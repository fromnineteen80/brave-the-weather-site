"""Searches the web for run clubs, town by town. find.py calls it in each sweep, and every club it brings is checked like all others.
It needs the free key of at least one search service, kept as a secret of the repository: EXA_KEY, TAVILY_KEY or BRAVE_KEY. Without one it does nothing.
tools/feeds.txt can hold the addresses of Google Alerts that are delivered as RSS, one in each line. They need no key.
Each night it asks for the next towns, the largest first. A town within 10 miles of one that was asked counts as asked. After the last one it begins again."""
import datetime as D, html, json, math, os, re, urllib.error, urllib.parse as U, urllib.request as Q

HERE = os.path.dirname(os.path.abspath(__file__)); SOCIAL = ['facebook.com', 'instagram.com', 'strava.com', 'meetup.com']
# How many questions each night, so that the free amount of the month is never passed: 2,500, 1,000 and 1,000.
NIGHT = {'EXA_KEY': 78, 'TAVILY_KEY': 31, 'BRAVE_KEY': 31}
NO = ['runsignup.com', 'raceroster.com', 'active.com', 'findarace.com', 'racemob.com', 'runningintheusa.com', 'rrca.org', 'yelp.com', 'eventbrite.com', 'reddit.com', 'youtube.com', 'tiktok.com', 'linkedin.com', 'wikipedia.org', 'amazon.com']


def call(url, head, body=None):
    r = Q.Request(url, headers={'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)', 'Accept': 'application/json', **head}, data=json.dumps(body).encode() if body else None)
    with Q.urlopen(r, timeout=30) as a: return json.load(a)


def exa(key, q, only):
    b = {'query': q, 'type': 'lite', 'numResults': 10, 'contents': {'highlights': True}, **({'includeDomains': SOCIAL} if only else {'excludeDomains': NO + SOCIAL})}
    return [(x.get('title') or '', x['url'], ' '.join(x.get('highlights') or [])) for x in call('https://api.exa.ai/search', {'x-api-key': key, 'Content-Type': 'application/json'}, b).get('results', [])]


def tavily(key, q, only):
    b = {'query': q, 'max_results': 15, 'search_depth': 'basic', **({'include_domains': SOCIAL} if only else {'exclude_domains': NO + SOCIAL})}
    return [(x.get('title') or '', x['url'], x.get('content') or '') for x in call('https://api.tavily.com/search', {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}, b).get('results', [])]


def brave(key, q, only):
    q += ' (site:facebook.com OR site:instagram.com OR site:strava.com)' if only else ''
    return [(x.get('title') or '', x['url'], x.get('description') or '') for x in call('https://api.search.brave.com/res/v1/web/search?' + U.urlencode({'q': q, 'count': 20, 'country': 'us'}), {'X-Subscription-Token': key}).get('web', {}).get('results', [])]


def route():
    """Towns so that every town of the country lies within 10 miles of one of them, the largest first: [(town, state, lat, lon)]"""
    L = []
    for l in open(os.path.join(HERE, '..', 'places.txt'), encoding='utf8'):
        x = l.rstrip('\n').split('|')
        if len(x) > 6 and x[6] == 'X': continue
        n = sum(int(a.split('-')[1]) - int(a.split('-')[0][-2:]) + 1 if '-' in a else 1 for a in x[3].split()); L.append((-n, x[0][:-4], x[0][-2:], float(x[1]), float(x[2])))
    L.sort(key=lambda x: x[0]); o, grid = [], {}
    for _, n, st, a, b in L:
        c = (int(a * 4), int(b * 4)); near = (y for i in range(-1, 2) for j in range(-1, 2) for y in grid.get((c[0] + i, c[1] + j), ()))
        if any(69.1 * math.hypot(a - y[0], (b - y[1]) * math.cos(a * math.pi / 180)) < 10 for y in near): continue
        o.append((n, st, a, b)); grid.setdefault(c, []).append((a, b))
    return o


