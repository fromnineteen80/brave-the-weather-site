"""Looks for run clubs that are not on the page yet. clubs.py calls it at the start of each sweep, and reads the new ones like all others.
It asks three sources: the public list of clubs on RunSignup, the links that known clubs put on their own pages to other clubs near them,
and the websites of the clubs that host the events of our own event list.
Neither is copied. Each club has to show on its own page that it is a run club, and everything about it comes from there."""
import html, json, math, os, re, time, urllib.parse as U

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
# A name that says it is a club for runners. What only trains for one race, teaches children or sells something is none.
CLUB = re.compile(r"\b(?:run(?:ning)?\W{0,2}(?:club|group|crew|team|society|community|collective|tribe|co\b)|runners?\b|run crew|road ?runners?|striders?|harriers?|hash house|track (?:&|and) field club|track club|trail runners?|joggers?|pacers?|milers?|pace ?makers?|roadrunners?|run ?club)\b", re.I)
NONE = re.compile(r"\b(?:program|training|camp|clinic|series|challenge|virtual|youth|kids?|junior|jr|girls on the run|elementary|middle school|high school|academy|foundation|coaching|class(?:es)?|couch|c25k|test|demo|donat\w*|fund\w*|ticket|volunteers?|race team|ambassadors?|store|shop|llc|inc\.? race|timing|triathlon|tri club|multisport|cycling|swim\w*|season|session|summer|winter|spring|fall|early|membership|beginners?|intermediate|under \d+|boys|team|employees?|corporate|police|hospital|church|university|college|20[012]\d|\d{1,2}k|half|marathon (?:group|team)|boosters?|scholarship|sponsor\w*|series pass|annual|weekend|festival|grand prix)\b", re.I)
# What is no club for grown runners, by its name.
OTHER = re.compile(r"\b(?:tri(?![- ]?(?:count|cit|state|town|lakes))|triathlon|triathletes?|multisport|swim\w*|bik\w*|bicycle|cycl\w*|ski\w*|paddl\w*|horse(?! park)|garden|yoga|youth|kids?|junior|jr|girls on the run|boys|children\w*|elementary|middle school|high school|school|schhol|academy|university|college|coaching|training|trainings|program|classes|class|class of|camp|clinic|workshop|series|season pass|pass|challenge|virtual|test|deleted|demo|waiver|store|sponsor\w*|donat\w*|fund|foundation|timing|volunteers?|ambassadors?|relay|5k|10k|half|mileage log|race (?:team|club|company)|vip|employees?|police|20[012]\d|20[012]\d-\d\d|couch|c25k|cross country|xc|grand prix|syrathon|4 miler)\b", re.I)
MEET = re.compile(r"group runs?|weekly (?:runs?|meet\w*|workouts?)|\bwe (?:also )?(?:run|meet|gather)\b|runs? (?:a|per|each|every) week|all (?:paces|levels|abilities)|every pace|(?:running|run|runners|striders|track) club|club runs?|community of (?:\w+ ){0,3}(?:run|walk)|come (?:run|join)|run together|social runs?|training runs|fellow runners|running (?:community|group|family)|love (?:of|for|to) run|promot\w* (?:\w+ ){0,4}running|run with us|runners and walkers|local runners", re.I)
OVER = re.compile(r"no longer (?:meet\w*|activ\w*|hold\w*)|come to an end|(?:currently |is |are )(?:paused|on hold|inactive|dissolved)|hiatus|won['’]t be meeting|has (?:closed|disbanded)|\bemployees\b|only for (?:staff|employees)", re.I)
PAID = re.compile(r"\$\d+ ?(?:a|per|/) ?(?:month|session|week)|monthly fee|personal(?:ized)? (?:coaching|training|plan)|coach(?:ing|es)? (?:plan|service|package)|physical therapy|race timing|timing compan", re.I)
PERKS = re.compile(r"season pass|(?:free|discount\w*) (?:entr\w+|registration\w*) (?:to|for|on|into) (?:all |any |our )|race (?:series|credits?|perks?)|vip|loyalty|virtual (?:challenge|run)", re.I)
YOUNG = re.compile(r"\byouth\b|middle school|elementary|high school|\bgrades? [k\d]|\bk ?- ?\d\b|\bchildren\b|\bkids\b|\bages? \d{1,2} ?(?:-|–|to|and) ?1\d\b|student.athletes?|young (?:runners|athletes)", re.I)


