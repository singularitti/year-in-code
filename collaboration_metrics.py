"""Count timestamped public or authorized GitHub collaboration metadata."""

from datetime import datetime, timezone
import json
import subprocess


_ACCOUNT = "query { viewer { login } }"
_SEARCH = """
query($search: String!, $cursor: String) {
  search(query: $search, type: ISSUE, first: 35, after: $cursor) {
    issueCount
    pageInfo { hasNextPage endCursor }
    nodes { FIELDS }
  }
}
"""
_THREAD = """
query($id: ID!, $cursor: String) {
  node(id: $id) { FIELDS }
}
"""
_PAGE = """
totalCount
pageInfo { hasPreviousPage startCursor }
nodes { id author { login } TIMESTAMP }
"""
_MERGES = "... on PullRequest { id mergedAt }"
_SEARCH_LIMIT = 1000


def _graphql(query, **variables):
    # Pass potentially identifying query variables via stdin. GitHub errors
    # sometimes echo those variables, so surface only a generic error.
    request = json.dumps({"query": query, "variables": variables})
    try:
        response = subprocess.run(
            ["gh", "api", "graphql", "--input", "-"],
            input=request,
            capture_output=True,
            text=True,
            timeout=90,
        )
        payload = json.loads(response.stdout)
    except (OSError, subprocess.TimeoutExpired, ValueError):
        raise RuntimeError("Could not read GitHub collaboration metadata.") from None
    return payload.get("data") or {}


def _search(term, fields):
    query = _SEARCH.replace("FIELDS", fields)
    cursor = None
    records = {}
    expected = 0
    received = 0
    while True:
        page = _graphql(query, search=term, cursor=cursor).get("search")
        if page is None:
            if cursor is None:
                raise RuntimeError("GitHub collaboration search was unavailable.")
            break
        expected = max(expected, page["issueCount"])
        nodes = page["nodes"] or []
        received += len(nodes)
        for node in nodes:
            if node and node.get("id"):
                records[node["id"]] = node
        info = page["pageInfo"]
        if not info["hasNextPage"] or received >= _SEARCH_LIMIT:
            break
        next_cursor = info["endCursor"]
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return records.values(), max(0, expected - len(records))


def _activity_fields(connection, timestamp, before=""):
    page_fields = _PAGE.replace("TIMESTAMP", timestamp)
    fragment = f"{{ id activity: {connection}(last: 100{before}) {{ {page_fields} }} }}"
    if connection == "reviews":
        return f"... on PullRequest {fragment}"
    return f"... on Issue {fragment} ... on PullRequest {fragment}"


def _thread_activity(thread, connection, timestamp):
    fields = _activity_fields(connection, timestamp, before=", before: $cursor")
    query = _THREAD.replace("FIELDS", fields)
    nodes = {}
    expected = 0
    cursor = None
    page = thread.get("activity")
    while page is not None:
        expected = max(expected, page["totalCount"])
        for node in page["nodes"] or []:
            if node and node.get("id"):
                nodes[node["id"]] = node
        info = page["pageInfo"]
        if not info["hasPreviousPage"]:
            return nodes.values(), len(nodes) < expected
        next_cursor = info["startCursor"]
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        result = _graphql(query, id=thread["id"], cursor=cursor).get("node")
        page = (result or {}).get("activity")
    return nodes.values(), True


def _timestamp(value):
    if not value.endswith("Z"):
        raise ValueError("Expected a UTC timestamp ending in Z.")
    return datetime.fromisoformat(value[:-1]).replace(tzinfo=timezone.utc)


def collect(start: str, end: str) -> dict[str, int]:
    """Return searchable merges, submitted reviews, and direct comments.

    The UTC interval includes both endpoints. Merges are for PRs authored by
    the account. Reviews and comments are interactions by the account on
    searchable threads. Counts are lower bounds when GitHub's search caps or
    hides results or a thread is unavailable. The incomplete count includes
    missing search records and known partially fetched threads.
    """
    lower, upper = _timestamp(start), _timestamp(end)
    if lower > upper:
        raise ValueError("The beginning of the interval must precede its end.")
    viewer = _graphql(_ACCOUNT).get("viewer") or {}
    login = viewer.get("login")
    if not login:
        raise RuntimeError("No authenticated GitHub account was available.")
    normalized_login = login.casefold()
    start_date = lower.date().isoformat()
    end_date = upper.date().isoformat()

    def in_window(value):
        return value is not None and lower <= _timestamp(value) <= upper

    merge_term = f"is:pr author:{login} merged:{start_date}..{end_date}"
    merges, missing = _search(merge_term, _MERGES)
    counts = {
        "merged": sum(in_window(pr.get("mergedAt")) for pr in merges),
        "merged_missing": missing,
        "reviews": 0,
        "comments": 0,
    }
    partial_threads = set()
    activity_searches = (
        ("reviews", "submittedAt", f"is:pr reviewed-by:{login}"),
        ("comments", "createdAt", f"commenter:{login}"),
    )
    for connection, timestamp, qualifier in activity_searches:
        # A thread may be updated after the end of the measurement window.
        # Use the individual activity timestamps to impose the upper bound.
        term = f"{qualifier} updated:>={start_date}"
        threads, unavailable = _search(term, _activity_fields(connection, timestamp))
        missing += unavailable
        counts[connection + "_missing"] = unavailable
        for thread in threads:
            records, incomplete = _thread_activity(thread, connection, timestamp)
            if incomplete:
                partial_threads.add(thread["id"])
                counts[connection + "_missing"] += 1
            counts[connection] += sum(
                ((record.get("author") or {}).get("login") or "").casefold()
                == normalized_login
                and in_window(record.get(timestamp))
                for record in records
            )
    counts["incomplete_threads"] = missing + len(partial_threads)
    return counts
