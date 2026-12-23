#!/usr/bin/env python3
"""Back up every man_made=storage_tank in a country from OpenStreetMap.

Writes to data/:
  <iso>_storage_tanks.geojson       latest data, for QGIS and other tools
  backups/<iso>_<date>.json.gz      full dated snapshot: all tags, node ids, versions
  <iso>_changes.md                  what changed since the previous backup
Prints "alert=true" to $GITHUB_OUTPUT when the changes look like damage.
Standard library only. User names are left out on purpose (OSM privacy guidance).
"""
import gzip, json, math, os, sys, time, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ISO = os.environ.get('COUNTRY_ISO2', 'IQ').upper()
DATA = Path(os.environ.get('DATA_DIR', Path(__file__).resolve().parent.parent / 'data'))
ENDPOINTS = os.environ.get('OVERPASS_URLS', ' '.join([
    'https://overpass-api.de/api/interpreter',
    'https://overpass.private.coffee/api/interpreter',
    'https://overpass.kumi.systems/api/interpreter',
    'https://maps.mail.ru/osm/tools/overpass/api/interpreter'])).split()
RETRY_WAIT = float(os.environ.get('RETRY_WAIT', '60'))
MAX_AGE_H = 24        # refuse a mirror whose copy of OSM is older than this
ALERT_LOST = 25       # tanks gone, or contents removed, since the last backup
ALERT_CHANGED = 100   # contents changed to something else
MOVED_M = 20
QUERY = f'''[out:json][timeout:240];
area["ISO3166-1"="{ISO}"][admin_level=2]->.a;
nwr["man_made"="storage_tank"](area.a);
out meta geom;'''


def fetch():
    """Newest complete answer from the first healthy mirror."""
    for attempt in range(3):
        for url in ENDPOINTS:
            host = url.split('/')[2]
            try:
                req = urllib.request.Request(url, urllib.parse.urlencode({'data': QUERY}).encode(), {
                    'User-Agent': 'StorageMapper-Backup/1.0 (+https://github.com/rawazrauf/storage_mapper)'})
                with urllib.request.urlopen(req, timeout=300) as r:
                    d = json.load(r)
                if d.get('remark'):
                    raise ValueError('incomplete answer: ' + d['remark'])
                if not d.get('elements'):
                    raise ValueError('no tanks returned')
                base = d['osm3s']['timestamp_osm_base']
                age = (datetime.now(timezone.utc) - datetime.fromisoformat(base.replace('Z', '+00:00'))).total_seconds() / 3600
                if age > MAX_AGE_H:
                    raise ValueError(f'its OSM copy is {age:.0f} h old')
                print(f'{host}: {len(d["elements"])} tanks, OSM data as of {base}')
                return d['elements'], base
            except Exception as e:
                print(f'{host}: {e}', file=sys.stderr)
        if attempt < 2:
            time.sleep(RETRY_WAIT * (attempt + 1))
    sys.exit('No Overpass mirror gave a complete, recent answer. Nothing was written.')


def metres(a, b):
    return math.hypot((a[1] - b[1]) * 111320, (a[0] - b[0]) * 111320 * math.cos(math.radians(a[1])))


def ring(geom):
    pts = [[round(p['lon'], 7), round(p['lat'], 7)] for p in geom or [] if p]
    return pts if len(pts) >= 4 and pts[0] == pts[-1] else None


def geometry(el):
    if el['type'] == 'node':
        return {'type': 'Point', 'coordinates': [el['lon'], el['lat']]}
    if el['type'] == 'way':
        r = ring(el.get('geometry'))
        if r:
            return {'type': 'Polygon', 'coordinates': [r]}
    else:
        rings = [ring(m.get('geometry')) for m in el.get('members', []) if m.get('role') != 'inner']
        if rings and all(rings):
            return {'type': 'MultiPolygon', 'coordinates': [[r] for r in rings]}
    b = el['bounds']  # open way or complex relation: fall back to its centre
    return {'type': 'Point', 'coordinates': [round((b['minlon'] + b['maxlon']) / 2, 7), round((b['minlat'] + b['maxlat']) / 2, 7)]}


def centre(g):
    c = g['coordinates']
    if g['type'] == 'Point':
        return c
    pts = (c[0] if g['type'] == 'Polygon' else c[0][0])[:-1]
    return [sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)]


def diameter(g):
    if g['type'] != 'Polygon':
        return None
    r = g['coordinates'][0]
    x0, y0 = r[0]  # work from a local origin to keep precision
    k = math.cos(math.radians(y0))
    p = [((x - x0) * 111320 * k, (y - y0) * 111320) for x, y in r]
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:]))) / 2
    return round(2 * math.sqrt(area / math.pi), 1)