def judge(name, text, year):
    """Why a page is no open running club for adults, or nothing when it is one. Only from what the club itself wrote there."""
    i = max(text.rfind(' Help '), text.rfind('Accept Cookie Policy')); body = re.split(r'Club Officers|Discounted Events|If you continue to use this site', text[max(i, 0):])[0]
    if OTHER.search(name): return 'name'
    meet = len({m[0].lower() for m in MEET.finditer(body)}); club = bool(CLUB.search(name)); strong = re.search(r'group runs?|weekly (?:runs?|meet)|runs? (?:a|per) week|club runs?|social runs?|\bwe (?:run|meet)\b|run together|all (?:paces|levels|abilities)|every pace', body, re.I)
    if re.search(r'no (?:current )?membership levels', body, re.I): return 'no membership open'
    if not re.search(r'Join Now|Membership Options|Membership Levels|Member(?:ship)? (?:is )?free', body, re.I) and not strong: return 'nothing to join'
    if OVER.search(body): return 'over, or only for some'
    young = len(YOUNG.findall(body))
    if young >= 2 and not re.search(r'\badults?\b|all ages|every age|runners of all', body, re.I) and (not strong or YOUNG.search(body[:500])): return 'children'
    if PAID.search(body) and not re.search(r'group runs?|weekly (?:runs?|meet)|club runs?|social runs?|\bwe (?:run|meet)\b', body, re.I): return 'paid training'
    if PERKS.search(body) and not strong: return 'perks of races'
    if not meet and not (club and len(body) < 700): return 'no word of running together'
    if not club and not strong: return 'no word of running together'
    Y = [int(y) for y in re.findall(r'\b(20[012]\d)\b', body)]
    if Y and max(Y) < year - 2: return 'old'
    return ''


