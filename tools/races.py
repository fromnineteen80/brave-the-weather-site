"""Reads the running races of the U.S. from RunSignup and writes them in our own form.
Usage: races.py out.json [sample.json]. The key comes from RUNSIGNUP_KEY and RUNSIGNUP_SECRET and is never printed."""
import datetime as D, gzip, html, itertools, json, os, re, sys, time, urllib.parse, urllib.request, zoneinfo

HERE = os.path.dirname(os.path.abspath(__file__))
API = 'https://api.runsignup.com/rest/races'
RUN = {'running_race', 'running_only', 'trail_race', 'race_walk', 'walking_only', 'ruck', 'obstacle_course', 'ultra', 'open_course_trail'}
ASK = ['running_race', 'ultra', 'trail_race', 'open_course_trail', 'running_only']   # RunSignup gives one kind at a time. A race with several kinds comes more than once and counts once.
TIMED = re.compile(r'\b(\d{1,2})[- ]?(?:hours?|hrs?)\b(?! (?:limit|cut))', re.I); LONG = re.compile(r'\bultra\b|backyard|last \w+ standing|\b(?:[6-9]|[1-9]\d) hours\b', re.I)
STATES = set('AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY'.split())
KNOWN = [(5, '5K'), (10, '10K'), (8, '8K'), (15, '15K'), (12, '12K'), (3, '3K'), (6, '6K'), (7, '7K'), (4, '4K'), (2, '2K'), (1, '1K'), (20, '20K'), (25, '25K'), (30, '30K'), (50, '50K'), (100, '100K'), (21.0975, 'Half marathon'), (42.195, 'Marathon')]
NOT = re.compile(r"\bvendors?\b|\bfolded\b|prior year|\bdefer\w*|\bhorse\w*|chariot|equestrian|\btest\b|sold ?out|invite.?only|\b(?:bike|bikes|bicycle|cyclist|cycling|mtb|e-?bike|duathlon|triathlon|aquabike|aquathlon|gran fondo|(?:double|metric|half) century)\b|interest list|wait(?:ing)?[- ]?list|\btiming\b|charity (?:bib|entr|spot)|\bbibs?\b|fundrais|not used|do not (?:use|register)|virtual|volunteer|donat|t-?shirt|merch|spectator|no shirt|\bseries\b|vip|sponsor|packet|parking|pasta|post.?race|anywhere|single day|week \d|challenge only|\bpass(?:es)?\b", re.I)
LESS = re.compile(r"youth|kid|child|student|under|toddler|teen|military|team|relay|senior|eco|group|and dog|buddy|tutu|stroller|early", re.I)

# What a race has for children. RunSignup has no field for it, so the name of the event tells, and its text may give the ages.
KIDS = re.compile(r"\bkid|kiddie|youth|\bchild|\bjunior|\bjr\b|toddler|\btots?\b|diaper|pee.?wee|elementary|middle school|\bk-[2-8]\b|\bboys\b|\bgirls\b(?! (on the run|run|race|weekend))|\bages? (?:[2-9]|1[0-4])\b(?! ?(?:\+|and (?:up|over|older)|& (?:up|over)))|\b(?:under|u) ?(?:[5-9]|1[0-8])\b|(?:[5-9]|1[0-8]) ?(?:and|&) under", re.I)
GROWN = re.compile(r"\badults?\b(?!.*(kid|child|youth))|(no|without|benefit\w*) (the )?(kids|children)\b|(?<!run )(?<!dash )(?<!walk )(?<!mile )for (the )?(kids|children)\b|masters|alumni|parents? only", re.I)
AGES = re.compile(r"\bages? ?:? ?(\d{1,2}) ?(?:-|–|to|through) ?(\d{1,2})\b|\b(\d{1,2}) ?(?:-|–|to) ?(\d{1,2}) (?:years?|yrs?)\b|\b(\d{1,2}) ?(?:and|&) (under|younger)|\bunder (\d{1,2})\b", re.I)

BARE = re.compile(r"(?<![\d/.])(\d{1,2}) ?[-–] ?(\d{1,2})(?![\d/.]| ?(?:k|km|mi|miles?|m|meters?|yards?|yds?|am|pm)\b)", re.I)


def ages(*texts):
    for s in texts:
        m = AGES.search(clean(s))
        if not m: continue
        a, b = (m[1], m[2]) if m[1] else (m[3], m[4]) if m[3] else (None, m[5] or str(int(m[7]) - 1))
        if int(b) <= 18 and (not a or int(a) < int(b)): return f'{a} to {b}' if a else f'{b} and under'
    m = BARE.search(clean(texts[0])) if KIDS.search(clean(texts[0])) and not re.search('grade|k-', clean(texts[0]), re.I) else None
    return f'{m[1]} to {m[2]}' if m and int(m[1]) < int(m[2]) <= 14 else ''