def feature(el):
    t, g = el.get('tags', {}), geometry(el)
    props = {'osm_id': f"{el['type']}/{el['id']}", 'osm_url': f"https://www.openstreetmap.org/{el['type']}/{el['id']}"}
    props.update({k: t.get(k) for k in ('content', 'name', 'operator', 'capacity', 'building', 'check_date')})
    props.update(diameter_m=diameter(g), version=el.get('version'), last_edit=el.get('timestamp'),
                 all_tags=json.dumps(t, ensure_ascii=False, sort_keys=True))
    return {'type': 'Feature', 'properties': props, 'geometry': g}


def compare(old, new):
    out = {'gone': [], 'content removed': [], 'content changed': [], 'moved': [], 'added': []}
    for k, f in old.items():
        n = new.get(k)
        if not n:
            out['gone'].append((k, f['properties'].get('content') or 'no content tag'))
            continue
        a, b = f['properties'].get('content'), n['properties'].get('content')
        if a and not b:
            out['content removed'].append((k, f'was {a}'))
        elif a and a.lower() != b.lower():
            out['content changed'].append((k, f'{a} → {b}'))
        d = metres(centre(f['geometry']), centre(n['geometry']))
        if d > MOVED_M:
            out['moved'].append((k, f'{d:.0f} m'))
    out['added'] = [(k, f['properties'].get('content') or 'no content tag') for k, f in new.items() if k not in old]
    return out


def main():
    elements, base = fetch()
    for el in elements:
        el.pop('user', None)
        el.pop('uid', None)
    elements.sort(key=lambda e: (e['type'], e['id']))
    feats = [feature(e) for e in elements]
    new = {f['properties']['osm_id']: f for f in feats}
    iso, today = ISO.lower(), datetime.now(timezone.utc).strftime('%Y-%m-%d')
    latest = DATA / f'{iso}_storage_tanks.geojson'
    old = {f['properties']['osm_id']: f for f in json.loads(latest.read_text('utf-8'))['features']} if latest.exists() else None

    (DATA / 'backups').mkdir(parents=True, exist_ok=True)
    snap = {'country': ISO, 'osm_base': base, 'license': 'ODbL 1.0, © OpenStreetMap contributors', 'elements': elements}
    (DATA / 'backups' / f'{iso}_{today}.json.gz').write_bytes(
        gzip.compress(json.dumps(snap, ensure_ascii=False, separators=(',', ':')).encode(), 9, mtime=0))
    # One feature per line keeps the git history readable and small.
    head = json.dumps({'country': ISO, 'osm_base': base, 'license': snap['license']}, ensure_ascii=False)
    latest.write_text('{"type":"FeatureCollection","metadata":' + head + ',"features":[\n' + ',\n'.join(
        json.dumps(f, ensure_ascii=False, separators=(',', ':')) for f in feats) + '\n]}\n', 'utf-8')

    tagged = sum(1 for f in feats if f['properties']['content'])
    lines = [f'# Storage tanks in {ISO}: changes', '', f'Backup of {today}: **{len(feats)} tanks**, {tagged} with a content tag. OSM data as of {base}.', '']
    alert, summary = False, f'{len(feats)} tanks'
    if old is None:
        lines.append('First backup, so there is nothing to compare with yet.')
    else:
        ch = compare(old, new)
        alert = len(ch['gone']) + len(ch['content removed']) >= ALERT_LOST or len(ch['content changed']) >= ALERT_CHANGED
        summary += ', ' + ', '.join(f'{len(v)} {k}' for k, v in ch.items() if v) if any(ch.values()) else ', no changes'
        if alert:
            lines += ['> ⚠ **Unusually many tanks or contents were lost. Check for vandalism.**', '']
        lines += ['"Gone" means deleted, or no longer tagged `man_made=storage_tank`.', '']
        for k, v in ch.items():
            lines += [f'## {k.capitalize()}: {len(v)}', '']
            lines += [f'- [{i}](https://www.openstreetmap.org/{i}/history): {note}' for i, note in v[:200]]
            if len(v) > 200:
                lines.append(f'- …and {len(v) - 200} more')
            lines.append('')
    (DATA / f'{iso}_changes.md').write_text('\n'.join(lines).rstrip() + '\n', 'utf-8')
    print(summary, '| ALERT' if alert else '')
    if os.environ.get('GITHUB_OUTPUT'):
        with open(os.environ['GITHUB_OUTPUT'], 'a', encoding='utf-8') as f:
            f.write(f'alert={str(alert).lower()}\nsummary={summary}\n')


if __name__ == '__main__':
    main()