core = lambda s: ' '.join(re.sub(r"\b(?:the|run|running|runners?|club|group|crew|of|and|inc|road|track)\b|[^a-z0-9 ]", ' ', s.lower().replace("'", '').replace('roadrunners', '')).split())
USUAL = set('trail trails women womens social fleet feet pace paces team elite beer brewing brew coffee morning evening night north south east west central county city street social fitness health community collective family friends happy free downtown beach river valley lake mountain hill park track field athletic athletics moms black latino wild sole pacers striders harriers strider milers joggers running movement'.split())
YES = {l.split(' | ')[0].strip() for l in open(os.path.join(HERE, 'run-clubs-yes.txt'), encoding='utf8') if l.startswith('http')}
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
    a, t = c.get(page); text = ' '.join(c.visible(t)); why = '' if page in YES else judge(name, text, c.TODAY.year)
    name = re.sub(r' - (?:yearly|annual) membership$|^summer run club - | membership$', '', name, flags=re.I)
    if why in ('name', 'over, or only for some', 'perks of races'): return None
    web, ok = '', False
    for m in re.finditer(r'<a\b[^>]*href=["\'](https?://[^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
        h = (U.urlsplit(m[1]).hostname or '').replace('www.', '')
        if c.CLOSED.search(h) or re.search(r'runsignup|ticketsignup|givesignup|whatismybrowser|google|apple\.|adobe|race|bonfire|cloudfront|gstatic|rrca|usatf|eventbrite|shop|printful|customink|runnersworld|news|gear|youtube|linkedin', h): continue
        if c.like(h.split('.')[0], name) or len(flat(name)) > 6 and flat(name)[:12] in flat(h) or re.search(r'\bwebsite\b|official site', re.sub(r'<[^>]+>', ' ', m[2]), re.I): web = html.unescape(m[1]).rstrip('/'); break
    if web:
        try:
            b, w = c.get(web) if c.may(web) else ('', '')
            say = ' '.join(c.visible(w)); ok = bool(re.search(r'group runs?|weekly (?:runs?|meet)|club runs?|social runs?|\bwe (?:run|meet)\b|all (?:paces|levels)|(?:become|be) a member|membership', say, re.I)) and len(re.findall(r'\brun', say, re.I)) > 3
            if not re.search(r'\brun(?:s|ning|ners?)?\b', say, re.I) or re.search(r'race timing|timing (?:company|services)|physical therapy', say, re.I): web = ''
        except Exception: web = ''
    # Its own website can say what the page on RunSignup does not.
    if why and not (web and ok): return None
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


STATE = dict(x.split('=') for x in 'AL=Alabama,AK=Alaska,AZ=Arizona,AR=Arkansas,CA=California,CO=Colorado,CT=Connecticut,DE=Delaware,DC=DC,FL=Florida,GA=Georgia,HI=Hawaii,ID=Idaho,IL=Illinois,IN=Indiana,IA=Iowa,KS=Kansas,KY=Kentucky,LA=Louisiana,ME=Maine,MD=Maryland,MA=Massachusetts,MI=Michigan,MN=Minnesota,MS=Mississippi,MO=Missouri,MT=Montana,NE=Nebraska,NV=Nevada,NH=New Hampshire,NJ=New Jersey,NM=New Mexico,NY=New York,NC=North Carolina,ND=North Dakota,OH=Ohio,OK=Oklahoma,OR=Oregon,PA=Pennsylvania,RI=Rhode Island,SC=South Carolina,SD=South Dakota,TN=Tennessee,TX=Texas,UT=Utah,VT=Vermont,VA=Virginia,WA=Washington,WV=West Virginia,WI=Wisconsin,WY=Wyoming'.split(','))

LONG = {v: k for k, v in STATE.items()}


def named(text, W, t):
    """The town that the words of a search result name: [town, state], in the state of the question, or anywhere for an alert. It may be another one than the town that was asked."""
    o = {}
    for st in STATE:
        for m in re.finditer(r"\b([A-Z][\w.'’]+(?: [A-Z][\w.'’]+){0,2}),? (?:" + st + '|' + STATE[st] + r')\b', text):
            w = m[1].split()
            for k in range(len(w)):
                if (p := W.town.get((flat(' '.join(w[k:])).replace('saint', 'st'), st))) and (not t or 69.1 * math.hypot(p[1] - t[2], (p[2] - t[3]) * math.cos(t[2] * math.pi / 180)) < 60): o[p[0], st] = o.get((p[0], st), 0) + 1; break
    if o: return max(o, key=o.get)
    return (t[0], t[1]) if t and re.search(r'\b' + re.escape(t[0]) + r'\b', text, re.I) else None


def seen1(x, c, W):
    """A club from a search result. On a platform, which no program may read, the title of the result is the evidence. A website is read."""
    from search import handle, title
    t, u, words, town = x; n = nice(title(t)); h = handle(u); host1 = (U.urlsplit(u).hostname or '').replace('www.', '')
    if c.CLOSED.search(host1):
        if not h or not 6 <= len(n) <= 50 or not CLUB.search(n) or OTHER.search(n) or c.person(n): return None
        p = named(t + ' ' + words + ' ' + re.sub(r'[._-]', ' ', h[1]), W, town); at = p and W.at(*p)
        if not at or YOUNG.search(words): return None
        o = [n, at[0], p[1], at[3], '', '', '', '', '', '', at[1], at[2], at[4], '']; o[{'i': 6, 'f': 7, 's': 8}[h[0]]] = h[1]; return o
    if U.urlsplit(u).path.strip('/').count('/') > 2 or not c.may(u): return None
    a, p = c.get(u); text = ' '.join(c.visible(p)); q = named(t + ' ' + words, W, town) or named(text[:6000], W, town); at = q and W.at(*q)
    # A local article or a store that lists the run clubs of the area: each link there with the name of a club leads to the club itself.
    if town and re.search(r'run(?:ning)? (?:clubs|groups|crews)|group runs', t, re.I):
        o = []
        for m in re.finditer(r'<a\b[^>]*href=["\'](https?://[^"\'#]+)[^>]*>(.*?)</a>', p, re.S | re.I):
            w = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m[2]))).strip(); v = html.unescape(m[1])
            if not 6 <= len(w) <= 50 or not CLUB.search(w) or OTHER.search(w): continue
            if handle(v): at1 = W.at(town[0], town[1]); q1 = [nice(w), at1[0], town[1], at1[3], '', '', '', '', '', '', at1[1], at1[2], at1[4], ''] if at1 else None
            else:
                try: q1 = linked((nice(w), v, (town[2], town[3])), c, W, lambda a, b: 69.1 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(a[0] * math.pi / 180)))
                except Exception: q1 = None
            if q1 and handle(v): q1[{'i': 6, 'f': 7, 's': 8}[handle(v)[0]]] = handle(v)[1]
            if q1: o.append(q1)
        return o[:25] or None
    N = [nice(re.sub(r'<[^>]+>', ' ', z)) for m in re.findall(r'og:site_name["\'][^>]*content=["\']([^"\']+)|<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>', p, re.S | re.I) for w in m if w for z in re.split(r'\s[|–—-]\s|\s*[|:]\s*', html.unescape(w))]; N = [re.sub(r'^(?:welcome to|home of|join) (?:the )?', '', z, flags=re.I).strip() for z in N]
    N = [z for z in N if 6 <= len(z) <= 50 and CLUB.search(z) and not OTHER.search(z) and not re.search(r'\b(?:best|top|guide|clubs|groups|near|find|list|in [A-Z])\b', z)]
    if not at or not N or judge(N[0], text + ' Membership Levels', c.TODAY.year) or not (c.like(host1.split('.')[0], N[0]) or flat(N[0]) in flat(text[:3000])): return None
    P = c.nets(p, N[0], host1); return [N[0], at[0], q[1], at[3], a.split('?')[0].rstrip('/'), '', P.get('i', ''), P.get('f', ''), P.get('s', ''), P.get('x', ''), at[1], at[2], at[4], '']