def kid(n, race, age):
    """The name of a children's event without what stands elsewhere: the race, the year, the ages, the sign-up words."""
    s = clean(n).replace('’', "'"); s = re.sub(r'\.{2,}|…', '', s)
    for w in {clean(race), title(race)}:
        if len(w) > 3 and len(s) > len(w) + 3: s = re.sub(r'^' + re.escape(w) + r'\s*[-–|:(]*\s*', '', s, flags=re.I)
    s = re.sub(r'\b20\d\d\b|\(?\b(chip|gun|clock|un|non-?)[- ]?timed\b\)?|\b(online |early |late |individual )?(registrations?|sign.?ups?|entry|entries)\b|\bwith (t-?)?shirt\b|\bfree\b(?!dom)|\bno (t-?)?shirt\b', ' ', s, flags=re.I)
    if age: s = re.sub(r"\(?\b(?:for )?(?:kids |children )?(?:ages? ?:? ?)?(?:\d{1,2} ?(?:-|–|to|through|and|&) ?(?:\d{1,2}|under|younger)|under \d{1,2})(?: ?(?:years?|yrs?)(?: olds?)?)?\b\)?", lambda m: ' ' if re.search(r'age|under|younger|year|yr|\(', m[0], re.I) or re.findall(r'\d+', m[0]) == re.findall(r'\d+', age) else m[0], s, flags=re.I)
    s = re.sub(r'\(\s*[-–,:]*\s*\)|\[\s*\]', ' ', s); s = re.sub(r'(\d+(?:\.\d+)?)\s?k\b', r'\1K', s, flags=re.I); s = re.sub(r'\b(kid|kids|youth|child|children|student|students)\s*/\s*', lambda m: m[1] + ' / ', s, flags=re.I)
    s = re.sub(r'\((youth|kids?|child|children|junior)\)', r'\1', s, flags=re.I); s = re.sub(r'\s*(powered|presented|sponsored) by .*$', '', s, flags=re.I); s = re.sub(r"\b(kid|child)['’]s\b", lambda m: 'Kids' if m[1][0].lower() == 'k' else "Children's", s, flags=re.I); s = re.sub(r'\s+', ' ', s).strip(' -–—|:,;/*.!')
    m = re.fullmatch(r'(.+?)\s*[-–—:]\s*(youth|kids|junior)', s, re.I); s = m[2] + ' ' + m[1] if m else s
    if s.count('(') != s.count(')'): s = re.sub(r'\s*\([^)]*$', '', s).replace(')', '')
    m = re.fullmatch(r'(.{1,14}?) (youth|kids?|child|junior)', s, re.I)
    if m and re.match(r'[\d.½¼/]', m[1]): s = m[2] + ' ' + m[1]
    if len(re.findall('[A-Z]', s)) > 4 and not re.search('[a-z]{2}', s): s = ' '.join(w if re.search(r'\d', w) else w.capitalize() for w in s.split())
    s = s[:1].upper() + s[1:]
    if len(s) > 44: s = s[:44].rsplit(' ', 1)[0].rstrip(' -–,(&')
    if s.lower() in ('kids', 'youth', 'junior', 'children'): s += ' race'
    return s if KIDS.search(s) or len(s) > 7 else ('Kids ' + s).strip() if s else 'Kids run'


def join(A):
    """Age groups that follow each other are one: 2 to 4 and 5 to 7 are 2 to 7. With a gap between them both stay."""
    R = sorted((0 if 'under' in a else int(re.match(r'\d+', a)[0]), int(re.findall(r'\d+', a)[-1])) for a in set(A) if a); o = []
    for a, b in R:
        if o and a <= o[-1][1] + 1: o[-1][1] = max(b, o[-1][1])
        else: o.append([a, b])
    return ', '.join(f'{b} and under' if a == 0 else f'{a} to {b}' for a, b in o)


def core(s):
    """What race it is, without who it is for: the girls and the boys of one dash are one race."""
    s = re.sub(r"\b(boys?|girls?|males?|females?|kids?'?|youth|children'?s?|juniors?|jr|grades?|race|run|event|and|the)\b|[^a-z0-9/.½¼ ]", ' ', s.lower()); return ' '.join(s.split())


def tidy(L):
    """The children's races of one day, as [name, start, price, ages, kilometers]. The same race at the same start and the same price is one line with all its ages.
    Another race, another start or another price is a line of its own."""
    G = {}
    for x in L: G.setdefault((core(x[0]), x[1], x[2], x[4]), []).append(x)
    out = []
    for g in G.values():
        N = sorted({x[0] for x in g}, key=len); name = N[0]
        if len(N) > 1 and re.search(r'\b(boys|girls)\b', ' '.join(N), re.I): name = re.sub(r'\s+', ' ', re.sub(r'\s*[-–]?\s*\b(boys|girls)\b\s*[-–]?', ' ', name, flags=re.I)).strip() or 'Kids race'; name = name if KIDS.search(name) else 'Kids ' + name
        out.append([name, g[0][1], g[0][2], join([x[3] for x in g]) if all(x[3] for x in g) else '', g[0][4]])
    far = {}
    for x in out: far.setdefault(x[0].lower(), set()).add(x[4])
    for x in out:   # Two with one name are told apart by their distance.
        if len(far[x[0].lower()]) > 1 and x[4] and not re.search(r'\d', x[0]): x[0] += ', ' + label(x[4], '', '')
    first = lambda x: int(re.search(r'\d+', x[3])[0]) if x[3] and 'under' not in x[3] else 0
    return [x[:4] for x in sorted(out, key=lambda x: (x[1] or '99', first(x), x[4] or 0, x[0], x[2] or 0))[:12]]


def plainly(n, what, race):
    """What makes one of two lines of the same distance different, such as Timed or Walk, from the name of the event."""
    s = kid(n, race, ''); s = re.sub(r'^Kids (?=\d)', '', s); return '' if s.lower() in (what.lower(), what.lower() + ' run', what.lower() + ' race', 'run') else s[:44]


