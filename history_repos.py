"""Cache attributed repository, organization, and Linguist activity by year."""

from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, timezone
import fcntl
import os
from pathlib import Path
import re

from collect import graphql


CAP = 100
SCHEMA = 1
CATEGORIES = {
    'commits': ('commit', 'Commits'),
    'prs': ('pullRequest', 'PullRequests'),
    'issues': ('issue', 'Issues'),
    'reviews': ('pullRequestReview', 'PullRequestReviews'),
}
REPO_FIELDS = 'alias org visibility language commits prs issues reviews languages label'.split()
ORG_FIELDS = ['alias', *CATEGORIES]
LOOKUP_FIELDS = ['alias', 'id', 'name']
COVERAGE_FIELDS = [
    'year', 'start_utc', 'end_utc', 'schema', 'collected_utc',
    'restricted_contributions', 'repos_without_language_metadata',
    *CATEGORIES, *(f'unassigned_{kind}' for kind in CATEGORIES),
]
REPOSITORY = """
id name nameWithOwner visibility
owner { __typename id login }
primaryLanguage { name }
"""
LANGUAGES = """
query($ids:[ID!]!, $cursor:String) {
  nodes(ids:$ids) {
    ... on Repository {
      id
      languages(first:100, after:$cursor) {
        nodes { name }
        pageInfo { hasNextPage endCursor }
      }
    }
  }
}
"""


def _collection_query():
    fields = ['restrictedContributionsCount']
    for action, noun in CATEGORIES.values():
        filters = 'excludeFirst:false, excludePopular:false' if action in ('issue', 'pullRequest') else ''
        count_scope = f'({filters})' if filters else ''
        grouping_scope = f', {filters}' if filters else ''
        total = action[0].upper() + action[1:]
        fields += [
            f'total{total}Contributions',
            f'totalRepositoriesWithContributed{noun}{count_scope}',
            f'{action}ContributionsByRepository(maxRepositories:{CAP}{grouping_scope}) '
            f'{{ repository {{ {REPOSITORY} }} contributions {{ totalCount }} }}',
        ]
    return (
        'query($start:DateTime!, $end:DateTime!) { viewer { login '
        'contributionsCollection(from:$start,to:$end) {'
        + '\n'.join(fields) + '} } }'
    )


def _iso(instant):
    return instant.strftime('%FT%TZ')


def _grouped(start, end):
    viewer = graphql(_collection_query(), start=_iso(start), end=_iso(end))['viewer']
    collection = viewer['contributionsCollection']
    metadata, credits, totals, truncated = {}, {}, {}, set()
    for kind, (action, noun) in CATEGORIES.items():
        field = f'total{action[0].upper() + action[1:]}Contributions'
        rows = collection[f'{action}ContributionsByRepository']
        totals[kind] = collection[field]
        credits[kind] = Counter()
        for row in rows:
            repo = row['repository']
            metadata[repo['id']] = repo
            credits[kind][repo['id']] += row['contributions']['totalCount']
        if collection[f'totalRepositoriesWithContributed{noun}'] > len(rows):
            truncated.add(kind)
        elif len(rows) == CAP and sum(credits[kind].values()) < totals[kind]:
            truncated.add(kind)
    return viewer['login'], metadata, credits, totals, truncated, collection['restrictedContributionsCount']


def _credits(start, end):
    login, metadata, credits, totals, capped, restricted = _grouped(start, end)
    days = (end.date() - start.date()).days
    if capped and days:
        # The service accepts an inclusive interval. Bisect at midnight UTC.
        midpoint = start + timedelta(days=(days + 1) // 2)
        _, left_meta, left, _, _ = _credits(start, midpoint - timedelta(seconds=1))
        _, right_meta, right, _, _ = _credits(midpoint, end)
        metadata.update(left_meta)
        metadata.update(right_meta)
        for kind in capped:
            credits[kind] = left[kind] + right[kind]
    if any(sum(credits[kind].values()) > total for kind, total in totals.items()):
        raise ValueError('Repository contributions exceed the matching profile category.')
    return login, metadata, credits, totals, restricted


def _languages(ids):
    languages = {}
    missing = set(ids)
    for offset in range(0, len(ids), 25):
        batch = ids[offset:offset + 25]
        for repo in graphql(LANGUAGES, ids=batch, cursor=None)['nodes']:
            if not repo or not repo.get('languages'):
                continue
            repo_id = repo['id']
            page = repo['languages']
            names = set()
            seen = set()
            while True:
                names.update(lang['name'] for lang in page['nodes'] if lang)
                info = page['pageInfo']
                if not info['hasNextPage']:
                    missing.discard(repo_id)
                    break
                cursor = info['endCursor']
                if not cursor or cursor in seen:
                    raise ValueError('Invalid GitHub language page cursor.')
                seen.add(cursor)
                more = graphql(LANGUAGES, ids=[repo_id], cursor=cursor)['nodes'][0]
                if not more or not more.get('languages'):
                    break
                page = more['languages']
            languages[repo_id] = '|'.join(sorted(names, key=str.casefold))
    return languages, missing


def _read_csv(path):
    if not path.is_file():
        return []
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def _replace_csv(path, fields, rows):
    staged = path.with_name(path.name + '.building')
    fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'w', newline='', encoding='utf-8') as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)
    staged.replace(path)


