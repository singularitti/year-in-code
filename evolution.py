"""Save 2017–2026 once, then render the film and private explorer without GitHub."""
import argparse
from collections import Counter
from datetime import datetime,timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

import collaborators
import ai_review
import explorer
import file_history
import history_calendar
import history_repos
import outbound
import trends
from history_calendar import save
from movie import BASE, ROOT, environment

NAME = 'year-in-code-evolution-2017-2026-github-to-film'
PRIVATE_NAME = 'year-in-code-private-2017-2026-cache-to-film'
START = '2017-01-01T00:00:00Z'
FINISH = '2026-12-31T23:59:59Z'
MOVIE = 'evolution-2017-2026.mp4'
PRIVATE_MOVIE = 'private-evolution-2017-2026.mp4'
SOURCE = ('README.md','LICENSE','collect.py','movie.py','collaboration_metrics.py','evolution.py',
          'history_calendar.py','history_repos.py','file_history.py','file_types.py','collaborators.py',
          'outbound.py','trends.py','explorer.py','ai_review.py','canvas.hpp','evolution.cpp')
COMPILE = ['clang++','-std=c++17','-O3','-Wall','-Wextra','-fno-modules','inputs/source/evolution.cpp',
           '-framework','CoreGraphics','-framework','CoreText','-framework','CoreFoundation',
           '-o','build/decade']
ENCODE = ['ffmpeg','-v','error','-n','-f','rawvideo','-pix_fmt','bgra','-video_size','1920x1080',
          '-framerate','60','-i','-','-i','inputs/evolution.wav','-map_metadata','-1',
          '-vf','scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
          '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
          '-c:v','libx264','-preset','medium','-crf','17','-c:a','aac','-b:a','224k',
          '-movflags','+faststart','-metadata','title=A decade in code • 2017–2026',
          '-progress','build/progress.txt','build/encoding.mp4']


def new_run(private=False):
    BASE.mkdir(exist_ok=True)
    name = PRIVATE_NAME if private else NAME
    i=1
    while True:
        dest=BASE/(name if i==1 else f'{name}-{i}')
        try:
            dest.mkdir(mode=0o700)
            break
        except FileExistsError:
            i+=1
    for child in ('inputs','outputs','build'):
        (dest/child).mkdir(mode=0o700)
    return dest


def current_cutoff():
    return min(FINISH,datetime.now(timezone.utc).strftime('%FT%TZ'))


def snapshot(source, dest, refresh=False):
    """The normal path is a plain file copy. Only explicit refresh needs gh."""
    existing=source and (source/'inputs').is_dir()
    score=source/'inputs/evolution.wav' if existing else ROOT/'assets/evolution.wav'
    shutil.copyfile(score,dest/'evolution.wav')
    if existing:
        for f in (source/'inputs').glob('*.csv'):
            if refresh and f.name.endswith('-2026.csv'):
                continue
            shutil.copyfile(f,dest/f.name)
        if not refresh:
            return
    end=current_cutoff()
    for year in range(2017,2027):
        cutoff=end if year==2026 else f'{year}-12-31T23:59:59Z'
        history_calendar.collect_year(year,cutoff,dest)
        history_repos.collect_year(year,cutoff,dest)
    collaborators.collect_history(START,end,dest)
    outbound.collect(dest,START,end)
    file_history.collect(dest,START,end)


def archive_source(dest):
    src=dest/'inputs/source'
    src.mkdir(mode=0o700,exist_ok=True)
    for name in SOURCE:
        shutil.copyfile(ROOT/name,src/name)


def render_commands(private):
    renderer = ['build/decade','outputs']
    encoder = list(ENCODE)
    if private:
        renderer.append('--private')
        encoder[encoder.index('-metadata')+1] = 'title=A decade in code • Private edition'
    return renderer,encoder


def verify_snapshot(source):
    """Check every consumed CSV and the score before any private render."""
    checks={row['file']:row['sha256'] for row in trends.read(source/'outputs/checksums.csv')}
    inputs=source/'inputs'
    files=[inputs/'evolution.wav',*inputs.glob('*.csv')]
    if not any(p.name=='repo_lookup.csv' for p in files):
        raise ValueError('The cache has no repository lookup.')
    for p in files:
        if sha256(p.read_bytes()).hexdigest()!=checks.get(str(p.relative_to(source))):
            raise ValueError('A cached input differs from the original run manifest.')


