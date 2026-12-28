"""Create a private, reproducible 60-second GitHub Year in Code video on macOS."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys

from collect import collect, write_csv

ROOT = Path(__file__).resolve().parent
BASE = Path('/Users/Shared/Codex')
SOURCES = ('movie.py', 'collect.py', 'collaboration_metrics.py', 'film.cpp', 'canvas.hpp',
           'README.md', 'LICENSE')
TABLES = ('days.csv', 'metrics.csv', 'languages.csv', 'window.csv')
FLAGS = ['-std=c++17', '-O3', '-Wall', '-Wextra', '-fno-modules', 'film.cpp',
         '-framework', 'CoreGraphics', '-framework', 'CoreText', '-framework', 'CoreFoundation']


def new_run(year):
    BASE.mkdir(exist_ok=True)
    name = f'year-in-code-{year}-github-to-film'
    attempt = 1
    while True:
        run = BASE / (name if attempt == 1 else f'{name}-{attempt}')
        try:
            run.mkdir(mode=0o700)
            break
        except FileExistsError:
            attempt += 1
    for child in ('build', 'inputs', 'outputs'):
        (run / child).mkdir(mode=0o700)
    return run


def environment(run):
    os.umask(0o077)
    os.environ['TMPDIR'] = str(run / 'build')


def read_csv(path):
    with path.open(encoding='utf-8', newline='') as f:
        return list(csv.DictReader(f))


def encode(run):
    environment(run)
    inputs, out, build = (run / folder for folder in ('inputs', 'outputs', 'build'))
    year = read_csv(inputs / 'window.csv')[0]['start_utc'][:4]
    movie = out / f'year-in-code-{year}.mp4'
    src = inputs / 'source'
    src.mkdir(mode=0o700, exist_ok=True)
    for file in SOURCES:
        shutil.copyfile(ROOT / file, src / file)
    subprocess.run(['clang++', *FLAGS, '-o', build / 'film'], check=True, cwd=src)
    video = ['-hide_banner', '-v', 'error', '-n', '-f', 'rawvideo', '-pix_fmt', 'bgra',
             '-video_size', '1920x1080', '-framerate', '60', '-i', '-', '-i', 'inputs/score.wav',
             '-map_metadata', '-1', '-vf', 'scale=out_color_matrix=bt709:out_range=tv,format=yuv420p',
             '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709',
             '-c:v', 'libx264', '-preset', 'medium', '-crf', '17', '-c:a', 'aac', '-b:a', '224k',
             '-movflags', '+faststart', '-metadata', 'title=My year in code • '+year,
             '-progress', 'build/encode.txt', str(movie.relative_to(run))]
    print('Rendering 3,600 frames and mixing the score…', flush=True)
    with subprocess.Popen(['build/film', 'inputs'], stdout=subprocess.PIPE, cwd=run) as frames:
        try:
            subprocess.run(['ffmpeg', *video], stdin=frames.stdout, cwd=run, check=True)
        finally:
            frames.stdout.close()
        if frames.wait():
            raise RuntimeError('The renderer did not finish.')
    write_csv(out / 'commands.csv', ['working_directory', 'command'],
              [('inputs/source', shlex.join(['clang++', *FLAGS, '-o', '../../build/film'])),
               ('.', 'build/film inputs | '+shlex.join(['ffmpeg', *video]))])
    verify(run)


def verify(run):
    out = run / 'outputs'
    movie, = out.glob('*.mp4')
    probe = subprocess.check_output(['ffprobe', '-v', 'error', '-show_streams',
                                     '-of', 'json', movie], text=True)
    streams = json.loads(probe)['streams']
    v, a = streams
    if (v['codec_name'], v['width'], v['height'], v['r_frame_rate'], v['nb_frames'],
        a['codec_name'], a['channels']) != ('h264', 1920, 1080, '60/1', '3600', 'aac', 2):
        raise ValueError('Unexpected media stream properties.')
    if any(abs(float(s['duration']) - 60) > .025 for s in streams):
        raise ValueError('Incorrect stream length.')
    print('Checking every video frame and audio packet…', flush=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-xerror', '-i', movie,
                    '-map', '0:v', '-map', '0:a', '-f', 'null', '-'], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-n', '-ss', '2.50', '-i', movie,
                    '-frames:v', '1', '-q:v', '1', out / 'cover.jpg'], check=True)
    write_csv(out / 'media.csv', ['stream', 'codec', 'seconds', 'frames', 'dimensions_or_sample_rate'],
              [(s['codec_type'], s['codec_name'], s['duration'], s['nb_frames'],
                s.get('sample_rate', '1920x1080')) for s in streams])
    print('Verified 60 seconds of H.264 video and stereo AAC audio.', flush=True)


def describe(run, origin):
    inputs, out = run / 'inputs', run / 'outputs'
    dates = read_csv(inputs / 'window.csv')[0]
    year = dates['start_utc'][:4]
    days = read_csv(inputs / 'days.csv')
    metrics = {r['metric']:int(r['value']) for r in read_csv(inputs / 'metrics.csv')}
    active = sum(int(day['contributions']) > 0 for day in days)
    peak = max(days, key=lambda day:int(day['contributions']))
    monthly = {}
    for row in days:
        month = row['date'][:7]
        monthly.setdefault(month, [0, 0])
        n = int(row['contributions'])
        monthly[month][0] += n
        monthly[month][1] += n > 0
    write_csv(out / 'monthly.csv', ['month','contributions','active_days'],
              [(month, *counts) for month, counts in monthly.items()])
    version_rows = [('Python', sys.version.split()[0])]
    for tool, flag in [('clang++','--version'), ('ffmpeg','-version'), ('ffprobe','-version'),
                       ('gh','--version')]:
        if shutil.which(tool):
            version = subprocess.check_output([tool,flag],text=True).splitlines()[0]
            version_rows.append((tool, version))
    write_csv(out / 'versions.csv', ['tool', 'version'], version_rows)
    created = datetime.fromtimestamp(run.stat().st_birthtime,timezone.utc).strftime('%FT%TZ')
    doc = f"""# My year in code · {year}