ONSITE = re.compile(r"\b(?:race|event|same|walk)[- ]?(?:day|up)[- ](?:online |on-?site |in-?person )?(?:registration|sign-? ?ups?|entr(?:y|ies))\b|\bday[- ]of(?:[- ](?:race|event|the race|the event))?[- ](?:registration|sign-? ?ups?|entry)\b|\b(?:on-? ?site|in-? ?person|race morning|morning of) (?:registration|sign-? ?ups?)\b|\b(?:registration|register|sign-? ?ups?)\b[^.]{0,70}\b(?:race day|day of (?:the )?(?:race|event)|on-? ?site|in[- ]person|race morning|morning of the (?:race|event))\b", re.I)
NONE = re.compile(r"\b(?:no|not|without|won['’]t|isn['’]t|unavailable|cannot|can['’]t|online only|only online)\b", re.I)
ABOUT = re.compile(r"choose your|\bcloses?\b|refund|volunteer|sponsor|guarantee|t-?shirt|waiver|team captain|fundrais|donat|virtual|transfer|shuttle|parking|discount code|check[- ]in only|in[- ]person (?:events?|races?|5k|10k|and|participants?|runners?)|races in person|until the day|^contact\b|% off", re.I)
PACKET = re.compile(r"\b(?:packet|bib|race kit)s?[- ]?pick-? ?up\b|\bpick-? ?up (?:your )?(?:race )?(?:packet|bib)s?\b", re.I)
MONTHS = 'jan feb mar apr may jun jul aug sep oct nov dec'.split()
TIME = r"\d{1,2}(?::\d\d)?\s?(?:[ap]\.?m\b|noon)|\bnoon\b"


def fits(s, d):
    """Whether the dates in a sentence belong to the race of this day. Many pages still have the text of last year."""
    for y in re.findall(r'\b(20\d\d)\b', s):
        if int(y) not in (d.year, (d - D.timedelta(75)).year): return False
    L = [(MONTHS.index(m[1].lower()[:3]) + 1, int(m[2])) for m in re.finditer(r'\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})(?!\d|:)', s, re.I)] + [(int(m[1]), int(m[2])) for m in re.finditer(r'\b(\d{1,2})/(\d{1,2})(?:/\d{2,4})?\b', s)]
    for m, n in L:
        try: x = D.date(d.year, m, n)
        except ValueError: return False
        if x > d + D.timedelta(3): x = x.replace(year=d.year - 1, day=min(n, 28))
        if not d - D.timedelta(75) <= x <= d + D.timedelta(3): return False
    # The day of the week has to be right too: Friday, March 6 was last year.
    for m in re.finditer(r'\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\.?,? (?:the )?(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.? (\d{1,2})(?!\d|:)', s, re.I):
        k, n, y = MONTHS.index(m[2].lower()) + 1, int(m[3]), d.year
        if (k, n) > (d.month, d.day + 3): y -= 1
        try:
            if 'mon tue wed thu fri sat sun'.split()[D.date(y, k, n).weekday()] != m[1].lower(): return False
        except ValueError: return False
    return not re.search(r'/(\d\d)\b(?<=\d/\d\d)', s) or all(int(y) in (d.year % 100, (d - D.timedelta(75)).year % 100) for y in re.findall(r'\d{1,2}/\d{1,2}/(\d\d)\b', s))


def said(text):
    """The lines and sentences of the description, without addresses of mail and phone numbers."""
    t = re.sub(r'<(?:br|/p|/li|/h\d|/div|/tr)[^>]*>', '\n', text or '', flags=re.I); t = html.unescape(re.sub(r'<[^>]+>', ' ', t))
    o = []
    for l in t.split('\n'):
        for x in re.split(r'(?<=[.!?])(?<!\bSt\.)(?<!\bDr\.)(?<!\bMt\.)(?<!\bRd\.)(?<!\bFt\.)(?<!\bAve\.)(?<!\bMi\.)(?<!\bBlvd\.)(?<!\b[A-Z]\.)(?<!\b[ap]\.m\.)\s+(?=[A-Z*])', l):
            x = re.sub(r'\s+', ' ', x).strip(' *•·-–—~_|#'); x = re.sub(r'[^\x20-\x7e\u00a0-\u024f\u2010-\u2027]', '', x).strip(' *')
            if x: o.append(x)
    return o


plain = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())


def short(s, most=190):
    if re.search(r'@|\(?\b\d{3}\)?[-. ]\d{3}[-. ]\d{4}\b|https?:|www\.', s): return ''
    if s.isupper() or sum(c.isupper() for c in s) > len(s) * .5: s = re.sub(r'\b(Am|Pm)\b', lambda m: m[0].upper(), s.capitalize())
    return s if len(s) <= most else ''


def signup(S, d):
    """What the organizer says about signing up on the race day or in person, and about the packets: {"d": words, or "no"; "p": words}"""
    yes, no, pack = [], False, []
    for i, x in enumerate(S):
        head = len(x.split()) <= 8 and not re.search(r'\d', x); more = ''
        if head and i + 1 < len(S) and re.search(TIME, S[i + 1], re.I): more = S[i + 1]
        if ONSITE.search(x) and x.endswith('?') and i + 1 < len(S) and re.match(r'(?:yes|no)\b', S[i + 1], re.I) and fits(S[i + 1], d):   # A question and its answer.
            if S[i + 1][:1] in 'nN': no = True
            else: yes.append(short(S[i + 1]) if len(S[i + 1].split()) > 2 and short(S[i + 1]) else 'Yes, you can sign up on race day')
        if ONSITE.search(x) and not ABOUT.search(x):
            m = ONSITE.search(x)
            if NONE.search(x[max(0, m.start() - 45):m.end() + 45]): no = True
            elif fits(x + ' ' + more, d) and '?' not in x:
                s = short(x.rstrip(':') + (': ' + more if more else ''))
                if s and (re.search(r'\d', s) or len(s.split()) >= 5): yes.append(s)
        if PACKET.search(x) and not re.search(r'volunteer|refund|results', x, re.I):
            s = x if re.search(TIME, x, re.I) else (x.rstrip(':?') + ': ' + more if more else '')
            s = short(s) if s and fits(s, d) else ''
            # Saturday before the race, as a heading, belongs to the hours under it.
            top = S[i - 1] if i and len(S[i - 1].split()) <= 7 and re.search(r'\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|race day|day before)\b', S[i - 1], re.I) and not re.search(TIME, S[i - 1], re.I) else ''
            if s and top and not re.search(r'\b(?:(?:mon|tues|wednes|thurs|fri|satur|sun)day|race day|morning of|day before)\b', s, re.I) and fits(top, d): s = short(top.rstrip(':') + ': ' + s) or s
            if s and s not in yes: pack.append(s)
    o = {}
    if no and not yes: o['d'] = 'no'
    elif yes and not no: o['d'] = min(yes, key=lambda s: (not re.search(TIME, s, re.I), not re.search(r'\$', s)))
    pack = [re.sub(r'^(?:race )?packet pick-? ?up\s*[:–—-]+\s*', '', s, flags=re.I) for s in pack]; pack = [s[0].upper() + s[1:] for s in pack if s]
    pack = [s for i, s in enumerate(pack) if not any(i != j and plain(s) in plain(x) and (len(x) > len(s) or j < i) for j, x in enumerate(pack))]
    if pack: o['p'] = list(dict.fromkeys(pack))[:3]
    return o


