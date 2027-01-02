"""Searches the web for run clubs, town by town. find.py calls it in each sweep, and every club it brings is checked like all others.
It needs the free key of at least one search service, kept as a secret of the repository: EXA_KEY, TAVILY_KEY or BRAVE_KEY. Without one it does nothing.
tools/feeds.txt can hold the addresses of Google Alerts that are delivered as RSS, one in each line. They need no key.
First, once: every club on the page without a website is looked up by its name, its town and its state, all in one or two nights. So the sweep has a website to read for each club that has one.
After that, each night it asks for the next towns, the largest first. A town within 10 miles of one that was asked counts as asked. After the last one it begins again."""
import datetime as D, html, json, math, os, re, time, urllib.error, urllib.parse as U, urllib.request as Q

HERE = os.path.dirname(os.path.abspath(__file__)); SOCIAL = ['facebook.com', 'instagram.com', 'strava.com', 'meetup.com']
# How many questions each night, so that the free amount of the month is never passed: 2,500, 1,000 and 1,000.
NIGHT = {'EXA_KEY': 78, 'TAVILY_KEY': 31, 'BRAVE_KEY': 31}
# What is free in a month, with a little left over. The first lookup of the clubs may take four fifths of it at once.
MONTH = {'EXA_KEY': 2400, 'TAVILY_KEY': 950, 'BRAVE_KEY': 950}
NO = ['runsignup.com', 'raceroster.com', 'active.com', 'findarace.com', 'racemob.com', 'runningintheusa.com', 'rrca.org', 'yelp.com', 'eventbrite.com', 'reddit.com', 'youtube.com', 'tiktok.com', 'linkedin.com', 'wikipedia.org', 'amazon.com']


def call(url, head, body=None):
    r = Q.Request(url, headers={'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)', 'Accept': 'application/json', **head}, data=json.dumps(body).encode() if body else None)
    with Q.urlopen(r, timeout=30) as a: return json.load(a)


def exa(key, q, only):
    b = {'query': q, 'type': 'lite', 'numResults': 10, 'contents': {'highlights': True}, **({'includeDomains': SOCIAL} if only else {'excludeDomains': NO + SOCIAL if only is False else NO})}
    return [(x.get('title') or '', x['url'], ' '.join(x.get('highlights') or [])) for x in call('https://api.exa.ai/search', {'x-api-key': key, 'Content-Type': 'application/json'}, b).get('results', [])]


def tavily(key, q, only):
    b = {'query': q, 'max_results': 15, 'search_depth': 'basic', **({'include_domains': SOCIAL} if only else {'exclude_domains': NO + SOCIAL if only is False else NO})}
    return [(x.get('title') or '', x['url'], x.get('content') or '') for x in call('https://api.tavily.com/search', {**({'X-Tavily-Access-Mode': 'keyless'} if key == 'free' else {'Authorization': 'Bearer ' + key}), 'Content-Type': 'application/json'}, b).get('results', [])]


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


def used(found, c):
    """How many questions each service had this month."""
    m = str(c.TODAY)[:7]
    if found.get('used', {}).get('month') != m: found['used'] = {'month': m}
    return found['used']


def fits(x, X, c, taken):
    """What the results X say about the club x: {'w': website, 'i': ..., 'f': ..., 's': ...}. A page counts only when it names the club, is about running, and is in the same town or state."""
    from find import STATE, USUAL, core, flat
    name, town, st = x[0], x[1], x[2]; me = flat(core(name)) or flat(name); full = flat(name); o = {}
    near = lambda t: bool(re.search(r'\b' + re.escape(town) + r'\b', t, re.I) or re.search(r'\b(?:' + st + '|' + re.escape(STATE.get(st, st)) + r')\b', t))
    there = lambda t: full in flat(t) or len(me) > 6 and me in flat(t)
    for t, u, words in X:
        h = handle(u); q = U.urlsplit(u); host = (q.hostname or '').replace('www.', '')
        if h:
            n = {'i': 'i', 'f': 'f', 's': 's'}[h[0]]
            if n not in o and (n, h[1].lower()) not in taken and (there(title(t)) or full in flat(h[1])) and near(t + ' ' + words) and not re.search(r'youth|high school|cross country team', t, re.I): o[n] = h[1]
        elif 'w' not in o and not c.CLOSED.search(host) and host and q.path.strip('/').count('/') < 3 and not re.search(r'/20\d\d/|/(?:news|blog|article|story|stories|event|events|tag|category)s?/|guide|best-|directory|\.pdf$|patch\.com|meetup\.com|mapquest|chamber|foursquare|tripadvisor|alltrails|strava', u, re.I):
            sure = len(full) > 7 and (full in flat(host) or flat(host.rsplit('.', 1)[0]) == me + 'runclub' or flat(host.rsplit('.', 1)[0]) == me + 'runningclub') and near(t + ' ' + words); bare = re.sub(r'^https?://(?:www\.)?', '', u.lower().split('?')[0].rstrip('/'))
            try:
                if not c.may(u): raise OSError
                a, p = c.get(u)
            except Exception:   # It does not answer a program. When the address is the whole name of the club, that is enough.
                if sure and bare not in taken: o['w'] = u.split('?')[0].rstrip('/')
                continue
            L = ' '.join(c.visible(p)); head = ' '.join(re.sub(r'<[^>]+>', ' ', m) for z in re.findall(r'<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>|og:(?:site_name|title)["\'][^>]*content=["\']([^"\']+)', p, re.S | re.I) for m in z if m); a = a.split('?')[0].rstrip('/'); key = re.sub(r'^https?://(?:www\.)?', '', a.lower())
            if key in taken or c.CLOSED.search((U.urlsplit(a).hostname or '')): continue
            front = flat(host.rsplit('.', 1)[0]); W = [w for w in re.findall(r'[a-z0-9]{4,}', name.lower()) if w not in c.PLAIN and w not in USUAL and w not in flat(town) and w not in flat(STATE.get(st, ''))]; first = ''.join(w[0] for w in re.findall(r'[a-z0-9]+', name.lower()))
            own = any(w in front for w in W) or len(first) > 2 and front.startswith(first) or len(me) > 5 and me in front   # The address has to be the one of the club. A magazine or a list of clubs also names it.
            if sure or own and (there(html.unescape(head)) or there(L)) and len(re.findall(r'\brun', L, re.I)) > 2 and near(L + ' ' + words): o['w'] = a
    return o