def handle(u):
    """('i', name) and the like for the page of a club on a platform, and nothing for a post, an event or a person."""
    q = U.urlsplit(u); h = (q.hostname or '').replace('www.', '').replace('m.facebook', 'facebook'); p = [x for x in q.path.split('/') if x]
    if h == 'instagram.com' and len(p) == 1 and re.fullmatch(r'[\w.]{3,30}', p[0]) and p[0] not in ('p', 'reel', 'explore', 'accounts'): return 'i', p[0]
    if h == 'facebook.com' and len(p) >= 2 and p[0] == 'groups': return 'f', 'groups/' + p[1]
    if h == 'facebook.com' and len(p) == 1 and re.fullmatch(r'[\w.-]{4,60}', p[0]) and '.php' not in p[0]: return 'f', p[0]
    if h == 'strava.com' and len(p) >= 2 and p[0] == 'clubs': return 's', p[1]
    return None


def title(t):
    t = html.unescape(re.sub(r'<[^>]+>', '', t)); t = re.sub(r'\s*\((?:@[^)]*)\).*$|\s*[•|·]\s*(?:Instagram|Facebook|Strava|Meetup|Photos).*$|\s*[-–—|]\s*(?:Home|Posts|About|Facebook|Instagram|Strava|Meetup)\b.*$|\s+on (?:Instagram|Strava|Facebook|Meetup).*$|\s*\|\s*[A-Z][\w .]+,? [A-Z]{2}.*$', '', t, flags=re.I); return t.strip(' -–—|•"“”')


def feeds():
    """What the Google Alerts of tools/feeds.txt say: [(title, address, words)]"""
    o = []
    try: F = [l.strip() for l in open(os.path.join(HERE, 'feeds.txt'), encoding='utf8') if l.startswith('https://www.google.')]
    except OSError: F = []
    for f in F:
        try:
            with Q.urlopen(Q.Request(f, headers={'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)'}), timeout=30) as a: x = a.read(2000000).decode('utf8', 'replace')
        except Exception: continue
        for e in re.findall(r'<entry>(.*?)</entry>', x, re.S):
            g = lambda t: html.unescape(html.unescape((re.search(rf'<{t}[^>]*>(.*?)</{t}>', e, re.S) or [0, ''])[1])); u = html.unescape((re.search(r'<link[^>]*href="([^"]+)"', e) or [0, ''])[1]); v = U.parse_qs(U.urlsplit(u).query).get('url', [u])[0]
            o.append((g('title'), v, re.sub(r'<[^>]+>', '', g('content'))))
    return o, len(F)


def ask(found, c):
    """[(title, address, words, town or None)] for the next towns. found['asked'] keeps where it is."""
    keys = {k: os.environ.get(k, '').strip() for k in NIGHT}; A, F = feeds(); o = [(*x, None) for x in A]; B = []
    for k, f in (('EXA_KEY', exa), ('TAVILY_KEY', tavily), ('BRAVE_KEY', brave)):
        if keys[k]: B.append([f, keys[k], NIGHT[k], k])
    if not B: print('No key for a search service, so no town was asked.', F, 'feeds of Google Alerts,', len(A), 'entries'); return o
    if found.get('asked_on') == str(c.TODAY): print('The towns of today were asked already.'); return o   # A second sweep on a day must not use up the month.
    R = route(); i = found.get('asked', 0) % len(R); n = 0
    from find import STATE
    for t in [*R[i:], *R[:i]]:
        if not B: break
        where = f'{t[0]}, {STATE.get(t[1], t[1])}'; ok = False
        for only, q in ((False, f'run club or running group in {where}'), (True, f'{where} run club')):
            while B:
                b = B[0]
                try: X = b[0](b[1], q, only); b[2] -= 1; n += 1; ok = True; o += [(*x, t) for x in X]
                except urllib.error.HTTPError as e: print(b[3], 'answered', e.code); B.pop(0); continue   # Used up, or the key is wrong.
                except Exception: b[2] -= 1
                B.append(B.pop(0)) if b[2] > 0 else B.pop(0)
                break
        if ok: i += 1
    found['asked'] = i % len(R); found['asked_on'] = str(c.TODAY); print(n, 'questions,', i, 'of', len(R), 'towns so far,', len(o), 'results,', F, 'feeds of Google Alerts')
    return o
