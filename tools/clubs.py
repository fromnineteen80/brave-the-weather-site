"""The daily sweep: when did each run club last change its own website?
Usage: clubs.py <folder with seen.json and state.json of the last time> [how many, for a test]
It reads only the clubs' own pages, as robots.txt allows, and no Facebook, Instagram, Strava or X, which do not let programs read them.
The date is the newest one the page itself gives (its feed, its sitemap, its own marks, the dates in its text) or, later on, the day on which we saw it change."""
import concurrent.futures as F, datetime as D, zoneinfo, email.utils, hashlib, html, json, os, re, shutil, subprocess, sys, threading, time, urllib.parse as U, urllib.request as Q

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import reader, find
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = sys.argv[1] if len(sys.argv) > 1 else '.'; MANY = int(sys.argv[2]) if len(sys.argv) > 2 and sys.argv[2].isdigit() else None
VERSION = 10   # One more after a change in how the pages are read, so that the next sweep reads them all again.
UA = 'BraveTheWeather/1.0 (+https://bravetheweather.com)'; TODAY = D.date.today(); OLD = D.date(2012, 1, 1)
CLOSED = re.compile(r'(^|\.)(facebook|instagram|strava|x|twitter|tiktok|linktr|threads|(?<!sites\.)google|goo)\.(com|ee|net|gl)$')
# A website that is for sale, or that somebody else took over for bets: the club is gone from it.
GONE = re.compile(r"is parked free|this domain (?:name )?(?:is|may be) for sale|buy this domain|domain (?:name )?has expired|sedoparking|parkingcrew|hugedomains\.com|godaddy\.com/forsale|deneme bonusu|bahis siteleri|casino siteleri|slot gacor|situs (?:judi|slot)|judi online|\btogel\b", re.I)
WRONG = {l.strip().lower() for l in open(os.path.join(HERE, 'gone-sites.txt'), encoding='utf8') if l.strip() and l[0] != '#'}   # Looked at by hand: the site on the list is not the club's any more.


class Gone(Exception):
    code, now = 410, True
MON = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
key = lambda st, n: st + '/' + re.sub(r'[^a-z0-9]', '', n.lower().replace('&', 'and').replace('saint', 'st'))


def day(y, m, d):
    try: x = D.date(int(y), int(m), int(d))
    except ValueError: return None
    return x if OLD <= x <= TODAY else None


def iso(s):
    m = re.search(r'(20\d\d)-(\d\d)-(\d\d)', s or ''); return day(*m.groups()) if m else None


def words(s):
    """The dates in running text."""
    o = [day(m[3], MON[m[1][:3].lower()], m[2]) for m in re.finditer(r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})(?:st|nd|rd|th)?,? (20\d\d)\b', s, re.I)]
    o += [day(m[3], m[1], m[2]) for m in re.finditer(r'\b(\d{1,2})/(\d{1,2})/(20\d\d)\b', s)] + [iso(m[0]) for m in re.finditer(r'\b20\d\d-\d\d-\d\d\b', s)]
    return [x for x in o if x]


robots, lock, hosts = {}, threading.Lock(), {}


def rules(text):
    """What robots.txt allows us, with the longest rule first, as the standard says."""
    G, who, last = {}, [], False
    for l in text.splitlines():
        k, _, v = l.split('#')[0].partition(':'); k, v = k.strip().lower(), v.strip()
        if k == 'user-agent': who = who + [v.lower()] if last else [v.lower()]; last = True; [G.setdefault(w, []) for w in who]
        elif k in ('allow', 'disallow'):
            last = False
            if v: [G[w].append((len(v), k == 'allow', re.compile(re.escape(v).replace(r'\*', '.*').replace(r'\$', '$')))) for w in who]
    mine = next((G[w] for w in G if w != '*' and w in UA.lower()), G.get('*', [])); return sorted(mine, key=lambda r: (-r[0], not r[1]))


def may(url):
    h = U.urlsplit(url); root = f'{h.scheme}://{h.netloc}'
    if root not in robots:
        try:
            with Q.urlopen(Q.Request(root + '/robots.txt', headers={'User-Agent': UA}), timeout=10) as a: robots[root] = rules(a.read(300000).decode('utf8', 'replace'))
        except Exception as e: robots[root] = [(0, False, re.compile(''))] if getattr(e, 'code', 0) in (401, 403) else []
    path = h.path + ('?' + h.query if h.query else '') or '/'
    return next((ok for _, ok, r in robots[root] if r.match(path)), True)


CHROME = next(filter(None, map(shutil.which, ('google-chrome', 'chromium', 'chromium-browser'))), None); drawn, pens = set(), threading.Semaphore(3)


def get(url, most=1500000):
    a, t = plain_get(url, most); h = U.urlsplit(a).netloc
    # Some sites are an empty page that a script fills in. The browser of the machine fills it in as it does for a visitor.
    if CHROME and most >= 1500000 and '<script' in t and (h in drawn or len(' '.join(visible(t))) < 250) and len(drawn) < 150:
        with pens:
            try: x = subprocess.run([CHROME, '--headless', '--no-sandbox', '--disable-gpu', '--blink-settings=imagesEnabled=false', '--user-agent=' + UA, '--virtual-time-budget=9000', '--dump-dom', a], capture_output=True, timeout=40).stdout.decode('utf8', 'replace')
            except Exception: x = ''
        if len(' '.join(visible(x))) > len(' '.join(visible(t))) + 100: drawn.add(h); return a, x
    return a, t


def plain_get(url, most):
    h = U.urlsplit(url).netloc
    with lock: wait = max(0, hosts.get(h, 0) - time.time()); hosts[h] = time.time() + wait + 1   # One page a second from each host.
    time.sleep(wait)
    with Q.urlopen(Q.Request(url, headers={'User-Agent': UA, 'Accept': 'text/html,application/xml;q=0.9,*/*;q=0.5'}), timeout=20) as r: return r.geturl(), r.read(most).decode(r.headers.get_content_charset() or 'utf8', 'replace')


