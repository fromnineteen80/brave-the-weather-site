"""Reads the weekly runs of a club from the lines of its pages, as a person does: the day, then the time and the place in the same words or in the lines under it.
A line alone often says nothing (Tuesday / 6:00 PM / Wick Field), so a day and what stands under it, up to the next day, is one block."""
import collections, datetime as D, re

DAY = r'(?:mon|tues?|wed(?:nes)?|thu(?:rs?)?|fri|sat(?:ur)?|sun)(?:d?day)?s?'   # Also Tuesddays, which a club wrote.
DAYS = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
MONTH = r'(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?'
MON = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
DATED = re.compile(r'\b(?:(' + DAY + r')\.?,? +)?(' + MONTH + r') (\d{1,2})(?:st|nd|rd|th)?\b(?!:)(?:,? (20\d\d))?', re.I)
TIME = re.compile(r'(?<![\d:/$.])(\d{1,2})(?:[:.](\d\d))?\s?(?::\s?)?(?:(a|p)\.?\s?m?\b\.?(?!\w)|(noon)\b)|(?<![\d:/$.-])(\d{1,2}):(\d\d)(?![\d:])(?!\s?(?:[-–]\s?\d{1,2}:\d\d)?\s?(?:/ ?mi|per mi|min\b|minutes?\b|pace|mile))|\b(noon)\b', re.I)
RANGE = re.compile(r'(\d{1,2})(?::(\d\d))?\s?(?:([ap])\.?m?\.?)?\s?(?:-|–|—|to|until|till)\s?(\d{1,2})(?::(\d\d))?\s?([ap])\.?m?\b', re.I)
RUN = re.compile(r'\b(?:runs?|running|runners?|jog\w*|track|miles?|milers?|\d+k|pace[sd]?|trails?|tempo|speed\w*|intervals?|workouts?|walk\w*|hills?|loop|hash|laps?|route|strid\w+)\b', re.I)
SOFT = re.compile(r'\b(?:every|each|weekly|year.?round|all year|rain or shine)\b|\b(?:mon|tues|wednes|thurs|fri|satur|sun)days\b', re.I)
# What is no weekly run, whatever day stands next to it.
NOT = re.compile(r"\b(?:first|1st|second|2nd|third|3rd|fourth|4th|last) (?:and \w+ )?" + DAY + r"\b|\b(?:every other|alternat\w+|once a month|monthly|each month|of the month|of each month|cancel\w*|no longer|hiatus|suspended|discontinued|used to|paused|resum\w+ in|on hold|(?:start|begin|return|back)\w* (?:in|again in|up in) (?:spring|summer|fall|autumn|march|april|may|june|july|august|september|october)|until (?:the )?spring|virtual|trainer session|board meeting|committee|kids?|youth|children|toddlers?|camp|barre\d?|pilates|yoga|spin class|swim\w*|cycling|bike ride|trivia|karaoke|happy hour|open mic|bingo|brunch|customer service|store hours|hours of operation|office hours|closed|webinar|podcast|deadline|packet pick\w*|expo|early bird|price increase|sign.?ups? (?:open|close)s?|registration (?:opens|closes|ends))\b", re.I)
LESS = re.compile(r'\b(?:posted|registr\w*|check.?in|doors?|arriv\w*|announce\w*|sign.?in|warm.?ups?|stretch\w*|gather\w*|social hour|dinner|drinks?|after|ends?|finish\w*|until|parking|stragglers?|leave by|back by)\b', re.I)
MORE = re.compile(r'\b(?:runs? (?:begins?|starts?|leaves?|departs?|kicks? off)|start(?:s|ing)?(?: time)?|begins?|promptly|sharp|depart\w*|go|off)\b', re.I)
OTHERS = re.compile(r'\b(?:other|more|area|local|neighbou?r\w*|partner|affiliat\w+|nearby|community) (?:\w+ ){0,3}(?:clubs|groups|crews|group runs|runs|organi[sz]ations)\b|\b(?:clubs|groups|runs) (?:in the|around) (?:area|region|city|town)\b', re.I)   # From here on a page tells of other clubs.
ADATE = re.compile(r'\b\d{1,2}(?:st|nd|rd|th)? (?:of )?' + MONTH + r'(?!\w)|\b' + MONTH + r' \d{1,2}(?:st|nd|rd|th)?\b(?!:)|\b' + DAY + r'\.?,? ' + MONTH + r'$|\b\d{1,2}/\d{1,2}/\d{2,4}\b', re.I); SINCE = re.compile(r'\b(?:start(?:s|ing)?|begin(?:s|ning)?|since|from|through|until|updated|new)\b', re.I)
RACE = re.compile(r'\b(?:aid stations?|bibs?|race (?:morning|day|director|start)|start line|finish (?:line|area)|course map|chip.?timed|timing|packet|medals?|age group|entry fee|refunds?)\b', re.I)   # The page of a race and not of a club.
PROGRAM = re.compile(r'training programs?|program (?:schedule|includes?|fee|cost|details|dates)|\b\d{1,2}[- ]weeks?\b|\bcohort\b|coached (?:runs?|workouts?)|\$\d{2,3}\b|register (?:now|today|here)|registration', re.I)
WHY = {}   # For tests: the words behind each run.
SUMMER, WINTER = re.compile(r'\b(?:summers?|memorial day|june|july|august|hot months?|heat)\b', re.I), re.compile(r'\b(?:winters?|december|january|february|cold months?)\b', re.I)