Created {created} to turn authenticated GitHub activity into a one-minute film and check the calendar against the category totals. All timestamps are UTC. The source snapshot covers {dates['start_utc']} through {dates['end_utc']}. {origin}

## Inputs

- `inputs/days.csv` holds each of the {len(days)} calendar dates in the snapshot. `window.csv` records the cutoff. `metrics.csv` contains profile, inventory, membership, private history, and collaboration counts. `languages.csv` groups credited commits by repository primary language.
- `inputs/source/` holds a copy of the exact project code, instructions, and license. Source files were copied from the local project. See its README for field definitions, API assumptions, and commands for refreshing and replaying this run.
- `inputs/score.wav` is the 60-second stereo instrumental input. It was generated for this film with Sound. The original generation is kept privately with the first run. The renderer needs only the WAV.
- The original data and the score are local. Public sharing of the run directory is discouraged because the tables include private aggregate activity.

## Outputs and checks

- `outputs/year-in-code-{year}.mp4` is the finished film. `outputs/cover.jpg` is a still from it. `outputs/monthly.csv` lists contributions and active days by month.
- The calendar has **{metrics['total']:,} contributions** on **{active} active days**. The highest count was {peak['contributions']} on {peak['date']}. The total includes {metrics['restricted']} restricted contributions. Counts for organizations, default branches, and collaboration overlap and are never added to that total.
- The private history scan read {metrics['private_branches_read']} current default branches from {metrics['accessible_private']} private repositories. {metrics['private_branch_entries']} entries represent {metrics['private_branch_commits']} distinct authored commits in {metrics['private_branches_active']} repositories. Commit IDs were compared in memory.
- Search returned {metrics['merged']} merged PRs, {metrics['reviews']} submitted reviews, and {metrics['comments']} direct comments. Missing or incomplete records by group were {metrics['merged_missing']}, {metrics['reviews_missing']}, and {metrics['comments_missing']}, respectively. A plus sign flags a known lower bound.
- `outputs/media.csv` records verified streams. Both streams were decoded to the end. `outputs/commands.csv` and `outputs/versions.csv` provide build settings. `outputs/checksums.csv` records SHA-256 hashes for the source, tables, and film.
- `build/` holds the local renderer, encoding progress and any review material. The film and its reproducible inputs live separately.
"""
    (run / 'README.md').write_text(doc, encoding='utf-8')
    files = [run / 'README.md', *sorted(inputs.rglob('*')), *sorted(out.glob('*'))]
    write_csv(out / 'checksums.csv', ['file','bytes','sha256'],
              [(str(p.relative_to(run)),p.stat().st_size,hashlib.sha256(p.read_bytes()).hexdigest())
               for p in files if p.is_file() and p.suffix != '.dat' and p.name != 'checksums.csv'])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--year', type=int, default=2026)
    parser.add_argument('--replay', type=Path, help='Existing run to render offline')
    parser.add_argument('--score', type=Path, help='Path to the original 60-second WAV')
    args = parser.parse_args()
    os.umask(0o077)
    year = args.year
    if args.replay:
        year = int(read_csv(args.replay / 'inputs/window.csv')[0]['start_utc'][:4])
    original = args.replay or (BASE / f'year-in-code-{year}-github-to-film')
    score = args.score or (original / 'inputs/score.wav' if args.replay else ROOT / 'assets/score.wav')
    if not args.score and not score.is_file():
        score = ROOT.parent / 'score.wav'
    if not score.is_file():
        parser.error('A 60-second WAV is required. Use --score to choose the file.')
    run = new_run(year)
    environment(run)
    print('Run directory', run, flush=True)
    dest = run / 'inputs'
    shutil.copyfile(score, dest / 'score.wav')
    if args.replay:
        for name in TABLES:
            shutil.copyfile(args.replay / 'inputs' / name, dest / name)
        origin = 'The CSVs and soundtrack were copied locally for an offline replay.'
    else:
        collect(year, dest)
        origin = 'The CSVs came from a fresh GitHub API read. The score was copied locally.'
    encode(run)
    describe(run, origin)
    print('Completed', run / 'outputs' / f'year-in-code-{year}.mp4')


if __name__ == '__main__':
    main()
