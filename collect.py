"""Collect a private, identifier-free snapshot of GitHub profile activity."""
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
import json
import subprocess
from pathlib import Path

from collaboration_metrics import collect as collaboration

PROFILE = """
query($start: DateTime!, $end: DateTime!) {
  viewer {
    id
    contributionsCollection(from:$start, to:$end) {
      totalCommitContributions totalIssueContributions totalPullRequestContributions
      totalPullRequestReviewContributions totalRepositoryContributions
      restrictedContributionsCount totalRepositoriesWithContributedCommits
      contributionCalendar { totalContributions weeks { contributionDays {date contributionCount} } }
      commitContributionsByRepository(maxRepositories:100) {
        repository { primaryLanguage {name} }
        contributions {totalCount}
      }
    }
  }
}
"""
ORG = """
query($start: DateTime!, $end: DateTime!, $org: ID!) {
  viewer {
    contributionsCollection(from:$start, to:$end, organizationID:$org) {
      contributionCalendar {totalContributions}
    }
  }
}
"""
PRIVATE_HISTORY = """
query($ids:[ID!]!, $author:ID!, $start:GitTimestamp!, $end:GitTimestamp!, $cursor:String) {
  nodes(ids:$ids) {
    ... on Repository {
      id
      defaultBranchRef {
        target {
          ... on Commit {
            history(first:100, after:$cursor, author:{id:$author}, since:$start, until:$end) {
              totalCount nodes {oid} pageInfo {hasNextPage endCursor}
            }
          }
        }
      }
    }
  }
}
"""


def api(args, request=None):
    r = subprocess.run(['gh', 'api', *args], text=True, capture_output=True, input=request)
    if r.returncode:
        # The CLI's unfiltered response may contain identifiers.
        raise RuntimeError('GitHub request failed. Check gh auth status and rate limits.')
    return r.stdout


def graphql(query, **variables):
    doc = json.loads(api(['graphql', '--input', '-'],
                         json.dumps(dict(query=query, variables=variables))))
    if doc.get('errors'):
        raise RuntimeError('GitHub returned a partial GraphQL response.')
    return doc['data']


def write_csv(path, fields, rows):
    with path.open('x', newline='', encoding='utf-8') as f:
        out = csv.writer(f, lineterminator='\n')
        out.writerow(fields)
        out.writerows(rows)


def inventory(viewer, window):
    # REST affiliation defaults to owner, collaborator, and organization member.
    raw = api(['user/repos?per_page=100', '--paginate', '--jq',
               '.[] | [.node_id,.visibility,.owner.node_id] | @tsv'])
    repos = {}
    for row in raw.splitlines():
        node, visibility, owner = row.split('\t')
        repos[node] = (visibility, owner == viewer)
    counts = {}
    for kind in ('public', 'private', 'internal'):
        counts['accessible_' + kind] = sum(v == kind for v, _ in repos.values())
        counts['owned_' + kind] = sum(v == kind and own for v, own in repos.values())
    # A history check, never used to inflate the calendar or infer event types.
    private = [node for node, (visibility, _) in repos.items() if visibility == 'private']
    histories, distinct = [], set()
    for i in range(0, len(private), 20):
        batch = graphql(PRIVATE_HISTORY, ids=private[i:i + 20], author=viewer, **window)
        for repo in batch['nodes']:
            ref = repo and repo.get('defaultBranchRef')
            if not ref or 'history' not in ref['target']:
                continue
            history = ref['target']['history']
            expected = history['totalCount']
            commits = set()
            while True:
                commits.update(item['oid'] for item in history['nodes'])
                info = history['pageInfo']
                if not info['hasNextPage']:
                    break
                more = graphql(PRIVATE_HISTORY, ids=[repo['id']], author=viewer,
                               cursor=info['endCursor'], **window)
                history = more['nodes'][0]['defaultBranchRef']['target']['history']
            if len(commits) != expected:
                raise ValueError('Incomplete private commit history.')
            histories.append(expected)
            distinct.update(commits)
    counts['private_branches_read'] = len(histories)
    counts['private_branches_active'] = sum(n > 0 for n in histories)
    counts['private_branch_entries'] = sum(histories)
    counts['private_branch_commits'] = len(distinct)
    return counts


def collect(year, dest: Path):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    first = datetime(year, 1, 1, tzinfo=timezone.utc)
    last = min(now, first.replace(year=year + 1) - timedelta(seconds=1))
    if first > last:
        raise ValueError('The selected year has not started.')
    window = dict(start=first.strftime('%FT%TZ'), end=last.strftime('%FT%TZ'))
    print('Reading profile calendar and repository language totals…', flush=True)
    viewer = graphql(PROFILE, **window)['viewer']
    c = viewer['contributionsCollection']
    cal = c['contributionCalendar']
    days = [(d['date'], d['contributionCount'])
            for w in cal['weeks'] for d in w['contributionDays']]
    expected = [(first + timedelta(days=i)).date().isoformat()
                for i in range((last - first).days + 1)]
    if [date for date, _ in days] != expected:
        raise ValueError('Incomplete or unordered daily calendar')
    totals = dict(commits=c['totalCommitContributions'],
                  restricted=c['restrictedContributionsCount'],
                  pull_requests=c['totalPullRequestContributions'],
                  issues=c['totalIssueContributions'],
                  repositories=c['totalRepositoryContributions'],
                  review_credit=c['totalPullRequestReviewContributions'])
    count = cal['totalContributions']
    if sum(n for _, n in days) != count or sum(totals.values()) > count:
        raise ValueError('The calendar, categories and daily totals do not reconcile.')
    totals['other_contributions'] = count - sum(totals.values())
    langs = Counter()
    for repo in c['commitContributionsByRepository']:
        language = repo['repository']['primaryLanguage']
        langs[language['name'] if language else 'Unclassified'] += repo['contributions']['totalCount']
    if sum(langs.values()) > totals['commits']:
        raise ValueError('More language assignments than visible commits.')
    if sum(langs.values()) < totals['commits']:
        langs['Unassigned'] = totals['commits'] - sum(langs.values())
    print('Checking repository access and active organization memberships…', flush=True)
    totals.update(total=count, commit_repos=c['totalRepositoriesWithContributedCommits'],
                  **inventory(viewer['id'], window))
    orgs = set(api(['user/memberships/orgs?state=active&per_page=100', '--paginate',
                    '--jq', '.[] | .organization.node_id']).splitlines())
    orgs_check = set(api(['user/orgs?per_page=100', '--paginate',
                          '--jq', '.[] | .node_id']).splitlines())
    if orgs != orgs_check:
        raise ValueError('Organization membership inventories disagree.')
    projects = [graphql(ORG, org=org, **window)['viewer']['contributionsCollection']
                ['contributionCalendar']['totalContributions'] for org in orgs]
    totals.update(memberships=len(orgs), active_orgs=sum(n > 0 for n in projects),
                  org_contributions=sum(projects))
    print('Counting separately dated collaboration activity…', flush=True)
    totals.update(collaboration(**window))
    write_csv(dest / 'days.csv', ['date', 'contributions'], days)
    write_csv(dest / 'metrics.csv', ['metric', 'value'], totals.items())
    write_csv(dest / 'languages.csv', ['repository_primary_language', 'commit_contributions'],
              langs.most_common())
    write_csv(dest / 'window.csv', ['start_utc', 'end_utc', 'collected_utc'],
              [(window['start'], window['end'], now.strftime('%FT%TZ'))])
    print('Reconciled', count, 'contributions across', len(days), 'dates.', flush=True)
