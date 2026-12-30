"""Take a private, resumable GitHub history snapshot. Never check out file contents."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
from datetime import datetime, timezone
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
import tempfile
import time

BASE = Path('/Users/Shared/Codex')
NAME = 'year-in-code-ai-signatures-github-to-csv'
GQL = """query($endCursor:String){viewer{repositories(first:100,after:$endCursor,
 affiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER],
 ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){
 pageInfo{hasNextPage endCursor} nodes{id databaseId nameWithOwner owner{__typename}
 visibility isFork isArchived diskUsage defaultBranchRef{name} pushedAt isEmpty}}}}"""
REST = '.[] | [.id,.full_name,.owner.type,.visibility,.fork,.archived,.size,.default_branch,.pushed_at,.permissions.admin,.permissions.push,.node_id]|@tsv'
GRAPH = '.data.viewer.repositories.nodes[]|[.databaseId,.nameWithOwner,.owner.__typename,(.visibility|ascii_downcase),.isFork,.isArchived,.diskUsage,.defaultBranchRef.name,.pushedAt,null,null,.id]|@tsv'
COLS = ['id','repo','scope','visibility','fork','archived','default_branch','pushed_at','inventory']
FIELDS = ['sha','committed','authored','merge','personal','name','email','committer_name','committer_email','message']
PROGRESS = ['id','status','commits','branches','tags','captured_utc','issue']


def now():
    return datetime.now(timezone.utc).strftime('%FT%TZ')


def safe_folder(p):
    if p.is_symlink() or p.stat().st_uid != os.getuid() or p.stat().st_mode & 0o077:
        raise ValueError('Use an owner-only archive.')


def read(p):
    with p.open(encoding='utf8', newline='') as f:
        return list(csv.DictReader(f))


def save(p, columns, rows):
    tmp = p.with_suffix(p.suffix+'.writing')
    with tmp.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,columns,lineterminator='\n')
        w.writeheader()
        w.writerows(rows)
    tmp.replace(p)


def gh(*args):
    proc=sp.run(['gh','api',*args], capture_output=True, timeout=240)
    if proc.returncode:
        raise RuntimeError('Cannot read authenticated metadata.')
    return proc.stdout.decode('utf8')


def identify():
    user=json.loads(gh('user','--jq','{id,login,email}'))
    login=user['login']
    addresses={login+'@users.noreply.github.com',str(user['id'])+'+'+login+'@users.noreply.github.com'}
    if user['email']:
        addresses.add(user['email'])
    configured=sp.run(['git','config','user.email'],capture_output=True,text=True).stdout.strip()
    if configured:
        addresses.add(configured)
    try:
        verified=gh('user/emails','--paginate','--jq','.[] | select(.verified) | .email').splitlines()
    except RuntimeError:
        verified=[]
    addresses.update(verified)
    return login.casefold(), {a.strip().casefold() for a in addresses}, len(verified)


def inventory(dest,login):
    work=dest/'build'
    def load(name,*args):
        path=work/name
        if not path.exists():
            path.write_text(gh(*args))
        return path.read_text().splitlines()
    joins=set(x.casefold() for x in load('members.txt','user/memberships/orgs?state=active&per_page=100',
                                         '--paginate','--jq','.[].organization.login'))
    rest=load('affiliations.tsv','user/repos','--method','GET','-f','affiliation=owner,collaborator,organization_member',
              '-f','visibility=all','-f','per_page=100','-f','sort=full_name','--paginate','--jq',REST)
    private=load('private.tsv','user/repos?per_page=100&visibility=private','--paginate','--jq',REST)
    graph=load('graph.tsv','graphql','--paginate','-f','query='+GQL,'--jq',GRAPH)
    counts=json.loads(gh('graphql','-f','query=query{viewer{repositories(ownerAffiliations:[OWNER]){totalCount} all:repositories(affiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER],ownerAffiliations:[OWNER,COLLABORATOR,ORGANIZATION_MEMBER]){totalCount}}}', '--jq','.data.viewer'))
    if len(set(graph))!=counts['all']['totalCount']:
        raise ValueError('GraphQL inventory incomplete. Recheck pagination.')
    repos={}
    for source,lines in [('REST',rest),('private',private),('GraphQL',graph)]:
        for r in csv.reader(lines, delimiter='\t'):
            if len(r)!=12 or not r[0].isdigit() or not re.fullmatch(r'[\w.-]+/[\w.-]+',r[1]):
                raise ValueError('Invalid inventory entry.')
            if r[0] in repos:
                repos[r[0]]['inventory']+='+'+source
                continue
            owner=r[1].split('/')[0].casefold()
            scope='owned' if owner==login else 'organization' if owner in joins else 'collaborator'
            repos[r[0]]=dict(zip(COLS,[r[0],r[1],scope,r[3],int(r[4]=='true'),int(r[5]=='true'),
                                        r[7],r[8],source]))
    if sum(x['scope']=='owned' for x in repos.values())!=counts['repositories']['totalCount']:
        raise ValueError('Owned repository count mismatch.')
    save(dest/'inputs/repositories.csv',COLS,repos.values())
    return list(repos.values())


def history(dest,r):
    return dest/'inputs/history'/(r['id']+'.csv.gz')


def capture(dest,r,emails,extend=False):
    path=history(dest,r)
    env={**os.environ,'GIT_TERMINAL_PROMPT':'0','GIT_NO_LAZY_FETCH':'1','GIT_LFS_SKIP_SMUDGE':'1',
         'GIT_NO_REPLACE_OBJECTS':'1','LC_ALL':'C'}
    opts=['git','-c','credential.helper=','-c','credential.helper=!gh auth git-credential',
          '-c','protocol.version=2','-c','core.hooksPath=/dev/null','-c','gc.auto=0',
          '-c','maintenance.auto=false','-c','fetch.writeCommitGraph=false']
    with tempfile.TemporaryDirectory(dir=dest/'build',prefix='git-') as bare:
        def git(*args,timeout=420):
            p=sp.run([*opts,*args],cwd=bare,env=env,capture_output=True,timeout=timeout)
            if p.returncode:
                error=p.stderr.lower()
                reason=next((label for keyword,label in [
                    (b'not found','not_found'),(b'authentication','authentication'),
                    (b'403','denied'),(b'could not resolve host','dns'),(b'429','rate_limit'),
                    (b'early eof','incomplete'),(b'timed out','timeout')] if keyword in error),'git_'+args[0])
                raise RuntimeError(reason)
            return p.stdout
        git('init','--quiet','--bare')
        git('remote','add','origin','https://github.com/'+r['repo']+'.git')
        git('config','remote.origin.promisor','true')
        git('config','remote.origin.partialclonefilter','tree:0')
        git('fetch','--quiet','--no-tags','--no-write-fetch-head','--filter=tree:0','origin',
            '+refs/heads/*:refs/heads/*','+refs/tags/*:refs/tags/*')
        refs=git('for-each-ref','--format=%(objectname)%09%(refname)','refs/heads','refs/tags')
        branches=refs.count(b'\trefs/heads/')
        tags=refs.count(b'\trefs/tags/')
        if not branches and r['default_branch'] and not tags:
            # Distinguish an empty repository from a silently incomplete fetch.
            if git('ls-remote','--heads','--tags','origin').strip():
                raise RuntimeError('missing_refs')
        refs_file=dest/'inputs/history'/(r['id']+'.refs')
        if extend and refs_file.read_bytes()!=refs:
            raise RuntimeError('changed_refs')
        log=git('log','--no-show-signature','--no-notes','--encoding=UTF-8','--branches','--tags',
                '-z','--format=%H%x00%ct%x00%at%x00%P%x00%an%x00%ae%x00%cn%x00%ce%x00%B')
        tmp=path.with_suffix('.part')
        count=0
        with gzip.open(tmp,'wt',encoding='utf8',newline='',compresslevel=4) as f:
            w=csv.writer(f)
            w.writerow(FIELDS)
            it=iter(log.split(b'\0'))
            for raw in it:
                if not raw:
                    break
                sha=raw.decode('ascii')
                if not re.fullmatch('[a-f0-9]{40,64}',sha):
                    raise RuntimeError('log_framing')
                when,date,parents,name,email,cn,ce,message=[next(it).decode('utf8','replace') for i in range(8)]
                w.writerow([sha,int(when),int(date),int(len(parents.split())>1),
                            int(email.strip().casefold() in emails),name,email,cn,ce,message])
                count+=1
        if count != int(git('rev-list','--count','--branches','--tags').strip()):
            raise RuntimeError('commit_count')
        if extend:
            with gzip.open(path,'rt',encoding='utf8',newline='') as old, gzip.open(tmp,'rt',encoding='utf8',newline='') as new:
                for a,b in zip(csv.DictReader(old),csv.DictReader(new),strict=True):
                    if any(a[k]!=b[k] for k in a):
                        raise RuntimeError('changed_history')
        refs_file.write_bytes(refs)
        tmp.replace(path)
        return dict(zip(PROGRESS,[r['id'],'ok' if count else 'empty',count,branches,tags,now(),'']))


def collect(dest,workers,extend=False):
    login,emails,verified=identify()
    src=dest/'inputs'
    inventory_path=src/'repositories.csv'
    repos=read(inventory_path) if inventory_path.is_file() else inventory(dest,login)
    selected=hashlib.sha256('\n'.join(sorted(emails)).encode()).hexdigest()
    identity=src/'identity.csv'
    if identity.exists() and read(identity)[0]['digest']!=selected:
        raise ValueError('Different identity. Start a new snapshot.')
    save(identity,['digest','addresses','verified'],[dict(digest=selected,addresses=len(emails),verified=verified)])
    progress=src/'progress.csv'
    done={r['id']:r for r in read(progress)} if progress.exists() else {}
    jobs=[r for r in repos if done.get(r['id'],{}).get('status') not in {'ok','empty'} or not history(dest,r).exists()]
    if extend:
        import sys
        csv.field_size_limit(sys.maxsize)
        for r in repos:
            if r not in jobs:
                with gzip.open(history(dest,r),'rt',encoding='utf8') as stream:
                    if 'committer_name' not in stream.readline():
                        jobs.append(r)
    def run(r):
        for trial in range(3):
            try:
                return capture(dest,r,emails,extend and history(dest,r).exists())
            except RuntimeError as ex:
                issue=str(ex)
            except Exception as ex:
                issue=type(ex).__name__
            if trial<2:
                time.sleep(2**(trial+1))
        return dict(zip(PROGRESS,[r['id'],'failed','','','',now(),issue]))
    print('Start',len(jobs),'of',len(repos),flush=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        tasks=[pool.submit(run,r) for r in jobs]
        for i,task in enumerate(as_completed(tasks),1):
            row=task.result()
            done[row['id']]=row
            save(progress,PROGRESS,done.values())
            if i%30==0 or i==len(tasks):
                print('Done',i,'failed',sum(r['status']=='failed' for r in done.values()),flush=True)
    if any(r['status']=='failed' for r in done.values()):
        raise SystemExit('Check the private progress table for failed repositories.')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--resume',type=Path)
    parser.add_argument('--extend',action='store_true',help='Add committer identities to older snapshots with identical refs')
    parser.add_argument('--workers',type=int,default=5)
    args=parser.parse_args()
    os.umask(0o077)
    if args.resume:
        dest=args.resume.resolve()
        if dest.parent!=BASE or not dest.name.startswith(NAME):
            raise ValueError('Invalid run folder.')
    else:
        BASE.mkdir(exist_ok=True)
        i=1
        while True:
            dest=BASE/(NAME if i==1 else NAME+'-'+str(i))
            try:
                dest.mkdir(mode=0o700)
                break
            except FileExistsError:
                i+=1
    safe_folder(dest)
    for item in ('inputs','inputs/source','inputs/history','outputs','build'):
        p=dest/item
        p.mkdir(exist_ok=True,mode=0o700)
        safe_folder(p)
    os.environ['TMPDIR']=str(dest/'build')
    print('Snapshot',dest,flush=True)
    collect(dest,args.workers,args.extend)


if __name__=='__main__':
    main()