def render(dest,private=False):
    """Build from the archived copy. Fail closed if either stream is incomplete."""
    environment(dest)
    archive_source(dest)
    out=dest/'outputs'
    annual=trends.summarize(dest/'inputs',out)
    movie=PRIVATE_MOVIE if private else MOVIE
    renderer,encoder=render_commands(private)
    if private:
        trends.named_leaders(dest/'inputs',out)
        ai_review.write_report(dest/'inputs',out)
    explorer.build(dest/'inputs',out/'explorer.html')
    encode(dest, movie, renderer, encoder)
    return annual


def encode(dest, movie, renderer, encoder):
    out=dest/'outputs'
    subprocess.run(COMPILE,cwd=dest,check=True)
    media=dest/'build/encoding.mp4'
    if (out/movie).exists():
        raise FileExistsError('Use a new run for another export.')
    if media.exists():
        media.rename(media.with_name(f'incomplete-{media.stat().st_mtime_ns}.mp4'))
    print('Encoding 5,400 frames from cached observations…',flush=True)
    with subprocess.Popen(renderer,stdout=subprocess.PIPE,cwd=dest) as frames:
        try:
            subprocess.run(encoder,stdin=frames.stdout,cwd=dest,check=True)
        finally:
            frames.stdout.close()
        if frames.wait():
            raise RuntimeError('Animation renderer failed.')
    streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams',
                                               '-of','json',media]))['streams']
    v,a=streams
    if (v['codec_name'],v['width'],v['height'],v['r_frame_rate'],v['nb_frames'],
        a['codec_name'],a['channels'])!=('h264',1920,1080,'60/1','5400','aac',2):
        raise ValueError('Unexpected streams.')
    if any(abs(float(s['duration'])-90)>.025 for s in streams):
        raise ValueError('Stream duration mismatch.')
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',media,'-map','0:v','-map','0:a',
                    '-f','null','-'],check=True)
    subprocess.run(['ffmpeg','-v','error','-y','-ss','2.8','-i',media,
                    '-frames:v','1','-q:v','1',out/'cover.jpg'],check=True)
    save(out/'media.csv',['stream','codec','seconds','frames','dimensions_or_sample_rate'],
         [(s['codec_type'],s['codec_name'],s['duration'],s['nb_frames'],
           s.get('sample_rate','1920x1080')) for s in streams])
    media.rename(out/movie)
    print('Verified both streams.',flush=True)


def document(dest,origin,private=False):
    inputs,out=dest/'inputs',dest/'outputs'
    annual=trends.read(out/'annual.csv')
    coverage=Counter(r['status'] for r in trends.read(inputs/'file_coverage.csv'))
    start=datetime.fromtimestamp(dest.stat().st_birthtime,timezone.utc).strftime('%FT%TZ')
    versions=[('Python',sys.version.split()[0])]
    for tool,option in [('git','--version'),('clang++','--version'),('ffmpeg','-version'),
                        ('ffprobe','-version')]:
        if shutil.which(tool):
            versions.append((tool,subprocess.check_output([tool,option],text=True).splitlines()[0]))
    save(out/'versions.csv',['tool','version'],versions)
    renderer,encoder=render_commands(private)
    movie=PRIVATE_MOVIE if private else MOVIE
    save(out/'commands.csv',['phase','command'],
         [('compile',shlex.join(COMPILE)),('render',shlex.join(renderer)+' | '+shlex.join(encoder))])
    privacy=('This private film shows real repository paths, including private projects, organization names and account handles. Keep the video and named tables private.'
             if private else 'The film displays aliases.')
    extras=('The named CSVs resolve annual and all-time rankings and retain ties. The AI review report and CSV measure identified reviewer bots on authored PRs. The source tables lack PR identifiers and links to individual repositories.'
            if private else '')
    doc=f"""# A decade in code

Created {start}. This local run compares ten calendar years of activity from {START} through {annual[-1]['end']}. It tests how the mix of languages, projects and collaborators changed over time using the same definitions each year.

{origin}

{privacy} {extras}

## Inputs

- `inputs/source/` is a copy of the local source and instructions. The original 90-second Sound instrumental is `inputs/evolution.wav`.
- `calendar-*`, `days-*`, `history-*` are the annual contribution totals, daily series, and private default-branch and current membership aggregates.
- `repos-*`, `orgs-*`, `repo_coverage-*` hold attributed credits, owner groupings and coverage. `partners-*` and `partner_summary-*` track distinct authored PRs per other account and coverage. `outbound.csv` tracks the viewer's submitted reviews and direct comments. Window files identify the observation boundaries.
- `file_languages.csv`, `file_commits.csv` and `file_coverage.csv` record language changes by repository and UTC commit year, non-merge commit entries and scan status. {coverage['ok']} repositories supplied file changes, {coverage['empty']} had no matching changes and {coverage['trees_unavailable']} were unavailable. Matching uses local and public author email addresses and GitHub no-reply forms. Old or unlinked addresses, inaccessible branches, renamed files and ambiguous extensions limit this measure.
- Private lookup tables map aliases to real entities only on this computer. Never distribute these tables or the explorer.

## Outputs

- `outputs/{movie}` and `cover.jpg` are the film and cover. Every video frame and the stereo audio were decoded successfully.
- `outputs/explorer.html` is a private, offline interactive report. Its embedded data include the names behind the optional reveal control.
- `annual.csv` contains one row per year. `monthly.csv` records monthly totals. `rankings.csv` and `all_time.csv` assign tied ranks to equal scores by year and across the full period. `languages.csv` distinguishes primary-language credits, repository tags and observed file edits. `film.csv` is a projection of annual.csv consumed by the animation.
- `commands.csv`, `versions.csv`, `media.csv` and `checksums.csv` record render settings and verification. The renderer and review materials are isolated in `build/`. Scratch Git directories under `build/trees-*` are removed automatically after reading tree metadata.

See `inputs/source/README.md` for scope, exact measures and replay commands. There are {sum(int(y['total']) for y in annual):,} profile contributions across these snapshots. The final year may be incomplete. Repository and organization scores exclude restricted contributions. Partner scores are limited to participants on the viewer's own pull requests.
"""
    (dest/'README.md').write_text(doc,encoding='utf-8')
    files=[dest/'README.md',*sorted(inputs.rglob('*')),*sorted(out.glob('*'))]
    save(out/'checksums.csv',['file','bytes','sha256'],
         ((str(p.relative_to(dest)),p.stat().st_size,sha256(p.read_bytes()).hexdigest()) for p in files
          if p.is_file() and p.suffix not in {'.dat','.lock'} and p.name!='checksums.csv'))