def visible(t):
    body = re.sub(r'<!--.*?-->', ' ', t, flags=re.S); body = re.sub(r'<(script|style|noscript|svg|nav|footer)\b.*?</\1>', ' ', body, flags=re.S | re.I)
    return [x for x in (re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', l))).strip() for l in re.split(r'</?(?:p|li|h\d|div|tr|td|br|section|article|ul|ol|table|dd|dt)\b[^>]*>', body, flags=re.I)) if x]


WEEK = r'(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:day)?s?'
HOUR = r'\d{1,2}(?::\d\d)?\s?(?:a|p)\.?m\b\.?|\b\d{1,2}:\d\d\b|\bnoon\b'
SAFE = lambda s: re.sub(r'\S+@\S+|\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b', '', s)


def told(L):
    """The lines that say on which day and at what time the club runs, each with the line after it, where the place often stands."""
    o = []
    for i, l in enumerate(L):
        near = ' | '.join(L[i:i + 3])
        if len(l) < 400 and re.search(r'\b' + WEEK + r'\b', l, re.I) and re.search(HOUR, near, re.I) and not re.search(r'store hours|office hours|hours of operation|\bclosed\b', near, re.I) and not re.search(r'\b20\d\d\b', l): o.append(SAFE(near)[:420])
    return list(dict.fromkeys(o))[:12]


DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
CLOCK = re.compile(r'\b(\d{1,2})(?::(\d\d))?\s?:?\s?(a|p)\.?\s?m\b\.?|\b(noon)\b', re.I)
SPAN = re.compile(r'\d\s?(?:[ap]\.?m\.?)?\s?(?:-|–|—|to|until)\s?\d{1,2}(?::\d\d)?\s?(?:[ap]\.?m)?', re.I)
RUNS = re.compile(r'\b(run|runs|running|runners?|jog|track|miles?|milers?|[35]k|pace|trail|tempo|speed|intervals|workout|walk|hills?|social|loop)\b', re.I)
NOPLACE = re.compile(r"\b(style|usually|rules?|don't|committee|we|our|us|you|your|all|every|each|join|meet|group|run|runs|running|pace|paces|miles?|please|free|welcome|contact|email|call|see|check|more|info|click|visit|view|read|sign|register|time|date|when|who|what|why|how|like|cookies?|privacy|loading|details|week|weekly|monthly|month|ages?|workouts?|attack|session|series|practice|training|summer|winter|spring|fall|level|levels|ability|abilities|coach|leader|http\S*|www\S*|[ap]m)\b|\d{4,}|[|@{}<>]|\.\.\.|\?|!", re.I)

# A place next to a time counts only with one of these words, so that the name of a person is never taken for one.
SITE = re.compile(r"\b(park|brew\w*|trail\w*|school|store|shop|cent(?:er|re)|street|st|ave(?:nue)?|road|rd|blvd|plaza|hall|ymca|track|stadium|coffee|cafe|café|library|church|lake|beach|square|bridge|fleet feet|running co\w*|tap\w*|pub|bar|grill|house|lot|lodge|field|pavilion|mill|market|river\w*|green(?:way|belt|top|field)s?|campus|university|college|fountain|boathouse|marina|harbor|pier|gym|hotel|bakery|bagels?|downtown|parkway|pkwy|forest|garden|museum|ale|cider\w*|winery|distillery|kitchen|pizza|corner|entrance|garage|sports|path|common|island|point|canal|dam|creek|reservoir|preserve)\b", re.I)


# The first names that are common, so that "at Shannon Green" or "Kevin & Shannon Green" stays out. Words that only a business or a public place has let it in again.
FIRST = re.compile(r"^(?:aaron|adam|alan|alex|alice|allison|amanda|amy|andrea|andrew|andy|angela|ann|anna|anne|anthony|ashley|barbara|becky|ben|beth|bill|bob|bobby|brad|brandon|brenda|brian|bruce|carl|carol|caroline|catherine|chad|charles|charlie|cheryl|chris|christina|christine|cindy|craig|dan|daniel|danny|dave|david|dawn|deb|debbie|deborah|dennis|derek|diana|diane|don|donald|donna|doug|ed|eddie|elizabeth|ellen|emily|emma|eric|erica|erin|frank|fred|gary|george|greg|hannah|heather|heidi|henry|holly|jack|jackie|jacob|jake|james|jamie|jan|jane|janet|jason|jay|jeff|jen|jenna|jennifer|jenny|jeremy|jerry|jess|jessica|jill|jim|jimmy|joan|joe|joel|john|johnny|jon|jonathan|jose|joseph|josh|joshua|joy|juan|judy|julia|julie|justin|karen|kate|katherine|kathleen|kathy|katie|keith|kelly|ken|kevin|kim|kristen|kyle|larry|laura|lauren|leah|lee|linda|lisa|liz|lori|lynn|marc|marcus|margaret|maria|marie|mark|martha|martin|mary|matt|matthew|megan|melissa|michael|michelle|mike|molly|nancy|natalie|nate|nathan|nick|nicole|pam|pat|patricia|patrick|paul|peter|phil|rachel|ray|rebecca|rich|richard|rick|rob|robert|robin|roger|ron|ross|ruth|ryan|sam|samantha|sandra|sandy|sara|sarah|scott|sean|shannon|sharon|shawn|stacy|stephanie|stephen|steve|steven|sue|susan|tammy|tara|ted|teresa|terry|thomas|tim|tina|todd|tom|tony|tracy|travis|tyler|vicki|victoria|wendy|will|william|zach)(?:['’]s)?$", re.I)
PUBLIC = re.compile(r"\b(brew\w*|trail\w*|school|store|shop|cent(?:er|re)|street|st|ave(?:nue)?|road|rd|blvd|plaza|ymca|track|stadium|coffee|cafe|café|library|church|park|tap\w*|pub|bar|grill|restaurant|lot|pavilion|university|college|boathouse|marina|gym|hotel|bakery|bagels?|winery|distillery|pizza|sports|running|elementary|airport)\b", re.I)
LABEL = re.compile(r'^(?:(?:meeting |start(?:ing)? |run )?(?:where|locations?|place|address|venue|point|the station)|start)\s*[:\-–—]+\s*', re.I)
NOTHING = re.compile(r"^(?:parking lot|bowl|track or hills|labor day|memorial day|born|bridge club|the store|the shop|store|shop|track|park|downtown|location|st|street|costs?|schedule|home|menu|contact|details|distances?|rsvp|various|about|news|gallery|calendar|stay updated|faqs?|january|february|march|april|may|june|july|august|september|october|november|december|today|tonight|mission statement|destination|ticket office|do i park|track-tion|seven|trail|pro|wichita|getting here|(?!YMCA)[A-Z]{2,5}|(?![\w ]*(?:parking|picnic|rest|staging|entrance|beach|recreation) area)[\w ]+ area|one|two|three|four|five|six|eight|nine|ten)$|^shop (?:now|online|merch\w*|all|here)|\b(?:google|strava|gift cards?|calendar|programs?|goals|fees?|merchandise|sign.?up|log.?in|subscribe|newsletter|cart|checkout|read more|learn more|click)\b|^(?:january|february|march|april|may|june|july|august|september|october|november|december)\b.*(?:\b(?:through|to|until)\b|[-–]|\d)|^exit\b|^kids\b|^(?:come|explore|enjoy|bring|note|starting)\b|\bfacebook\b|\binstagram\b|\bevents?$|^swim\b|warriors$|rotating|locations$|…|same times|change|\*|\d(?:am|pm)\b|^[A-Z][a-z]{2}[–-][A-Z][a-z]{2}\b|[()]$", re.I)


def person(s):
    W = s.split(); return bool(W) and bool(FIRST.match(W[0].strip(',.'))) and not PUBLIC.search(s) or bool(re.search(r"['’]s (?:house|home|place)\b|\b(?:residence|home of|house of)\b", s, re.I))


def spot(s, sure=True):
    """A place, if the words look like one: short, with capitals, and nothing that belongs to a sentence."""
    s = re.sub(r'^[\s\-–—:,.•|]+|^(?:in |the )(?=[A-Z])', '', s); s = re.sub(r'^meets? (?:at|up at)\s*:?\s*(?:the )?', '', s, flags=re.I); s = re.sub(r'^typically\s+|:\s.*$|\s(?:track )?(?:from|until|or)(?:\s+[A-Z][a-z]+)?$', '', s, flags=re.I); s = LABEL.sub('', s); s = re.split(r'\s(?:for|and then|with|where|followed|rain|as|then|on|every|each|starting|beginning|until|to|before|after|unless)\s|\sat\s(?=\d)|\s·\s|[.;|(!?]|,\s|\s[-–—]\s', s)[0].strip(' ,:-–—•'); s = re.sub(r'(?:\s(?:at|is|in|on|of|the|and|meets|starting))+$', '', s)
    W = s.split()
    if not W or not sure and not SITE.search(s) or NOTHING.search(s) or person(s): return ''
    return s if 3 <= len(s) <= 46 and len(W) <= 7 and not NOPLACE.search(s) and not CLOCK.search(s) and not re.search(r'\b' + WEEK + r'\b', s, re.I) and (W[0][0].isupper() or W[0][0].isdigit()) and sum(w[0].isupper() for w in W) >= len(W) * .5 else ''


OTHER = re.compile(r"\b(?:kids?|youth|child(?:ren)?|toddlers?|teens?|camp|clinic|program(?:me)?|practices?|lessons?|barre\d?|pilates|spin|swim\w*|strength|bike|cycling|registration|register|passcode|deadline|results|packet|expo|volunteer\w*|webinar|podcast|store|shop|office|dinner|lunch|brunch|concert|sale|next|starts? times? var\w+|times? var\w+)\b", re.I)
EVERY = re.compile(r'\b(?:every|each|weekly)\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)days\b', re.I)


def start(s):
    """From 5:30-7:30 pm only the 5:30 pm stays."""
    def f(m):
        b, e = int(m[1]), int(m[4]); half = m[3] or (m[6] if (b % 12) <= (e % 12) else {'a': 'p', 'p': 'a'}[m[6].lower()]); return f'{b}:{m[2] or "00"} {half}m'
    return re.sub(r'\b(\d{1,2})(?::(\d\d))?\s?(?:([ap])\.?m\.?)?\s?(?:-|–|—|to|until|till)\s?(\d{1,2})(?::(\d\d))?\s?([ap])\.?m\b\.?', f, s, flags=re.I)


def weekly(T, ours, strict=False):
    """[the day from 0 for Monday, the time, the place] of the runs of every week, as far as the lines say it without doubt."""
    R = {}; Z = []
    for l in T:   # A sentence that has both the day and the time speaks for itself.
        a, _, more = l.partition(' | '); P = [x for x in re.split(r'(?<=[.!?])(?<![ap]\.m\.)(?<!\bSt\.)(?<!\bDr\.)\s+(?=[A-Z])', a) if re.search(r'\b' + WEEK + r'\b', x, re.I) and CLOCK.search(x)]
        tail1 = a[a.index(P[0]) + len(P[0]):].strip() if len(P) == 1 else ''; Z += [x + ''.join(' | ' + y for y in (tail1 if re.match(r'(?:location|where|meet)', tail1, re.I) else '', more) if y) for x in P] if P else [l]
    for l in Z:
        S = [start(x.strip()) for x in l.split(' | ')]; a = S[0]; d = [DAYS.index(m[1][:3].lower()) for m in re.finditer(r'\b(' + WEEK + r')\b', a, re.I)]
        if not d or len(set(d)) > 3 or re.search(r'\b(first|second|third|fourth|last|1st|2nd|3rd|4th|every other|monthly|month|meeting|potluck|board|class|yoga|happy hour|trivia|music|hours|open|closed)\b', ' '.join(S[:2]), re.I): continue
        if re.search(WEEK + r'\s?(?:-|–|—|to|through|thru|/)\s?' + WEEK, a, re.I): continue
        if re.search(r'\b(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? \d{1,2}(?:st|nd|rd|th)?\b|\b\d{1,2}(?:st|nd|rd|th)? (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)', a, re.I): continue
        near = ' '.join(S); long = 0
        for x in l.split(' | ')[:2]:   # From one time to another: a run is not longer than 3 hours, and a shop is open all day.
            for m in re.finditer(r'(\d{1,2})(?::(\d\d))?\s?([ap])?\.?m?\.?\s?(?:-|–|—|to|until)\s?(\d{1,2})(?::(\d\d))?\s?([ap])\.?m', x, re.I):
                b = int(m[4]) % 12 + (12 if m[6].lower() == 'p' else 0) + int(m[5] or 0) / 60; a0 = int(m[1]) % 12 + int(m[2] or 0) / 60; a0 += 12 if (m[3] or m[6]).lower() == 'p' else 0
                long |= not 0 < b - a0 <= 3
        if long: continue
        said1 = S[0] + ' ' + (S[1] if len(S) > 1 and not CLOCK.search(S[0]) else '')   # The line with the day, and the next one when the time stands there.
        # A schedule of a running club often has only the day and the time on a line, with the place or the miles under it.
        bare = ours and CLOCK.search(a) and not re.sub(r'\b(?:every|mornings?|evenings?|nights?|at|and|[cemp][sd]?t|sharp)\b|[^a-z]', '', re.sub(r'\b' + WEEK + r'\b', '', CLOCK.sub('', a), flags=re.I).lower())
        under = next((p for p in (spot(x) for x in S[1:3] if not RUNS.search(x) or SITE.search(x)) if p), '') if bare else ''
        if OTHER.search(said1) or not (RUNS.search(said1) or ours and EVERY.search(a) or bare and (under or RUNS.search(' '.join(S[1:2])))) or strict and not (EVERY.search(said1) and RUNS.search(said1)): continue
        for m in re.finditer(r'\b(' + WEEK + r')\b', a, re.I):
            day, rest = DAYS.index(m[1][:3].lower()), a[m.end():]; nxt = re.search(r'\b' + WEEK + r'\b', rest, re.I); tail = rest
            c = CLOCK.search(rest) or CLOCK.search(a[:m.start()]); seg = a
            if not c:
                seg = next((x for x in S[1:] if CLOCK.search(x) and not re.search(r'\b' + WEEK + r'\b', x, re.I)), ''); c = CLOCK.search(seg) if seg else None; tail = seg
            if not c: continue
            h = 12 if c[4] else int(c[1]) % 12 + (12 if c[3].lower() == 'p' else 0); mi = int(c[2] or 0)
            if c[4] is None and not 1 <= int(c[1]) <= 12 or mi > 59 or not 4 <= h <= 21: continue
            after = seg[c.end():]; k = re.match(r'[\s,:\-–—]*(?:sharp|start|central|eastern|et|ct)?[\s,:\-–—]*(?:at|@|from|in|meet(?:ing)? at|meets? at|leaving from)\s+(.*)', after, re.I) or re.match(r'\s*([-–—@·/])\s*(.*)', after)
            p = (spot(k[1]) if k.lastindex == 1 else spot(k[2], k[1] == '@')) if k else ''
            if not p:
                k = re.search(r'\b(?:at|@|from)\s+(?:the )?([A-Z].*)', rest if seg is a else ''); p = spot(k[1]) if k else ''
            if not p:   # Location: the place, in the same line or in one of the next two.
                k = next((z for z in (re.search(r'\b(?:locations?|where|meeting (?:spot|point|place))\s*:\s*(?:the )?(.+)', x, re.I) for x in [seg[c.end():], *S[1:3]]) if z), None); p = spot(k[1]) if k and not re.search(r'\b' + WEEK + r'\b', k[1].split('.')[0], re.I) else ''
            if not p:   # Or in front of the day.
                k = re.search(r'\b(?:meets? at|runs? from|starts? at|leaves? from|run at|runs at) (?:the )?([A-Z].*)', a[:m.start()]); p = spot(k[1], False) if k else ''
            if not p and len(a) < 60:
                i = S.index(seg); p = next((spot(x, False) for x in (S[i + 1:i + 2] + (S[1:i] if i > 1 else [])) if spot(x, False)), '') or next((spot(x[1:] if x[0] == '@' else x[3:]) for x in S[i + 1:i + 3] if re.match(r'@|at [A-Z]', x)), '')
            p = p or under
            key2 = (day, f'{h:02d}:{mi:02d}')
            if not R.get(key2): R[key2] = p
    o = sorted([d, h, p] for (d, h), p in R.items())
    return o if len(o) <= 10 else []


def events(t, at):
    """The coming events that the page itself marks as events."""
    o = []
    def walk(x):
        if isinstance(x, list): [walk(y) for y in x]
        elif isinstance(x, dict):
            k = x.get('@type'); k = k if isinstance(k, str) else ' '.join(map(str, k or []))
            if k.endswith('Event') and x.get('startDate') and 'ancel' not in str(x.get('eventStatus')) and 'ostpon' not in str(x.get('eventStatus')):
                p = x.get('location') or {}; p = p[0] if isinstance(p, list) and p else p; p = p.get('name', '') if isinstance(p, dict) else str(p)
                o.append((str(x['startDate']), str(x.get('name') or ''), str(p or ''), str(x.get('url') or at)))
            else: [walk(y) for y in x.values() if isinstance(y, (list, dict))]
    for s in re.findall(r'<script[^>]*application/ld\+json[^>]*>(.*?)</script>', t, re.S | re.I):
        try: walk(json.loads(s.strip(), strict=False))
        except ValueError: pass
    return o


def ics(x, at):
    o = []
    for e in re.sub(r'\r?\n[ \t]', '', x).split('BEGIN:VEVENT')[1:]:
        g = lambda k: (re.search(r'^' + k + r'(;[^:\n]*)?:(.*)$', e, re.M) or [None, '', ''])
        s, m = g('DTSTART')[2].strip(), g('SUMMARY')[2]; d = re.match(r'(\d{4})(\d\d)(\d\d)(?:T(\d\d)(\d\d)\d\d(Z?))?', s)
        if d and not d[6]: o.append((f'{d[1]}-{d[2]}-{d[3]}' + (f'T{d[4]}:{d[5]}' if d[4] else ''), re.sub(r'\\(.)', r'\1', m), re.sub(r'\\(.)', r'\1', g('LOCATION')[2]), at))
    return o


MAIN = {z: w.split() for z, w in {'America/New_York': 'CT DC DE FL GA IN KY MA MD ME MI NC NH NJ NY OH PA RI SC VA VT WV', 'America/Chicago': 'AL AR IA IL KS LA MN MO MS ND NE OK SD TN TX WI', 'America/Denver': 'CO ID MT NM UT WY', 'America/Phoenix': 'AZ', 'America/Los_Angeles': 'CA NV OR WA', 'America/Anchorage': 'AK', 'Pacific/Honolulu': 'HI'}.items()}


def local(s, u, st):
    """Meetup writes its times for London. Of other pages that say so nobody knows whether they mean it, so only the day stays, and nothing when even the day is in doubt."""
    m = re.match(r'(20\d\d-\d\d-\d\d)T(\d\d):(\d\d)(?::\d\d)?(?:\.\d+)?(?:Z|\+00:?00)$', s)
    if not m: return s
    if 'meetup.com' in u:
        z = next((z for z, w in MAIN.items() if st in w), None)
        return D.datetime.fromisoformat(f'{m[1]}T{m[2]}:{m[3]}+00:00').astimezone(zoneinfo.ZoneInfo(z)).strftime('%Y-%m-%dT%H:%M') if z else ''
    return '' if '00:00' < f'{m[2]}:{m[3]}' < '04:30' else m[1]


def rounds(x, st, ours):
    """The runs of every week in a calendar: [the day, the time, the place]. A calendar that nobody touched for a year and a half tells nothing."""
    o = []; code = 'MO TU WE TH FR SA SU'.split(); old = str(TODAY - D.timedelta(550)).replace('-', '')
    for e in re.sub(r'\r?\n[ \t]', '', x).split('BEGIN:VEVENT')[1:]:
        g = lambda k: ((re.search(r'^' + k + r'(?:;[^:\n]*)?:(.*)$', e, re.M) or ['', ''])[1]).strip()
        r, m = g('RRULE'), re.match(r'(\d{4})(\d\d)(\d\d)T(\d\d)(\d\d)\d\d(Z?)', g('DTSTART')); n = re.sub(r'\\(.)', r'\1', g('SUMMARY'))
        if not m or 'FREQ=WEEKLY' not in r or re.search(r'INTERVAL=(?!1\b)|COUNT=', r) or max(g('DTSTART')[:8], g('LAST-MODIFIED')[:8]) < old: continue
        u = re.search(r'UNTIL=(\d{8})', r)
        if u and u[1] < str(TODAY).replace('-', '') or not (ours or RUNS.search(n)) or re.search(r'meeting|cancel|closed|virtual|zoom|yoga|happy hour|trivia', n, re.I): continue
        t = D.datetime(*map(int, m.groups()[:5])); z = next((z for z, w in MAIN.items() if st in w), None); move = 0
        if m[6]:
            if not z: continue
            q = t.replace(tzinfo=D.timezone.utc).astimezone(zoneinfo.ZoneInfo(z)); move = q.date().toordinal() - t.date().toordinal(); t = q
        if not 4 <= t.hour <= 21: continue
        d = re.search(r'BYDAY=([A-Z,]+)', r); d = [code.index(y) for y in d[1].split(',') if y in code] if d and not move else [t.weekday()]
        p = SAFE(re.sub(r'\\(.)', r'\1', g('LOCATION'))).split(',')[0].strip()[:46]; p = '' if person(p) or NOTHING.search(p) or re.search(r'https?:|@|\b(?:tba|tbd|varies|online)\b', p, re.I) else p
        o += [[y, f'{t:%H:%M}', p] for y in d]
    return o


def both(a, b):
    """The runs that the pages say and the ones of the calendar, each once."""
    R = {(d, h): p for d, h, p in b}; R.update({(d, h): p or R.get((d, h), '') for d, h, p in a}); o = sorted([d, h, p] for (d, h), p in R.items()); return o if len(o) <= 14 else a


def coming(E, ours=True, st=''):
    """Up to 6 events of the next 90 days: the day, the time, the name, the place and the page. The site shows the first 3."""
    o = {}
    for s, n, p, u in E:
        s = local(s, u, st)
        d = re.match(r'(20\d\d)-(\d\d)-(\d\d)(?:[T ](\d\d):(\d\d))?', s); n = SAFE(re.sub(r'\s+', ' ', html.unescape(html.unescape(re.sub(r'<[^>]+>', ' ', n))))).strip(' -–|')
        if not d or not n: continue
        try: x = D.date(int(d[1]), int(d[2]), int(d[3]))
        except ValueError: continue
        if not TODAY <= x <= TODAY + D.timedelta(90) or re.search(r'virtual|zoom|webinar|board meeting|private|closed|cancel|^no\b|postponed', n, re.I): continue
        if not ours and not re.search(r'\b(run|runs|running|race|5k|10k|marathon|trail|jog|miler?s?)\b', n, re.I): continue
        p = SAFE(re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', p)))).strip(' ,'); p = p.split(',')[0][:60]; p = '' if person(p) or NOTHING.search(p) else p; hour = f'{d[4]}:{d[5]}' if d[4] else ''
        o.setdefault((str(x), n.lower()[:30]), [str(x), hour if '04:30' <= hour <= '21:30' else '', n[:80], p if p.lower() not in ('tba', 'tbd', 'online') else '', u if u.startswith('http') else ''])
    seen, out = {}, []
    for x in sorted(o.values()):   # The same weekly run is there once.
        if seen.setdefault(x[2].lower(), 0) < 1: out.append(x)
        seen[x[2].lower()] += 1
    return out[:6]


# How to take part, when the club says it in clear words. When it says both, nothing is said.
UP = re.compile(r"\b(?:just (?:show|turn|come) up|show up(?: and (?:run|have)|\W+that['’]s it)|show up, have fun|no (?:membership|registration|sign.?ups?|rsvp|commitment|reservations?)(?:,? (?:or|no) \w+)*(?: is| are)? (?:required|needed|necessary)|no (?:rsvp|sign.?ups?|registration)\b(?! link)|(?:no need|(?:don['’]t|do not|not) (?:have|need|required)) to (?:be an? (?:\w+ )?member|be a member|join|register|sign up|rsvp)|non-?members (?:are )?(?:always |also )?(?:welcome|may|can)|(?:runs?|club|group|workouts?|events?) (?:is|are) (?:always )?(?:free(?: of charge)? and )?open to (?:everyone|anyone|all|the public)|free and open to (?:everyone|anyone|all|the public)|open to all runners|drop.?ins? (?:are )?(?:always )?welcome|(?:everyone|anyone|all) (?:is|are) (?:always )?welcome to (?:join|run|come|attend|participate)|feel free to (?:come|join us|drop|stop|show)|(?:invited|welcome) to join (?:us|any|a |our)[^.]{0,40}\b(?:runs?|workouts?)|(?:no cost|free) to join|before you (?:decide to )?(?:formally )?join|try (?:a (?:run|workout)|us out))\b", re.I)
BEFORE = re.compile(r"\b(?:must be an? (?:\w+ ){0,2}member to (?:run|join|attend|participate|take part)|membership is required(?! for (?:the )?(?:race|discount))|members.only (?:group |weekly )?(?:runs?|workouts?)|(?:runs?|workouts?) (?:is|are) (?:for )?members.only|(?:register|sign up|rsvp|waiver\b[^.]{0,40}) (?:in advance|(?:before|prior to) (?:joining|running|your first|the run|you run|attending|coming))|(?:must|need to|required to|ask that you|please) (?:first )?(?:complete|sign|fill out|submit) (?:\w+ ){0,5}waiver\b[^.]{0,30}(?:before|prior)|rsvp as a guest|requir\w+ every participant)\b", re.I)


def how(t):
    """Said both, such as a waiver before the first run at a club that is open to all, it is the stricter one."""
    a, b = bool(UP.search(t)), bool(BEFORE.search(t))
    # No registration necessary, in these words, is the answer, also when a waiver is asked for before the first run. Only members is not.
    plain = re.search(r"\bno (?:membership|registration|sign.?ups?|rsvp)(?:,? (?:or|no) \w+)*(?: is| are)? (?:required|needed|necessary)", t, re.I) and not re.search(r"must be an? (?:\w+ ){0,2}member|membership is required|members.only", t, re.I)
    return 'up' if plain else 'first' if b else 'up' if a else ''


ROLE = re.compile(r'^(?:info|contact(?:us)?|hello|hi|hey|runs?|running|run(?:ning)?club|club|admin|membership|members?|join|president|secretary|board|team|general|mail|e?mail|office|support|events?|community|social|races?|coach(?:es)?|training|customerservice|store|shop)\d*$', re.I)
PLAIN = {'club', 'clubs', 'running', 'runner', 'runners', 'group', 'crew', 'track', 'road', 'social', 'team', 'with', 'from', 'city', 'company', 'store', 'sports', 'community', 'brewing', 'brewery', 'fleet', 'feet'} | set('alabama alaska arizona arkansas california colorado connecticut delaware florida georgia hawaii idaho illinois indiana iowa kansas kentucky louisiana maine maryland massachusetts michigan minnesota mississippi missouri montana nebraska nevada hampshire jersey mexico york carolina dakota ohio oklahoma oregon pennsylvania rhode tennessee texas utah vermont virginia washington wisconsin wyoming north south east west'.split())
FREE = re.compile(r'^(?:gmail|googlemail|yahoo|outlook|hotmail|aol|icloud|comcast|protonmail|proton|msn|live)\.(?:com|net|me)$')


def like(x, name):
    """Whether a handle or the front of an address is the one of the club: a word of its name that is its own, or its first letters."""
    x = re.sub(r'[^a-z0-9]', '', x.lower()); W = re.findall(r'[a-z0-9]+', name.lower()); first = ''.join(w[0] for w in W)
    return any(len(w) >= 4 and w not in PLAIN and w in x for w in W) or len(first) >= 3 and x.startswith(first) or re.sub(r'[^a-z0-9]', '', name.lower()) == x


def private(a):
    """An address with the first name of somebody in it, at its start, as a part or at its end, or one that a calendar made up."""
    w = a.split('@')[0].lower(); names = FIRST.pattern[4:FIRST.pattern.index(')(?')].split('|')
    return any(FIRST.match(x) for x in re.split(r'[._\d-]+', w) if x) or bool(re.search(r'\d{8}', w)) or any(len(n) > 2 and w.endswith(n) and len(w) - len(n) <= 5 for n in names) or a == 'cowgill.trail@gmail.com'


def address(t, name, host):
    """The address that the club gives as its contact, never the one of a person."""
    t = html.unescape(U.unquote(t)); o = []
    for m in re.finditer(r'(?<![\w.+-])([\w.+-]{2,40})@((?:[\w-]+\.)+[a-z]{2,10})\b', t, re.I):
        a, d = m[1].lower(), m[2].lower(); own = host.replace('www.', '').endswith(d)
        if re.search(r'\.(?:png|jpe?g|gif|svg|webp|js|css)$', d) or re.search(r'example|domain\.com|sentry|wix|wixstudio|squarespace|godaddy|email\.com', d): continue
        if private(a + '@' + d) or not (own or FREE.match(d)): continue
        if ROLE.match(a) and own or like(a, name): o.append((0 if ROLE.match(a) else 1, a + '@' + d))
    return min(o)[1] if o else ''


NET = {'i': r'instagram\.com/([\w.]{2,30})', 'f': r'facebook\.com/((?:groups/)?[\w.-]{3,80})', 's': r'strava\.com/clubs/([\w-]{2,80})', 'x': r'(?://|\.)(?:twitter|x)\.com/@?(\w{2,15})'}


def nets(t, name, host):
    """The pages of the club on the platforms, as its own website links them. Two different ones of the same platform: nothing is said."""
    o = {}
    L = [html.unescape(x) for x in re.findall(r"""href=["']([^"']+)""", t)]
    for k, r in NET.items():
        S = {}
        for u in L:
            m = re.search(r, u, re.I)
            if m and not re.search(r'sharer|share\?|intent/|/plugins/', u) and not re.match(r'(?:p|reel|reels|explore|stories|accounts|share|sharer|sharer\.php|intent|home|i|search|hashtag|tr|plugins|dialog|events?|photos?|photo\.php|profile\.php|people|pages?|watch|login|groups|wix|wixstudio|squarespace|godaddy|wordpress\w*|facebook|instagram|twitter|shopify|weebly|duda|hugeinc|themeforest|elementor|webflow|runsignup|meetup|strava|youtube|linkedin|\d{1,6}\.\w+)$', m[1].rstrip('/'), re.I): S[m[1].lower()] = m[1].rstrip('/.')
        if len(S) > 1:   # Several, such as the town's or a sponsor's: the one with the name of the club.
            S = {a: b for a, b in S.items() if like(b.replace('groups/', ''), name) or like(b.replace('groups/', ''), host.replace('www.', '').split('.')[0])}
        if len(S) == 1:
            h = next(iter(S.values())); w = h.replace('groups/', '')
            o[k] = h   # The only one on the site of the club itself is the one of the club.
    return o


def others(raw, at):
    """[[words, address]]: links to the pages of other clubs, for the search for new ones."""
    me = (U.urlsplit(at).hostname or '').replace('www.', ''); o = {}
    for t in raw:
        for m in re.finditer(r'<a\b[^>]*href=["\'](https?://[^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
            u = html.unescape(m[1]).rstrip('/'); h = (U.urlsplit(u).hostname or '').replace('www.', ''); w = re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]+>', ' ', m[2]))).strip()
            if h and h != me and not CLOSED.search(h) and not re.search(r'runsignup|raceroster|eventbrite|youtube|linkedin|amazon|wikipedia|rrca|usatf|active\.com|ultrasignup', h) and 6 <= len(w) <= 50 and find.CLUB.search(w) and not find.NONE.search(w): o.setdefault(u, w)
    return [[w, u] for u, w in o.items()][:40]


def one(name, url, was, st='', alone=True, again=False):
    """d: the day it changed, w: how we know, m: the print of the page, n and s: how often it was different, e: events, t: how many lines are about run times, j: the page to join"""
    name = re.sub(r'\b(?:[A-Z]\.){2,}', lambda m: m[0].replace('.', ''), name)   # F.E.A.R. is fear in an address.
    if not may(url): return None
    kept = was if was and was.get('on', '').endswith(f' {VERSION}') else {}; C = []
    # What is found once stays: when the club runs, how to take part, where to join. Until then the whole site is read, once a week. Events and meeting places are read every day.
    deep = kept.get('whole', '') <= str(TODAY - D.timedelta(7 if not (kept.get('r') and kept.get('h')) else 30))
    at, t = get(url); h = U.urlsplit(at); host = h.hostname or ''
    if CLOSED.search(host): return None
    if GONE.search(t[:80000]) and not re.search(r'group runs?|weekly runs?|club runs?|all paces', t, re.I): raise Gone(at)
    full = lambda x: re.sub(r'[^a-z0-9]', '', re.sub(r'\b(?:the|inc|club)\b', '', x.lower()))
    home = (U.urlsplit(url).hostname or '').replace('www.', '').split('.')[0]; moved = U.urlsplit(url).path.strip('/') == '' and len(full(name)) > 5 and full(name) in home
    mine = moved or any(w in host.replace('-', '') for w in re.findall(r'[a-z0-9]{4,}', name.lower()) if w not in ('club', 'running', 'runners', 'group')) or h.path.strip('/') == ''
    article = re.search(r'property=["\']og:type["\'][^>]*content=["\']article', t, re.I)
    if not mine and article and not re.search(r'run|meetup|harrier|stride|athletic', host): return None   # A newspaper that writes about the club.
    # On RunSignup a club often has only its membership. Its own site is linked there, and says the rest.
    if re.search(r'(^|\.)runsignup\.com$', host) and not again:
        for m in re.finditer(r'<a\b[^>]*href=["\'](https?://[^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
            q = (U.urlsplit(m[1]).hostname or '').replace('www.', '')
            if not CLOSED.search(q) and not re.search(r'runsignup|ticketsignup|givesignup|google|apple|race|cloudfront', q) and (like(q.split('.')[0], name) or len(full(name)) > 6 and full(name) in q or re.search(r'\bwebsite\b', re.sub(r'<[^>]+>', ' ', m[2]), re.I)):
                try: x = one(name, html.unescape(m[1]), was, st, alone, True)
                except Exception: x = None
                if x: x['j'] = x['j'] or (at.split('?')[0].rstrip('/') if 'Member' in at or '/Club/' in at else ''); return x
                break
    extra = []
    if re.search(r'(^|\.)runsignup\.com$', host):   # A club without a site of its own often has a page about its runs there.
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
            u = U.urljoin(at, html.unescape(m[1].strip())).rstrip('/'); q = U.urlsplit(u)
            if q.hostname == h.hostname and q.path.lower().startswith(h.path.rstrip('/').lower() + '/page/') and re.search(r'group.?runs?|weekly|schedule|\bruns?\b|workouts?|when|where|meet', re.sub(r'<[^>]+>', ' ', m[2]) + ' ' + q.path.rsplit('/', 1)[-1], re.I) and not re.search(r'result|standing|series|race|store|board|contact|volunteer|sponsor|partner', q.path, re.I) and u not in extra and len(extra) < 2: extra.append(u)
    # The site says itself that it is the one of the club: its name is the name of the whole site.
    sitename = re.search(r'property=["\']og:site_name["\'][^>]*content=["\']([^"\']+)', t, re.I); title0 = re.search(r'<title[^>]*>(.*?)</title>', t, re.S | re.I); title0 = full(html.unescape(title0[1])) if title0 else ''
    if not mine and not article and len(full(name)) > 7 and not re.search(r'runsignup|meetup|fleetfeet|patch|visit|chamber|city|gov$|news|times|herald|journal|gazette|tribune|post\b|magazine|wiki', host) and (sitename and full(html.unescape(sitename[1])) == full(name) or title0 and (title0.endswith(full(name)) or title0.startswith(full(name))) and h.path.strip('/').count('/') < 2): mine = True
    if not mine and not re.search(r'/20\d\d/|news|article|blog|story|best-|guide', h.path, re.I) and not re.search(r'runsignup|meetup|patch|visit|chamber|city|gov$', host) and any(w in h.path.lower() for w in re.findall(r'[a-z0-9]{4,}', name.lower()) if w not in PLAIN): mine = True   # A page of its own inside the site of somebody else.
    got = []
    for m in re.finditer(r'(?:article:modified_time|article:published_time|og:updated_time)["\'][^>]*content=["\']([^"\']+)|"date(?:Modified|Published)"\s*:\s*"([^"]+)|<time[^>]*datetime=["\']([^"\']+)', t, re.I): got.append((iso(next(filter(None, m.groups()))), 'page'))
    L = visible(t); text = ' '.join(L)
    if mine: got += [(x, 'text') for x in words(text) if x < TODAY]   # Many pages only print the day it is.
    E, join, said, raw, miss, doors = events(t, at), '', [text], [t], 0, {}; PG = [(at, L)]
    for u in extra:
        try:
            if may(u): a, x = get(u); K = visible(x); PG.append((a, K)); said.append(' '.join(K)); raw.append(x)
        except Exception: miss += 1
    extra = {a for a, _ in PG[1:]}; ours = bool(re.search(r'run|track|stride|pace|harrier|trail|mile|marathon|athletic', host + (h.path if not mine else ''), re.I)) and not re.search(r'brew|beer|tap|cafe|coffee', host, re.I)
    if mine:
        feed = re.search(r'<link[^>]*type=["\']application/(?:rss|atom)\+xml["\'][^>]*>', t, re.I); href = feed and re.search(r'href=["\']([^"\']+)', feed[0])
        if href:
            try:
                f = U.urljoin(at, html.unescape(href[1]))
                if may(f):
                    x = get(f, 400000)[1]; x = x[x.find('<item'):] if '<item' in x else x[x.find('<entry'):] if '<entry' in x else ''
                    for m in re.findall(r'<pubDate>([^<]+)', x)[:5]:
                        try: q = email.utils.parsedate_to_datetime(m).date(); got.append((q if OLD <= q <= TODAY else None, 'feed'))
                        except (TypeError, ValueError): pass
                    got += [(iso(m), 'feed') for m in re.findall(r'<(?:updated|published)>([^<]+)', x)[:5]]
            except Exception: pass
        if h.path.strip('/') == '':
            try:
                s = U.urljoin(at, '/sitemap.xml')
                if may(s):
                    M = [x for x in map(iso, re.findall(r'<lastmod>([^<]+)', get(s, 800000)[1])) if x]
                    if M and not (len(M) > 2 and min(M) == TODAY): got.append((max(M), 'sitemap'))   # Some write today behind everything.
            except Exception: pass
        # More pages of the same site: the runs and the calendar every day, and on a deep day also what it says about itself, for new runners, and how to join.
        more, cal = {}, []; first = U.urlsplit(url).path.rstrip('/'); base = h.path.rstrip('/') if h.path.rstrip('/').count('/') > 1 or first.count('/') > 1 and h.path.strip('/') else ''   # A club with a page inside a big site, such as a store: only what is under that page is about it.
        town = '|'.join(w for w in re.findall(r'[a-z]{5,}', name.lower()) if w not in PLAIN and w not in host and w not in ('ladies', 'women', 'woman', 'black', 'girls', 'brewing', 'trail', 'street', 'north', 'south', 'society'))   # The Chicago of a club that has a page for each of its towns.
        def look(b, t, down=0):
            for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)[^>]*>(.*?)</a>', t, re.S | re.I):
                u = U.urljoin(b, html.unescape(m[1].strip())).split('#')[0].rstrip('/'); w = re.sub(r'<[^>]+>|\s+', ' ', m[2]).strip().lower()[:60]; q = U.urlsplit(u)
                if re.search(r'\.ics(\?|$)|^webcal:', u): cal.append(re.sub('^webcal:', 'https:', u)); continue
                if q.scheme not in ('http', 'https') or re.search(r'\.(pdf|jpe?g|png|docx?|zip)$', q.path, re.I): continue
                sign = re.match(r'(?:\W*)(join|become|membership|memberships|member benefits|sign.?up|register|get involved|how to join|renew|waiver)\b', w) and not re.search(r'donat|volunteer|sponsor|newsletter|e-?mail|log.?in|sign.?in|race|5k|10k|half|marathon|strava|facebook|instagram|whatsapp|discord', w) and not re.search(r'/20\d\d-\d\d|fitting|appointment|[a-z]+-signup|/(?:signup|sign-up|register|login|account\S*)/?$|mentor|leader|volunteer|coach|pacer|ambassador|/race|marathon|half', u, re.I)
                same = (q.hostname or '').replace('www.', '') == host.replace('www.', '')
                if sign and (same or re.search(r'runsignup\.com/(?:club|memberorg)|heylo|redpodium|sportngin|sportsengine|hakuapp|memberplanet|wildapricot|clubexpress|docs\.google\.com/forms|forms\.gle|jotform|linktr\.ee|meetup\.com|clubrunner|teamsnap|raceroster\.com/memberships', u, re.I)): doors.setdefault(u, 1 if re.match(r'(?:\W*)(join|become|how to join|register|sign.?up)', w) else 2)
                elif re.search(r'runsignup\.com/(?:club|memberorg)/', u, re.I): doors.setdefault(u, 2)
                if not same or u == at.rstrip('/') or base and not q.path.startswith(base): continue
                k = w + ' ' + q.path.lower() + ' ' + re.sub(r'[-_/]+', ' ', q.path.lower())
                if re.search(r'partner|other.{0,3}(?:clubs|groups)|local.{0,3}(?:clubs|groups|runs)|resourc|sponsor|discount|results|donat|volunteer|log.?in|sign.?in|account|cart|product|/blog|/news|polic|terms|photo|gallery|picture|/shop|/collections|/products/(?!.*member)|shoes|footwear|apparel|audio|portal|/tag/|/category/|/author/|/wp-', k): continue
                r = 1 if town and re.search(r'\b(?:' + town + r')\b', k) else 1 if re.search(r'group.?runs?|club.?runs?|weekly|run schedule|schedule|when.{0,5}where|our runs|run with us|\bruns\b|running$|locations?\b|meet.?ups?\b|workouts?\b|practice|where we run|(?:mon|tues|wednes|thurs|fri|satur|sun)day', k) else 2 if re.search(r'\bevents?\b|calendar', k) else 3 if sign else 4 if re.search(r'\babout|faq|question|new (?:runner|member|here)|visitor|first.?time|beginner|get started|start here|\binfo|training|welcome|who we are|member|join|contact|programs?\b', k) else 8 if q.path.strip('/').count('/') < 1 and q.path.strip('/') else 9
                if down and r > 1: continue   # From a page about the runs also to each single run.
                if r < 9 and more.get(u, 9) > r: more[u] = r
        look(at, t)
        gcal = lambda x: [cal.append('https://calendar.google.com/calendar/ical/' + m[1] + '/public/basic.ics') for m in re.finditer(r'calendar\.google\.com/calendar/(?:u/\d/)?(?:embed|r)?\?[^"\']*?src=([^&"\']+)', html.unescape(x))]
        gcal(t); read = set(); most = 14 if deep else 6
        while len(read) < most:
            u = next((u for u in sorted(more, key=more.get) if u not in read and (deep or more[u] < 3)), None)
            if not u: break
            read.add(u)
            try:
                if not may(u): continue
                a, x = get(u); E += events(x, a); K = visible(x); said.append(' '.join(K)); raw.append(x); PG.append((a, K)); gcal(x); look(a, x, 1) if more[u] == 1 else None
                cal += [re.sub('^webcal:', 'https:', U.urljoin(a, html.unescape(c))) for c in re.findall(r'href=["\']((?:webcal:|https?:|/)[^"\']*\.ics[^"\']*)', x)[:1]]
            except Exception: miss += 1   # A page that did not answer: the whole site is tried again tomorrow, and what is known stays.
        join = min(doors, key=lambda u: (doors[u], 'renew' in u.lower(), len(u))) if doors else ''
        for c in list(dict.fromkeys(cal))[:3]:
            try:
                if may(c): x = get(c, 3000000)[1]; E += ics(x, at); C += rounds(x, st, ours)
            except Exception: pass
    got = [x for x in got if x[0]]; best = max(got) if got else (None, '')
    mark = hashlib.sha1(re.sub(r'[\d\W]+', ' ', text).lower().encode()).hexdigest()[:12]; n = seen = 0
    if was:
        n, seen = was['n'] if isinstance(was['n'], int) else 0, was['s'] + 1   # A sweep before January 2 wrote the name of an event here.
        if mark != was['m']:
            n += 1
            if not (seen >= 4 and n >= seen * .7): best = (TODAY, 'change')   # A page that is never the same twice tells nothing.
        elif was['w'] == 'change' and (not best[0] or was['d'] > str(best[0])): best = (D.date.fromisoformat(was['d']), 'change')
    # One town of a club that is in many, such as /new-york-ny: when its page says when it runs, the pages of the other towns are not read.
    alone_page = h.path.strip('/') and not re.search(r'run|event|schedule|calendar|about|home|index|join|where|training|club', h.path, re.I)
    own = moved or re.search(r'run|track|strid|harrier|trail|pace|hash|endur|athletic', host, re.I) or like(host.replace('www.', '').split('.')[0], name) and not re.search(r'brew|beer|pub|tap|cafe|coffee|bar\b', host); big = re.search(r'fleetfeet|meetup|runsignup|sites\.google', host); W = {}; X = []; DP = {}
    local_pages = [a for a, _ in PG if a != at and town and re.search(r'(?:' + town + r')', U.urlsplit(a).path.lower()) and re.search(r'run', a, re.I)] if mine else []
    for a, K in PG:
        say = ' '.join(K); paid = len(reader.PROGRAM.findall(say))
        if re.search(r'/(?:training|programs?|coaching)(?:/|$)', U.urlsplit(a).path, re.I) and paid >= 4 and paid > 2 * len(re.findall(r'group runs?|club runs?|weekly runs?|free', say, re.I)): continue   # The page of a program that one pays for, and not of runs for all.
        if local_pages and a != at and a not in local_pages and re.search(r'/(?:group-?runs?|run-?clubs?|locations?|runs)(?:/|$)', U.urlsplit(a).path, re.I): continue
        path = U.urlsplit(a).path
        if not mine and a != at and a not in extra or a != at and (re.search(r'race-|races\b|marathon|[-/]?\d+k\b|\d+k?program|trainingprogram|training-program|youth|kids|/xc\b|cross-?country|coaching|couch', path, re.I) or alone_page and W): continue
        ctx = 2 if own and not big or re.search(r'run|workout', path, re.I) and mine else 1 if big or mine else 0
        x, y = reader.read(K, ctx, spot, SITE, TODAY)
        for d, v, p in x: W[d, v] = W.get((d, v)) or p
        X += y
        for d, part, p in reader.dayparts(K, ctx, spot, SITE):   # Saturday mornings: the day without the hour.
            if d not in DP or part and not DP[d][0]: DP[d] = [part, DP.get(d, ['', ''])[1] or p]
            elif p and not DP[d][1]: DP[d][1] = p
    # Runs that the page marks as events, three times on the same weekday at the same hour, are one of every week too.
    G = {}
    for z, title, p, u in E:
        m = re.match(r'(20\d\d-\d\d-\d\d)T(\d\d:\d\d)', local(z, u, st))
        if m and RUNS.search(title) and not re.search(r'race|marathon|5k|10k|festival|kids', title, re.I): G.setdefault((D.date.fromisoformat(m[1]).weekday(), m[2]), {})[m[1]] = p
    for k, v in G.items():
        if len(v) >= 3: W[k] = W.get(k) or spot(next(iter(v.values())).split(',')[0])
    E += [(d + ('T' + v if v else ''), n, p, at) for d, v, n, p in X if n]
    R = both([[d, v, p] for (d, v), p in sorted(W.items())], C) 
    # What is not on the site any more goes after two weeks, and at once when the site says so.
    sure = str(TODAY) if R else kept.get('sure', '')
    if not R and not re.search(r'no (?:weekly|regular|group) (?:runs?|events?)', ' '.join(said), re.I) and (miss or sure >= str(TODAY - D.timedelta(14))): R = kept.get('r', [])
    # A day stands without an hour only where no run with an hour stands on it. A page that did not answer keeps what was known.
    dp = [[d, v[0], v[1]] for d, v in sorted(DP.items()) if not any(x[0] == d for x in R)] or (kept.get('dp', []) if miss else [])
    return {'k': others(raw, at) or kept.get('k', []), 'whole': (str(TODAY) if not miss else '') if deep else kept.get('whole', ''), 'd': str(best[0]) if best[0] else '', 'w': best[1], 'm': mark, 'n': n, 's': seen, 'e': coming(E, ours, st), 'r': R, 'dp': dp, 'sure': sure, 't': len(W), 'a': kept.get('a') or (address(' '.join(raw), name, host) if mine and alone else ''), 'p': {**(nets(t, name, host) if mine and alone else {}), **kept.get('p', {})}, 'j': kept.get('j') or join, 'h': (how(' '.join(said)) if mine and deep and not miss else '') or kept.get('h') or (how(' '.join(said)) if mine else ''), 'u': at}


def shared(L, names):
    """A page that lists several clubs, such as the groups of a town by their days: {name: [the lines of this club, with the day that stands over them]}"""
    flat = lambda x: re.sub(r'[^a-z0-9]', '', x.lower().replace('&', 'and')); P = [flat(l) for l in L]; N = {n: flat(n) for n in names if len(flat(n)) > 5}; o = {}
    alone = lambda l: len(l) < 24 and re.fullmatch(r'\W*' + WEEK + r'\W*', l, re.I)
    for n, q in N.items():
        for i, p in enumerate(P):
            if q not in p or len(L[i]) > 600: continue
            head = [] if re.search(r'\b' + WEEK + r'\b', L[i], re.I) else [L[j] for j in range(i - 1, max(i - 40, -1), -1) if alone(L[j])][:1]
            block = [L[i]]; j = i + 1
            while j < len(L) and len(block) < 4 and len(L[j]) < 200 and not alone(L[j]) and not re.search(r'\b' + WEEK + r'\b', L[j], re.I) and not any(m in P[j] for m in N.values()): block.append(L[j]); j += 1
            o.setdefault(n, []).append(head + block)
    return o


def towns(rows):
    """The short names of the metros of the new clubs, such as Abilene."""
    N = {x[3]: re.split(r'--|-|/', x[0].rsplit(', ', 1)[0])[0] for x in (l.rstrip('\n').split('|') for l in open(os.path.join(HERE, '..', 'metros.txt'), encoding='utf8'))}
    return {x[3]: N[x[3]] for x in rows if x[3] in N}


def main():
    s = open(os.path.join(HERE, '..', 'run-clubs.html'), encoding='utf8').read(); C = json.loads(re.search(r'const D=(\{.*?\});\nconst I', s, re.S)[1])['clubs']
    try: state = json.load(open(os.path.join(OUT, 'state.json')))
    except Exception: state = {}
    # First the clubs that are not there yet. They come to the page with this sweep.
    try: found = json.load(open(os.path.join(OUT, 'found.json')))
    except Exception: found = {}
    at = {key(c[2], c[0]): [c[10], c[11]] for c in C}; at.update({k: [x[10], x[11]] for k, x in found.get('rows', {}).items()})
    if not MANY:
        try:
            with F.ThreadPoolExecutor(12) as P: C = C + find.new(C, found, [[*l, at[k]] for k, v in state.items() if k in at for l in v.get('k') or []], sys.modules[__name__], P)
        except Exception as e: print('The search for new clubs stopped:', repr(e)[:200]); C = C + list(found.get('rows', {}).values())
        # Fleet Feet has one site with a page for each store. What is known of them stands in tools/fleet.txt, and each night a tenth of the stores is asked again.
        try:
            import stores; W = find.World(); have = {key(c[2], c[0]) for c in C}; R = [stores.known(C, sys.modules[__name__])]
            if found.get('stores_on') != str(TODAY): found['stores_on'] = str(TODAY); R.append(stores.clubs(C, sys.modules[__name__], TODAY.toordinal() % 10))
            for web, more in R:
                for k, u in web.items():
                    if k in have: found.setdefault('web', {})[k] = {**found.get('web', {}).get(k, {}), 'w': u, 'on': str(TODAY)}
                for n, town, st, u in more:
                    a = W.at(town, st); k = key(st, n)
                    if a and k not in have: have.add(k); found['rows'][k] = [n, a[0], st, a[3], u, '', '', '', '', '', a[1], a[2], a[4], '']; C.append(found['rows'][k])
        except Exception as e: print('The stores did not answer:', repr(e)[:200])
        # The training programs of each store of Fleet Feet are what its running club does. Each store is asked about every five days, and what is known stays.
        try:
            P = found.setdefault('programs', {}); slug = lambda c: re.search(r'fleetfeet\.com/s/([\w-]+)', c[4] or found.get('web', {}).get(key(c[2], c[0]), {}).get('w', '') or '')
            S = sorted({slug(c)[1] for c in C if re.search(r'fleet ?feet', c[0], re.I) and slug(c)}); ask = [x for x in S if P.get(x, {}).get('on', '') < str(TODAY - D.timedelta(4))][:100]
            for x, L in stores.programs(ask, TODAY).items(): P[x] = {'on': str(TODAY), 'list': L}
            print(len(S), 'stores of Fleet Feet with a club,', len(ask), 'asked for their training programs,', sum(bool(v.get('list')) for v in P.values()), 'have some')
        except Exception as e: print('The training programs did not come:', repr(e)[:200])
        try: import search; search.lookup(C, found, sys.modules[__name__])
        except Exception as e: print('The lookup of websites stopped:', repr(e)[:200])
        json.dump(found, open(os.path.join(OUT, 'found.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    by = {}
    for c in C:
        if c[4] and not CLOSED.search((U.urlsplit(c[4]).hostname or '')) and not any(w in c[4].lower() for w in WRONG): by.setdefault(c[4].rstrip('/'), []).append(c)
    # A site with the clubs of several towns gives the address and the pages of all of them, and not the ones of this club.
    site = lambda u: (U.urlsplit(u).hostname or '').replace('www.', ''); hosts1 = {}
    for c in C: hosts1[site(c[4])] = hosts1.get(site(c[4]), 0) + 1
    todo = [(key(L[0][2], L[0][0]), L[0][0], u) for u, L in by.items() if len(L) == 1]   # A page that stands for several clubs says nothing about one.
    if MANY: todo = todo[::max(1, len(todo) // MANY)][:MANY]
    fail = {}
    try: bad = json.load(open(os.path.join(OUT, 'bad.json')))   # How many days in a row a website was not there: [days, the last one, the address]
    except Exception: bad = {}
    def missed(k, url, e):
        if getattr(e, 'code', 0) in (404, 410) or 'Name or service not known' in str(e) or 'No address associated' in str(e):
            b = bad.get(k); b = b if b and b[2] == url else [0, '', url]
            if b[1] != str(TODAY) or getattr(e, 'now', 0): bad[k] = [max(b[0] + (b[1] != str(TODAY)), 7 if getattr(e, 'now', 0) else 0), str(TODAY), url]
    def go(x):
        w = state.get(x[0])
        if w and w.get('on') == f'{TODAY} {VERSION}' and w.get('v') == x[2]: return x[0], w   # Read today already. So a new club is read at once, and the others rest until tomorrow.
        try: r = one(x[1], x[2], w if w and w.get('v') == x[2] else None, x[0][:2], hosts1[site(x[2])] == 1); bad.pop(x[0], None); return x[0], r and {**r, 'on': f'{TODAY} {VERSION}', 'v': x[2]}
        except Exception as e: missed(x[0], x[2], e); fail[type(e).__name__ + str(getattr(e, 'code', ''))] = fail.get(type(e).__name__ + str(getattr(e, 'code', '')), 0) + 1; return x[0], None if getattr(e, 'now', 0) else state.get(x[0])
    with F.ThreadPoolExecutor(24) as P: new = {k: v for k, v in P.map(go, todo) if isinstance(v, dict)}
    if not MANY and len(new) < len(todo) * .3: raise SystemExit(f'Only {len(new)} of {len(todo)} pages answered, so the old dates stay.')
    # A page that stands for several clubs: each club gets the lines that name it, with the day over them. The club whose name is the name of the site is read as the others are.
    more = 0
    for u, L in ([] if MANY else sorted(by.items())):
        if not 2 <= len(L) <= 40: continue
        try:
            if not may(u): continue
            at, t = get(u); K = visible(t); S = shared(K, [c[0] for c in L])
        except Exception as e: fail['shared ' + type(e).__name__] = fail.get('shared ' + type(e).__name__, 0) + 1; continue
        for c in L:
            k = key(c[2], c[0]); W, DP = {}, {}
            for block in S.get(c[0], []):
                for d, v, p in reader.read(block, 2, spot, SITE, TODAY)[0]: W[d, v] = W.get((d, v)) or p
                for d, part, p in reader.dayparts(block, 2, spot, SITE): DP.setdefault(d, [part, p])
            R = sorted([d, v, p] for (d, v), p in W.items())
            if not R and not DP or len(R) > 6: continue
            more += 1; new[k] = {'k': [], 'whole': str(TODAY), 'd': '', 'w': '', 'm': '', 'n': 0, 's': 0, 'e': [], 'r': R, 'dp': [[d, v[0], v[1]] for d, v in sorted(DP.items()) if not any(x[0] == d for x in R)], 'sure': str(TODAY), 't': len(R), 'a': '', 'p': {}, 'j': '', 'h': '', 'u': at, 'on': f'{TODAY} {VERSION}', 'v': u}
    print(more, 'clubs got their runs from a page that they share with others')
    names = {x[0] for x in todo}; json.dump({k: v for k, v in bad.items() if k in names}, open(os.path.join(OUT, 'bad.json'), 'w'), separators=(',', ':'))
    dated = {k: v['d'] for k, v in new.items() if v['d']}
    coming1 = {k: v['e'] for k, v in new.items() if v['e']}
    for c in C:   # What a store of Fleet Feet trains for, with the day it starts.
        m = re.search(r'fleetfeet\.com/s/([\w-]+)', c[4] or found.get('web', {}).get(key(c[2], c[0]), {}).get('w', '') or '')
        L = [e for e in found.get('programs', {}).get(m[1], {}).get('list', []) if e[0] >= str(TODAY)] if m and re.search(r'fleet ?feet', c[0], re.I) else []
        if L: k = key(c[2], c[0]); coming1[k] = sorted(L + [e for e in coming1.get(k, []) if not any(e[0] == x[0] and e[2].lower()[:20] == x[2].lower()[:20] for x in L)])[:8]
    json.dump(new, open(os.path.join(OUT, 'state.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    json.dump({'day': str(TODAY), 'new': list(found.get('rows', {}).values()), 'metros': towns(found.get('rows', {}).values()), 'clubs': dated, 'events': coming1, 'runs': {k: v['r'] for k, v in new.items() if v.get('r')}, 'days': {k: v['dp'] for k, v in new.items() if v.get('dp')}, 'join': {k: v['j'] for k, v in new.items() if v['j']}, 'mail': {k: v['a'] for k, v in new.items() if v.get('a') and not private(v['a'])}, 'web': {k: v['w'] for k, v in found.get('web', {}).items() if v.get('w')}, 'social': {**{k: {n: v[n] for n in 'ifs' if v.get(n)} for k, v in found.get('web', {}).items() if any(v.get(n) for n in 'ifs')}, **{k: {**{n: w for n, w in found.get('web', {}).get(k, {}).items() if n in ('i', 'f', 's')}, **v['p']} for k, v in new.items() if v.get('p')}}, 'how': {k: v['h'] for k, v in new.items() if v.get('h')}}, open(os.path.join(OUT, 'seen.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    how = {}
    for v in new.values(): how[v['w']] = how.get(v['w'], 0) + 1
    print(len(C), 'clubs,', len(todo), 'with a page of their own,', len(new), 'read,', len(dated), 'with a date', how, '| no answer:', fail)
    print('in the last 90 days:', sum(D.date.fromisoformat(d) > TODAY - D.timedelta(90) for d in dated.values()), '| older than a year:', sum(D.date.fromisoformat(d) < TODAY - D.timedelta(365) for d in dated.values()))
    print('with coming events:', sum(bool(v['e']) for v in new.values()), '| with lines about run times:', sum(bool(v['t']) for v in new.values()), '| with clear run times:', sum(bool(v.get('r')) for v in new.values()), '| with a day and no hour:', sum(bool(v.get('dp')) for v in new.values()), '| with a page to join:', sum(bool(v['j']) for v in new.values()), '| just show up:', sum(v.get('h') == 'up' for v in new.values()), '| emails:', sum(bool(v.get('a')) for v in new.values()), '| platforms:', sum(len(v.get('p') or {}) for v in new.values()), '| join first:', sum(v.get('h') == 'first' for v in new.values()))


if __name__ == '__main__': main()
