"""Render a public retrospective from two verified offline snapshots."""
import argparse
from collections import defaultdict
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import re
import shlex
import shutil

import evolution as film
from history_calendar import save
from trends import read

MOVIE = 'a-decade-in-code-2017-2026.mp4'
NAME = 'year-in-code-public-2017-2026-cache-to-film'


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare(out, decade, audit):
    checks = {d: {r['file']:r['sha256'] for r in read(d/'outputs/checksums.csv')}
              for d in (decade,audit)}
    used = []
    def source(d, file):
        if digest(d/file) != checks[d].get(file):
            raise ValueError('Unverified input.')
        used.append((d.name,file,checks[d][file]))
        return d/file

    # Resolve only public labels. Do not load private or participant lookups.
    blocked = {r['repo'].casefold() for r in read(source(audit,'outputs/coverage.csv'))
               if r['visibility']!='public'}
    names = {k:{r['alias']:r['name'] for r in read(source(decade,f'inputs/{k}_lookup.csv'))}
             for k in ('repo','org')}
    allowed = {'repo':set(),'org':set()}
    years = [str(i) for i in range(2017,2027)]
    for year in years:
        for row in read(source(decade,f'inputs/repos-{year}.csv')):
            if row['visibility']!='public':
                continue
            repo=names['repo'][row['alias']]
            if repo.casefold() in blocked:
                continue
            allowed['repo'].add(row['alias'])
            if row['org'] and names['org'][row['org']].casefold()==repo.split('/')[0].casefold():
                allowed['org'].add(row['org'])
    winners=defaultdict(list)
    for table in ('rankings','all_time'):
        for row in read(source(decade,f'outputs/{table}.csv')):
            kind=row['kind']
            if row['rank']!='1' or kind=='bot':
                continue
            alias=row['alias']
            if kind in allowed:
                if alias not in allowed[kind]:
                    raise ValueError('Missing public visibility evidence.')
                label=names[kind][alias]
                pattern=r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+' if kind=='repo' else r'[A-Za-z0-9-]+'
            else:
                label=alias
                pattern={'private':r'Private [0-9]+','partner':r'Partner [0-9]+'}[kind]
            if not re.fullmatch(pattern,label):
                raise ValueError('Invalid display label.')
            winners[row.get('year','all'),kind].append((label,int(row['score'])))
    groups=['repo','org','private','partner']
    rows=[]
    for year in years+['all']:
        vals=[year]
        for kind in groups:
            top=winners[year,kind]
            vals.extend(['  /  '.join(k for k,_ in top) or '—',top[0][1] if top else 0])
        rows.append(vals)
    save(out/'public_leaders.csv',['year']+[x for k in groups for x in (k,k+'_score')],rows)
    for file in ('film.csv','languages.csv'):
        shutil.copyfile(source(decade,'outputs/'+file),out/file)
    shutil.copyfile(source(decade,'inputs/evolution.wav'),out.parent/'inputs/evolution.wav')
    annual=[]
    tools=[]
    for row in read(source(audit,'outputs/annual.csv')):
        if row['scope']=='affiliated' and row['year'] in years:
            n=int(row['personal'])
            k=int(row['personal_signed'])
            annual.append((row['year'],n,k,f'{k/n:.2%}' if n else '—'))
    for row in read(source(audit,'outputs/tools.csv')):
        k=int(row['personal_signed'])
        if row['scope']!='affiliated' or row['year'] not in years or not k:
            continue
        if row['tool'] not in {'Claude','Codex','ChatGPT'} or k>27:
            raise ValueError('Review tool labels and layout for this snapshot.')
        role='Co-author' if int(row['personal_strict_coauthor'])==k else 'Generated content'
        if role=='Generated content' and int(row['personal_declaration'])!=k:
            raise ValueError('Mixed credit types need separate labels.')
        tools.append((row['tool'],role,row['year'],k))
    if [r[0] for r in annual]!=years or sum(r[2] for r in annual)!=sum(r[3] for r in tools):
        raise ValueError('Inconsistent attribution totals.')
    save(out/'signatures.csv',['year','commits','credited','rate'],annual)
    save(out/'tools.csv',['tool','role','year','count'],sorted(tools,key=lambda r:(-r[3],r[2])))
    save(out.parent/'inputs/provenance.csv',['run','file','sha256'],used)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('decade',type=Path)
    parser.add_argument('audit',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    i=1
    while True:
        d=film.BASE/(NAME if i==1 else f'{NAME}-{i}')
        try:
            d.mkdir(mode=0o700)
            break
        except FileExistsError:
            i+=1
    print(d,flush=True)
    for child in ('inputs','outputs','build'):
        (d/child).mkdir(mode=0o700)
    film.environment(d)
    film.archive_source(d)
    shutil.copyfile(Path(__file__),d/'inputs/source/profile_film.py')
    out=d/'outputs'
    prepare(out,args.decade,args.audit)
    cmd=['build/decade','outputs','--profile']
    save(out/'commands.csv',['phase','command'],[('compile',shlex.join(film.COMPILE)),
        ('render',shlex.join(cmd)+' | '+shlex.join(film.ENCODE))])
    (d/'README.md').write_text(f"""# Public profile film

Created {datetime.now(timezone.utc):%FT%TZ} to show the public project and organization leaders
and explicit AI credits in the 2017–2026 profile retrospective. The activity and commit
snapshots are from December 28, 2026. No live activity was collected.
The in-place inputs and checksums are in inputs/provenance.csv. Inputs include the
copied soundtrack and working-tree source under inputs/source. Only public repository
and organization identities are resolved. Private projects and PR partners use aliases.
AI counts use the primary author's commits across affiliated repositories, deduplicated
by SHA in UTC committer years. Credits include explicit declarations for files or documents.
Outputs include the MP4, its cover, rendering tables, media checks and commands.
Build holds the renderer, progress log and verification artifacts. Keep this folder local.
To replay, run python3 -B inputs/source/profile_film.py with the decade and audit
directories listed in the provenance table, in that order.
""")
    film.encode(d,MOVIE,cmd,film.ENCODE)
    save(out/'checksums.csv',['file','sha256'],((str(f.relative_to(d)),digest(f))
         for f in sorted(d.rglob('*')) if f.is_file() and 'build' not in f.parts
         and f.name!='checksums.csv' and not f.name.startswith('.')))


if __name__=='__main__':
    main()
