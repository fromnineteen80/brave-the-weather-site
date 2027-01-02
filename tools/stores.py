"""The races that the stores of Fleet Feet have on their own pages, for those that RunSignup does not have. races.py asks for them each night.
Their site allows programs to read it. What is taken is the day, the hour, the name, the town, the distances and the link to sign up."""
import concurrent.futures as F, datetime as D, html, json, re, time, urllib.request as Q, zlib

BASE = 'https://www.fleetfeet.com'; HEAD = {'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)'}
NOT = re.compile(r'triathlon|duathlon|\btri\b|aquathlon|swim|cycling|bike|percussion camp|application|training|clinic|information session|demo run|packet pick|volunteer|canceled|cancelled|seminar|ironman|70\.3|american bottoms|expo\b|workshop|trunk show|massage|printing|birthday|virtual|newbies night|plunge|yoga', re.I)
MORE = {'chico': ['races-2'], 'tulsa': ['localraces'], 'cleveland': ['local-races'], 'stlouis': ['racecalendar'], 'mechanicsburg': ['race-calendar']}; LOST = []
TZ = {'E': 'America/New_York', 'C': 'America/Chicago', 'M': 'America/Denver', 'Z': 'America/Phoenix', 'P': 'America/Los_Angeles', 'A': 'America/Anchorage', 'D': 'America/Adak', 'H': 'Pacific/Honolulu'}
MON = {m: i + 1 for i, m in enumerate('january february march april may june july august september october november december'.split())}
plain = lambda t: html.unescape(re.sub(r'<[^>]+>|\s+', ' ', t)).replace('\xa0', ' ').strip()


def get(u):
    """A page, one after the other and slowly. When the site says it is too much, a pause. LOST: what did not answer."""
    for wait in (1, 30, 90):
        time.sleep(wait)
        try: return Q.urlopen(Q.Request(BASE + u, headers=HEAD), timeout=40).read().decode('utf8', 'replace')
        except Exception as e:
            if getattr(e, 'code', 0) in (404, 410): return ''
            if len(LOST) > 3: break   # It does not want more tonight.
    LOST.append((u, getattr(e, 'code', ''))) if 'e' in dir() else LOST.append((u, '')); return ''


def lists():
    """[(day, hour, name, town, state, distances, link, page, street)]"""
    t = get('/locations'); S, o = {}, []
    for m in re.finditer(r'<div class="location"\s+data-lat="[-\d.]+" data-lng="[-\d.]+">(.*?)</p>', t, re.S):
        a = re.search(r'href="(?:https?://www\.fleetfeet\.com)?/s/([\w-]+)', m[1]); b = re.search(r'([A-Z][\w .\'’-]+),\s*([A-Z]{2})\s+\d{5}', re.sub(r'<br>', '\n', m[1]))
        if a and b and (a[1] not in S or re.sub(r'[^a-z]', '', b[1].lower().replace('saint', 'st')) == a[1].replace('-', '')): S[a[1]] = (b[1].strip(), b[2])
    if 'stlouis' in S: S['stlouis'] = ('St. Louis', 'MO')   # Its stores are in the towns around it.
    T = [(u, get(u[0])) for u in [(f'/s/{s}/{p}', *at) for s, at in S.items() for p in ['races', *MORE.get(s, [])]]]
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
        lat, lon = float(x[1]), float(x[2]); A, full = words(n), re.sub(r'\W', '', n.lower()); k = (d, full[:10], st)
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
        if not ev[0][2] and not re.search(r'\brun|race|marathon|\d ?k\b|mile|ultra|hour|dash|chase|trot|gallop|hundred|relay|100|250', n, re.I): continue   # A party at the store is no race.
        url = re.sub(r'[?&](?:fbclid|utm_\w+|srsltid)=[^&#]*', '', url); url = url if re.match(r'https?://[\w-]+(\.[\w-]+)+(/\S*)?$', url) and len(url) < 250 and not re.search(r'facebook\.com/?$|runsignup\.com/?$', url) else BASE + page
        own = '' if 'fleetfeet.com' in url or 'runsignup.com' in url else url; tail = [0, 0, own, '', {'t': 1}] if re.search(r'\btrail|mountain|canyon|ultra', n, re.I) or any(e[2] > 43 for e in ev) and not re.search(r'\broad\b', n, re.I) else [0, 0, own]
        while tail and not tail[-1]: tail.pop()
        o.append([900000000 + zlib.crc32((d + full + st).encode()) % 90000000, d, n, x[0][:-4], st, (x[3].split() or [''])[0].split('-')[0], street[:70], lat, lon, zone.get(int(x[5]), '') or 'America/Chicago', url.replace('https://runsignup.com', ''), 0, ev, x[4], int(x[5]), *tail])
    if LOST:   # What was there yesterday stays when its page did not answer.
        try: old = json.load(Q.urlopen('https://raw.githubusercontent.com/fromnineteen80/brave-the-weather-site/races-data/races.json', timeout=90))
        except Exception: old = {'races': []}
        now = {r[0] for r in o}
        for r in old['races']:
            if int(r[0]) >= 900000000 and r[0] not in now and r[1] >= today: r[9] = old['zones'][r[9]]; o.append(r)
    print(len(LOST), 'pages did not answer', LOST[:3]); print(len(L), 'races on the pages of the stores,', len(seen), 'to come,', len(o), 'that RunSignup does not have'); return o


