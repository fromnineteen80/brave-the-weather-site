"""The races that the stores of Fleet Feet have on their own pages, for those that RunSignup does not have. races.py asks for them each night.
Their site allows programs to read it. What is taken is the day, the hour, the name, the town, the distances and the link to sign up."""
import concurrent.futures as F, datetime as D, html, json, re, time, urllib.request as Q, zlib

BASE = 'https://www.fleetfeet.com'; HEAD = {'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)'}
NOT = re.compile(r'triathlon|duathlon|\btri\b|aquathlon|swim|cycling|bike|percussion camp|application|training|clinic|information session|demo run|packet pick|volunteer|canceled|cancelled|seminar|ironman|70\.3|american bottoms|expo\b|workshop|trunk show', re.I)
PAGES = ('races', 'races-2', 'localraces', 'local-races', 'racecalendar', 'race-calendar')
TZ = {'E': 'America/New_York', 'C': 'America/Chicago', 'M': 'America/Denver', 'Z': 'America/Phoenix', 'P': 'America/Los_Angeles', 'A': 'America/Anchorage', 'D': 'America/Adak', 'H': 'Pacific/Honolulu'}
MON = {m: i + 1 for i, m in enumerate('january february march april may june july august september october november december'.split())}
plain = lambda t: html.unescape(re.sub(r'<[^>]+>|\s+', ' ', t)).replace('\xa0', ' ').strip()


def get(u):
    time.sleep(.5)
    try: return Q.urlopen(Q.Request(BASE + u, headers=HEAD), timeout=40).read().decode('utf8', 'replace')
    except Exception: return ''


def lists():
    """[(day, hour, name, town, state, distances, link, page, street)]"""
    t = get('/locations'); S, o = {}, []
    for m in re.finditer(r'<div class="location"\s+data-lat="[-\d.]+" data-lng="[-\d.]+">(.*?)</p>', t, re.S):
        a = re.search(r'href="(?:https?://www\.fleetfeet\.com)?/s/([\w-]+)', m[1]); b = re.search(r'([A-Z][\w .\'’-]+),\s*([A-Z]{2})\s+\d{5}', re.sub(r'<br>', '\n', m[1]))
        if a and b and (a[1] not in S or re.sub(r'[^a-z]', '', b[1].lower().replace('saint', 'st')) == a[1].replace('-', '')): S[a[1]] = (b[1].strip(), b[2])
    if 'stlouis' in S: S['stlouis'] = ('St. Louis', 'MO')   # Its stores are in the towns around it.
    with F.ThreadPoolExecutor(3) as P: T = list(P.map(lambda u: (u, get(u[0])), [(f'/s/{s}/{p}', *at) for s, at in S.items() for p in PAGES]))
    for (u, city, st), t in T:
        for b in re.split(r'<div class="race">', t)[1:]:
            g = lambda k: plain((re.search(r'class="data ' + k + r'">(.*?)</div>', b, re.S) or [0, ''])[1]); m = re.match(r'(\d+)/(\d+)/(\d+)$', g('date'))
            l = re.search(r'class="data register">\s*<a[^>]*href="([^"]+)', b) or re.search(r'class="data details">\s*<a[^>]*href="([^"]+)', b)
            if m: o.append((f'20{m[3]}-{int(m[1]):02d}-{int(m[2]):02d}', g('time'), g('title'), g('city') or city, g('state') or st, g('distance'), html.unescape(l[1]).strip() if l else '', u, '', city))
        year = 0   # St. Louis writes them in lines: 01/09 | Sat | 8:00am | Forest Park | Frostbite Series | 20K, 5K
        for x in re.split(r'<br\s*/?>|</p>|</h\d>|</li>|</div>', t) if 'racecalendar' in u or 'race-calendar' in u else ():
            l = re.search(r'href="(https?://[^"]+)', x); x = plain(x); m = re.match(r'(\w+) (20\d\d)$', x)
            if m and m[1].lower() in MON: year = int(m[2]); continue
            p = [q.strip() for q in x.split('|')]; m = re.match(r'(\d\d?)[/.](\d\d?)$', p[0])
            if m and year and len(p) >= 6:
                w = re.search(r'([A-Z][\w’\'. ]+), ?([A-Z]{2})$', p[3]); o.append((f'{year}-{int(m[1]):02d}-{int(m[2]):02d}', p[2], p[4], w[1].strip() if w else city, w[2] if w else st, p[5], html.unescape(l[1]) if l else '', u, '' if w else p[3], city))
    return o


