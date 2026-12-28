"""Count language touches in authored commits by reading Git trees, without a checkout."""
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import csv
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

from collect import api, graphql
from file_types import classify
from history_calendar import save


def read(path):
    with path.open(encoding='utf-8',newline='') as f:
        return list(csv.DictReader(f))


def identities():
    # Even with private repository access, GitHub may withhold verified emails.
    # Only match exact addresses, never display names or partial matches.
    user=json.loads(api(['user','--jq','{id,login,email}']))
    login=user['login']
    emails={login+'@users.noreply.github.com',str(user['id'])+'+'+login+'@users.noreply.github.com'}
    if user['email']:
        emails.add(user['email'])
    configured=subprocess.run(['git','config','user.email'],capture_output=True,text=True).stdout.strip()
    if configured:
        emails.add(configured)
    return {email.casefold() for email in emails}


def inventory(dest):
    # Scope the Git scan to repos with commit credit, plus accessible private repos.
    names={row['alias']:row['name'] for row in read(dest/'repo_lookup.csv')}
    tags=defaultdict(set)
    for path in sorted(dest.glob('repos-*.csv')):
        for row in read(path):
            if int(row['commits']):
                tags[row['alias']].update(set(row['languages'].split('|'))-{''})
    private=dest/'private_lookup.csv'
    aliases={r['name']:r['alias'] for r in read(private)} if private.exists() else {}
    remote=api(['user/repos?per_page=100&visibility=private','--paginate','--jq','.[].full_name'])
    next_alias=max((int(alias.split()[-1]) for alias in aliases.values()),default=0)
    for name in sorted(set(remote.splitlines())):
        if name not in aliases:
            next_alias+=1
            aliases[name]='Private '+str(next_alias).zfill(3)
        alias=aliases[name]
        names[alias]=name
        tags[alias]
    save(private,['alias','name'],((a,k) for k,a in aliases.items() if a in tags))
    return [(alias,names[alias],languages) for alias,languages in tags.items()]


def git_paths(name, emails, start, end, root, languages):
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',name):
        raise ValueError('Unexpected repository URL')
    env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1'}
    base=['git','-c','credential.helper=','-c','credential.helper=!gh auth git-credential',
          '-c','core.hooksPath=/dev/null','-c','protocol.version=2']
    with tempfile.TemporaryDirectory(dir=root,prefix='trees-') as work:
        # Avoid materializing any file bodies. All path and author data stays in memory.
        def git(args,stdin=None,timeout=180):
            result=subprocess.run(base+args,capture_output=True,input=stdin,env=env,timeout=timeout)
            if result.returncode:
                raise RuntimeError('Git metadata unavailable')
            return result.stdout
        git(['clone','--bare','--no-tags','--single-branch','--filter=blob:none',
             '--quiet','https://github.com/'+name+'.git',work],timeout=300)
        base.extend(['-C',work])
        data=git(['log','--since-as-filter='+start,'--until='+end,
                  '--format=%H%x00%ct%x00%ae%x00%P','HEAD'])
        commits={}
        yearly=Counter()
        merges=0
        for line in data.splitlines():
            entry=line.split(b'\0')
            if len(entry)!=4:
                continue
            sha,when,email,parents=entry
            if email.decode('utf-8','replace').casefold() not in emails:
                continue
            year=datetime.fromtimestamp(int(when),timezone.utc).year
            if len(parents.split())>1:
                merges+=1
                continue
            commits[sha.decode()]=year
            yearly[year]+=1
        if not commits:
            return {},{},yearly,merges
        diff=git(['diff-tree','--stdin','-r','--root','--no-renames','--no-ext-diff',
                  '--format=%x00%H','--name-only','-z'], ('\n'.join(commits)+'\n').encode())
        groups=defaultdict(set)
        files=Counter()
        current=None
        for raw in diff.split(b'\0'):
            if not raw:
                continue
            path=raw.decode('utf8','replace').lstrip('\n')
            if len(path)==40 and path in commits:
                current=path
            elif current and path:
                lang,kind=classify(path,languages)
                key=commits[current],lang,kind
                groups[key].add(current)
                files[key]+=1
        return groups,files,yearly,merges


def contribution_windows(dest, alias, start, end):
    """Narrow very large histories to dates around the account's credited commits."""
    node=next(r['id'] for r in read(dest/'repo_lookup.csv') if r['alias']==alias)
    query="""query($from:DateTime!,$to:DateTime!){
      viewer {contributionsCollection(from:$from,to:$to) {
        commitContributionsByRepository(maxRepositories:100) {
          repository{id} contributions(first:100) {nodes{occurredAt}}
        }
      }}
    }"""
    for year_table in sorted(dest.glob('repos-*.csv')):
        if not any(r['alias']==alias and int(r['commits']) for r in read(year_table)):
            continue
        y=year_table.stem[-4:]
        args={'from':y+'-01-01T00:00:00Z','to':min(end,y+'-12-31T23:59:59Z')}
        collection=graphql(query,**args)['viewer']['contributionsCollection']
        for repo in collection['commitContributionsByRepository']:
            if repo['repository']['id']==node:
                for item in repo['contributions']['nodes']:
                    date=datetime.fromisoformat(item['occurredAt'].replace('Z','+00:00')).astimezone(timezone.utc)
                    yield (max(start,(date-timedelta(days=2)).strftime('%FT%TZ')),
                           min(end,(date+timedelta(days=2)).strftime('%FT%TZ')))


