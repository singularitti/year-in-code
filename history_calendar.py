"""Yearly calendar and authenticated private default-branch metadata, stored as CSV."""
import csv
from datetime import date, timedelta
from pathlib import Path
from collect import api, graphql, inventory, ORG

CALENDAR = """
query($start:DateTime!, $end:DateTime!) {
  viewer {
    id
    contributionsCollection(from:$start, to:$end) {
      totalCommitContributions totalIssueContributions totalPullRequestContributions
      totalPullRequestReviewContributions totalRepositoryContributions
      totalRepositoriesWithContributedCommits restrictedContributionsCount
      contributionCalendar {totalContributions weeks {contributionDays {date contributionCount}}}
    }
  }
}
"""


def save(path, fields, rows):
    """Replace only a complete table. No authentication details are serialized."""
    tmp = path.with_suffix('.writing')
    with tmp.open('w', newline='', encoding='utf-8') as f:
        writer = csv.writer(f, lineterminator='\n')
        writer.writerow(fields)
        writer.writerows(rows)
    tmp.replace(path)


def collect_year(year: int, end: str, dest: Path):
    days_path = dest / f'days-{year}.csv'
    stats_path = dest / f'calendar-{year}.csv'
    history_path = dest / f'history-{year}.csv'
    if days_path.is_file() and stats_path.is_file() and history_path.is_file():
        return
    window = dict(start=f'{year}-01-01T00:00:00Z', end=end)
    user = graphql(CALENDAR, **window)['viewer']
    c = user['contributionsCollection']
    cal = c['contributionCalendar']
    days = [(d['date'], d['contributionCount']) for w in cal['weeks'] for d in w['contributionDays']]
    start = date(year, 1, 1)
    n = (date.fromisoformat(end[:10]) - start).days + 1
    if [d for d, _ in days] != [str(start + timedelta(days=i)) for i in range(n)]:
        raise ValueError(f'Unexpected dates in {year}')
    stats = dict(commits=c['totalCommitContributions'], prs=c['totalPullRequestContributions'],
                 issues=c['totalIssueContributions'], reviews=c['totalPullRequestReviewContributions'],
                 repositories=c['totalRepositoryContributions'], restricted=c['restrictedContributionsCount'])
    total = cal['totalContributions']
    if sum(v for _, v in days) != total or sum(stats.values()) > total:
        raise ValueError(f'Contribution counts disagree for {year}')
    stats['other'] = total - sum(stats.values())
    stats.update(total=total, commit_repos=c['totalRepositoriesWithContributedCommits'], end=end)
    if not (stats_path.exists() and days_path.exists()):
        save(days_path, ['date', 'count'], days)
        save(stats_path, stats.keys(), [stats.values()])
    if not history_path.is_file():
        counts = inventory(user['id'], window)
        orgs = set(api(['user/memberships/orgs?state=active&per_page=100', '--paginate',
                        '--jq', '.[] | .organization.node_id']).splitlines())
        activity = [graphql(ORG, org=o, **window)['viewer']['contributionsCollection']
                    ['contributionCalendar']['totalContributions'] for o in orgs]
        counts.update(active_memberships=sum(v > 0 for v in activity),
                      membership_credits=sum(activity))
        save(history_path, counts.keys(), [counts.values()])