def words(s): return {w for w in re.findall(r'[a-z0-9]+', s.lower()) if w not in ('the', 'of', 'and', 'run', 'walk', '5k', '10k', 'race', 'annual', 'mile', 'half', 'marathon', 'fun', 'for', 'a', 'in', 'at', 'series', 'trail') and not re.fullmatch(r'\d+(?:st|nd|rd|th)?', w)}


def rows(have, R):
    """The rows to add, in the form of races.py (given as R, for its rules about distances). have: what there is already."""
    import os
    cities, zone = {}, {}
    for i, l in enumerate(open(os.path.join(R.HERE, '..', 'counties.txt'), encoding='utf8')): x = l.rstrip('\n').split('|'); zone[i] = TZ.get(next((q for q in x[1:] if q in TZ), ''), '')
    for l in open(os.path.join(R.HERE, '..', 'places.txt'), encoding='utf8'): x = l.rstrip('\n').split('|'); cities.setdefault((x[0][:-4].lower().replace('’', "'"), x[0][-2:]), x)
    by = {}
    for r in have: by.setdefault(r[1], []).append(r)
    o, L, seen = [], lists(), set(); today = str(D.date.today()); far = str(D.date.today() + D.timedelta(400))
    for d, t, n, city, st, dist, url, page, street, home in L:
        n = re.sub(r'\s+', ' ', n).strip(' -–'); n = R.title(n) if callable(getattr(R, 'title', None)) else n
        if not n or not today <= d <= far or NOT.search(n + ' ' + dist): continue
        x = cities.get((city.lower().replace('saint ', 'st. ').replace('ft. ', 'fort '), st)) or cities.get((home.lower().replace('saint ', 'st. '), st))
        if not x: continue
        lat, lon = float(x[1]), float(x[2]); A, full = words(n), re.sub(r'\W', '', n.lower()); k = (d, full[:14], st)
        if k in seen: continue
        seen.add(k); day = D.date.fromisoformat(d); twin = False
        for z in range(-1, 2):
            for r in by.get(str(day + D.timedelta(z)), []):
                if abs(r[7] - lat) > 1 or abs(r[8] - lon) > 1.2: continue
                B = words(r[2])
                if full == re.sub(r'\W', '', r[2].lower()) or A and B and len(A & B) >= max(1, min(len(A), len(B)) * .5): twin = True
        if twin: continue
        m = re.match(r'(\d+)(?::(\d\d))?\s*([ap])', t.lower()); hour = f'{int(m[1]) % 12 + (12 if m[3] == "p" else 0):02d}:{m[2] or "00"}' if m else ''
        s = re.sub(r'(?<![\d/])1/2 ?-?marath?on', 'Half Marathon', dist, flags=re.I); s = re.sub(r'\b(\d+(?:\.\d+)?) ?M\b', r'\1 miles', s); ev = {}
        for q in re.findall(r'half ?-?marath?on|(?:full )?marathon|\d+(?:\.\d+)? ?-?(?:k|km|miles?|mi|milers?)\b', s or '', re.I) or [n]:
            q = re.sub('marthon', 'marathon', q, flags=re.I); km = R.kilo(q, ''); w = R.label(km, q, '') if km else ''
            if w: ev.setdefault(w, [w, hour, round(km, 2), None, '', ''])
        ev = sorted(ev.values(), key=lambda e: -e[2]) or [['Race', hour, 0, None, '', '']]
        url = re.sub(r'[?&](?:fbclid|utm_\w+|srsltid)=[^&#]*', '', url); url = url if re.match(r'https?://[\w-]+(\.[\w-]+)+(/\S*)?$', url) and len(url) < 250 and not re.search(r'facebook\.com/?$|runsignup\.com/?$', url) else BASE + page
        own = '' if 'fleetfeet.com' in url or 'runsignup.com' in url else url; tail = [0, 0, own, '', {'t': 1}] if re.search(r'\btrail|mountain|canyon|ultra', n, re.I) or any(e[2] > 43 for e in ev) and not re.search(r'\broad\b', n, re.I) else [0, 0, own]
        while tail and not tail[-1]: tail.pop()
        o.append([900000000 + zlib.crc32((d + full + st).encode()) % 90000000, d, n, x[0][:-4], st, (x[3].split() or [''])[0].split('-')[0], street[:70], lat, lon, zone.get(int(x[5]), '') or 'America/Chicago', url.replace('https://runsignup.com', ''), 0, ev, x[4], int(x[5]), *tail])
    print(len(L), 'races on the pages of the stores,', len(seen), 'to come,', len(o), 'that RunSignup does not have'); return o
