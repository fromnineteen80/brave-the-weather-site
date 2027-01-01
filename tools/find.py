"""Looks for run clubs that are not on the page yet. clubs.py calls it at the start of each sweep, and reads the new ones like all others.
It asks three sources: the public list of clubs on RunSignup, the links that known clubs put on their own pages to other clubs near them,
and the websites of the clubs that host the events of our own event list.
Neither is copied. Each club has to show on its own page that it is a run club, and everything about it comes from there."""
import html, json, os, re, time, urllib.parse as U

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
# A name that says it is a club for runners. What only trains for one race, teaches children or sells something is none.
CLUB = re.compile(r"\b(?:run(?:ning)?\W{0,2}(?:club|group|crew|team|society|community|collective|tribe|co\b)|runners?\b|run crew|road ?runners?|striders?|harriers?|hash house|track (?:&|and) field club|track club|trail runners?|joggers?|pacers?|milers?|pace ?makers?|roadrunners?|run ?club)\b", re.I)
NONE = re.compile(r"\b(?:program|training|camp|clinic|series|challenge|virtual|youth|kids?|junior|jr|girls on the run|elementary|middle school|high school|academy|foundation|coaching|class(?:es)?|couch|c25k|test|demo|donat\w*|fund\w*|ticket|volunteers?|race team|ambassadors?|store|shop|llc|inc\.? race|timing|triathlon|tri club|multisport|cycling|swim\w*|season|session|summer|winter|spring|fall|early|membership|beginners?|intermediate|under \d+|boys|team|employees?|corporate|police|hospital|church|university|college|20[012]\d|\d{1,2}k|half|marathon (?:group|team)|boosters?|scholarship|sponsor\w*|series pass|annual|weekend|festival|grand prix)\b", re.I)
core = lambda s: ' '.join(re.sub(r"\b(?:the|run|running|runners?|club|group|crew|of|and|inc|road|track)\b|[^a-z0-9 ]", ' ', s.lower().replace("'", '').replace('roadrunners', '')).split())
flat = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())


class World:
    """Where a town is: its point, its metro and its county."""
    def __init__(self):
        self.zip, self.town = {}, {}
        for l in open(os.path.join(HERE, 'zips.txt'), encoding='utf8'): z, a, b, m, c = l.rstrip('\n').split('|'); self.zip[z] = (round(float(a), 2), round(float(b), 2), m, int(c) if c else -1)
        self.state = [l.split('|')[0][-2:] for l in open(os.path.join(ROOT, 'counties.txt'), encoding='utf8')]
        for l in open(os.path.join(ROOT, 'places.txt'), encoding='utf8'):
            x = l.rstrip('\n').split('|')
            if len(x) > 6 and x[6] == 'X': continue
            self.town.setdefault((flat(x[0][:-4]).replace('saint', 'st'), x[0][-2:]), (x[0][:-4], float(x[1]), float(x[2]), x[4], int(x[5])))

    def at(self, city, st, z=''):
        t = self.town.get((flat(city).replace('saint', 'st'), st))
        if t: return t
        p = self.zip.get(z[:5]); return (city.title() if city.isupper() or city.islower() else city, *p) if p and p[3] >= 0 and self.state[p[3]] == st else None


def nice(n):
    n = re.sub(r'\s+', ' ', html.unescape(n)).strip(' -–|,.'); n = re.sub(r',? (?:inc|llc)\.?$', '', n, flags=re.I)
    return ' '.join(w if re.search(r'\d', w) or len(w) < 4 and w.upper() not in ('THE', 'RUN', 'AND', 'OF') else w.capitalize() for w in n.split()) if n.isupper() or n.islower() else n


def listed(get):
    """[(name, town, state, ZIP code, page)] of the clubs on RunSignup, in a handful of pages."""
    o, last = [], 1; p = 1
    while p <= last and p <= 20:
        t = get(f'https://runsignup.com/Clubs?page={p}&num=250', 3000000)[1]
        last = max([last] + [int(x) for x in re.findall(r'/Clubs\?page=(\d+)&amp;num=250', t)])
        for m in re.finditer(r'<a href="(/(?:Club|MemberOrg)/[^"]+)">.*?<span class="race-name">\s*(.*?)\s*</span>\s*<span>\s*<span>([^<]*)</span>,?\s*<span>([A-Z]{2})</span>\s*<span>US</span>\s*(?:<span class="postalCode">([^<]*)</span>)?', t, re.S): o.append((nice(m[2]), nice(m[3]), m[4], m[5] or '', 'https://runsignup.com' + m[1]))
        p += 1
    return o


PLAT = {'i': (r'instagram\.com', 6), 'f': (r'facebook\.com', 7), 's': (r'strava\.com/clubs', 8)}


