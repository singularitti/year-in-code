"""Build AI attribution tables and an offline report from the local history cache."""
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
import argparse
import os
import re
import subprocess

import ai_signatures as signs
from attribution_scan import data, key, stream
from attribution_history import read, safe_folder, save
import attribution_report
import attribution_archive

CODING={'author','coauthor','declaration'}
OTHER={'signoff','session','committer','review'}
STATS=['commits','signed','coauthor','strict_coauthor','declaration','author','review',
       'signoff','session','committer','any_ai','merges']
COUNT=STATS+['personal' if k=='commits' else 'personal_'+k for k in STATS]+['signed_with_viewer_as_coauthor']
REPO=['repo','scope','visibility','fork','archived']
DETAIL=REPO+['year','date_utc','sha','personal','viewer_coauthor','merge','signed','kinds','tools']
PROOF=DETAIL+['kind','tool','git_trailer','evidence']


def add(count, flags):
    count.update(flags)


def fields(c):
    return {key:c[key] for key in COUNT}


def recognized_trailers(msg):
    g=subprocess.run(['git','-c','trailer.separators=:','interpret-trailers','--parse'],
                     input=msg,capture_output=True,text=True,check=True)
    return {(k,t) for k,t,_ in signs.detect(g.stdout,'','') if k=='coauthor'}


def redact(text):
    text=re.sub(r'(?i)https?://\S+','[link]',text)
    text=re.sub(r'[^\s<>]+@[^\s<>]+','[address]',text)
    if text.lstrip().startswith(('=','+','-','@')):
        text="'"+text
    return text