RUNS = re.compile(r'(?:group|fun|social|weekly|pub|community|store|free|our|local|track|morning|evening)-?runs?\b|run-?clubs?|running-?(?:clubs?|groups?)|run-?groups?|weeklyruns|run-?with-?us|(?:mon|tues|wednes|thurs|fri|satur|sun)day-?(?:night|morning)?-?(?:run|track)|/track$', re.I)
SKIP = re.compile(r'example|girls-on|workplace|medical|brands|career|waiver|mentor|injur|hours|submit|where-to-run|spots|question|check-in|form$|marathon|5k|10k|half|program|races/|instagram|resources/|blog|jolly|holiday|local-run|runclubs$(?<!/runclubs)|free-thirsty-x', re.I)


def programs(S, today):
    """{store: [[day, hour, name, '', page]]}: the training programs of a store, with the day each one starts. They are what its running club does, so they stand with the club."""
    o = {}; far = str(today + D.timedelta(150))
    for s in S:
        if len(LOST) > 3: break   # It does not want more tonight.
        t = get(f'/s/{s}/training'); L = []
        for b in re.split(r'<div class="trainingProgram ', t)[1:]:
            b = b.split('window.onload')[0]; h = re.search(r'<h3>(.*?)</h3>', b, re.S)
            if not h: continue
            name = plain(re.sub(r'<a\b.*?</a>', '', h[1], flags=re.S)); link = re.search(r'href="([^"]+)"', h[1]) or re.search(r'class="trainingProgram-signup">\s*<a[^>]*href="([^"]+)"', b)
            g = lambda k: plain((re.search(r'<strong>\s*' + k + r'\s*:?\s*</strong>(.*?)</div>', b, re.S) or [0, ''])[1])
            m = re.search(r'([A-Z][a-z]+) (\d{1,2})(?:st|nd|rd|th)?,? (20\d\d)', g('Program Start') or g('Start Date'))
            if not name or not m or m[1].lower() not in MON or NOT.search(re.sub(r'(?i)training|clinic', '', name)): continue
            try: day = D.date(int(m[3]), MON[m[1].lower()], int(m[2]))
            except ValueError: continue
            if not str(today) <= str(day) <= far: continue
            # The hour of the first day, when the schedule says it: Tuesdays 6PM & Saturdays 7:30AM.
            w = re.search(r'\b' + day.strftime('%A') + r's?\b[ ,]*(?:evenings?|mornings?|nights?)?[ ,(@at]*(\d{1,2})(?::(\d\d))?\s?([ap])\.?m', g('Program Schedule'), re.I)
            hour = f'{int(w[1]) % 12 + (12 if w[3].lower() == "p" else 0):02d}:{w[2] or "00"}' if w else ''
            u = html.unescape(link[1]).strip() if link else f'/s/{s}/training'; u = BASE + u if u.startswith('/') else u
            L.append([str(day), hour if '04:30' <= hour <= '21:30' else '', name if re.search(r'training|program', name, re.I) else name + ' Training Program', '', u])
        if t: o[s] = sorted(L)[:8]
    return o


