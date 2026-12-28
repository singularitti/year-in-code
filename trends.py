"""Build the same year-level measures and rankings from offline, private CSV snapshots."""
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import csv
from history_calendar import save

KINDS = ('commits','prs','issues','reviews')


def read(path):
    with path.open(newline='',encoding='utf-8') as f:
        return list(csv.DictReader(f))


def table(path, records):
    fields = list(records[0])
    save(path, fields, ([row[key] for key in fields] for row in records))


def points(r):
    return sum(int(r[k]) for k in KINDS)


def best(counts):
    # A stable alias is used only for displaying a representative of a tie.
    if not counts:
        return '—', 0, 0
    peak = max(counts.values())
    winners = sorted(k for k,v in counts.items() if v==peak)
    return winners[0], peak, len(winners)


def summarize(src:Path, out:Path):
    cutoff=read(src/'calendar-2026.csv')[0]['end']
    start='2017-01-01T00:00:00Z'
    for window in ('outbound_window','partner_history_window'):
        row=read(src/f'{window}.csv')[0]
        if (row['start_utc'],row['end_utc'])!=(start,cutoff):
            raise ValueError(f'Different observation interval for {window}')
    scans=read(src/'file_coverage.csv')
    expected={r['alias'] for p in src.glob('repos-*.csv') for r in read(p) if int(r['commits'])}
    expected.update(r['alias'] for r in read(src/'private_lookup.csv'))
    if len(scans)!=len(expected) or {r['alias'] for r in scans}!=expected:
        raise ValueError('The file-language scan is still incomplete.')
    if any(r['start']!=start or r['end']!=cutoff for r in scans):
        raise ValueError('The file-language snapshot does not match the calendar.')
    outbound = {int(r['year']):r for r in read(src/'outbound.csv')}
    file_counts = defaultdict(Counter)
    file_commits = defaultdict(Counter)
    file_repos = defaultdict(set)
    for row in read(src/'file_languages.csv'):
        y=int(row['year'])
        lang=(row['language'] or 'Unclassified',row['category'])
        file_counts[y][lang]+=int(row['file_changes'])
        file_commits[y][lang]+=int(row['commits'])
        file_repos[y,lang].add(row['alias'])
    annual, languages, rankings, monthly, film = [],[],[],[],[]
    for year in range(2017,2027):
        def rows(name):
            return read(src/f'{name}-{year}.csv')
        def info(name):
            return rows(name)[0]
        cal = info('calendar')
        details=info('history')
        summary=info('partner_summary')
        coverage=info('repo_coverage')
        if not (cal['end']==summary['end_utc']==coverage['end_utc']):
            raise ValueError(f'Inconsistent data windows in {year}')
        days = rows('days')
        values = [int(day['count']) for day in days]
        if sum(values)!=int(cal['total']):
            raise ValueError(f'Daily contributions disagree in {year}')
        cumulative = 0
        for month, days_in_month in groupby(days, key=lambda day:day['date'][:7]):
            month_counts=[int(r['count']) for r in days_in_month]
            cumulative+=sum(month_counts)
            monthly.append(dict(month=month,total=sum(month_counts),year_to_date=cumulative,
                                active_days=sum(v>0 for v in month_counts),maximum=max(month_counts)))
        streak, best_run, last = 0,0,0
        for i,n in enumerate(values):
            streak = streak+1 if n else 0
            if streak>best_run:
                best_run,last=streak,i
        repos,orgs,partners=rows('repos'),rows('orgs'),rows('partners')
        for kind in KINDS:
            if sum(int(r[kind]) for r in repos)+int(coverage['unassigned_'+kind])!=int(cal[kind]):
                raise ValueError(f'Unreconciled {kind} in {year}')
        repo={r['alias']:points(r) for r in repos}
        org={r['alias']:points(r) for r in orgs}
        check=Counter()
        for r in repos:
            if r['org']:
                check[r['org']]+=points(r)
        if dict(check)!=org:
            raise ValueError(f'Organization totals disagree in {year}')
        humans={r['alias']:int(r['threads']) for r in partners if not int(r['bot'])}
        bots={r['alias']:int(r['threads']) for r in partners if int(r['bot'])}
        private={r['alias']:int(r['commits']) for r in read(src/'file_commits.csv')
                 if r['year']==str(year) and r['alias'].startswith('Private ')}
        leaders={}
        for view,counts in [('repo',repo),('org',org),('partner',humans),('bot',bots),('private',private)]:
            a,n,tied=best(counts)
            leaders.update({f'top_{view}':a,f'{view}_points':n,f'{view}_ties':tied})
            rank,prev=0,None
            for pos,(alias,v) in enumerate(sorted(counts.items(),key=lambda pair:(-pair[1],pair[0])),1):
                if v!=prev:
                    rank,prev=pos,v
                rankings.append(dict(year=year,kind=view,rank=rank,alias=alias,score=v))
        primary, tags=Counter(),Counter()
        for r in repos:
            commits=int(r['commits'])
            if commits:
                primary[r['language'] or 'Unclassified']+=commits
                tags.update(set(r['languages'].split('|'))-{''})
        if int(coverage['unassigned_commits']):
            primary['Unassigned']+=int(coverage['unassigned_commits'])
        files=file_counts[year]
        code={name:n for (name,cat),n in files.items() if cat=='code' and n}
        for name in sorted(set(primary)|set(tags)|{k[0] for k in files}):
            groups=[k for k in files if k[0]==name]
            languages.append(dict(year=year,language=name,
                primary_commit_credits=primary[name],tagged_repos=tags[name],
                path_categories='|'.join(sorted(k[1] for k in groups)),
                file_changes=sum(files[k] for k in groups),
                code_file_changes=code.get(name,0),
                commits_touching_language=sum(file_commits[year][k] for k in groups),
                repos_with_file_changes=len(set().union(*(file_repos[year,k] for k in groups)))))
        record = dict(year=year,**cal,active_days=sum(n>0 for n in values),
            streak_days=best_run,streak_from=days[last-best_run+1]['date'],streak_to=days[last]['date'],
            peak_day=days[values.index(max(values))]['date'], peak=max(values),
            repos=len(repo),orgs=len(org),partners=len(humans),bots=len(bots),
            org_credits=sum(org.values()),distinct_primary=len(set(primary)-{'Unclassified','Unassigned'}),
            tagged_languages=len(tags),code_languages=len(code),lead_primary=best(primary)[0],
            lead_touched=best(code)[0],**leaders,
            private_commits=details['private_branch_commits'],private_repos=details['private_branches_active'],
            current_org_credits=details['membership_credits'],active_memberships=details['active_memberships'],
            merged=summary['merged_all'],opened_searchable=summary['prs'],
            merged_same_year=summary['merged'],partner_prs=summary['partner_prs'],
            pr_missing=summary['missing'],merge_missing=summary['missing_merges'],
            submitted_reviews=outbound[year]['reviews'],comments=outbound[year]['comments'],
            missing_outbound=outbound[year]['missing'])
        annual.append(record)
        film.append({k:record[k] for k in ('year','total','active_days','commits','prs',
                    'repos','orgs','partners','merged','private_commits','code_languages','end',
                    'top_repo','repo_points','top_org','org_points','top_partner','partner_points',
                    'partner_ties','partner_prs','restricted','submitted_reviews','comments','streak_days')})
    table(out/'annual.csv',annual)
    table(out/'monthly.csv',monthly)
    table(out/'languages.csv',languages)
    table(out/'rankings.csv',rankings)
    overall=[]
    for view in ('repo','org','partner','bot','private'):
        counts,years=Counter(),Counter()
        for r in rankings:
            if r['kind']==view:
                counts[r['alias']]+=r['score']
                years[r['alias']]+=1
        prev=None
        for i,(label,n) in enumerate(sorted(counts.items(),key=lambda kv:(-kv[1],kv[0])),1):
            if n!=prev:
                rank,prev=i,n
            overall.append(dict(kind=view,rank=rank,alias=label,score=n,years_active=years[label]))
    table(out/'all_time.csv',overall)
    table(out/'film.csv',film)
    return annual


