#!/usr/bin/env python3
"""Local, stdlib-only LX/Spotify round-trip helpers. See --help."""
import argparse
import copy
import csv
import datetime
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import urllib.request

DEFAULT_DATA = Path(os.environ.get('LX_SORT_DATA', Path.home() / '.local/share/lxmusic-playlist-sort'))

def read(p):
    return json.loads(Path(p).read_text(encoding='utf-8-sig'))

def save(p, data):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + '.tmp')
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    tmp.replace(p)

def digest(b):
    return hashlib.sha256(b).hexdigest()

def key(t):
    # Quality and cover changes do not invalidate musical identity; version/album do.
    fields = [t.get(k) for k in ('source', 'id', 'name', 'singer', 'interval')]
    fields.append(t.get('meta', {}).get('albumName'))
    return digest(json.dumps(fields, ensure_ascii=False).encode())

def archive(path):
    raw = Path(path).read_bytes()
    compressed = raw.startswith(b'\x1f\x8b')
    obj = json.loads((gzip.decompress(raw) if compressed else raw).decode('utf-8-sig'))
    if obj.get('type') != 'playList_v2' or not isinstance(obj.get('data'), list):
        raise ValueError('Unsupported LX schema: expected playList_v2/data list')
    return raw, obj, compressed

def select(obj, name):
    found = [(i, p) for i, p in enumerate(obj['data']) if p.get('id') == name or p.get('name') == name]
    if len(found) != 1:
        raise ValueError('Playlist selector is absent or ambiguous; use exact playlist ID')
    return found[0]

def cache(data):
    p = Path(data) / 'mappings.json'
    return read(p) if p.exists() else {'version': 1, 'tracks': {}, 'duplicates': []}

def track_id(value):
    m = re.fullmatch(r'(?:spotify:track:|https://open\.spotify\.com/(?:intl-[^/]+/)?track/)([A-Za-z0-9]{22})(?:\?[^\s]*)?', value.strip())
    if not m:
        raise ValueError('Expected Spotify track URI/URL: ' + value)
    return m.group(1)

def canonical(k, db):
    for group in db.get('duplicates', []):
        if k in group:
            return group[0]
    return k

def load_run(path):
    r = read(Path(path) / 'run.json')
    raw, obj, compressed = archive(Path(path) / 'source.lxmc')
    if digest(raw) != r['source_sha256']:
        raise ValueError('Run source snapshot checksum changed')
    i, pl = select(obj, r['playlist_id'])
    return r, obj, i, pl['list'], compressed

