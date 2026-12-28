"""Cache per-year PR collaboration counts and an owner-only account lookup.

A partner gets one credit per pull request opened by the viewer during the
year if they submitted a review or posted a top-level comment by that year's
cutoff. The authenticated PR inventory and repository permissions bound the
observed activity.
"""

from __future__ import annotations

from collections import Counter
from datetime import date, datetime, timedelta, timezone
import csv
import json
import os
from pathlib import Path
import re
import subprocess
from time import sleep


ACCOUNT = "query { viewer { id login } }"
ACTOR = "author { __typename login ... on Node { id } }"
PR_SEARCH = """
query($term: String!, $after: String) {
  search(query:$term, type:ISSUE, first:50, after:$after) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { ... on PullRequest { FIELDS } }
  }
}
"""
PAGE = "totalCount pageInfo { hasNextPage endCursor }"
PR_FIELDS = """
id createdAt mergedAt
repository { visibility }
reviews(first:16) { PAGE nodes { id submittedAt ACTOR } }
comments(first:16) { PAGE nodes { id createdAt ACTOR } }
""".replace("PAGE", PAGE).replace("ACTOR", ACTOR)
VIEWER_PRS = (
    "query($after:String) { viewer { pullRequests(first:80, after:$after, "
    "orderBy:{field:CREATED_AT, direction:ASC}) { " + PAGE
    + " nodes { " + PR_FIELDS.replace("first:16", "first:8") + " } } } }"
)
THREAD = """
query($id:ID!, $after:String) {
  node(id:$id) { ... on PullRequest { FIELDS } }
}
"""
MERGES = "id mergedAt"
SEARCH_LIMIT = 1000
YEARLY_FIELDS = ("alias", "threads", "bot", "reviews", "comments")
LOOKUP_FIELDS = ("alias", "account", "account_type", "node_id")
SUMMARY_FIELDS = (
    "year", "start_utc", "end_utc", "prs", "merged", "merged_all", "humans",
    "bots", "covered", "missing", "missing_merges", "partner_prs", "bot_prs",
    "unknown_events", "reviews", "comments", "public_prs", "private_prs",
    "internal_prs",
)


def _graphql(query, **variables):
    request = json.dumps(dict(query=query, variables=variables))
    for attempt in range(4):
        retry_in = 2 ** attempt
        try:
            sleep(1.0)
            result = subprocess.run(
                ["gh", "api", "graphql", "--include", "--input", "-"],
                input=request,
                text=True,
                capture_output=True,
                timeout=75,
            )
            header, _, body = result.stdout.partition("\n\n")
            if not header.startswith("HTTP/"):
                body = result.stdout
                header = ""
            limited = ("secondary rate limit" in (body + result.stderr).casefold()
                       or bool(re.match(r"HTTP/\S+ 429\b", header)))
            if limited:
                retry_after = re.search(r"^Retry-After:\s*(\d+)", header, re.I | re.M)
                retry_in = max(int(retry_after[1]) if retry_after else 0, 60 * 2 ** attempt)
            else:
                response = json.loads(body)
                data = response.get("data")
                if data:
                    return data
                errors = {error.get("type") for error in response.get("errors", [])}
                if "RATE_LIMITED" in errors:
                    retry_in = 60 * 2 ** attempt
                elif not errors & {"INTERNAL", "TIMEOUT"}:
                    break
        except (ValueError, subprocess.TimeoutExpired):
            pass
        except OSError:
            break
        if attempt < 3:
            sleep(retry_in)
    raise RuntimeError("GitHub collaboration request failed. Check CLI access and rate limits.") from None


def _search(login, qualifier, first, last, fields):
    # Split exceptionally large searches by calendar date to stay below 1000.
    term = f"is:pr author:{login} {qualifier}:{first.isoformat()}..{last.isoformat()}"
    query = PR_SEARCH.replace("FIELDS", fields)
    if fields == MERGES:
        query = query.replace("first:50", "first:100")
    page = _graphql(query, term=term, after=None).get("search")
    if page is None:
        raise RuntimeError("GitHub collaboration search was unavailable.")
    expected = page["issueCount"]
    if expected > SEARCH_LIMIT and first < last:
        middle = first + (last - first) // 2
        earlier, lost_earlier = _search(login, qualifier, first, middle, fields)
        later, lost_later = _search(login, qualifier, middle + timedelta(days=1), last, fields)
        return earlier | later, lost_earlier + lost_later

    records = {}
    cursor = None
    received = 0
    while page:
        nodes = page["nodes"] or []
        received += len(nodes)
        for node in nodes:
            if node and node.get("id"):
                records[node["id"]] = node
        info = page["pageInfo"]
        next_cursor = info["endCursor"]
        if (received >= SEARCH_LIMIT or not info["hasNextPage"]
                or not next_cursor or next_cursor == cursor):
            break
        cursor = next_cursor
        page = _graphql(query, term=term, after=cursor).get("search")
    return records, max(0, expected - len(records))