def named_leaders(src: Path, out: Path):
    """Resolve aliases only for explicitly requested, local private exports."""
    if any(folder.stat().st_mode & 0o077 for folder in (src, out)):
        raise ValueError('Named exports require owner-only directories.')
    groups = ('repo', 'org', 'private', 'partner')
    lookup = {}
    for group in groups:
        field = 'account' if group == 'partner' else 'name'
        lookup[group] = {r['alias']:r[field] for r in read(src/f'{group}_lookup.csv')}
    lookup['bot'] = lookup['partner']
    winners = defaultdict(list)
    for base in ('rankings', 'all_time'):
        rows = []
        for row in read(out/f'{base}.csv'):
            kind = row['kind']
            label = lookup[kind][row['alias']]
            if not label or any(c in label for c in ',\n\r\t'):
                raise ValueError('Unsupported name in the cached lookup.')
            if kind in ('partner','bot'):
                label = '@'+label
            rows.append({**row, 'name':label})
            if row['rank']=='1':
                winners[row.get('year','all'),kind].append((label,row['score']))
        table(out/f'named_{base}.csv',rows)

    labels = []
    for year in [str(y) for y in range(2017,2027)]+['all']:
        row = {'year':year}
        for group in groups:
            leaders = winners[year,group]
            row[group] = '  /  '.join(label for label,_ in leaders) or '—'
            row[group+'_score'] = leaders[0][1] if leaders else 0
        labels.append(row)
    table(out/'named_leaders.csv',labels)