def latest():
    if ROOT.name=='source' and (ROOT.parent/'calendar-2026.csv').exists():
        return ROOT.parent.parent
    candidates=[p for p in BASE.glob(NAME+'*') if (p/'outputs/checksums.csv').is_file()]
    return max(candidates,key=lambda p:p.stat().st_mtime_ns) if candidates else None


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,help='Existing run directory for an offline replay')
    parser.add_argument('--private',action='store_true',help='Offline only. Display real names, including private repositories.')
    parser.add_argument('--refresh',action='store_true',help='Update the last year and cross-year histories')
    parser.add_argument('--resume',type=Path,help='Continue data collection in an unfinished run')
    args=parser.parse_args()
    os.umask(0o077)
    source=args.cache or latest()
    if args.private:
        if args.refresh or args.resume or source is None:
            parser.error('Private mode needs a complete saved cache and disallows live collection.')
        verify_snapshot(source)
    if source and not (source/'inputs/evolution.wav').is_file():
        parser.error('Choose a run folder containing inputs/evolution.wav.')
    if args.resume:
        dest=args.resume.resolve()
        if dest.parent!=BASE or not dest.name.startswith(NAME) or (dest/'outputs'/MOVIE).exists():
            parser.error('Resume only an unfinished local evolution run.')
        environment(dest)
        inputs=dest/'inputs'
        end=(trends.read(inputs/'calendar-2026.csv')[0]['end']
             if (inputs/'calendar-2026.csv').is_file() else current_cutoff())
        for y in range(2017,2027):
            cutoff=end if y==2026 else f'{y}-12-31T23:59:59Z'
            history_calendar.collect_year(y,cutoff,inputs)
            history_repos.collect_year(y,cutoff,inputs)
        collaborators.collect_history(START,end,inputs)
        outbound.collect(inputs,START,end)
        file_history.collect(inputs,START,end)
        origin='Resumed incomplete GitHub collection using existing local checkpoints.'
    else:
        dest=new_run(args.private)
        environment(dest)
        print('Run directory',dest,flush=True)
        snapshot(source,dest/'inputs',args.refresh)
        if not source:
            origin='Collected live GitHub metadata and copied the score from the source project.'
        elif args.refresh:
            origin='Copied saved historical tables and score, then refreshed 2026 and cross-year histories.'
        else:
            origin='Replayed the existing CSV and audio inputs locally without refreshing GitHub data.'
    if args.private:
        origin += (' All input CSVs and the WAV were checked against the source manifest. '
                   'The input snapshot was copied from the saved run. No GitHub calls were made.')
    render(dest,args.private)
    document(dest,origin,args.private)
    print('Completed',dest/'outputs'/(PRIVATE_MOVIE if args.private else MOVIE))


if __name__=='__main__':
    main()