def lookup(C, found, c):
    """The websites and platforms of clubs on the page that have no website. found['web'] keeps them: {key: {'w': ..., 'on': day}}. What was not there is asked again after half a year."""
    import concurrent.futures as F
    web = found.setdefault('web', {}); k = lambda x: c.key(x[2], x[0]); live = {k(x) for x in C}; old = str(c.TODAY - D.timedelta(182))
    for q in [q for q, v in web.items() if q not in live or not v.get('w') and v['on'] < old]: del web[q]
    keys = [[f, os.environ.get(n, '').strip(), n] for n, f in (('EXA_KEY', exa), ('TAVILY_KEY', tavily), ('BRAVE_KEY', brave))]; keys = [x for x in keys if x[1]]
    # Without any key: Tavily answers a few questions without an account, for light use. So only 50 each night, one after the other, and no more once it says stop.
    free = not keys and used(found, c).get('free_on') != str(c.TODAY)
    if free: keys = [[tavily, 'free', 'FREE']]; used(found, c)['free_on'] = str(c.TODAY)
    todo = sorted((x for x in C if not x[4] and k(x) not in web), key=lambda x: sum(map(bool, x[6:9]))); m = used(found, c)
    if todo and keys:
        from find import STATE
        plan, left = [], {n: 50 if free else max(0, int(MONTH[n] * .8) - m.get(n, 0)) for _, _, n in keys}
        for x in todo:
            b = max(keys, key=lambda b: left[b[2]])
            if left[b[2]] <= 0: break
            left[b[2]] -= 1; plan.append((x, b))
        taken = {re.sub(r'^https?://(?:www\.)?|/$', '', x[4].lower()) for x in C if x[4]} | {(n, x[i].lower()) for x in C for n, i in (('i', 6), ('f', 7), ('s', 8)) if x[i]}; stop = {}
        def go(j):
            x, b = j
            for b in [b, *(z for z in keys if z is not b)]:
                if stop.get(b[2], 0) > 5: continue
                for wait in (0, 2, 6):
                    time.sleep(wait)
                    try: X = b[0](b[1], f'{x[0]} {"" if re.search("run", x[0], re.I) else "running club "}{x[1]}, {STATE.get(x[2], x[2])}', None); m[b[2]] = m.get(b[2], 0) + 1; return x, fits(x, X, c, taken)
                    except urllib.error.HTTPError as e:
                        if e.code == 429 and wait < 6 and not free: continue
                        stop[b[2]] = stop.get(b[2], 0) + (6 if free or e.code in (401, 402, 403, 432, 433) else 1); print(b[2], 'answered', e.code) if stop[b[2]] in (1, 6) else None; break
                    except Exception: break
            return x, None
        with F.ThreadPoolExecutor(1 if free else 4) as P:
            for x, r in P.map(go, plan):
                if r is None: continue
                r = {n: v for n, v in r.items() if (v if n == 'w' else (n, v.lower())) not in taken}
                for n, v in r.items(): taken.add(re.sub(r'^https?://(?:www\.)?', '', v.lower()) if n == 'w' else (n, v.lower()))
                web[k(x)] = {**r, 'on': str(c.TODAY)}
        print(len(plan), 'clubs without a website looked up,', sum(1 for v in web.values() if v.get('w')), 'websites known so far,', len(todo) - len(plan), 'left')
    for x in C:
        v = web.get(k(x))
        if v:
            for n, i in (('w', 4), ('i', 6), ('f', 7), ('s', 8)): x[i] = x[i] or v.get(n, '')


def ask(found, c):
    """[(title, address, words, town or None)] for the next towns. found['asked'] keeps where it is."""
    keys = {k: os.environ.get(k, '').strip() for k in NIGHT}; A, F = feeds(); o = [(*x, None) for x in A]; B = []; m = used(found, c)
    for k, f in (('EXA_KEY', exa), ('TAVILY_KEY', tavily), ('BRAVE_KEY', brave)):
        if keys[k] and MONTH[k] > m.get(k, 0): B.append([f, keys[k], min(NIGHT[k], MONTH[k] - m.get(k, 0)), k])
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
                try: X = b[0](b[1], q, only); b[2] -= 1; m[b[3]] = m.get(b[3], 0) + 1; n += 1; ok = True; o += [(*x, t) for x in X]
                except urllib.error.HTTPError as e: print(b[3], 'answered', e.code); B.pop(0); continue   # Used up, or the key is wrong.
                except Exception: b[2] -= 1
                B.append(B.pop(0)) if b[2] > 0 else B.pop(0)
                break
        if ok: i += 1
    found['asked'] = i % len(R); found['asked_on'] = str(c.TODAY); print(n, 'questions,', i, 'of', len(R), 'towns so far,', len(o), 'results,', F, 'feeds of Google Alerts')
    return o