def units(L):
    """The lines, and long ones sentence by sentence."""
    o = []; L = [re.sub(r'(\d{1,2}:\d\d)\s?(/|&|and|or|,)\s?(\d{1,2}:\d\d)\s?([ap])\.?m\b\.?', r'\1 \4m \2 \3 \4m', re.sub(r'\bnoon\b', lambda m: '12 pm', l, flags=re.I), flags=re.I) for l in L]
    for l in L:
        if len(l) < 70: o.append(l)
        else: o += [x for x in re.split(r'(?<=[.!?;])(?<![ap]\.m\.)(?<!\b[A-Z]\.)(?<!\b(?:Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\.)(?<!\bSept\.)(?<!\bSt\.)(?<!\bDr\.)(?<!\bMt\.)\s+(?=[A-Z0-9*•–-])|\s[|•●]\s', l) if x and x.strip()]
    return [x.strip(' \t•●*·') for x in o if x.strip(' \t•●*·')]


def times(s):
    """[(where it stands, minutes, the words near it)], with a. m. or p. m. taken from the words when the club left it out."""
    o = []; long = [(m.start(), m.end(), m) for m in RANGE.finditer(s)]; part = 'p' if re.search(r'evening|night|after work|tonight|p\.?m\b', s, re.I) else 'a' if re.search(r'morning|sunrise|dawn|a\.?m\b', s, re.I) else ''
    for m in TIME.finditer(s):
        if m[4] or m[7]: h, mi = 12, 0
        else:
            h, mi, x = int(m[1] or m[5]), int(m[2] or m[6] or 0), (m[3] or '').lower()
            if m[1] and not re.match(r'\d{1,2}(?:[:.]\d\d)?\s?(?::\s?)?(?:[ap]\.?\s?m\b|(?<=\d)[ap]\b)', m[0], re.I): continue
            r = next((r for a, b, r in long if a <= m.start() < b), None)
            if r and m.start() > r.start() and m.start() >= r.start(4): continue   # The end of a run, not its start.
            if not x and r: b, e = int(r[1]), int(r[4]); x = (r[3] or (r[6] if b % 12 <= e % 12 else {'a': 'p', 'p': 'a'}[r[6].lower()])).lower()
            if r:
                e = int(r[4]) % 12 * 60 + int(r[5] or 0) + (720 if r[6].lower() == 'p' else 0); b = h % 12 * 60 + mi + (720 if x == 'p' else 0)
                if not 0 < e - b <= 215: continue   # A shop is open all day.
            x = x or ('' if 13 <= h <= 21 else part)
            if not (x or 13 <= h <= 21) or h > 23 or mi > 59 or x and not 1 <= h <= 12: continue
            if x: h = h % 12 + (12 if x == 'p' else 0)
        if 4 * 60 <= h * 60 + mi <= 21 * 60 + 30: o.append((m.start(), h * 60 + mi, s[max(0, m.start() - 45):m.end() + 45], m[0].strip()))
    # 6:30 pm in front of 5:30-7:30 pm: a range without am or pm in its first half.
    for a, b, r in long:
        if not r[3] and not r[2] and not any(a <= p < b for p, *_ in o):
            x = r[6].lower(); b1, e1 = int(r[1]), int(r[4]); x = x if b1 % 12 <= e1 % 12 else {'a': 'p', 'p': 'a'}[x]; v = b1 % 12 * 60 + (720 if x == 'p' else 0); w = e1 % 12 * 60 + int(r[5] or 0) + (720 if r[6].lower() == 'p' else 0)
            if 1 <= b1 <= 12 and 0 < w - v <= 215 and 240 <= v <= 1290: o.append((a, v, s[max(0, a - 45):b + 45], s[a:b]))
    return sorted(o)


