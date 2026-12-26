"""Rebuild from Git history, or merge new snapshots with --incremental."""
import argparse
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parent
if subprocess.check_output(['git', 'rev-parse', '--is-shallow-repository'], cwd=ROOT).strip() != b'false':
    raise SystemExit('Full Git history required')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--incremental', action='store_true')
parser.add_argument('--since-commit', help='Last station commit included in the separate archive branch')
parser.add_argument('--output', type=Path, default=ROOT / 'station-archive.json')
args = parser.parse_args()
archive = args.output
previous = {}
revision_range = []
if args.incremental and archive.exists():
    previous = json.loads(archive.read_text())
    if not previous:
        raise SystemExit('Empty archive: run a full rebuild')
    # Include the last archive commit itself in case it also updated the feed.
    last = args.since_commit or subprocess.check_output(
        ['git', 'log', '-1', '--format=%H', '--', archive.name], cwd=ROOT
    ).strip().decode()
    if last:
        revision_range = [last + '..HEAD']

def feed_log(*options):
    return subprocess.check_output(
        ['git', 'log', '--format=%H', *options, '--', 'weather_data.json'], cwd=ROOT
    ).splitlines()

revs = feed_log(*revision_range)
if revision_range:
    revs.extend(feed_log('-1', last))
samples = {}
# Newest snapshot wins if the logger corrected a reading in a later commit.
with subprocess.Popen(['git', 'cat-file', '--batch'], cwd=ROOT, stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE) as git:
    for rev in revs:
        git.stdin.write(rev + b':weather/weather_data.json\n')
        git.stdin.flush()
        header = git.stdout.readline().split()
        if header[-1] == b'missing':
            continue
        data = git.stdout.read(int(header[-1]))
        if git.stdout.read(1) != b'\n':
            raise SystemExit('Incomplete Git snapshot')
        try:
            rows = json.loads(data)
        except ValueError:
            print('Invalid snapshot', rev.decode())
            continue
        for row in rows:
            stamp = row['date'].replace('T', ' ')
            if stamp in samples:
                continue
            try:
                temp = float(row['temperature'])
                humidity = float(row['humidity']) if row.get('humidity') else None
            except (TypeError, ValueError):
                continue
            if math.isfinite(temp):
                samples[stamp] = [temp, humidity]
    git.stdin.close()
    if git.wait():
        raise SystemExit('Git read failed')
if not samples:
    raise SystemExit('No usable station readings found')
for day, values in previous.items():
    for clock, temp, humidity in values:
        samples.setdefault(day + ' ' + clock, [temp, humidity])
days = {}
for stamp in sorted(samples):
    day, time = stamp.split()
    days.setdefault(day, []).append([time, *samples[stamp]])
print(len(revs), 'revisions,', len(samples), 'readings,', len(days), 'days', min(days), max(days))
archive.write_text('{\n' + ',\n'.join(
    json.dumps(day) + ':' + json.dumps(values, separators=(',', ':'), allow_nan=False)
    for day, values in days.items()) + '\n}\n')