def _interaction_events(pr, connection, timestamp):
    query = THREAD.replace(
        "FIELDS",
        f"{connection}(first:100, after:$after) {{ {PAGE} nodes {{ id {timestamp} {ACTOR} }} }}",
    )
    nodes = {}
    cursor = None
    expected = 0
    page = pr.get(connection)
    while page is not None:
        expected = max(expected, page["totalCount"])
        for node in page["nodes"] or []:
            if node and node.get("id"):
                nodes[node["id"]] = node
        info = page["pageInfo"]
        next_cursor = info["endCursor"]
        if not info["hasNextPage"]:
            return nodes.values(), len(nodes) == expected
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        answer = _graphql(query, id=pr["id"], after=cursor).get("node")
        page = (answer or {}).get(connection)
    return nodes.values(), False


def _write(path, fields, rows):
    # Rename from the same directory so interrupted writes cannot look cached.
    temp = path.with_suffix(f".{os.getpid()}.pending")
    try:
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600),
                       "w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def _lookup(path):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as stream:
        return {row["node_id"]: row for row in csv.DictReader(stream)}


def _inside(timestamp, start, end):
    return timestamp is not None and start <= timestamp <= end


def _account_type(actor):
    if not actor or not actor.get("id") or not actor.get("login"):
        return None
    if actor["__typename"] == "Bot" or actor["login"].casefold().endswith("[bot]"):
        return "bot"
    if actor["__typename"] == "User":
        return "user"
    return None


def _cached(year, start, end, dest):
    table = dest / f"partners-{year}.csv"
    coverage = dest / f"partner_summary-{year}.csv"
    lookup_path = dest / "partner_lookup.csv"
    if table.is_file() and coverage.is_file() and lookup_path.is_file():
        with coverage.open(newline="", encoding="utf-8") as stream:
            cached = next(csv.DictReader(stream), {})
        if (cached.get("start_utc") == start and cached.get("end_utc") == end
                and table.stat().st_mtime_ns <= coverage.stat().st_mtime_ns):
            return {key: value if key.endswith("_utc") else int(value)
                    for key, value in cached.items()}
    return None