def roam(h, c, W):
    """A web address that sounds like a run club, from the list of Common Crawl. Its own page has to name a club, say where in this country it is, and that people run together there."""
    u = 'https://' + h
    if not c.may(u): return None
    a, t = c.get(u); host1 = (U.urlsplit(a).hostname or '').replace('www.', ''); L = c.visible(t); text = ' '.join(L)
    if c.CLOSED.search(host1) or host1 != h and not c.like(host1.split('.')[0], h.split('.')[0]) or len(re.findall(r'\brun', text, re.I)) < 3: return None
    if re.search(r'domain (?:is|may be|name) ?(?:for sale|available)|buy this domain|casino|snowmobil|motorcycl|\b4x4\b|\bATVs?\b|slot|escort|race timing|timing services', text, re.I): return None
    N = [nice(re.sub(r'<[^>]+>', ' ', z)) for m in re.findall(r'og:site_name["\'][^>]*content=["\']([^"\']+)|<title[^>]*>(.*?)</title>|<h1[^>]*>(.*?)</h1>', t, re.S | re.I) for w in m if w for z in re.split(r'\s[|–—-]\s|\s*[|:]\s*', html.unescape(w))]; N = [re.sub(r'^(?:welcome to|home of|join|home) (?:the )?', '', z, flags=re.I).strip() for z in N]; front = h.rsplit('.', 1)[0].replace('-', '')
    N = [z for z in N if 6 <= len(z) <= 50 and CLUB.search(z) and not OTHER.search(z) and not NONE.search(z) and not re.search(r'\b(?:best|top|guide|clubs|groups|near|find|list|for|your|our|we|shoes?|store)\b', z, re.I) and (flat(z) in front or front in flat(z) or c.like(front, z) or len(core(z).split()) > 1 and front.startswith(''.join(w[0] for w in core(z).split())) and CLUB.search(z))]
    if not N: return None
    n = min(N, key=len); P, G, more = {}, {}, {}
    for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)', t, re.I):   # What the front page does not say is on the pages about the club.
        v = U.urljoin(a, html.unescape(m[1])).split('#')[0]
        if (U.urlsplit(v).hostname or '').replace('www.', '') == host1 and re.search(r'about|contact|location|join|member|runs|schedule|calendar|who-we|info|faq', U.urlsplit(v).path, re.I) and not re.search(r'login|signin|cart|\.(?:pdf|jpe?g|png)$', v, re.I): more.setdefault(v.rstrip('/'), 1)
    for v in list(more)[:4]:
        try: text += ' ' + ' '.join(c.visible(c.get(v)[1]))
        except Exception: pass
    why = judge(n, text + ' Membership Levels', c.TODAY.year)
    if why and not (why in ('no word of running together', 'nothing to join') and re.search(r'run(?:ning)? (?:club|group|crew)', n, re.I)) or re.search(r'youth|ages \d+ ?(?:-|to) ?1\d|middle school|high school|charter|errand|food rescue|parkrun|county council|\+44|\+61|\.co\.uk|\.au\b|postcode', text, re.I) and not re.search(r'group runs?|\ball (?:paces|levels)', text, re.I) or re.search(r'\+44|\+61|\.co\.uk|\.com\.au|parkrun|postcode|England Athletics|Athletics Australia', text) or not re.search(r'group runs?|weekly|club runs?|social runs?|fun runs?|\bwe (?:run|meet)\b|all (?:paces|levels|abilities)|every pace|members?(?:hip)?\b|join (?:us|the club|our)|meet (?:at|up|every)', text, re.I): return None
    if re.search(r'£|\bUK\b|England|Scotland|Ireland|Australia|Canada|Ontario|\bKent\b.*\d(?:st|nd|rd|th) |€|\bkm\b.*\bkm\b.*\bkm\b', text) and not re.search(r'\b[A-Z]{2} \d{5}\b', text): return None
    say = text + ' ' + html.unescape(' '.join(N))
    for m in re.finditer(r"\b([A-Z][A-Za-z.'’]+(?: [A-Z][A-Za-z.'’]+){0,2}),? ([A-Z]{2}|" + '|'.join(STATE.values()) + r")\b", say):
        st = LONG.get(m[2], m[2])
        for k in range(len(m[1].split())):
            p = W.town.get((flat(' '.join(m[1].split()[k:])).replace('saint', 'st'), st))
            if p: P[p, st] = P.get((p, st), 0) + 1 + 3 * (flat(p[0]) in front); break
    for m in re.finditer(r'\b(' + '|'.join(sorted(STATE.values(), key=len, reverse=True)) + r')\b|\b(' + '|'.join(STATE) + r') \d{5}\b', say): st = m[2] or LONG.get(m[1], m[1]); G[st] = G.get(st, 0) + (3 if m[2] else 1)
    if not P and G:   # Elmhurst Running Club, and Illinois somewhere on its pages.
        st = max(G, key=G.get); w = re.findall(r"[A-Za-z.'’]+", n)
        for j in (3, 2, 1):
            for k in range(len(w) - j + 1):
                p = W.town.get((flat(''.join(w[k:k + j])).replace('saint', 'st'), st))
                if p and not P: P[p, st] = 1
    if not P:   # Charlottesville is in one state only.
        w = re.findall(r"[A-Za-z.'’]+", n)
        for j in (3, 2, 1) if re.search(r'\b\d{3}[-.) ]{1,2}\d{3}[-. ]\d{4}\b|\bUSA?\b|RRCA|USATF', text) else ():
            for k in range(len(w) - j + 1):
                q = flat(''.join(w[k:k + j])).replace('saint', 'st'); X = [(W.town[q, st], st) for st in STATE if (q, st) in W.town] if len(q) > 6 else []
                if len(X) == 1 and not P: P[X[0]] = 1
    P = {q: v for q, v in P.items() if q[0][0] not in ('Western', 'Eastern', 'Northern', 'Southern', 'Central', 'Mexico', 'Startup', 'Prairie', 'Union', 'Downtown')}
    if not P: return None
    (p, st), _ = max(P.items(), key=lambda q: q[1]); S = c.nets(t, n, host1)
    return [n, p[0], st, p[3], a.split('?')[0].rstrip('/'), '', S.get('i', ''), S.get('f', ''), S.get('s', ''), S.get('x', ''), p[1], p[2], p[4], '']