def ask(page, kind='running_race'):
    q = {'format': 'json', 'results_per_page': 1000, 'page': page, 'events': 'T', 'event_type': kind, 'sort': 'date ASC', 'start_date': 'today'}
    head = {'User-Agent': 'BraveTheWeather/1.0 (+https://bravetheweather.com)'}
    if os.environ.get('RUNSIGNUP_KEY'):
        q['api_key'] = os.environ['RUNSIGNUP_KEY'].strip(); q['api_secret'] = os.environ['RUNSIGNUP_SECRET'].strip()
    for go in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + '?' + urllib.parse.urlencode(q), headers=head), timeout=120) as r: d = json.load(r)
            if 'error' in d: raise SystemExit('RunSignup said: ' + str(d['error'])[:200])
            return d.get('races', [])
        except (OSError, ValueError) as e:
            if go == 3: raise SystemExit('No answer from RunSignup: ' + type(e).__name__)
            time.sleep(15 * (go + 1))


def town(s):
    s = clean(s)
    if s.isupper() or s.islower(): s = s.title()
    return re.sub(r'\bMc([a-z])', lambda m: 'Mc' + m[1].upper(), s)


def when(s):
    try: return D.datetime.strptime(s, '%m/%d/%Y %H:%M')
    except (TypeError, ValueError): return None


def clean(s): return re.sub(r'\s+', ' ', html.unescape(re.sub(r'<[^>]*>', '', s or ''))).strip()


def title(s):
    s = clean(s)
    s = re.sub(r'^(the )?(20\d\d\s+|\d+(st|nd|rd|th) (annual|running of the)\s+)+', '', s, flags=re.I)
    s = re.sub(r'\s*[-–|:(]*\s*20\d\d\)?$', '', s)
    s = re.sub(r'\s+20\d\d(?=\s*[-–:|])', '', s)
    s = re.sub(r'\s*[-–|]*\s*(\(?(presented|powered|sponsored) by .*)$', '', s, flags=re.I)
    s = re.sub(r'\s*//\s*', ': ', s)
    if len(re.findall('[A-Z]', s)) > 3 and not re.search('[a-z]', s.replace('th', '').replace('k', '')):
        s = ' '.join(w if re.search(r'\d', w) or len(w) < 3 or w.strip(':,') in ('YMCA', 'USA', 'MLK', 'CTA') else w.capitalize() for w in s.split())
    s = re.sub(r'(\d+)\s?k\b', r'\1K', s, flags=re.I)
    s = re.sub(r'\s*/\s*', ' / ', s) if ' / ' in s else s
    return s.strip(' -–|:,!')[:90] or clean(s)


def kilo(d, name):
    """The distance in kilometers, from the field or from the name of the event."""
    def far(t):
        if not t: return None
        if re.search(r'half.?marathon|\bhalf\b(?! ?(?:mile|day|k\b))|13\.1|(?<![\d/])1/2 ?-?marathon|½ ?-?marathon', t, re.I): return 21.0975
        if re.search(r'(?<!\d/\d )(?<!\d/\d)(?<!quarter )(?<!mini )(?<!mini-)\bmarathon\b(?! relay)|26\.2', t, re.I) and not re.search('relay', t, re.I): return 42.195
        m = re.search(r'(?<![\d/.,])(\d+(?:\.\d+)?)\s?-?(k|km|kilometers?|miles?|milers?|mi|m|meters?|yards?)\b', t, re.I)
        if m:
            n, u = float(m[1]), m[2].lower()
            return n if u.startswith('k') else n * 1.609344 if u.startswith('mi') else n * .0009144 if u.startswith('y') else n / 1000
        return 1.609344 if re.search(r'\bone mile\b|\b1 mile', t, re.I) else None
    a, b = far(clean(d)), far(clean(name)); a = a if a and a <= 800 else None; b = b if b and b <= 800 else None
    # Some fields have a typing error. The name of the event, with one distance in it, is what people sign up for.
    w = clean(name); one = len(re.findall(r'\d+(?:\.\d+)?\s?-?(?:k|km|miles?|milers?|mi)\b|(?:half|1/2|½)[ -]?marathon|\bmarathon', w, re.I)) == 1 and b and b >= 1.5 and not re.search(r"\bhalf\b(?!.?marathon)|\d ?x ?\d|\band\b|&|\+|both|combo|bundle|plus|double|triple|ultra|level|qtr|quarter|day \w+|\d or \d|bike|swim|relay|kid|child|youth|under|loon|virtual", w, re.I)
    k = b if a and b and one else a or b
    # A marathon is 26.2 miles. Organizers write 26, 26.2, 26.22, 42K or what their trail measures, up to 27 miles and a half: it stays a marathon, and no ultra.
    return 42.195 if k and 41.4 <= k <= 44.3 and re.search(r'marathon|26\.2', clean(d) + ' ' + w, re.I) and not re.search(r'ultra|half|relay', w, re.I) or k and 41.8 <= k <= 42.6 else k


