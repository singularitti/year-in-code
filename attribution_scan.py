"""Extract explicit AI credits from a complete local history, with optional identity checks."""
import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timezone
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import ai_signatures as signs
from attribution_history import history, now, read, safe_folder, save

csv.field_size_limit(sys.maxsize)
EVIDENCE=['id','sha','kind','tool','line']
CANDIDATES=['id','sha','line']
COAUTHORS=['id','sha','address']
VERIFY=['address','id','sha','match']
CO_RE=re.compile(r'^\s*(?:[-*+]\s+)?co[ -]?authored[ -]?(?:by|with)\s*:\s*[^<>]*<([^<>\n]+)>',re.I|re.M)


def data(d):
    src=d/'inputs'
    repos=read(src/'repositories.csv')
    seen={r['id']:r for r in read(src/'progress.csv')}
    if set(seen)!={r['id'] for r in repos}:
        raise RuntimeError('Finish collecting all repositories first.')
    return repos,seen


def stream(d,repo,stats):
    if stats['status']=='failed':
        return
    n=0
    with gzip.open(history(d,repo),'rt',encoding='utf-8',newline='') as f:
        for row in csv.DictReader(f):
            n+=1
            yield row
    if n!=int(stats['commits']):
        raise ValueError('Incomplete local history.')


def key(s):
    return sha256(s.strip().casefold().encode()).hexdigest()


def extract(d):
    repos,stats=data(d)
    named=set()
    known=set()
    addresses={}
    authors=defaultdict(set)
    positives=set()
    lines=[]
    candidates=[]
    coauthors=[]
    for repo in repos:
        rid=repo['id']
        for row in stream(d,repo,stats[rid]):
            sha=row['sha']
            email=row['email'].strip().casefold()
            name=row['name'].strip().casefold()
            msg=row['message']
            if email:
                addresses.setdefault(email,(rid,sha))
                if name:
                    authors[name].add(email)
                if row['personal']=='1':
                    named.add(name)
                    known.add(email)
            hits=signs.detect(msg,row['name'],email)
            committer=signs.committer_credit(row['committer_name'],row['committer_email'])
            if committer:
                hits.append(committer)
            for kind,tool,line in hits:
                lines.append(dict(zip(EVIDENCE,(rid,sha,kind,tool,line))))
                if email:
                    positives.add(email)
            for line in signs.candidates(msg,row['name'],email):
                candidates.append(dict(zip(CANDIDATES,(rid,sha,line))))
            if hits and 'authored' in msg.casefold():
                for _,line in signs._message_lines(msg):
                    match=CO_RE.fullmatch(line.rstrip('.! '))
                    if match:
                        coauthors.append(dict(zip(COAUTHORS,(rid,sha,key(match[1])))))
    src=d/'inputs'
    save(src/'detections.csv',EVIDENCE,lines)
    save(src/'candidates.csv',CANDIDATES,candidates)
    save(src/'coauthors.csv',COAUTHORS,coauthors)
    # Only account linkage can add a new address. A matching display name is never sufficient.
    relevant=known|positives
    for n in named-{''}:
        relevant.update(authors[n])
    for email in list(known):
        stem=email.split('@')[0].split('+')[-1]
        if len(stem)>=3:
            relevant.update(x for x in addresses if x.split('@')[0].split('+')[-1]==stem)
    save(src/'identities_to_verify.csv',VERIFY,
         (dict(zip(VERIFY,(key(email),*addresses[email],int(email in known)))) for email in sorted(relevant)))
    print('Evidence rows',len(lines),'unclassified lines',len(candidates),'identities for verification',len(relevant),flush=True)


def resolve(d):
    """Resolve one primary-author example per candidate address against the current viewer."""
    src=d/'inputs'
    repos={r['id']:r['repo'].split('/') for r in read(src/'repositories.csv')}
    cache=src/'linked_identities.csv'
    answers={r['address']:r for r in read(cache) if r['match'] in ('0','1','unlinked')} if cache.exists() else {}
    work=[r for r in read(src/'identities_to_verify.csv') if r['address'] not in answers]
    def batch(rows):
        fields=[]
        for i,r in enumerate(rows):
            owner,name=map(json.dumps,repos[r['id']])
            oid=json.dumps(r['sha'])
            fields.append(f'r{i}:repository(owner:{owner},name:{name})'+'{object(oid:'+oid+'){... on Commit{author{user{id}}}}}')
        q='query{viewer{id} '+ ' '.join(fields)+'}'
        payload=json.dumps({'query':q})
        for attempt in range(3):
            result=subprocess.run(['gh','api','graphql','--input','-'],input=payload,capture_output=True,text=True,timeout=120)
            try:
                response=json.loads(result.stdout)['data']
                viewer=response['viewer']['id']
                break
            except (ValueError,KeyError,TypeError):
                response=None
                time.sleep(1+attempt)
        failed=[]
        for i,r in enumerate(rows):
            try:
                account=response['r'+str(i)]['object']['author']['user']
                answer=int(account['id']==viewer) if account else 'unlinked'
            except (TypeError,KeyError):
                failed.append(r)
                continue
            answers[r['address']]={**r,'match':answer}
        if failed:
            if len(rows)>1:
                for a in range(0,len(failed),max(1,len(rows)//2)):
                    batch(failed[a:a+max(1,len(rows)//2)])
            else:
                answers[rows[0]['address']]={**rows[0],'match':'unavailable'}
        save(cache,VERIFY,answers.values())
    for i in range(0,len(work),36):
        batch(work[i:i+36])
    print('Author lookup outcomes',Counter(str(r['match']) for r in answers.values()),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run',type=Path)
    parser.add_argument('--resolve',action='store_true',help='Check candidate primary authors against GitHub')
    parser.add_argument('--reuse',action='store_true',help='Reuse the latest local detection results')
    args=parser.parse_args()
    os.umask(0o077)
    for folder in (args.run,args.run/'inputs',args.run/'outputs'):
        safe_folder(folder)
    if not args.reuse:
        extract(args.run)
    if args.resolve:
        resolve(args.run)