def days(s):
    """[(where it stands, the day)] of the weekdays that are not part of a date."""
    gone = [(m.start(), m.end()) for m in DATED.finditer(s)]; o = []
    for m in re.finditer(r'\b' + DAY + r'\b', s, re.I):
        w = m[0].lower()
        if any(a <= m.start() < b for a, b in gone) or w in ('sun', 'sat', 'wed', 'mon', 'suns', 'sats', 'weds') and not m[0][0].isupper(): continue
        o.append((m.start(), DAYS.index(w[:3]), m.end()))
    for m in re.finditer(r'\b(' + DAY + r')\.?\s?(?:-|–|—|to|through|thru)\s?(' + DAY + r')\b', s, re.I):   # Monday to Friday.
        a, b = DAYS.index(m[1].lower()[:3]), DAYS.index(m[2].lower()[:3]); o = [x for x in o if not m.start() <= x[0] < m.end()]
        if a < b: o += [(m.start(), d, m.end()) for d in range(a, b + 1)]
    return sorted(o)


def best(T, month):
    """The start among several times: not the one of the sign-in, and the one of this season."""
    def score(t):
        w = t[2]; noon = t[1] == 720 and re.search(r'posted|by noon|by 12 pm|call|phone|deadline', w, re.I)
        if noon: return -9
        near = w[max(0, len(w) // 2 - 32):len(w) // 2 + 32]
        # 7:00 am in the summer, 8:00 am in the winter: the season in the same breath counts.
        k = w.find(t[3]) if len(t) > 3 else -1; tail = re.split(r'[,;)]|\d{1,2}:\d\d', w[k + len(t[3]):])[0] if k >= 0 else ''
        if SUMMER.search(tail) or WINTER.search(tail): near = tail
        return (-9 if re.search(r'seasonal|\bcan (?:start|begin)|sometimes|may (?:start|begin)', w, re.I) else 0) + (-4 if LESS.search(near) else 0) + (3 if MORE.search(near) else 0) - (5 if SUMMER.search(near) and not 6 <= month <= 8 else 0) - (5 if WINTER.search(near) and not (month >= 11 or month <= 2) else 0)
    return max(T, key=lambda t: (score(t), -t[0])) if T else None


def places(B, spot, site):
    """The meeting place in the words of a block: behind a label, behind at, from or @, or alone on a line."""
    for x in B:
        for r in (r'\b(?:locations?|where|meeting (?:spot|point|place|location)|meet(?:ing)?(?: up)? (?:at|in|outside|behind|in front of)|starts? (?:at|from)|leav\w+ from|runs? from|based at|held at)\s*:?\s*(?:the |our )?(.+)', r'^(?:from|at|@|in) (?:the )?([A-Z].+)', r'(?:\bat|@|\bfrom|\boutside|\bbehind|\bin front of) (?:the )?([A-Z][^.]+)'):
            for m in re.finditer(r, x):
                p = spot(TIME.sub('', m[1]).strip(' ,-–at@')) if not days(m[1][:12]) else ''
                if p: return p
            m = re.search(r, x, re.I)
            if m and m[1][:1].isupper():
                p = spot(m[1])
                if p: return p
    for x in B[1:]:
        if len(x) < 75 and not RUN.search(re.sub(r'\b(?:trail\w*|track|running (?:co|store)\w*)\b', '', x, flags=re.I)) and not times(x):
            p = spot(x, False)
            if p: return p
    return ''


def read(L, context, spot, site, today=None):
    """context: 2 on a page about the runs of a running club, 1 on its other pages, 0 on the page of a shop or a brewery.
    Gives [[day, 'hh:mm', place]] and the dated runs [(date, 'hh:mm' or '', name, place)]."""
    today = today or D.date.today(); U = units(L); cut = next((i for i, u in enumerate(U) if i > 3 and len(u) < 90 and OTHERS.search(u) and not re.search(r'\b(?:our|join|all)\b', u, re.I)), None); U = U[:cut] if cut else U
    R, seen = {}, collections.defaultdict(list); hm = lambda v: f'{v // 60:02d}:{v % 60:02d}'; W = [days(u) for u in U]
    if len({m[0].lower() for u in U for m in RACE.finditer(u)}) >= 5: return [], []
    table = set()
    for i in range(len(U) - 20):
        if [U[i + k][:3].lower() for k in range(7)] in (['sun', *DAYS[:6]], DAYS) and max(len(U[i + k]) for k in range(7)) <= 9: table |= set(range(i, i + 7))
    hours = {i for i, u in enumerate(U) if W[i] and RANGE.search(u) and not times(u)}
    for i, u in enumerate(U):
        # A day with a date is one run. The same weekday and time on two dates or more is a weekly one.
        for m in DATED.finditer(u):
            try: d = D.date(int(m[4]) if m[4] else today.year + (1 if MON[m[2].lower()[:3]] < today.month - 6 else -1 if MON[m[2].lower()[:3]] > today.month + 6 else 0), MON[m[2].lower()[:3]], int(m[3]))
            except (ValueError, KeyError): continue
            if m[1] and DAYS.index(m[1].lower()[:3]) != d.weekday() or not today - D.timedelta(45) <= d <= today + D.timedelta(90): continue
            block = [u[m.end():]]; j = i + 1
            while j < len(U) and j <= i + 4 and not DATED.search(U[j]) and not W[j]: block.append(U[j]); j += 1
            T = next((t for t in (times(x) for x in block) if t), []); head = next((U[k] for k in (i - 1, i - 2) if k >= 0 and len(U[k]) > 4 and not DATED.search(U[k]) and not times(U[k])), '') if len(u) < 60 else u[:m.start()].strip(' ,:-–|') or (block[1] if len(block) > 1 else '')
            text = head + ' ' + ' '.join(block[:3])
            if NOT.search(text) or not RUN.search(text): continue
            seen[d.weekday(), best(T, today.month)[1] if T else None].append((d, head, places(block, spot, site)))
        if not W[i] or NOT.search(u) or i in hours or i in table or ADATE.search(u) and not SINCE.search(u[:ADATE.search(u).start()][-30:]): continue
        T = times(u); block = [u]; j = i + 1
        while j < len(U) and j <= i + 6 and not W[j] and (not DATED.search(U[j]) or times(U[j]) and (SUMMER.search(U[j]) or WINTER.search(U[j])) and re.search(r'summer|winter', U[j], re.I)): block.append(U[j]); j += 1
        pairs = []
        seg = {}
        if T and T[0][0] < W[i][0][0] and T[-1][0] < W[i][-1][0] and len(W[i]) > 1:   # 6 pm Tuesday and Thursday, 8 am Sunday: here each day has the time in front of it.
            pairs = [(d, max((t for t in T if t[0] < p), key=lambda t: t[0])) for p, d, e in W[i]]
        elif T:
            for n, (p, d, e) in enumerate(W[i]):   # Saturdays at 8, Sundays at 9: each day has the time behind it, up to the next one. Tuesdays and Thursdays at 6: both have it.
                nxt = W[i][n + 1][0] if n + 1 < len(W[i]) else 1e9; own = [t for t in T if p < t[0] < nxt]
                k = n
                while not own and k + 1 < len(W[i]) and re.fullmatch(r'[\s,/&+|-]*(?:(?:and|or|plus)[\s,]*)?(?:on )?', u[W[i][k][2]:W[i][k + 1][0]], re.I):   # Only commas and "and" between the days.
                    k += 1; to = W[i][k + 1][0] if k + 1 < len(W[i]) else 1e9; own = [t for t in T if W[i][k][0] < t[0] < to]
                joined = n and re.fullmatch(r'[\s,/&+|-]*(?:(?:and|or|plus)[\s,]*)?(?:on )?', u[W[i][n - 1][2]:p], re.I); own = own or [t for t in T if t[0] < p and n == 0] or (was if joined else []); was = own; t = best(own, today.month)
                if t: pairs.append((d, t)); seg[d] = u[p:int(min(nxt, len(u)))] if len(W[i]) > 1 and any(p < x[0] < nxt for x in T) else ''
                # 6:00 and 6:30 am: two groups.
                pairs += [(d, x) for x in own if t and x is not t and 15 < abs(x[1] - t[1]) < 240 and not LESS.search(x[2]) and re.fullmatch(r'[\s,/&]*(?:and|or|&|/)?[\s/]*', u[min(x[0], t[0]) + len((x if x[0] < t[0] else t)[3]):max(x[0], t[0])], re.I)]
                # 5:30 am and 6:30 pm on the same day are two runs.
                pairs += [(d, x) for x in own if t and abs(x[1] - t[1]) >= 240 and not LESS.search(x[2])]
        else:
            look = []
            for k, x in enumerate(block[1:], 1):
                if NOT.search(x) and not times(x): break
                for t in times(x):   # A time alone on its line gets its meaning from its neighbors.
                    near = x if len(x) > 14 else x + ' ' + (block[k + 1] if k + 1 < len(block) else ''); look.append((k * 1000 + t[0], t[1], near[:70] if len(x) <= 14 else t[2], t[3]))
                if look and k > look[0][0] // 1000 + 2: break
            t = best(look, today.month)
            if t and not NOT.search(t[2]): pairs = [(d, t) for _, d, _ in W[i]]
            elif i and len(U[i - 1]) < 60 and not W[i - 1] and times(U[i - 1]) and len(u) < 40: pairs = [(d, times(U[i - 1])[0]) for _, d, _ in W[i]]
        if not pairs: continue
        words = ' '.join(block[:5]); before = ' '.join(U[max(0, i - 2):i]) if len(u) < 30 else ''
        ok = RUN.search(u) and (context or SOFT.search(u)) or context == 2 or context == 1 and (RUN.search(words) or SOFT.search(u) and RUN.search(before + words)) or not context and SOFT.search(u) and re.search(r'\brun(?:s|ning|ners?)?\b', words, re.I)
        if not ok: continue
        if re.search(r'\b(?:committee|board meeting)\b', ' '.join(block[:3]), re.I): continue
        p = places(block[:5], spot, site)
        for d, t in pairs:
            k = (d, t[1]); R[k] = R.get(k) or places([seg[d]], spot, site) if seg.get(d) else R.get(k) or p; WHY.setdefault(k, ' | '.join(block)[:260])
    # A month as a table: seven days on top, then the numbers, and under a number what is on that day.
    for i in range(len(U) - 20):
        if [U[i + k][:3].lower() for k in range(7)] not in (['sun', *DAYS[:6]], DAYS) or max(len(U[i + k]) for k in range(7)) > 9: continue
        first = 6 if U[i][:3].lower() == 'sun' else 0; cell = -1; G = collections.defaultdict(list)
        for u in U[i + 7:i + 260]:
            if re.fullmatch(r'\d{1,2}', u): cell += 1; continue
            if cell < 0 or cell > 41: break
            t = times(u)
            if t and RUN.search(u) and not NOT.search(u) and not LESS.search(u): G[(first + cell) % 7, t[0][1]].append((cell, places([u], spot, site)))
        for k, X in G.items():
            if len({x[0] for x in X}) >= 2: WHY.setdefault(k, 'table'); R[k] = R.get(k) or next((x[1] for x in X if x[1]), '')
    for (w, v), X in seen.items():
        if v is not None and len({x[0] for x in X}) >= 3 and max(x[0] for x in X) >= today - D.timedelta(3) and not any(d == w and abs(t - v) <= 20 for d, t in R):
            P = collections.Counter(x[2] for x in X if x[2]).most_common(1); WHY[w, v] = 'dated ' + X[0][1]; R[w, v] = P[0][0] if P and P[0][1] * 2 >= len(X) else ''
    out = []
    for (d, v), p in sorted(R.items()):
        near = next((x for x in out if x[0] == d and abs(x[3] - v) <= 20), None)
        if near: near[2] = near[2] or p
        else: out.append([d, hm(v), p, v])
    return [x[:3] for x in out], [(str(x[0]), hm(v) if v is not None else '', x[1][:80], x[2]) for (w, v), X in seen.items() for x in X if x[0] >= today]


# A club that gives the day and no hour: Saturday mornings, every Tuesday, Wednesday Workouts.
PART = re.compile(r'\b(?:(mornings?|a\.m\b\.?|am\b|sunrise|dawn)|(afternoons?)|(evenings?|nights?|p\.m\b\.?|pm\b|after work|sunset))', re.I)
PAST = re.compile(r'\b(?:19|20)\d\ds?\b|\b(?:began|started|founded|ago|was|were|met|had|used to|last (?:week|month|year)|this (?:' + DAY + r')|next (?:' + DAY + r')|tomorrow|tonight|today)\b', re.I)
ASIDE = re.compile(r'\b(?:january|february|march|april|june|july|august|september|october|november|december)\b|\b(?:series|consecutive|highlights?|spotlight|recap|on your own|rest day|occasionally|sometimes|frequently|usually|most runs|alt\.? ?w(?:ee)?ks?|qualifications?|availability|attacker|results|photos?|races?|racing|volunteer\w*|sale|discount|hours)\b', re.I)
PAID = re.compile(r'(?P<a>training programs?)|(?P<b>program (?:schedule|includes?|fee|cost|details|dates))|(?P<c>\b\d{1,2}[- ]weeks?\b)|(?P<d>\bcohort\b)|(?P<e>coached (?:runs?|workouts?))|(?P<f>\$\d{2,3}\b)|(?P<g>training plans?)', re.I)
PERSON = re.compile(r"\b(?:I|I['’](?:m|ve|ll|d))\b|(?i:\b(?:me|my|she|he|her|his|him|if)\b)")   # Somebody tells of themselves, or of what may be.
RUNS2 = re.compile(r'\b(?:runs?|run/walks?|workouts?|track|trails?|jogs?|miles|hills?|intervals?|tempo|speed ?work|shakeout|5k)\b', re.I)
KIND = r'(?:long|trail|track|group|social|recovery|tempo|speed|easy|fun|morning|evening|night|community|club|weekly|beer|pub|coffee)'
AFTER = re.compile(r"^[\s'’]*(?:(?:mornings?|evenings?|nights?|afternoons?)\s+)?(?:" + KIND + r'\s+){0,2}(?:runs?|run/walks?|workouts?|track|trails?|miles|hills|intervals|5k|jog|shakeout)\b', re.I)
BEFORE = re.compile(r'\b(?:runs?|workouts?|track|trail|tempo|hills?|miles?)\s+$', re.I)
EVERY2 = re.compile(r'\b(?:every|each|weekly(?: on)?|(?:we|group|club) (?:run|runs|meet|meets)(?: (?:every|on|each))?|run with us (?:every|on)|runs? (?:are|is|happen|take place)(?: held)?(?: every| on| each)?)\s+(?:\w+\s+){0,2}$', re.I)
LIST = re.compile(r"^[\s'’]*(?:mornings?|evenings?|nights?|afternoons?)?[\s,/&+|-]*(?:(?:and|or|plus)[\s,]*)?(?:on |every )?$", re.I)
NOSPOT = re.compile(r'^(?:alternat|var(?:y|ies|ious)|rotat|tbd|tba|locations?\b|check|see|visit|follow|details|all|every|we|our|join|meet|time|route)', re.I)


def dayparts(L, context, spot, site):
    """[[day, 'morning' | 'afternoon' | 'evening' | '', place]] of a club that says on which days it runs and not at what hour. Only from its own pages."""
    if context < 1: return []
    U = units(L); cut = next((i for i, u in enumerate(U) if i > 3 and len(u) < 90 and OTHERS.search(u) and not re.search(r'\b(?:our|join|all)\b', u, re.I)), None); U = U[:cut] if cut else U
    if len({m[0].lower() for u in U for m in RACE.finditer(u)}) >= 5 or len({m.lastgroup for u in U for m in PAID.finditer(u)}) >= 3: return []   # The page of a race, or of a program that one pays for.
    R = {}
    for u in U:
        W = days(u)
        if not W or len(u) > 240 or times(u) or RANGE.search(u) or NOT.search(u) or ADATE.search(u) or DATED.search(u) or PAST.search(u) or RACE.search(u) or PROGRAM.search(u) or ASIDE.search(u) or PERSON.search(u): continue
        if len({d for _, d, _ in W}) > 4 or re.search(r'\b(' + DAY + r')\.?\s?(?:-|–|—|to|through|thru)\s?(' + DAY + r')\b', u, re.I): continue
        ok = []
        for p, d, e in W:
            word, after, before = u[p:e].lower(), u[e:e + 48], u[max(0, p - 44):p]; near = RUNS2.search(u[max(0, p - 36):p] + ' ' + RUNS2.sub(lambda m: m[0], after[:34]))
            half = PART.match(after.lstrip(" ,'’")); often = word.endswith('days') or bool(EVERY2.search(before))
            ok.append([d, half, bool(half and near or often and (near or half) or AFTER.match(after) or BEFORE.search(before)), p, e])
        # Tuesday, Thursday and Saturday mornings: what holds for one of a list holds for all of it.
        for n in range(len(ok) - 2, -1, -1):
            if LIST.match(u[ok[n][4]:ok[n + 1][3]]) and ok[n + 1][2]: ok[n][2] = True; ok[n][1] = ok[n][1] or ok[n + 1][1]
        for n in range(1, len(ok)):
            if LIST.match(u[ok[n - 1][4]:ok[n][3]]) and ok[n - 1][2]: ok[n][2] = True
        both = len(ok) == 1 and len({k for m in PART.finditer(u) for k in (1, 3) if m[k]}) > 1   # Mornings or evenings, by the season.
        where = ''
        if len(ok) == 1:
            tail = u[ok[0][4]:]; c = re.search(r':\s*(.+)$', tail) if len(u) < 110 else None
            for cand in ([c[1]] if c else []) + [m[1] for m in re.finditer(r'(?:\bat|@|\bfrom|\boutside) (?:the )?([A-Z][^.;,]+)', tail)]:
                q = spot(TIME.sub('', cand).strip(' ,-–')) if not NOSPOT.match(cand.strip()) else ''
                if q and not days(q): where = q; break
        for d, half, sure, p, e in ok:
            if not sure: continue
            part = '' if both or not half else 'morning' if half[1] else 'afternoon' if half[2] else 'evening'
            if d not in R or part and not R[d][0]: R[d] = [part, R.get(d, ['', ''])[1] or where]
            elif where and not R[d][1]: R[d][1] = where
            WHY.setdefault(('day', d), u[:200])
    return [[d, v[0], v[1]] for d, v in sorted(R.items())] if len(R) <= 5 else []
