#!/usr/bin/env python3
"""The chain under the search of Races and Run Clubs: ZIP code or town -> county -> metro (CBSA) -> state.
Run: python3 tools/crosswalk.py <folder with the files of the Census Bureau> <App/areas.json of the app>
It writes places.txt, counties.txt, metros.txt and tools/zips.txt, and stops when a link of the chain is missing.

From www2.census.gov, all public domain:
  geo/docs/maps-data/data/gazetteer/  2021_Gaz_counties_national, 2023_Gaz_place_national (cities, towns, villages), 2023_Gaz_cousubs_national (townships)
  geo/docs/reference/codes2020/national_place_by_county2020.txt      the county of a city
  geo/docs/maps-data/data/rel2020/zcta520/tab20_zcta520_county20_natl.txt, rel/zcta_county_rel_10.txt      the county where most people of a ZIP code live
  programs-surveys/metro-micro/geographies/reference-files/2023/delineation-files/list1_2023.xlsx      the counties of each CBSA
tools/post.txt has the cities of the post offices with all their ZIP codes. App/areas.json gives a ZIP code outside of every CBSA to the closest one, as the app does."""
import collections, csv, json, math, os, re, sys, unicodedata
import openpyxl
G, AREAS = sys.argv[1:3]; H = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(H, '..'); f = lambda n: os.path.join(G, n)
FIPS = dict(zip('01 02 04 05 06 08 09 10 11 12 13 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30 31 32 33 34 35 36 37 38 39 40 41 42 44 45 46 47 48 49 50 51 53 54 55 56'.split(), 'AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split()))
plain = lambda s: re.sub(r'[^a-z0-9]', '', re.sub(r'\b(st|saint)\b', 'saint', re.sub(r"['’.]", '', ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if not unicodedata.combining(c)))))
def miles(a, b): t = math.pi / 180; return 69.1 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(a[0] * t))
def tab(n): return [[c.strip() for c in l.rstrip('\n').split('\t')] for l in open(f(n), encoding='utf-8')][1:]
# ---- The metro of a county, and of a ZIP code.
A = json.load(open(AREAS)); D = {c: i for i, c in enumerate('0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz')}
def app(z):
    l = A['zips'].get(z[:3]); i = int(z[3:]) * 2
    return A['places'][D[l[i]] * 62 + D[l[i + 1]]][1] or None if l and l[i] != '-' else None
title, cbsa = {}, {}
for r in list(openpyxl.load_workbook(f('list1_2023.xlsx'), read_only=True).active.values)[3:]:
    if r[0] and r[9] in FIPS: title[str(r[0])] = r[3]; cbsa[r[9] + str(r[10])] = str(r[0])
# ---- Counties. Connecticut keeps the counties that people know; its metros follow its ZIP codes.
county = {r[1]: (r[3], r[0], float(r[-2]), float(r[-1])) for r in tab('2021_Gaz_counties_national.txt') if r[0] in FIPS.values()}
# ---- ZIP codes: the county where most people live, or else the one with most of its land.
land, lived = collections.defaultdict(dict), collections.defaultdict(dict)
for r in csv.DictReader(open(f('tab20_zcta520_county20_natl.txt'), encoding='utf-8-sig'), delimiter='|'):
    if r['GEOID_ZCTA5_20']: land[r['GEOID_ZCTA5_20']][r['GEOID_COUNTY_20']] = float(r['AREALAND_PART'])
for r in csv.DictReader(open(f('zcta_county_rel_10.txt'))): lived[r['ZCTA5']][r['GEOID']] = int(r['POPPT'])
def zcounty(z):
    L = land.get(z)
    if not L: return None
    p = lived.get(z) or {}; b = max(p, key=p.get) if p else None
    return b if b in L and p[b] > 0 else max(L, key=L.get)
zips = {}
for l in open(os.path.join(H, 'zips.txt')): z, a, b = l.strip().split('|')[:3]; zips[z] = (float(a), float(b))
ZC = {z: c for z in set(zips) | set(land) if (c := zcounty(z)) in county}
grid = collections.defaultdict(list)
for z, c in ZC.items():
    if z in zips: grid[tuple(map(round, zips[z]))].append((zips[z], z, c))
def close(at, st=None):
    for R in (1, 3, 8):
        q = [x for i in range(-R, R + 1) for j in range(-R, R + 1) for x in grid.get((round(at[0]) + i, round(at[1]) + j), ()) if not st or county[x[2]][1] == st]
        if q: return min(q, key=lambda x: miles(at, x[0]))
    return min((x for g in grid.values() for x in g if not st or county[x[2]][1] == st), key=lambda x: miles(at, x[0]))