SEVERAL = re.compile(r"\bchallenge\b|\bcombo\b|\bdouble\b(?! marathon)|\btriple\b|\bboth\b|back.to.back|\bbundle\b|\btrifecta|\bhat.?trick|race and a half|\bdopey|\bgoofy|whole hog|\bloon|\b(?:two|three|2|3|4|5)[- ](?:day|race)s?\b|\ball (?:two|three|four|five|races)\b|\bgrand slam|\+|&|\bplus\b|\bseries\b|weekend|\band (?:the )?(?:5k|10k|half)", re.I)


def added(k, name, whole):
    """The longest single race in a challenge of several races, where RunSignup gives all kilometers added up: 5K, 10K, half and full are 48.6 miles, and nobody runs them in one go. None for a real distance."""
    if not k or k < 42.7 or k > 110 or any(abs(k - x) < .6 for x in (50, 80.47, 100)) or re.search(r'ultra|backyard|\b\d+ ?hours?\b|\bhr\b', name, re.I): return None
    if not SEVERAL.search(name) and re.search(r'\d ?(?:k\b|mi|miles?\b|miler\b)', name, re.I): return None
    own = {round(x, 1) for x in whole if x and 1.5 <= x <= 42.3}; P = sorted(own | ({5.0, 10.0, 21.1, 42.2} if SEVERAL.search(name) else set()), reverse=True)
    for n in range(2, 6):
        for c in itertools.combinations_with_replacement(P, n):
            if c[0] > 21 and abs(sum(c) - k) <= .45: return c[0]
    return None


def label(k, d, name):
    if k is None: return re.sub(r'\s*[-–|:(]*\s*(registration|sign.?up|entry|individual|adult)\)?$', '', clean(name), flags=re.I)[:40] or 'Race'
    mi = k / 1.609344
    if not re.search('mi', clean(d), re.I) or abs(mi - round(mi)) > .02:
        for n, t in KNOWN:
            if abs(k - n) <= n * .018: return t
    if k < 1: return f'{round(k * 1000)} meters' if not re.search('mi', clean(d), re.I) else f'{mi:.2g} miles'
    if re.search(r'\dk\b', clean(d), re.I) and not (abs(mi - round(mi)) < .01 and abs(k - round(k, 1)) > .004): return f'{k:g}K'
    t = f'{mi:.1f}'.rstrip('0').rstrip('.'); return t + (' mile' if t == '1' else ' miles')


def money(s):
    try: n = float(str(s).replace('$', '').replace(',', ''))
    except ValueError: return None
    return int(n) if n == int(n) else n


EAST = zoneinfo.ZoneInfo('America/New_York'); ZONE = {'E': 'America/New_York', 'C': 'America/Chicago', 'M': 'America/Denver', 'Z': 'America/Phoenix', 'P': 'America/Los_Angeles', 'A': 'America/Anchorage', 'D': 'America/Adak', 'H': 'Pacific/Honolulu'}


def there(t, zone):
    """The times of the registration are in Eastern time. This is the clock where the race is."""
    return t.replace(tzinfo=EAST).astimezone(zone).replace(tzinfo=None)


def day(t):
    """Until midnight, or an hour or two into the night, is the day before."""
    return (t - D.timedelta(hours=3)).date() if t.hour < 3 else t.date()


# A trail run: RunSignup says so, or the name of the event does. A paved rail trail is none.
PAVED = re.compile(r"(?:fully |entirely |all |mostly |100% |flat,? |95% |% )?\bpaved (?:and |,)?(?:\w+ )?(?:trails?|paths?|pathway|course|surface|route|roads?|rail|bike|multi|loop|greenway)|% paved|(?:trail|course|route|path) is (?:\w+ ){0,2}paved|rail.?trail|asphalt (?:trail|path|course)|greenway", re.I); DIRT = re.compile(r"single.?track|\bdirt (?:trail|path|road)|technical (?:trail|terrain)|rugged|\brocky\b|switchback|trail runn|trail shoes", re.I)
TRAIL = re.compile(r"\btrail (?:run|race|half|marathon|ultra|fest|challenge|series|running|runners|relay|classic|\d+ ?(?:k|m))|(?:\d ?k|miles?|marathon|ultra)\W{0,3}trail\b", re.I)


def together(rows):
    """A trail event on days in a row is one event on its first day. Each of its later races says on which day it starts."""
    o = []
    for r in rows:
        r = r + [0] * (20 - len(r)); w = o[-1] if o else None; end = max(r[1], (r[19] or {}).get('e', ''))
        if not w or D.date.fromisoformat(r[1]) - D.date.fromisoformat(max(w[20], w[21])) > D.timedelta(1): o.append(r + [end, r[1]]); continue
        w[12] += [e[:6] + [e[6] if len(e) > 6 else '', e[7] if len(e) > 7 else None, r[1]] for e in r[12]]
        if r[15]: w[15] = (w[15] or []) + [k[:4] + [r[1]] for k in r[15]]
        w[16] = int(bool(w[16] and r[16])); w[19] = {**(r[19] or {}), **(w[19] or {})}; w[20] = max(w[20], end); w[21] = r[1]
    for w in o:
        if w[20] > w[1]: w[19] = {**(w[19] or {}), 'e': w[20]}
        w[12].sort(key=lambda e: (-e[2], e[8] if len(e) > 8 else '', e[1], e[3] or 0)); w[12] = w[12][:24]; del w[20:]
        while len(w) > 15 and not w[-1]: w.pop()
    return o