def _alias(names, lookup_path, prefix):
    entries = _read_csv(lookup_path)
    records = {row['id']: row for row in entries}
    greatest = max((int(row['alias'][len(prefix):]) for row in entries), default=0)
    for node, name in sorted(names.items(), key=lambda pair: pair[1].casefold()):
        if node in records:
            records[node]['name'] = name
        else:
            greatest += 1
            records[node] = {'alias': f'{prefix} {greatest:03d}', 'id': node, 'name': name}
    _replace_csv(lookup_path, LOOKUP_FIELDS, records.values())
    return {node: row['alias'] for node, row in records.items()}


def _label(repo, identifying_names):
    name = repo['name']
    if repo['visibility'] != 'PUBLIC' or not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,39}', name):
        return ''
    normalized = re.sub(r'[^a-z0-9]', '', name.lower())
    return '' if any(part in normalized for part in identifying_names) else name


def collect_year(year: int, end: str, dest: Path):
    """Store cached attribution tables in an existing owner-only directory.

    Totals are profile credits for the UTC interval. The organization ranking
    attributes those credits to each repository's current owner. GitHub's
    restricted contribution count includes credit for which it supplies no
    repository. Languages describe the repository at collection time.
    """
    start = datetime(year, 1, 1, tzinfo=timezone.utc)
    if not end.endswith('Z'):
        raise ValueError('Expected a UTC cutoff ending in Z.')
    finish = datetime.fromisoformat(end[:-1]).replace(tzinfo=timezone.utc)
    if finish < start or finish.year != year:
        raise ValueError('Repository history cutoff must be inside its year.')
    if os.stat(dest).st_mode & 0o077:
        raise ValueError('Repository caches require an owner-only directory.')
    repo_path = dest / f'repos-{year}.csv'
    org_path = dest / f'orgs-{year}.csv'
    coverage_path = dest / f'repo_coverage-{year}.csv'
    repo_lookup = dest / 'repo_lookup.csv'
    org_lookup = dest / 'org_lookup.csv'

    lock = os.open(dest / 'repo_cache.lock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(lock, 'w') as guard:
        fcntl.flock(guard, fcntl.LOCK_EX)
        if all(path.is_file() for path in (repo_path, org_path, repo_lookup, org_lookup)):
            checkpoints = _read_csv(coverage_path)
            if checkpoints and checkpoints[0]['end_utc'] == _iso(finish) and checkpoints[0]['schema'] == str(SCHEMA):
                return

        login, metadata, credits, totals, restricted = _credits(start, finish)
        ids = sorted(set().union(*credits.values()))
        languages, no_metadata = _languages(ids)
        repos = _alias({node: metadata[node]['nameWithOwner'] for node in ids}, repo_lookup, 'Repo')
        owners = {node: metadata[node]['owner'] for node in ids}
        orgs = _alias({owner['id']: owner['login'] for owner in owners.values()
                       if owner['__typename'] == 'Organization'}, org_lookup, 'Org')
        identifying_names = {
            part for name in [login, *(owner['login'] for owner in owners.values())]
            if (part := re.sub(r'[^a-z0-9]', '', name.lower()))
        }
        org_totals = defaultdict(Counter)
        records = []
        for node in ids:
            repo, owner = metadata[node], owners[node]
            org = orgs[owner['id']] if owner['__typename'] == 'Organization' else ''
            counts = {kind: credits[kind][node] for kind in CATEGORIES}
            if org:
                org_totals[org].update(counts)
            records.append({
                'alias': repos[node], 'org': org,
                'visibility': repo['visibility'].lower(),
                'language': (repo['primaryLanguage'] or {}).get('name', ''),
                'languages': languages.get(node, ''),
                'label': _label(repo, identifying_names),
                **counts,
            })

        def score(row):
            return (-sum(row[kind] for kind in CATEGORIES), row['alias'])

        # Invalidate a previous cutoff before replacing any of its output tables.
        if coverage_path.exists():
            _replace_csv(coverage_path, COVERAGE_FIELDS, [])
        _replace_csv(repo_path, REPO_FIELDS, sorted(records, key=score))
        org_records = [{'alias': org, **counts} for org, counts in org_totals.items()]
        _replace_csv(org_path, ORG_FIELDS, sorted(org_records, key=score))
        coverage = {
            'year': year, 'start_utc': _iso(start), 'end_utc': _iso(finish),
            'schema': SCHEMA, 'collected_utc': _iso(datetime.now(timezone.utc)),
            'restricted_contributions': restricted,
            'repos_without_language_metadata': len(no_metadata),
            **totals, **{f'unassigned_{kind}': total - sum(credits[kind].values())
                         for kind, total in totals.items()},
        }
        _replace_csv(coverage_path, COVERAGE_FIELDS, [coverage])