def summarize(d):
    for p in (d,d/'inputs',d/'outputs'):
        safe_folder(p)
    src=d/'inputs'
    out=d/'outputs'
    repos,status=data(d)
    confirmed=src/'linked_identities.csv'
    verified={r['address'] for r in read(confirmed) if r['match']=='1'} if confirmed.exists() else set()
    local={r['address'] for r in read(src/'identities_to_verify.csv') if r['match']=='1'}
    identifiers=verified|local
    coauthored={r['sha'] for r in read(src/'coauthors.csv') if r['address'] in identifiers}
    bysha=defaultdict(list)
    for e in read(src/'detections.csv'):
        bysha[e['id'],e['sha']].append(e)
    seen=defaultdict(set)
    annual=defaultdict(Counter)
    tools=defaultdict(Counter)
    per_repo=[]
    coverage=[]
    details=[]
    evidence=[]
    personal_rows=[]
    dedup_hits={}
    aliases={}
    # A commit may belong to both an original repository and multiple forks.
    for repo in sorted(repos,key=lambda r:(r['scope']!='owned',r['fork'],r['repo'].casefold())):
        rid=repo['id']
        ref=status[rid]
        labels={field:repo[field] for field in REPO}
        years=defaultdict(Counter)
        total=Counter()
        groups=['affiliated']
        if repo['scope']=='owned':
            groups.append('owned')
        for row in stream(d,repo,ref):
            sha=row['sha']
            when=int(row['committed'])
            year=datetime.fromtimestamp(when,timezone.utc).year
            email=row['email'].strip().casefold()
            if email not in aliases:
                aliases[email]=key(email) in identifiers
            personal=row['personal']=='1' or aliases[email]
            merge=row['merge']=='1'
            entries=bysha.get((rid,sha),())
            kinds={e['kind'] for e in entries}
            signed=bool(kinds & CODING)
            flags=['commits']
            if merge:
                flags.append('merges')
            if entries:
                assert kinds<=CODING|OTHER
                flags.extend([*kinds,'any_ai'])
                if signed:
                    flags.append('signed')
                strict=recognized_trailers(row['message']) if 'coauthor' in kinds else set()
                if strict:
                    flags.append('strict_coauthor')
                full={**labels,'year':year,'date_utc':datetime.fromtimestamp(when,timezone.utc).strftime('%FT%TZ'),
                      'sha':sha,'personal':int(personal),'viewer_coauthor':int(sha in coauthored),
                      'merge':int(merge),'signed':int(signed),'kinds':'|'.join(sorted(kinds)),
                      'tools':'|'.join(sorted({e['tool'] for e in entries}))}
                details.append(full)
                if personal or sha in coauthored:
                    personal_rows.append(full)
                for e in entries:
                    evidence.append({**full,'kind':e['kind'],'tool':e['tool'],
                                     'git_trailer':int((e['kind'],e['tool']) in strict) if e['kind']=='coauthor' else '',
                                     'evidence':redact(e['line'])})
                value=(year,personal,kinds)
                assert dedup_hits.setdefault(sha,value)==value
            if personal:
                flags+=['personal' if k=='commits' else 'personal_'+k for k in flags]
            if signed and sha in coauthored and not personal:
                flags.append('signed_with_viewer_as_coauthor')
            add(years[year],flags)
            for group in groups:
                if sha in seen[group]:
                    continue
                seen[group].add(sha)
                add(annual[group,year],flags)
                if entries:
                    for tool in {e['tool'] for e in entries}:
                        part={e['kind'] for e in entries if e['tool']==tool}
                        toolflags=[*part,'any_ai']
                        if part & CODING:
                            toolflags.append('signed')
                        if ('coauthor',tool) in strict:
                            toolflags.append('strict_coauthor')
                        if personal:
                            toolflags+=['personal_'+k for k in toolflags]
                        add(tools[group,year,tool],toolflags)
        for year,c in sorted(years.items()):
            per_repo.append({**labels,'year':year,**fields(c)})
            total.update(c)
        if ref['status']!='failed':
            assert total['commits']==int(ref['commits'])
        coverage.append({**labels,**{k:ref[k] for k in ('status','branches','tags','captured_utc','issue')},
                         **(fields(total) if ref['status']!='failed' else {})})
    assert len(bysha)==len(details)
    for group in seen:
        assert sum(c['commits'] for (g,_),c in annual.items() if g==group)==len(seen[group])
    for row in list(annual.values())+list(tools.values()):
        assert row['strict_coauthor']<=row['coauthor']<=row['signed']<=row['any_ai']
        assert row['personal_signed']<=row['signed']
    ordered=lambda x: (x['date_utc'],x['repo'],x['sha'])
    save(out/'repo_year.csv',REPO+['year']+COUNT,per_repo)
    save(out/'coverage.csv',REPO+['status','branches','tags','captured_utc','issue']+COUNT,
         sorted(coverage,key=lambda x:(-x.get('personal_signed',0),-x.get('signed',0),x['repo'].casefold())))
    save(out/'annual.csv',['scope','year']+COUNT,
         ({'scope':s,'year':y,**fields(c)} for (s,y),c in sorted(annual.items())))
    toolfields=[k for k in COUNT if k not in ('commits','personal','merges','personal_merges','signed_with_viewer_as_coauthor')]
    save(out/'tools.csv',['scope','year','tool']+toolfields,
         ({'scope':s,'year':y,'tool':t,**{k:c[k] for k in toolfields}} for (s,y,t),c in sorted(tools.items())))
    save(out/'attributed_commits.csv',DETAIL,sorted(details,key=ordered))
    save(out/'personal_commits.csv',DETAIL,sorted(personal_rows,key=ordered))
    save(out/'evidence.csv',PROOF,sorted(evidence,key=ordered))
    save(out/'personal_repo_year.csv',REPO+['year']+COUNT,
         sorted((r for r in per_repo if r['personal_any_ai'] or r['signed_with_viewer_as_coauthor']),
                key=lambda r:(-r['year'],-r['personal_signed'],r['repo'])))
    attribution_report.write(out)
    attribution_archive.document(d)
    print('Repositories',len(coverage),'unique commits',len(seen['affiliated']),'with evidence',len(dedup_hits))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    args=parser.parse_args()
    os.umask(0o077)
    summarize(args.run)