def api_paths(name, emails, start, end, languages, dest, alias):
    """Recover large or inaccessible Git trees using the same author and date filters."""
    if not re.fullmatch(r'[\w.-]+/[\w.-]+',name):
        raise ValueError('Unexpected repository URL')
    login=api(['user','--jq','.login']).strip()
    query=['repos/'+name+'/commits','--method','GET','--paginate','-f','author='+login,
           '-f','since='+start,'-f','until='+end,'-f','per_page=100','--jq',
           '.[]|[.sha,.commit.committer.date,.commit.author.email,(.parents|length)]|@tsv']
    groups,files,yearly=defaultdict(set),Counter(),Counter()
    merges=0
    try:
        listed=api(query).splitlines()
    except RuntimeError:
        if alias.startswith('Private '):
            raise
        listed=set()
        for a,b in contribution_windows(dest,alias,start,end):
            local=[('since='+a if k.startswith('since=') else 'until='+b if k.startswith('until=') else k)
                   for k in query]
            listed.update(api(local).splitlines())
        if not listed:
            raise RuntimeError('No date window recovered')
    for row in listed:
        sha,date,email,parents=row.split('\t')
        if email.casefold() not in emails or not (start<=date<=end):
            continue
        if int(parents)>1:
            merges+=1
            continue
        year=int(date[:4])
        yearly[year]+=1
        paths=api(['repos/'+name+'/commits/'+sha+'?per_page=100','--paginate','--jq',
                   '.files[]|[.filename,.previous_filename // empty]|.[]|@json'])
        for line in paths.splitlines():
            lang,kind=classify(json.loads(line),languages)
            key=year,lang,kind
            groups[key].add(sha)
            files[key]+=1
    return groups,files,yearly,merges


def collect(dest:Path,start:str,end:str,workers=4):
    """Resume from per-repository CSV checkpoints. No Git objects are retained."""
    root=dest.parent/'build'
    coverage=dest/'file_coverage.csv'
    records=dest/'file_languages.csv'
    history=dest/'file_commits.csv'
    jobs=inventory(dest)
    emails=identities()
    audit={}
    retry_api=set()
    data=defaultdict(list)
    annual=defaultdict(list)
    if coverage.exists() and records.exists() and history.exists():
        for row in read(coverage):
            if row['start']==start and row['end']==end and row['status'] in ('ok','empty'):
                audit[row['alias']]=list(row.values())
            elif row['status']=='trees_unavailable':
                retry_api.add(row['alias'])
        for path,target in [(records,data),(history,annual)]:
            for row in read(path):
                if row['alias'] in audit:
                    target[row['alias']].append(list(row.values()))

    def resolve(job):
        alias,name,tags=job
        try:
            try:
                if alias in retry_api:
                    raise RuntimeError('Previously unreadable Git tree')
                groups,files,yearly,merges=git_paths(name,emails,start,end,root,tags)
            except (RuntimeError,subprocess.TimeoutExpired,OSError):
                groups,files,yearly,merges=api_paths(name,emails,start,end,tags,dest,alias)
            status='ok' if groups else 'empty'
            rows=[[alias,*key,len(changes),files[key]] for key,changes in groups.items()]
            return alias,[alias,start,end,status,sum(yearly.values()),merges],rows,[[alias,y,n] for y,n in yearly.items()]
        except (RuntimeError,subprocess.TimeoutExpired,OSError,ValueError):
            return alias,[alias,start,end,'trees_unavailable',0,0],[],[]

    def flush():
        save(records,['alias','year','language','category','commits','file_changes'],
             (r for a in sorted(data) for r in data[a]))
        save(history,['alias','year','commits'],(r for a in sorted(annual) for r in annual[a]))
        save(coverage,['alias','start','end','status','non_merge_commits','merges'],
             (audit[a] for a in sorted(audit)))
        print('Git trees',len(audit),'/',len(jobs),dict(Counter(x[3] for x in audit.values())),flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures=[pool.submit(resolve,j) for j in jobs if j[0] not in audit]
        for f in as_completed(futures):
            a,audit_row,rows,years=f.result()
            data[a],audit[a],annual[a]=rows,audit_row,years
            if len(audit)%10==0:
                flush()
    flush()