def export(runpath, db):
    r, _, _, songs, _ = load_run(runpath)
    seen, lines, rows = set(), [], []
    for pos, t in enumerate(songs, 1):
        k = key(t)
        group = canonical(k, db)
        if group in seen:
            continue
        seen.add(group)
        m = db['tracks'].get(k, {})
        line = ('https://open.spotify.com/track/' + m['preferred_id']) if m.get('preferred_id') else f"{t.get('singer', '')} - {t['name']}"
        line = ' '.join(line.splitlines())
        lines.append(line)
        rows.append({'original_position': pos, 'key': k, 'line': line,
                     'original_title': t['name'], 'original_artist': t.get('singer', ''),
                     'mapping': m})
    (Path(runpath) / 'complete.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    save(Path(runpath) / 'import_manifest.json', rows)
    # Freeze mappings used for this run so later cache changes cannot silently change restore.
    save(Path(runpath) / 'mappings.json', db)
    return len(lines)

def prepare(a):
    raw, obj, _ = archive(a.source)
    _, pl = select(obj, a.playlist)
    runpath = Path(a.run)
    runpath.mkdir(parents=True, exist_ok=False)
    (runpath / 'source.lxmc').write_bytes(raw)
    save(runpath / 'run.json', {'version': 1, 'source_path': str(Path(a.source).resolve()),
         'source_sha256': digest(raw), 'playlist_id': pl['id'], 'playlist_name': pl['name'],
         'created': datetime.datetime.now(datetime.timezone.utc).isoformat()})
    count = export(runpath, cache(a.data))
    print(json.dumps({'run': str(runpath.resolve()), 'complete_txt_count': count}))

def refresh(a):
    print('Complete TXT rows:', export(a.run, cache(a.data)))

def add_mapping(a):
    _, _, _, songs, _ = load_run(a.run)
    if a.position < 1 or a.position > len(songs):
        raise ValueError('Original position out of range')
    k = key(songs[a.position - 1])
    db = cache(a.data)
    tid = track_id(a.track)
    m = db['tracks'].setdefault(k, {'ids': []})
    if tid not in m['ids']:
        m['ids'].append(tid)
    m.update(preferred_id=tid, kind=a.kind, note=a.note,
             spotify_title=a.title, spotify_artist=a.artist,
             checked_at=datetime.date.today().isoformat())
    save(Path(a.data) / 'mappings.json', db)
    export(a.run, db)
    print('Saved mapping and regenerated complete.txt')

def reconcile(a):
    # Report failures without guessing their original row indices: importers deduplicate/reorder.
    with open(a.csv, encoding='utf-8-sig', newline='') as f:
        rows = list(csv.DictReader(f))
    if rows and not {'title', 'artist', 'isFound'}.issubset(rows[0]):
        raise ValueError('Expected report columns title,artist,isFound')
    manifest = read(Path(a.run) / 'import_manifest.json')
    def norm(s):
        return ' '.join(s.casefold().split())
    result = []
    for row in rows:
        status = row['isFound'].strip().casefold()
        if status in ('true', '1', 'yes'):
            continue
        if status not in ('false', '0', 'no'):
            raise ValueError('Unrecognized isFound value: ' + status)
        hits = []
        for m in manifest:
            aliases = [(m['original_title'], m['original_artist']),
                       (m['mapping'].get('spotify_title', ''), m['mapping'].get('spotify_artist', ''))]
            if any(norm(row['title']) == norm(t) and norm(row['artist']) == norm(s) for t, s in aliases):
                hits.append(m['original_position'])
        result.append({'report_row': row, 'candidate_original_positions': hits,
                       'requires_review': len(hits) != 1})
    save(Path(a.run) / 'failures.json', result)
    print(json.dumps({'failed': len(result), 'ambiguous_or_unmatched': sum(x['requires_review'] for x in result)}))

def extract_snapshot(data):
    if 'props' in data:
        ent = data['props']['pageProps']['state']['data']['entity']
        if ent.get('type') != 'playlist':
            raise ValueError('Expected Spotify playlist entity')
        return {'playlist_uri': ent['uri'], 'tracks': [
            {'uri': t['uri'], 'title': t.get('title', ''), 'artist': t.get('subtitle', '')}
            for t in ent['trackList']]}
    if not isinstance(data.get('tracks'), list):
        raise ValueError('Expected snapshot tracks array')
    return data

def snapshot(a):
    if a.playlist:
        m = re.fullmatch(r'(?:spotify:playlist:|https://open\.spotify\.com/(?:intl-[^/]+/)?playlist/)([A-Za-z0-9]{22})(?:\?[^\s]*)?', a.playlist)
        if not m:
            raise ValueError('Expected Spotify playlist URI/URL')
        req = urllib.request.Request('https://open.spotify.com/embed/playlist/' + m.group(1), headers={'User-Agent': 'Mozilla/5.0'})
        html = urllib.request.urlopen(req, timeout=30).read().decode()
        match = re.search(r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not match:
            raise ValueError('Spotify embed schema changed; provide a full ordered export')
        data = json.loads(match.group(1))
    else:
        data = read(a.input)
    snap = extract_snapshot(data)
    if len(snap['tracks']) != a.expected_count:
        raise ValueError(f"Incomplete/mismatched playlist: read {len(snap['tracks'])}, expected {a.expected_count}")
    for t in snap['tracks']:
        track_id(t['uri'])
    if a.expected_count < 1:
        raise ValueError('Empty playlist cannot determine sort order')
    snap.update(expected_count=a.expected_count, count_evidence=a.count_evidence,
                captured_at=datetime.datetime.now(datetime.timezone.utc).isoformat())
    save(a.output, snap)
    print('Verified snapshot rows:', len(snap['tracks']))

def restore(a):
    r, obj, index, songs, compressed = load_run(a.run)
    out = Path(a.output).resolve()
    if out in (Path(r['source_path']).resolve(), (Path(a.run) / 'source.lxmc').resolve()):
        raise ValueError('Refusing to overwrite source archive')
    if out.exists():
        raise ValueError('Output exists; choose a new filename')
    db = read(Path(a.run) / 'mappings.json')
    snap = read(a.snapshot)
    if not snap.get('count_evidence') or snap.get('expected_count') != len(snap['tracks']):
        raise ValueError('Snapshot completeness is unverified; use snapshot command with independent count')
    groups, retained, removed = {}, [], []
    for pos, song in enumerate(songs, 1):
        group = canonical(key(song), db)
        if group in groups:
            removed.append(pos)
        else:
            groups[group] = pos
            retained.append(pos)
    by_id = {}
    for pos, song in enumerate(songs, 1):
        representative = groups[canonical(key(song), db)]
        for tid in db['tracks'].get(key(song), {}).get('ids', []):
            by_id.setdefault(tid, set()).add(representative)
    order, unknown, matched, repeated = [], [], [], []
    for t in snap['tracks']:
        hits = by_id.get(track_id(t['uri']), set())
        if len(hits) != 1:
            unknown.append({'track': t, 'candidate_positions': sorted(hits)})
            continue
        pos = next(iter(hits))
        if pos in order:
            repeated.append(t)
            continue
        order.append(pos)
        matched.append({'spotify': t, 'original_position': pos})
    if unknown:
        save(Path(a.run) / 'unmatched.json', unknown)
        raise ValueError('Unknown/ambiguous Spotify tracks; review unmatched.json and add mappings before restoring')
    if not order:
        raise ValueError('No matched tracks')
    insertions = []
    for pos in retained:
        if pos in order:
            continue
        previous = next((p for p in reversed(retained) if p < pos and p in order), None)
        if previous is not None:
            order.insert(order.index(previous) + 1, pos)
        else:
            following = next((p for p in retained if p > pos and p in order), None)
            order.insert(order.index(following) if following else 0, pos)
        insertions.append({'original_position': pos, 'after_original_position': previous})
    result = copy.deepcopy(obj)
    result['data'][index]['list'] = [songs[p - 1] for p in order]
    if sorted(order) != retained or len(set(order)) != len(order):
        raise ValueError('Internal invariant: lost or repeated source songs')
    # All mutations must be confined to the selected playlist's list array.
    check = copy.deepcopy(result)
    check['data'][index]['list'] = songs
    if check != obj:
        raise ValueError('Internal invariant: unrelated metadata changed')
    encoded = json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode()
    payload = gzip.compress(encoded, mtime=0) if compressed else encoded
    if json.loads(gzip.decompress(payload) if compressed else payload) != result:
        raise ValueError('Archive roundtrip failed')
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open('xb') as f:
        f.write(payload)
    report = {'source_sha256': r['source_sha256'], 'spotify_count': len(snap['tracks']),
              'final_count': len(order), 'final_order_original_positions': order,
              'removed_duplicate_original_positions': removed, 'missing_insertions': insertions,
              'matched': matched, 'ignored_spotify_duplicates': repeated,
              'output_sha256': digest(payload)}
    save(Path(a.run) / 'restore_report.json', report)
    save(str(out) + '.report.json', report)
    print(json.dumps({'output': str(out), 'count': len(order), 'missing_inserted': len(insertions), 'duplicates_removed': len(removed)}))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data', default=str(DEFAULT_DATA), help='Persistent mapping cache directory')
    s = p.add_subparsers(dest='command', required=True)
    q = s.add_parser('prepare'); q.add_argument('source'); q.add_argument('--playlist', default='mylist'); q.add_argument('--run', required=True); q.set_defaults(func=prepare)
    q = s.add_parser('refresh'); q.add_argument('--run', required=True); q.set_defaults(func=refresh)
    q = s.add_parser('map'); q.add_argument('--run', required=True); q.add_argument('--position', type=int, required=True); q.add_argument('--track', required=True); q.add_argument('--kind', choices=['same-recording', 'proxy', 'observed-unverified'], required=True); q.add_argument('--note', required=True); q.add_argument('--title', default=''); q.add_argument('--artist', default=''); q.set_defaults(func=add_mapping)
    q = s.add_parser('reconcile'); q.add_argument('--run', required=True); q.add_argument('--csv', required=True); q.set_defaults(func=reconcile)
    q = s.add_parser('snapshot'); g = q.add_mutually_exclusive_group(required=True); g.add_argument('--playlist'); g.add_argument('--input'); q.add_argument('--expected-count', type=int, required=True); q.add_argument('--count-evidence', required=True, help='Independent UI/export/user count evidence, never inferred from fetched length'); q.add_argument('--output', required=True); q.set_defaults(func=snapshot)
    q = s.add_parser('restore'); q.add_argument('--run', required=True); q.add_argument('--snapshot', required=True); q.add_argument('--output', required=True); q.set_defaults(func=restore)
    a = p.parse_args()
    try:
        a.func(a)
    except (ValueError, KeyError, OSError, TypeError) as e:
        p.exit(1, 'Error: ' + str(e) + '\n')

if __name__ == '__main__':
    main()