def check(x, c, W):
    """The row of a club for the page, when its own page shows that people run there now. Else nothing."""
    name, city, st, z, page = x; at = W.at(city, st, z)
    if not at or not c.may(page): return None
    a, t = c.get(page); text = ' '.join(c.visible(t)); i = text.rfind('Help'); text = text[i:] if i > 0 else text
    if re.search(r'\byouth\b|ages? \d+ ?(?:-|to) ?1\d\b|\bUSATF junior', text[:1500], re.I): return None
    web = ''
    for m in re.finditer(r'<a\b[^>]*href=["\'](https?://[^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
        h = (U.urlsplit(m[1]).hostname or '').replace('www.', '')
        if c.CLOSED.search(h) or re.search(r'runsignup|ticketsignup|givesignup|whatismybrowser|google|apple\.|adobe|race|bonfire|cloudfront|gstatic|rrca|usatf|eventbrite|shop|printful|customink|runnersworld|news|gear|youtube|linkedin', h): continue
        if c.like(h.split('.')[0], name) or len(flat(name)) > 6 and flat(name)[:12] in flat(h) or re.search(r'\bwebsite\b|official site', re.sub(r'<[^>]+>', ' ', m[2]), re.I): web = html.unescape(m[1]).rstrip('/'); break
    if web:
        try:
            b, w = c.get(web) if c.may(web) else ('', '')
            if not re.search(r'\brun(?:s|ning|ners?)?\b', ' '.join(c.visible(w)), re.I): web = ''
        except Exception: web = ''
    years = [int(y) for y in re.findall(r'\b(20[12]\d)\b', text)]; levels = re.search(r'membership', text, re.I) and not re.search(r'no current membership levels', text, re.I)
    if not web and not (levels and ('/MemberOrg/' in a or years and max(years) >= c.TODAY.year - 1)): return None
    if not web and years and max(years) < c.TODAY.year - 2: return None
    P = c.nets(t, name, 'runsignup.com')
    if '/MemberOrg/' in a:   # The links on the page that the club keeps there are its own, when there is one for each platform.
        for n, (pat, _) in PLAT.items():
            H = {h for h in re.findall(pat + r'/([\w.-]{3,60})/?["\'?]', t, re.I) if not re.search(r'runsignup|sharer|share|\.php|^(?:p|reel|groups|events|pages|profile)$', h, re.I)}
            if len(H) == 1: P.setdefault(n, H.pop())
    site = web or a.split('?')[0].replace('/Info', '').rstrip('/')
    return [name, at[0], st, at[3], site, '', P.get('i', ''), P.get('f', ''), P.get('s', ''), P.get('x', ''), at[1], at[2], at[4], '']


def linked(x, c, W, near):
    """A club that another club links to: its page names itself and the town where it is."""
    name, url, home = x
    if not c.may(url): return None
    a, t = c.get(url); L = c.visible(t); text = ' '.join(L); head = ' '.join(re.sub(r'<[^>]+>', ' ', m) for m in re.findall(r'<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>|og:site_name["\'][^>]*content=["\']([^"\']+)', t, re.S | re.I) for m in m if m)
    if flat(name) not in flat(html.unescape(head)) or not re.search(r'\brun(?:s|ning|ners?)?\b', text, re.I) or U.urlsplit(a).path.strip('/').count('/') > 1: return None
    N = {}
    for m in re.finditer(r"\b([A-Z][A-Za-z.'’]+(?: [A-Z][A-Za-z.'’]+){0,2}),? ([A-Z]{2})\b", text + ' ' + html.unescape(head)):
        for k in range(len(m[1].split())):
            p = W.town.get((flat(' '.join(m[1].split()[k:])).replace('saint', 'st'), m[2]))
            if p: N[p, m[2]] = N.get((p, m[2]), 0) + 1; break
    N = {k: v for k, v in N.items() if near((k[0][1], k[0][2]), home) < 150}
    if not N: return None
    (p, st), _ = max(N.items(), key=lambda q: q[1]); P = c.nets(t, name, U.urlsplit(a).hostname or '')
    return [name, p[0], st, p[3], a.split('?')[0].rstrip('/'), '', P.get('i', ''), P.get('f', ''), P.get('s', ''), P.get('x', ''), p[1], p[2], p[4], '']


HOST = re.compile(r'run(?:ning)?-?(?:club|crew|group)|runners|striders|harriers|roadrunner|trackclub|joggers|pacers|milers|hash|trailrun')


def hosts(c, known):
    """[(website, town, state)] of events whose own website looks like the one of a run club."""
    try: X = json.loads(c.get('https://raw.githubusercontent.com/fromnineteen80/brave-the-weather-site/races-data/races.json', 60000000)[1])['races']
    except Exception: return []
    G = {}
    for r in X:
        w = r[17] if len(r) > 17 and r[17] else ''; h = (U.urlsplit(w).hostname or '').replace('www.', '') if w else ''
        if h and h not in known and HOST.search(h) and not re.search(r'runsignup|raceroster|facebook|instagram|ultrasignup|wordpress\.com|wixsite|google|race|event|timing|marathon|girlsontherun', h): G.setdefault(h, []).append((r[3], r[4]))
    return [(f'https://{h}', *max(set(L), key=L.count)) for h, L in G.items()]


def host(x, c, W):
    """A club that hosts events: its page has to name it, and it stands in the town of its events."""
    url, city, st = x; at = W.at(city, st)
    if not at or not c.may(url): return None
    a, t = c.get(url); L = c.visible(t); text = ' '.join(L)
    N = [nice(re.sub(r'<[^>]+>', ' ', p)) for m in re.findall(r'og:site_name["\'][^>]*content=["\']([^"\']+)|<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>', t, re.S | re.I) for q in m if q for p in re.split(r'\s[|–—-]\s|\s*[|:]\s*', html.unescape(q))]
    front = flat((U.urlsplit(a).hostname or '').replace('www.', '').split('.')[0]); N = [re.sub(r'^(?:welcome to|home of) (?:the )?', '', n, flags=re.I).strip() for n in N]; N = [n for n in N if 6 <= len(n) <= 50 and CLUB.search(n) and not NONE.search(n) and c.like(front, n)]
    if not N or not re.search(r'\b(?:members?(?:hip)?|join|weekly|group runs?|club runs?|all paces)\b', text, re.I) or len(re.findall(r'\brun', text, re.I)) < 3: return None
    n = min(N, key=len); P = c.nets(t, n, U.urlsplit(a).hostname or '')
    return [n, at[0], st, at[3], a.split('?')[0].rstrip('/'), '', P.get('i', ''), P.get('f', ''), P.get('s', ''), P.get('x', ''), at[1], at[2], at[4], '']


def new(C, found, links, c, pool, most=600):
    """Adds to found["rows"] what is not known yet. C: the rows of the page. links: [[words, address, [lat, lon]]] from the last sweep.
    What was no club is asked again after two months."""
    import datetime as D, math
    W = World(); rows = found.setdefault('rows', {}); no = found.setdefault('no', {}); old = str(c.TODAY - D.timedelta(60)); no = found['no'] = {k: d for k, d in no.items() if d > old}
    near = lambda a, b: 69.1 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(a[0] * math.pi / 180)); site = lambda u: re.sub(r'^https?://(?:www\.)?|/$|/info$', '', u.lower())
    here = {c.key(x[2], x[0]) for x in C}; names, sites, nets, every = {}, set(), set(), []
    def know(x):
        every.append(x); names.setdefault(core(x[0]), []).append(x); x[4] and sites.add(site(x[4])); [nets.add((i, x[i].lower())) for i in (6, 7, 8) if x[i]]
    def twin(n, metro, st, pt):
        k = core(n); me = set(k.split())
        if len(me) > 1 and any(y[3] == metro and len(o := set(core(y[0]).split())) > 1 and (o <= me or me <= o) for y in every): return True   # San Francisco Dolphin South End Runners and Dolphin South End Runners.
        return any(y[3] == metro or y[2] == st and near(pt, (y[10], y[11])) < 40 for y in names.get(k, [])) if k else True
    for x in C: know(x)
    for k in list(rows):   # It came to the page another way meanwhile.
        x = rows[k]
        if k in here or NONE.search(x[0]) or not CLUB.search(x[0]) or site(x[4]) in sites or twin(x[0], x[3], x[2], (x[10], x[11])): del rows[k]
        else: know(x)
    todo = []
    try: L = listed(c.get)
    except Exception as e: L = []; print('The list of RunSignup did not answer:', type(e).__name__)
    for x in L:
        if x[4] in no or not CLUB.search(x[0]) or NONE.search(x[0]) or len(x[0]) > 60 or site(x[4]) in sites: continue
        at = W.at(*x[1:4])
        if at and not twin(x[0], at[3], x[2], (at[1], at[2])): todo.append((check, x, x[4]))
    seen = set()
    for w, u, home in links:
        w = nice(w)
        if u in no or site(u) in sites or site(u).split('/')[0] in {s.split('/')[0] for s in sites} or u in seen or not CLUB.search(w) or NONE.search(w) or not 6 <= len(w) <= 50: continue
        seen.add(u); todo.append((lambda x, c, W: linked(x, c, W, near), (w, u, home), u))
    H = hosts(c, {s.split('/')[0] for s in sites}); todo += [(host, x, x[0]) for x in H if x[0] not in no]
    def go(x):
        try: return x[2], x[0](x[1], c, W)
        except Exception as e: return x[2], False if getattr(e, 'code', 0) not in (404, 410) else None
    n = 0
    for u, r in pool.map(go, todo[:most]):
        if r is None: no[u] = str(c.TODAY)
        if not r: continue
        if site(r[4]) in sites or any((i, r[i].lower()) in nets for i in (6, 7, 8) if r[i]) or twin(r[0], r[3], r[2], (r[10], r[11])): no[u] = str(c.TODAY); continue
        know(r); rows[c.key(r[2], r[0])] = r; n += 1
    print(len(L), 'clubs in the list of RunSignup,', len(seen), 'links to other clubs,', len(H), 'sites of clubs that host events,', len(todo), 'looked at,', n, 'new ones,', len(rows), 'found so far')
    return list(rows.values())