votes = collections.defaultdict(collections.Counter)
for z, c in ZC.items():
    if app(z): votes[c][app(z)] += sum((lived.get(z) or {}).values()) + 1
def cmetro(c): return cbsa.get(c) or (votes[c].most_common(1)[0][0] if votes[c] else app(close(county[c][2:])[1]))
CM = {c: cmetro(c) for c in county}
CT = lambda c: c[:2] == '09'
# A county of a CBSA gives its CBSA. Outside of them a town goes to the closest one, ZIP code by ZIP code, as in the app.
def metro(c, z): return cbsa[c] if c in cbsa and not CT(c) else (app(z) if z else None) or CM[c]
order = sorted(county, key=lambda c: (county[c][0] + ', ' + county[c][1])); line = {c: i for i, c in enumerate(order)}
# ---- Towns: the post offices with their ZIP codes, then every city, town and village, then the townships.
of = collections.defaultdict(list)
for l in list(open(f('national_place_by_county2020.txt'), encoding='utf-8'))[1:]: r = l.rstrip('\n').split('|'); of[r[1] + r[4]].append(r[1] + r[2])
END = re.compile(r' (city and borough|consolidated government|metropolitan government|metro government|unified government|urban county|charter township|municipality|township|plantation|corporation|borough|village|city|town|CDP|comunidad|zona urbana|gore|grant|location|purchase)( \(balance\)|\(balance\))?$')
def bare(n): n = re.sub(r' \(balance\)$', '', n); m = END.search(n); return (n[:m.start()], m[1]) if m else (n, '')
rows, seen = [], collections.defaultdict(list)
gaz = collections.defaultdict(list)
for r in tab('2023_Gaz_place_national.txt'):
    if r[0] in FIPS.values(): gaz[(r[0], plain(bare(r[3])[0]))].append((r[1], (float(r[-2]), float(r[-1])), bare(r[3])[0]))
def add(name, st, at, c, zl, kind=''):
    rows.append([name, st, at, c, zl, kind, metro(c, zl[0] if zl else (close(at, st) or [0, None])[1])]); seen[(st, plain(name))].append((at, c))
USED = set()
for l in open(os.path.join(H, 'post.txt'), encoding='utf-8'):
    if not l.strip(): continue
    n, a, b, z = l.rstrip('\n').split('|')[:4]; n, st = n.rsplit(', ', 1); at = (float(a), float(b)); zl = z.split()
    v = collections.Counter(ZC[x] for x in zl if x in ZC and county[ZC[x]][1] == st); g = [x for x in gaz.get((st, plain(n)), []) if miles(at, x[1]) < 25]
    have = of.get(g[0][0], []) if g else []
    if g: USED.add(g[0][0])
    if g: n, at = g[0][2], g[0][1]   # The name as the city writes it, O'Fallon or St. Louis, and its middle.
    c = v.most_common(1)[0][0] if v else None
    if have and c not in have: c = have[0]
    q = [zips[x] for x in zl if x in land and x in zips]; m = q and (sum(x[0] for x in q) / len(q), sum(x[1] for x in q) / len(q))
    if not g and m and miles(at, m) > 8: at = m
    v = [(sum((lived.get(x) or {}).values()), zips[x]) for x in zl if x in zips]; v = [x for x in v if x[0] > 300]; t = sum(x[0] for x in v)   # A city with several ZIP codes is where its people live, and not the middle of its map, which may be a lake or a bay.
    if len(v) >= 3: at = (sum(w * x[0] for w, x in v) / t, sum(w * x[1] for w, x in v) / t)
    add(n, st, at, c or close(at, st)[2], zl, '' if g or any(x in land for x in zl) else 'X')   # X: a bank or an office with a ZIP code of its own, or a few boxes. Nobody lives there.
posts = len(rows)
known = lambda st, n, at, c, d=12: any(x[1] == c or miles(at, x[0]) < d for x in seen.get((st, plain(n)), []))
for r in tab('2023_Gaz_place_national.txt'):
    if r[0] not in FIPS.values() or r[1] in USED: continue
    n, _ = bare(r[3]); at = (float(r[-2]), float(r[-1])); q = [c for c in of.get(r[1], []) if c in county]; c = q[0] if q else close(at, r[0])[2]
    if not known(r[0], n, at, c): add(n, r[0], at, c, [])
cities = len(rows)
for r in tab('2023_Gaz_cousubs_national.txt'):
    if r[0] not in FIPS.values() or r[4] not in 'ABCG': continue
    n, k = bare(r[3]); at = (float(r[-2]), float(r[-1])); c = r[1][:5]; c = c if c in county else close(at, r[0])[2]
    if 'ownship' in k: n += ' Township'; k = 'Township'
    else: k = ''
    if not known(r[0], n, at, c, 0 if k else 12): add(n, r[0], at, c, [], k)