def known(C, c):
    """What tools/fleet.txt says, in the form of clubs()."""
    import os
    L = [l.strip().split('|') for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fleet.txt'), encoding='utf8') if 'https' in l]
    return {x[0]: x[1] for x in L if len(x) == 2}, [x for x in L if len(x) == 4]


def clubs(C, c, part=0, parts=10):
    """The runs of each store: ({key of a club on the page: its page}, [[name, town, state, page]] of stores that are not there). C: the clubs of the page, c: clubs.py"""
    t = get('/locations'); S = {}
    for m in re.finditer(r'<div class="location"\s+data-lat="[-\d.]+" data-lng="[-\d.]+">(.*?)</p>', t, re.S):
        a = re.search(r'href="(?:https?://www\.fleetfeet\.com)?/s/([\w-]+)', m[1]); b = re.search(r'([A-Z][\w .\'’-]+),\s*([A-Z]{2})\s+\d{5}', re.sub(r'<br>', '\n', m[1]))
        if a and b: S.setdefault(a[1], []).append((b[1].strip(), b[2]))
    S = {s: v for i, (s, v) in enumerate(sorted(S.items())) if i % parts == part}
    def links(s, t): return {re.sub(r'^https?://www\.fleetfeet\.com', '', html.unescape(x)).split('?')[0].split('#')[0].rstrip('/') for x in re.findall(r'href="((?:https://www\.fleetfeet\.com)?/s/' + re.escape(s) + r'/[^"]+)"', t)}
    def look(s):
        h = get('/s/' + s); L = links(s, h); more = [x for x in L if re.search(r'/(?:training|community|events|run-with-us|calendar)(?:-\d)?$', x)][:3]
        for u in more: L |= links(s, get(u))
        R = sorted((x for x in L if RUNS.search(x) and not SKIP.search(x)), key=lambda x: (not re.search(r'group-?runs|weekly|run-?club|running-?club|social-?runs?$|fun-?runs$', x, re.I), x.count('/'), len(x)))
        name = plain((re.search(r'<title[^>]*>(.*?)</title>', h, re.S) or [0, ''])[1]); name = re.search(r'Fleet Feet [\w .&\'’-]+', name); return s, (re.sub(r' (?:Locally Owned|I Running|Running Shoes|Run(?:ning)? Store).*$', '', name[0]).replace('Spingfield', 'Springfield').strip() if name else ''), R[:4]
    T = [look(s) for s in S]
    web, new = {}, []; mine = [x for x in C if re.search(r'fleet ?feet', x[0], re.I)]
    for s, name, R in T:
        flat = lambda q: re.sub(r'[^a-z]', '', q.lower().replace('saint', 'st')); towns = {(flat(a), b) for a, b in S[s]}; known = [x for x in mine if x[2] in {b for _, b in towns} and ((flat(x[1]), x[2]) in towns or flat(s) in flat(x[0]) or len(name) > 14 and flat(name) in flat(x[0]))] + [x for x in C if x[4] and re.search(r'fleetfeet\.com/s/' + re.escape(s) + r'(?:/|$)', x[4])]
        good = ''
        for u in R:
            try: r = c.one(name or 'Fleet Feet ' + s, BASE + u, None, S[s][0][1], False)
            except Exception: r = None
            if r and r.get('r'): good = BASE + u; break
        for x in known:
            if not x[4]: web[c.key(x[2], x[0])] = (good if sum(not y[4] for y in known) == 1 else '') or BASE + (R[0] if R and sum(not y[4] for y in known) == 1 else '/s/' + s)
        if good and not known: a = next((q for q in S[s] if flat(q[0]) == flat(s)), S[s][0]); new.append([name if len(name) > 11 else 'Fleet Feet ' + a[0], *a, good])
    print(len(S), 'stores of Fleet Feet,', len(web), 'of their clubs got a page,', len(new), 'with runs that were not there'); return web, new