def one(r, places, now, counties=(), cities={}):
    a = r.get('address') or {}; z = (a.get('zipcode') or '')[:5]; st = (a.get('state') or '').upper()
    if r.get('is_draft_race') == 'T' or r.get('is_private_race') == 'T' or a.get('country_code') not in ('US', None) or st not in STATES: return
    name = title(r.get('name'))
    if re.search(r"\b(?:season|race|series|annual|multi-?race) pass(?:es)?\b|coupon|gift (?:card|certificate)|sponsorships?\b|\bmemberships?\b|\btest(ing)?\b|eventtest|\bdemo$|volunteer|virtual|donation|healthy kids running|(?<!non )cancell?ed|postponed(?! to )", clean(r.get('name')), re.I) or not name: return
    at = places.get(z)
    if not at: return
    # A ZIP code with a typing error lies in another state. Then the town says where it is.
    if counties and at[3] >= 0 and counties[at[3]][0] != st:
        at = cities.get((town(a.get('city')).lower(), st)); z = ''
        if not at: return
    # The zone of the county, where the feed says another one that has another clock.
    zone = r.get('timezone') or ''
    try: tz = zoneinfo.ZoneInfo(zone)
    except Exception: tz, zone = None, ''
    if counties and at[3] >= 0:
        q = ZONE[counties[at[3]][1]]; Q = zoneinfo.ZoneInfo(q); x = D.datetime(2027, 7, 1); y = D.datetime(2027, 1, 1); same = tz and x.replace(tzinfo=tz).utcoffset() == x.replace(tzinfo=Q).utcoffset() and y.replace(tzinfo=tz).utcoffset() == y.replace(tzinfo=Q).utcoffset()
        if not same and (not tz or abs(x.replace(tzinfo=tz).utcoffset() - x.replace(tzinfo=Q).utcoffset()) > D.timedelta(hours=1)): zone, tz = q, Q   # An hour off may be a town on the other side of the line.
    if not tz: return
    last, dirt = {}, []; whole = [kilo(e.get('distance'), e.get('name')) for e in r.get('events') or []][:30]
    days, kids, trail = {}, {}, set(); words = said(r.get('description'))
    for e in r.get('events') or []:
        t = when(e.get('start_time')); n = clean(e.get('name'))
        if not t or t.date() < now.date() or (t - now).days > 550 or e.get('event_type') not in RUN | {'other'} or e.get('volunteer') == 'T' and not KIDS.search(n) or re.search(r'not (?:used )?for registration', clean(e.get('details')), re.I) or NOT.search(n) or re.search(r'^pacers?\b|\bpacers?$', n, re.I): continue
        if KIDS.search(n) and not GROWN.search(n): kids.setdefault(t.date(), []).append([kid(n, r.get('name'), ages(n, e.get('details'))), t.strftime('%H:%M') if (t.hour, t.minute) != (0, 0) else '', min((p for p in (money(x.get('race_fee')) for x in e.get('registration_periods') or [] if (when(x.get('registration_closes')) or now) >= now) if p is not None), default=None), ages(n, e.get('details')), round(kilo(e.get('distance'), n) or 0, 2)])
        if e.get('event_type') not in RUN: continue
        end = when(e.get('end_time')); long = (end - t).days if end else 0
        if long > 9 and min(abs(long - 365), abs(long - 730)) > 2: continue   # A training program, a season or a challenge at home: nobody meets on that day.
        if not (KIDS.search(n) and not GROWN.search(n)) and (e['event_type'] != 'ultra' or TRAIL.search(n)): dirt.append(e['event_type'] in ('trail_race', 'open_course_trail') or bool(TRAIL.search(n)))
        k = kilo(e.get('distance'), n); what = label(k, e.get('distance'), n); h = TIMED.search(n); top = added(k, n, whole)
        if (k or 0) > 250 and re.search(r'k', clean(e.get('distance')) + n, re.I) and max([x or 0 for x in whole if x != k] or [0]) < 43: k = None; what = label(k, '', n)   # 305 is the area code of Miami.
        # A race that goes on for a day or more, or a challenge over several days: it stands on the day it starts, and its card says until when.
        hr = int(h[1]) if h and 3 <= int(h[1]) <= 144 else 0; stop = t + D.timedelta(hours=hr) if hr else end if end and ((k or 0) > 42.7 or top) else None
        if stop and 1 <= (stop.date() - t.date()).days <= 9 and not re.search(r'volunteer|crew|pacer', n, re.I): last[t.date()] = max(last.get(t.date(), stop.date()), stop.date())
        if top: k = top; what = kid(n, r.get('name'), '').removeprefix('Kids ') if len(kid(n, r.get('name'), '')) < 44 else 'Challenge'; what = what if not re.fullmatch(r'[\d.]+ ?(?:K|miles?)?', what) else 'Challenge'
        # A race against the clock goes by its hours. What RunSignup calls an ultra and has no distance says so.
        if h and 3 <= int(h[1]) <= 72 and not re.search(r'\d ?(?:k|km|mi|miles?)\b|marathon|cut-?off|limit', n, re.I): what = h[1] + ' hours'; k = k if (k or 0) > 42.7 else 0
        if re.search(r'backyard|last .{2,12} standing', n + ' ' + ('' if re.search(r'\d ?(?:k|hour)|marathon|\bhalf\b', n, re.I) else clean(r.get('name'))), re.I) and (k or 0) < 42.7: k = 0; what = 'Backyard ultra' if re.search('backyard', n + clean(r.get('name')), re.I) else 'Last one standing'   # One loop, again and again.
        if e['event_type'] == 'ultra' and not k and not LONG.search(what) and not re.search('hour', what): what = (what + ' ultra').strip()
        if (re.search('relay', n, re.I) or re.search('relay', clean(r.get('name')), re.I) and re.search(r'team|captain|member|\bleg', n, re.I) and not re.search(r'solo|individual', n, re.I)) and 'relay' not in what.lower(): what += ' relay'
        group = bool(re.search(r'\bteams?\b', n, re.I)) and (('hour' in what) or (k or 0) > 42) and 'relay' not in what.lower()   # Twelve hours as a team is another race than alone.
        if group and 'team' not in what.lower(): what += ' team'
        if e['event_type'] in ('walking_only', 'race_walk') and 'walk' not in what.lower(): what = what.replace(' miles', ' mile') + ' walk'
        if e['event_type'] == 'ruck' and 'ruck' not in what.lower(): what = what.replace(' miles', ' mile') + ' ruck'
        P = sorted((p for p in ((when(x.get('registration_opens')), when(x.get('registration_closes')), money(x.get('race_fee'))) for x in e.get('registration_periods') or []) if p[1] and p[2] is not None), key=lambda p: p[1])
        late = [p for p in P if p[1] > now]; price = until = by = then = None
        if late:
            price = late[0][2]; by = day(there(late[-1][1], tz))
            if len(late) > 1 and late[1][2] > price: until = day(there(late[0][1], tz)); then = late[1][2]
        shut = there(late[-1][1], tz).strftime(' %H:%M') if late else ''
        if by and by > t.date(): by = t.date(); shut = ''
        row = [what, t.strftime('%H:%M') if (t.hour, t.minute) != (0, 0) else '', round(k, 2) if k else 0, price, str(until) if until else '', str(by) + shut if by else '']
        days.setdefault(t.date(), []).append((bool(LESS.search(n)) and not group and not re.search(r'relay', what, re.I) and not ((k or 0) > 42 and re.search(r'\bearly start', n, re.I)), row + [n, bool(KIDS.search(n) and not GROWN.search(n)), then]))
    # The name of the event or most of its races say trail. One short trail run does not make a marathon a trail race, and a paved path is a road.
    full, story = clean(r.get('name')), ' '.join(words); soft = bool(DIRT.search(story)); typed = any(e.get('event_type') in ('trail_race', 'open_course_trail') for e in r.get('events') or []); hard = bool(PAVED.search(story)) and not soft and not typed
    is_trail = sum(dirt) * 2 >= len(dirt) > 0 and any(dirt) and not hard or bool(TRAIL.search(full)) and not hard or bool(re.search(r'\btrails?\b(?! ?(?:of|mix|game))', full, re.I)) and not re.search('turkey trail|oregon trail', full, re.I) and soft or bool(re.search(r'single.?track', story, re.I)) and len(re.findall(r'\btrails?\b', story, re.I)) > 1 and not hard and not re.search(r'\broad (?:race|marathon)', story, re.I)
    trail = set(days) | set(kids) if is_trail else set()
    out = []
    for d, E in sorted(days.items())[:12]:
        # One line for each distance, and another one when it has another start or another price. What is only for some people (a team, a student) is there when nothing else is.
        mine = all(x[1][7] for x in E)   # Every event is for children. Otherwise theirs stand in their own part, and not here.
        if not mine: E = [x for x in E if not x[1][7]]
        by = {}
        for less, row in sorted(E, key=lambda x: (x[0], x[1][1] or '99', x[1][3] or 0)): by.setdefault(row[0], []).append((less, row))
        rows = []
        for what, G in by.items():
            G = [x for x in G if x[0] == G[0][0]]; U = {}
            for _, row in G: U.setdefault((row[1], row[3]), row)
            U = list(U.values())
            if len(U) > 4: U = U[:1]   # Waves and corrals: the first start stands for all.
            T = [plainly(u[6], what, r.get('name')) for u in U]
            for u, s in zip(U, T): s = s if len(U) > 1 and s and T.count(s) == 1 else ''; rows.append(u[:6] + ([s, u[8]] if u[8] is not None else [s] if s else []))
        if any(x[2] >= 1.5 for x in rows): rows = [x for x in rows if not 0 < x[2] < .5]
        ev = sorted(rows, key=lambda x: (-x[2], x[1], x[3] or 0))[:14]
        only = mine or bool(max(x[2] for x in ev) and max(x[2] for x in ev) < 1.5)  # Only a dash for children: in the list when someone looks for that.
        if only and d not in kids: continue
        street = clean(a.get('street')).rstrip(' ,')
        if re.search(r'^see |e-?mail|tbd|tba|virtual', street, re.I): street = re.sub(r'\s*\(.*?\)', '', street) if '(' in street else ''
        url = r.get('url') or ''
        web = (r.get('external_race_url') or '').strip(); web = web if re.match(r'https?://[\w-]+(\.[\w-]+)+(/\S*)?$', web) and 'runsignup.com' not in web and len(web) < 200 else ''
        fb = str(r.get('fb_page_id') or '').strip().lstrip('@').split('#')[0]; fb = fb if re.fullmatch(r'[\w.-]{4,80}', fb) and '.php' not in fb and not re.fullmatch(r'1(?=\w*[A-Z])[A-Za-z0-9]{9}', fb) and fb.lower() not in ('groups', 'events', 'people', 'pages', 'share') else ''
        reg = signup(words, d)
        if d in trail: reg['t'] = 1
        if d in last: reg['e'] = str(last[d])
        tail = [tidy(kids[d]) if d in kids else 0, int(bool(only)), web, fb, reg or 0]
        while tail and not tail[-1]: tail.pop()
        out.append([r['race_id'], str(d), name, town(a.get('city')), st, z, street[:70], at[0], at[1], zone, url.replace('https://runsignup.com', ''), int(r.get('is_registration_open') == 'T'), ev, at[2], at[3], *tail])
    return together(out) if trail else out