def collect_year(year: int, end: str, dest: Path) -> dict[str, int | str]:
    """Reuse a cached year or run an independent search for one UTC year."""
    start = f"{year:04d}-01-01T00:00:00Z"
    last = datetime.strptime(end, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
    if last.year != year:
        raise ValueError("The cutoff must fall in the selected UTC year.")
    cached = _cached(year, start, end, dest)
    if cached is not None:
        return cached
    first = date(year, 1, 1)
    viewer = _graphql(ACCOUNT)["viewer"]
    prs, missing_search = _search(viewer["login"], "created", first, last.date(), PR_FIELDS)
    all_merges, missing_merges = _search(viewer["login"], "merged", first, last.date(), MERGES)
    merged_all = sum(_inside(pr["mergedAt"], start, end) for pr in all_merges.values())
    return _summarize(viewer, prs.values(), merged_all, missing_search, missing_merges,
                      year, start, end, dest)


def collect_history(start: str, end: str, dest: Path) -> list[dict[str, int | str]]:
    """Fetch authored PRs once and apply the same identity and time rules by year."""
    first = datetime.strptime(start, "%Y-%m-%dT%H:%M:%SZ")
    last = datetime.strptime(end, "%Y-%m-%dT%H:%M:%SZ")
    if (first.month, first.day, first.hour, first.minute, first.second) != (1, 1, 0, 0, 0):
        raise ValueError("The first comparison year must start at midnight on January 1.")
    if first > last:
        raise ValueError("The beginning of the UTC interval must precede its end.")
    years = range(first.year, last.year + 1)
    window = dest / "partner_history_window.csv"
    if window.exists():
        with window.open(newline="", encoding="utf-8") as stream:
            metadata = next(csv.DictReader(stream), {})
        if metadata.get("start_utc") == start and metadata.get("end_utc") == end:
            snapshots = [_cached(year, f"{year}-01-01T00:00:00Z",
                                 end if year == last.year else f"{year}-12-31T23:59:59Z", dest)
                         for year in years]
            if all(snapshot is not None for snapshot in snapshots):
                return snapshots

    viewer = _graphql(ACCOUNT)["viewer"]
    prs = {}
    cursor = None
    expected = 0
    incomplete = False
    while True:
        result = _graphql(VIEWER_PRS, after=cursor).get("viewer")
        page = (result or {}).get("pullRequests")
        if page is None:
            incomplete = True
            break
        expected = max(expected, page["totalCount"])
        prs.update((pr["id"], pr) for pr in page["nodes"] or [] if pr and pr.get("id"))
        info = page["pageInfo"]
        after = info["endCursor"]
        if not info["hasNextPage"]:
            break
        if not after or after == cursor:
            incomplete = True
            break
        cursor = after
    if not prs and incomplete:
        raise RuntimeError("The viewer's pull request connection was unavailable.")

    missing = max(int(incomplete), expected - len(prs))
    summaries = []
    for year in years:
        year_start = f"{year}-01-01T00:00:00Z"
        year_end = end if year == last.year else f"{year}-12-31T23:59:59Z"
        merged_all = sum(_inside(pr["mergedAt"], year_start, year_end) for pr in prs.values())
        summaries.append(_summarize(viewer, prs.values(), merged_all, missing, missing,
                                    year, year_start, year_end, dest))
    _write(window, ("start_utc", "end_utc"), [dict(start_utc=start, end_utc=end)])
    return summaries


def _summarize(viewer, prs, merged_all, missing_search, missing_merges, year, start, end, dest):
    table = dest / f"partners-{year}.csv"
    coverage = dest / f"partner_summary-{year}.csv"
    lookup_path = dest / "partner_lookup.csv"
    counts = Counter()
    visibility = Counter()
    lookup = _lookup(lookup_path)
    actors = {}
    seen = set()
    connections = {"reviews": "submittedAt", "comments": "createdAt"}
    for pr in prs:
        if not _inside(pr["createdAt"], start, end):
            continue
        counts["prs"] += 1
        counts["merged"] += _inside(pr["mergedAt"], start, end)
        repository = pr.get("repository") or {}
        visibility[repository.get("visibility")] += 1
        fully_read = True
        partner_types = set()
        for connection, timestamp in connections.items():
            events, full = _interaction_events(pr, connection, timestamp)
            fully_read &= full
            for event in events:
                if not _inside(event.get(timestamp), start, end):
                    continue
                actor = event.get("author")
                if actor and actor.get("id") == viewer["id"]:
                    continue
                counts[connection] += 1
                actor_type = _account_type(actor)
                if actor_type is None:
                    counts["unknown_events"] += 1
                    continue
                identity = actor["id"]
                actors[identity] = dict(account=actor["login"], account_type=actor_type)
                partner_types.add(actor_type)
                key = (identity, pr["id"], connection)
                seen.add(key)
        counts["covered"] += fully_read
        counts["partner_prs"] += "user" in partner_types
        counts["bot_prs"] += "bot" in partner_types

    # Keep the same aliases as long as this run's shared private lookup is kept.
    # Stable numeric aliases contain no GitHub identifiers. IDs are local-only.
    next_id = max((int(row["alias"].split()[-1]) for row in lookup.values()), default=0)
    for identity in sorted(actors):
        if identity not in lookup:
            next_id += 1
            lookup[identity] = dict(alias=f"Partner {next_id:04d}", node_id=identity)
        lookup[identity].update(actors[identity])
    participants = Counter(identity for identity, _ in {(a, p) for a, p, _ in seen})
    review_threads = Counter(a for a, _, kind in seen if kind == "reviews")
    comment_threads = Counter(a for a, _, kind in seen if kind == "comments")
    rankings = [
        dict(alias=lookup[identity]["alias"], threads=threads,
             bot=int(actors[identity]["account_type"] == "bot"),
             reviews=review_threads[identity], comments=comment_threads[identity])
        for identity, threads in participants.items()
    ]
    rankings.sort(key=lambda row: (row["bot"], -row["threads"], row["alias"]))
    summary = dict(
        year=year, start_utc=start, end_utc=end, prs=counts["prs"],
        merged=counts["merged"],
        merged_all=merged_all,
        humans=sum(row["bot"] == 0 for row in rankings),
        bots=sum(row["bot"] == 1 for row in rankings),
        covered=counts["covered"],
        missing=missing_search + counts["prs"] - counts["covered"],
        missing_merges=missing_merges,
        partner_prs=counts["partner_prs"],
        bot_prs=counts["bot_prs"],
        unknown_events=counts["unknown_events"],
        reviews=counts["reviews"],
        comments=counts["comments"],
        public_prs=visibility["PUBLIC"],
        private_prs=visibility["PRIVATE"],
        internal_prs=visibility["INTERNAL"],
    )
    _write(lookup_path, LOOKUP_FIELDS, sorted(lookup.values(), key=lambda row: row["alias"]))
    _write(table, YEARLY_FIELDS, rankings)
    _write(coverage, SUMMARY_FIELDS, [summary])
    return summary