def new(C, found, links, c, pool, most=2000):
    """Adds to found["rows"] what is not known yet. C: the rows of the page. links: [[words, address, [lat, lon]]] from the last sweep.
    What was no club is asked again after two months."""
    import datetime as D
    if found.get('v') != 3: old1 = {k: found[k] for k in ('asked', 'asked_on', 'web', 'used', 'tried', 'graph', 'stores_on') if k in found}; found.clear(); found.update(old1, v=3)   # The rules changed: all are looked at again.
    BLOCK = {l.split('|')[0].strip() for l in open(os.path.join(HERE, 'not-clubs.txt'), encoding='utf8') if l.strip() and l[0] != '#'}
    W = World(); rows = found.setdefault('rows', {}); no = found.setdefault('no', {}); old = str(c.TODAY - D.timedelta(60)); no = found['no'] = {k: d for k, d in no.items() if d > old}
    near = lambda a, b: 69.1 * math.hypot(a[0] - b[0], (a[1] - b[1]) * math.cos(a[0] * math.pi / 180)); site = lambda u: re.sub(r'^https?://(?:www\.)?|/$|/info$', '', u.lower())
    here = {c.key(x[2], x[0]) for x in C}; names, sites, nets, every = {}, set(), set(), []
    def know(x):
        every.append(x); names.setdefault(core(x[0]), []).append(x); x[4] and sites.add(site(x[4])); [nets.add((i, x[i].lower())) for i in (6, 7, 8) if x[i]]
    towns = {w for (t, _) in W.town for w in (t,)}
    def twin(n, metro, st, pt):
        """Whether a club of almost this name is known near there, also on the other side of a state line."""
        k = core(re.sub(r'\([^)]*\)', '', n)); me = set(k.split())
        for y in every:
            if y[3] != metro and near(pt, (y[10], y[11])) > 40: continue
            e = core(re.sub(r'\([^)]*\)', '', y[0])); o = set(e.split())
            if e == k and k: return True
            if len(me) > 1 and len(o) > 1 and (o <= me or me <= o): return True   # San Francisco Dolphin South End Runners and Dolphin South End Runners.
            both = me & o
            if both and (me <= o or o <= me or len(both) * 2 > min(len(me), len(o))) and any(len(w) > 3 and w not in towns and w not in USUAL for w in both): return True   # Loud Runners of Tampa Bay and Friends of LOUD Runners.
        return not k
    for x in C: know(x)
    for k in list(rows):   # It came to the page another way meanwhile.
        x = rows[k]
        if k in here or flat(x[0]) in BLOCK or site(x[4]) in sites or not any(site(y) == site(x[4]) for y in YES) and twin(x[0], x[3], x[2], (x[10], x[11])): del rows[k]
        else: know(x)
    todo = []
    try: L = listed(c.get)
    except Exception as e: L = []; print('The list of RunSignup did not answer:', type(e).__name__)
    for x in L:
        if x[4] in no or x[4] not in YES and OTHER.search(x[0]) or len(x[0]) > 60 or site(x[4]) in sites: continue
        at = W.at(*x[1:4])
        if flat(x[0]) in BLOCK: continue
        if at and (x[4] in YES or not twin(x[0], at[3], x[2], (at[1], at[2]))): todo.append((check, x, x[4]))
    seen = set()
    for w, u, home in links:
        w = nice(w)
        if u in no or site(u) in sites or site(u).split('/')[0] in {s.split('/')[0] for s in sites} or u in seen or not CLUB.search(w) or NONE.search(w) or not 6 <= len(w) <= 50: continue
        seen.add(u); todo.append((lambda x, c, W: linked(x, c, W, near), (w, u, home), u))
    H = hosts(c, {s.split('/')[0] for s in sites}); todo += [(host, x, x[0]) for x in H if x[0] not in no]
    import search
    try: S = search.ask(found, c)
    except Exception as e: S = []; print('The search of the web stopped:', repr(e)[:160])
    had = set()
    for x in S:
        u = x[1].split('?')[0].rstrip('/') if 'profile.php' not in x[1] else ''
        if u and u not in no and u not in had and site(u) not in sites and not any((i, h[1].lower()) in nets for h in [search.handle(u)] if h for i in (6, 7, 8)): had.add(u); todo.append((seen1, (x[0], u, *x[2:]), u))
    def go(x):
        try: return x[2], x[0](x[1], c, W)
        except Exception as e: return x[2], False if getattr(e, 'code', 0) not in (404, 410) else None
    n = 0
    try: search.HEARD = search.heard(found, c)
    except Exception as e: search.HEARD = None, ''; print('The list of Common Crawl did not answer:', repr(e)[:160])
    hosts1 = {s.split('/')[0] for s in sites}; far = [(roam, h, 'cc:' + h) for h in search.HEARD[0] or [] if search.CLUBBY.search(h) and h not in hosts1 and 'cc:' + h not in no]
    if far: import concurrent.futures as F; wide = F.ThreadPoolExecutor(64); print(len(search.HEARD[0]), 'addresses that sound like running,', len(far), 'of them like a run club')
    for u, r1 in (r for part in ([pool.map(go, todo[:most])] + ([wide.map(go, far)] if far else [])) for r in part):
        if r1 is None: no[u] = str(c.TODAY)
        for r in r1 if r1 and isinstance(r1[0], list) else [r1] if r1 else []:
            if r[4] and site(r[4]) in sites or any((i, r[i].lower()) in nets for i in (6, 7, 8) if r[i]) or flat(r[0]) in BLOCK or u not in YES and twin(r[0], r[3], r[2], (r[10], r[11])): no[u] = str(c.TODAY); continue
            know(r); rows[c.key(r[2], r[0])] = r; n += 1
    print(len(L), 'clubs in the list of RunSignup,', len(seen), 'links to other clubs,', len(H), 'sites of clubs that host events,', len(todo), 'looked at,', n, 'new ones,', len(rows), 'found so far')
    return list(rows.values())
