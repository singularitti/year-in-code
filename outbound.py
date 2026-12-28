"""Collect the viewer's submitted reviews and direct issue or PR comments."""

from __future__ import annotations

from collections import Counter
import csv
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from collaborators import ACCOUNT, ACTOR, PAGE, SEARCH_LIMIT, _graphql, _inside, _write


REVIEW_FIELDS = f"{PAGE} nodes {{ id submittedAt {ACTOR} }}"
SEARCH = f"""
query($term:String!, $login:String!, $cursor:String) {{
  search(query:$term, type:ISSUE, first:35, after:$cursor) {{
    issueCount pageInfo {{ hasNextPage endCursor }}
    nodes {{
      ... on PullRequest {{
        id reviews(author:$login, first:30) {{ {REVIEW_FIELDS} }}
      }}
    }}
  }}
}}
"""
MORE_REVIEWS = f"""
query($id:ID!, $login:String!, $cursor:String) {{
  node(id:$id) {{
    ... on PullRequest {{
      reviews(author:$login, first:100, after:$cursor) {{ {REVIEW_FIELDS} }}
    }}
  }}
}}
"""
COMMENTS = f"""
query($cursor:String) {{
  viewer {{
    issueComments(first:100, after:$cursor) {{ {PAGE} nodes {{ id createdAt }} }}
  }}
}}
"""
FIELDS = ("year", "reviews", "comments", "missing")


def _pages(first, more, count_field="totalCount", limit=None):
    records = {}
    expected = received = 0
    cursor = None
    page = first
    while page is not None:
        expected = max(expected, page[count_field])
        nodes = page["nodes"] or []
        received += len(nodes)
        records.update((item["id"], item) for item in nodes if item and item.get("id"))
        info = page["pageInfo"]
        if not info["hasNextPage"] or (limit is not None and received >= limit):
            return records, max(0, expected - len(records))
        next_cursor = info["endCursor"]
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
        page = more(cursor)
    return records, max(1, expected - len(records))


def _review_search(login, first, last):
    term = f"is:pr reviewed-by:{login} updated:{first.isoformat()}..{last.isoformat()}"

    def get(cursor):
        return _graphql(SEARCH, term=term, login=login, cursor=cursor).get("search")

    page = get(None)
    if page and page["issueCount"] > SEARCH_LIMIT and first < last:
        middle = first + (last - first) // 2
        earlier, lost_earlier = _review_search(login, first, middle)
        later, lost_later = _review_search(login, middle + timedelta(days=1), last)
        return earlier | later, lost_earlier + lost_later
    return _pages(page, get, count_field="issueCount", limit=SEARCH_LIMIT)


def collect(dest: Path, start: str, end: str) -> list[dict[str, int]]:
    """Reuse or populate outbound.csv for the inclusive UTC interval.

    Reviews come from searchable PRs and use submission timestamps. Comments
    come directly from the viewer's issue-comment connection, which also covers
    top-level comments on PRs. Inline review comments are outside this count.
    Each row repeats the known count of incomplete threads or unavailable
    records across the entire search because they cannot be assigned to years.
    """
    first = datetime.strptime(start, "%Y-%m-%dT%H:%M:%SZ").date()
    last = datetime.strptime(end, "%Y-%m-%dT%H:%M:%SZ").date()
    if start > end:
        raise ValueError("The beginning of the UTC interval must precede its end.")
    table = dest / "outbound.csv"
    window = dest / "outbound_window.csv"
    if table.exists() and window.exists() and table.stat().st_mtime_ns <= window.stat().st_mtime_ns:
        with window.open(newline="", encoding="utf-8") as stream:
            cached = next(csv.DictReader(stream), {})
        if cached.get("start_utc") == start and cached.get("end_utc") == end:
            with table.open(newline="", encoding="utf-8") as stream:
                return [{k: int(value) for k, value in row.items()} for row in csv.DictReader(stream)]

    viewer = _graphql(ACCOUNT)["viewer"]
    login = viewer["login"]
    # A relevant PR may have been updated again after the historical cutoff.
    today = datetime.now(timezone.utc).date()
    threads, missing = _review_search(login, first, max(today, last))
    reviews = {}
    for pr in threads.values():
        def more(cursor):
            node = _graphql(MORE_REVIEWS, id=pr["id"], login=login, cursor=cursor).get("node")
            return (node or {}).get("reviews")

        events, incomplete = _pages(pr.get("reviews"), more)
        missing += bool(incomplete)
        for identity, item in events.items():
            if (item.get("author") or {}).get("id") == viewer["id"]:
                reviews[identity] = item

    def comments_page(cursor):
        result = _graphql(COMMENTS, cursor=cursor).get("viewer")
        return (result or {}).get("issueComments")

    comments, unavailable = _pages(comments_page(None), comments_page)
    missing += unavailable
    review_totals = Counter(
        int(event["submittedAt"][:4]) for event in reviews.values()
        if _inside(event.get("submittedAt"), start, end)
    )
    comment_totals = Counter(
        int(event["createdAt"][:4]) for event in comments.values()
        if _inside(event.get("createdAt"), start, end)
    )
    rows = [
        dict(year=year, reviews=review_totals[year], comments=comment_totals[year], missing=missing)
        for year in range(first.year, last.year + 1)
    ]
    _write(table, FIELDS, rows)
    _write(window, ("start_utc", "end_utc"), [dict(start_utc=start, end_utc=end)])
    return rows