# ---- Nothing may hang in the air.
bad = [r for r in rows if r[3] not in line or county[r[3]][1] != r[1] or r[6] not in title]; assert not bad, bad[:5]
assert all(CM[c] in title for c in county); assert len(county) == 3143, len(county)
def span(z):
    o = []
    for x in sorted(z):
        if o and int(x) == int(o[-1][1]) + 1: o[-1][1] = x
        else: o.append([x, x])
    return ' '.join(a if a == b else a + '-' + b[-2:] if a[:3] == b[:3] else a + ' ' + ' '.join(f'{i:05d}' for i in range(int(a) + 1, int(b) + 1)) for a, b in o)
w = lambda n, L: open(os.path.join(OUT, n), 'w', encoding='utf-8').write('\n'.join(L) + '\n')
w('places.txt', [f'{n}, {s}|{at[0]:.2f}|{at[1]:.2f}|{span(z)}|{m}|{line[c]}' + ('|' + k[0] if k else '') for n, s, at, c, z, k, m in rows])
# The letter of the time zone: two zones with the same clock in January and in July are one.  pip install timezonefinder
import datetime, zoneinfo; from timezonefinder import TimezoneFinder; TF = TimezoneFinder()
ZONES = {'E': 'America/New_York', 'C': 'America/Chicago', 'M': 'America/Denver', 'Z': 'America/Phoenix', 'P': 'America/Los_Angeles', 'A': 'America/Anchorage', 'D': 'America/Adak', 'H': 'Pacific/Honolulu'}
offs = lambda z: [datetime.datetime(2027, m, 15, 12, tzinfo=datetime.timezone.utc).astimezone(zoneinfo.ZoneInfo(z)).utcoffset() for m in (1, 7)]
FORCE = {('Navajo County', 'AZ'): 'Z', ('Coconino County', 'AZ'): 'Z'}   # Most people there live where the clock stays.
clock = lambda lat, lon: next(k for k, z in ZONES.items() if offs(z) == offs(TF.timezone_at(lat=lat, lng=lon)))
w('counties.txt', [f'{county[c][0]}, {county[c][1]}|{county[c][2]:.2f}|{county[c][3]:.2f}|{CM[c]}|{FORCE.get(county[c][:2]) or clock(*county[c][2:4])}' for c in order])
at = {(s, plain(n)): p for n, s, p, *_ in reversed(rows)}; M = []
for m, t in title.items():
    n, ss = t.rsplit(', ', 1); ss = ss.split('-'); q = re.sub(r'^(Urban|Town of) ', '', re.split(r'--|-|/', n)[0]); q = {'Winston': 'Winston-Salem', 'Boise City': 'Boise', 'Barnstable Town': 'Barnstable', 'Amherst Town': 'Amherst'}.get(q, q)
    p = next((at[(s, plain(q))] for s in ss if (s, plain(q)) in at), None)
    if not p: v = [county[c][2:] for c in county if CM[c] == m]; p = (sum(x[0] for x in v) / len(v), sum(x[1] for x in v) / len(v))
    if any(CM[c] == m for c in county) or any(r[6] == m for r in rows): M.append((sum(len(r[4]) + 1 for r in rows if r[6] == m), f'{t}|{p[0]:.2f}|{p[1]:.2f}|{m}'))
w('metros.txt', [x[1] for x in sorted(M, key=lambda x: -x[0])])
os.makedirs(os.path.join(OUT, 'zip'), exist_ok=True)   # The same by the first digit, for the search of the pages.
for d in '0123456789': w(f'zip/{d}.txt', [f'{z}|{zips[z][0]:.2f}|{zips[z][1]:.2f}|' + (lambda c: f'{metro(c, z)}|{line[c]}')(ZC.get(z) or close(zips[z])[2]) for z in sorted(zips) if z[0] == d])
w('tools/zips.txt', [f'{z}|{zips[z][0]}|{zips[z][1]}|' + (lambda c: f'{metro(c, z)}|{line[c]}')(ZC.get(z) or close(zips[z])[2]) for z in sorted(zips) ])
same = [z for z in ZC if app(z) and not CT(ZC[z])]
print(len(rows), 'towns:', posts, 'with a post office,', cities - posts, 'more cities, towns and villages,', len(rows) - cities, 'more townships;', len(county), 'counties,', len(M), 'metros,', len({r[1] for r in rows}), 'states with DC;', len(zips), 'ZIP codes')
print('ZIP codes whose metro is the one of the app:', sum(metro(ZC[z], z) == app(z) for z in same), 'of', len(same))