def main(out, sample=None):
    # A ZIP code with its place, its metro (the CBSA) and its county (the line in counties.txt).
    places = {z: (round(float(a), 3), round(float(b), 3), m, int(c) if c else -1) for z, a, b, m, c in (l.rstrip('\n').split('|') for l in open(os.path.join(HERE, 'zips.txt'), encoding='utf8'))}
    counties = [(x[0][-2:], x[4]) for x in (l.rstrip('\n').split('|') for l in open(os.path.join(HERE, '..', 'counties.txt'), encoding='utf8'))]
    cities = {}
    for l in open(os.path.join(HERE, '..', 'places.txt'), encoding='utf8'):
        x = l.rstrip('\n').split('|'); cities.setdefault((x[0][:-4].lower(), x[0][-2:]), (float(x[1]), float(x[2]), x[4], int(x[5])))
    now = D.datetime.now(EAST).replace(tzinfo=None); rows, seen = [], set()
    for kind in ASK[:1] if sample else ASK:
        for page in range(1, 61):
            R = json.load(open(sample))['races'] if sample else ask(page, kind)
            for r in R:
                r = r['race']
                if r['race_id'] in seen: continue
                seen.add(r['race_id']); rows += one(r, places, now, counties, cities) or []
            if sample or len(R) < 1000: break
            time.sleep(1)
    # What the stores of Fleet Feet have and RunSignup does not.
    if not sample:
        try: import stores; rows += stores.rows(rows, sys.modules[__name__])
        except Exception as e: print('The races of the stores did not come:', repr(e)[:200])
    # Some organizers open a new page each year or two at once. The same name on the same day in the same town is one race: the page with more in it stays, and then the newer one.
    best = {}
    for r in rows:
        k = (re.sub(r'[^a-z0-9]', '', r[2].lower()), r[1], r[4], r[3].lower()); o = best.get(k)
        if not o or (len(r[12]), r[11], int(r[0])) > (len(o[12]), o[11], int(o[0])): best[k] = r
    # Some have one page for the season and one for each race. The same day, the same place and the same races under almost the same name are one event: the page with more in it stays.
    spot, gone = {}, set()
    for r in best.values(): spot.setdefault((r[1], r[7], r[8]), []).append(r)
    bare = lambda s: set(re.findall(r'[a-z]{3,}|\d+', s.lower())) - {'the', 'run', 'race', 'trail', 'marathon', 'half', 'series', 'and', 'walk', 'annual', '5k', '10k'}
    for L in spot.values():
        L.sort(key=lambda r: (-len(r[12]), -r[11], -int(r[0])))
        for i, r in enumerate(L):
            for o in L[:i]:
                A, B = bare(r[2]), bare(o[2]); lines = lambda x: {(e[1], round(e[2], 1)) for e in x[12]}
                if id(o) not in gone and A and B and len(A & B) * 2 > min(len(A), len(B)) and lines(r) <= lines(o) and any(e[1] for e in r[12]): gone.add(id(r)); break
    best = {k: r for k, r in best.items() if id(r) not in gone}
    double = len(rows) - len(best); rows = list(best.values()); print(double, 'pages of the same race left out')
    rows.sort(key=lambda r: (r[1], r[12][0][1], r[2]))
    if not sample and len(rows) < 2000: raise SystemExit(f'Only {len(rows)} races, so the old list stays.')
    zones = sorted({r[9] for r in rows})
    for r in rows: r[9] = zones.index(r[9])
    text = json.dumps({'day': str(D.date.today()), 'token': os.environ.get('RUNSIGNUP_TOKEN', '').strip(), 'zones': zones, 'races': rows}, ensure_ascii=False, separators=(',', ':'))
    open(out, 'w', encoding='utf8').write(text)
    # Who has a place gets the races of the states around it at once, all of them, in small files. Who has none gets the next weeks first. The rest comes behind.
    def write(name, L): open(os.path.join(os.path.dirname(os.path.abspath(out)), name), 'w', encoding='utf8').write(json.dumps({'day': str(D.date.today()), 'token': os.environ.get('RUNSIGNUP_TOKEN', '').strip(), 'zones': zones, 'races': L}, ensure_ascii=False, separators=(',', ':')))
    last = str((now + D.timedelta(days=35)).date()); write('soon.json', [r for r in rows if r[1] <= last])
    for st in sorted(STATES): write(f'in-{st}.json', [r for r in rows if r[4] == st])
    print(sum(len(r) > 15 and bool(r[15]) for r in rows), 'with something for children,', sum(len(r) > 16 and bool(r[16]) for r in rows), 'only for them,', sum(len(r) > 17 and bool(r[17]) for r in rows), 'with a website,', sum(len(r) > 18 and bool(r[18]) for r in rows), 'with Facebook,', sum(len(r) > 19 and bool({'d', 'p'} & set(r[19] or {})) for r in rows), 'with words about race day or packets')
    print(len(seen), 'races read,', len(rows), 'race days written,', len(text) // 1024, 'KB,', len(gzip.compress(text.encode())) // 1024, 'KB on the way')


if __name__ == '__main__': main(*sys.argv[1:])
