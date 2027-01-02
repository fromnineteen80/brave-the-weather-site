"""The cleanup after each sweep. Nothing new is looked up here: it only takes out what is wrong, double or said twice, before the pages get it.
Usage: clean.py clubs <folder with seen.json> [seen.json of the last time]   or   clean.py races <folder with races.json> [races.json of the last time]
It decides everything by itself and needs nobody. report.json says what it did, for whoever wants to know."""
import collections, datetime as D, json, os, re, sys, urllib.parse as U

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); TODAY = str(D.date.today())
DONE, LOOK = collections.Counter(), []
RACE = re.compile(r'\b(race|marathon|half|\d+k|challenge|party|social|festival|new year|resolution|training|program)\b', re.I)
# A line that is no name of an event: it stops in the middle of a sentence, it is the run of every week, a list of results, or it tells about the club.
CUT = re.compile(r"\b(?:on|for|through|thru|until|till|from|with|the|at|of|to|in|and|or|a|an|by|our|is|are|was|will|be|this|that|as|(?-i:starts|begins))$", re.I)
HELD = re.compile(r"[,:]?\s+(?:will (?:be held|take place|be run)|takes place|is (?:being )?held)\b.*$", re.I)
TAIL = re.compile(r"\s+(?:(?:begins|starts|kicks off|returns|is|are|will (?:start|begin|be))\s*)?(?:on|at)?$", re.I)
EVENT = re.compile(r"\b(?:race|marathon|half|\d+(?:\.\d)?\s?k|\d+[- ]?mile(?:r|s)?|relay|ultra|triathlon|challenge|party|festival|banquet|ceremony|meeting|picnic|clinic|classic|series|training|program|session|(?:fun|trail|group|long|pub|beer|social|shakeout) runs?|run/walk)\b", re.I)
WEEKLY = re.compile(r'\bevery (?:mon|tues|wednes|thurs|fri|satur|sun)day\b|^weekly\b', re.I)
TOLD = re.compile(r"\b(?:will|are|is|was|were|has|have|had|we|we[’']re|you|your|it|it[’']s|can|must|should|they|there)\b|(?-i:\bI\b(?![’']))", re.I)
OPENS = re.compile(r"^(?:each|that|these|those|since|but|or|also|be sure|help us|following|for more|an optional|they|there|because|while|although|then|at)\b", re.I)
LISTED = re.compile(r'https?:|www\.|\b\d{1,2}:\d\d:\d\d\b|(?:\b\d+(?:\.\d)?\s?(?:m|k|mi)\b.*){5}', re.I)
NOISE = re.compile(r"^(?:see (?:the|dates|all|more|our|details|below|above)|more (?:info|information|details)|registration|talk|some|all\s+(?:\w+\s+)?(?:races|events|results|runs|dates|programs|photos)$|we (?:encourage|will|are|have|hope|invite|look|meet|can|need))\b|\b(?:photos?|results|gallery|newsletter|meeting minutes|recap|archives?)\b|\b(?:ran|finished|placed|congratulations|congrats)\b|\b1-2-3\b|\b\d(?:st|nd|rd|th) place\b|\bat (?:[\w-]+ )?pace\b|\ball paces\b|\d+m? recovery\b|\b(?:facebook|instagram|offer|discount|coupon)\b|^(?:mon|tue|wed|thu|fri|sat|sun)[a-z]*\.? \d{1,2}$|^\d+(?:\.\d+)? miles?$", re.I)
DATED = re.compile(r"^(?:(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s*)?(?:19|20)\d\d(?:\s+dates)?$", re.I)
SPOT = re.compile(r"\b(?:park|trailhead|brewery|brewing(?: co(?:mpany)?)?|taproom|high school|parking lot|pavilion|shelter)$", re.I)
DIST = re.compile(r"\b(?:\d+(?:\.\d+)?\s?(?:k|m|mi|miles?|milers?)|half|marathon|ultra)\b", re.I)
stale = lambda s: any(int(y) <= int(TODAY[:4]) - 2 for y in re.findall(r'\b(?:19|20)\d\d\b', s))
mins = lambda t: int(t[:2]) * 60 + int(t[3:])
plain = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
# A name without the words that half of all clubs have.
core = lambda s: ' '.join(re.sub(r"\b(?:the|run|running|runners?|club|group|crew|of|and)\b|[^a-z0-9 ]", ' ', s.lower().replace("'", '')).split())


def page():
    s = open(os.path.join(HERE, '..', 'run-clubs.html'), encoding='utf8').read(); return json.loads(re.search(r'const D=(\{.*?\});\nconst I', s, re.S)[1])


def place(p):
    """A meeting place, or nothing when it is a label, half a sentence or the name of a person."""
    from clubs import LABEL, NOTHING, person
    q = re.sub(r'\s+', ' ', LABEL.sub('', p or '')).strip(' ,.:;-–—·|'); q = '' if not 3 <= len(q) <= 60 or NOTHING.search(q) or person(q) or re.search(r'https?:|@|\b\d{3}[-. ]\d{4}\b', q) or re.fullmatch(r'(?i)var(?:ies|ious|y)|tbd|tba|location varies', q) else q
    DONE['places made right or taken out'] += q != (p or ''); return q


def runs(L):
    """Each run of the week once, in order, with a day and a time that can be."""
    o = []
    for d, t, p in sorted(L, key=lambda x: (x[0], x[1], not x[2])):
        if not (isinstance(d, int) and 0 <= d <= 6 and re.fullmatch(r'\d\d:\d\d', t) and 240 <= mins(t) <= 1320): DONE['runs at an impossible time'] += 1; continue
        p = place(p); near = next((x for x in o if x[0] == d and abs(mins(x[1]) - mins(t)) <= 15 and (not x[2] or not p or plain(x[2]) == plain(p))), None)
        if near: near[2] = near[2] or p; DONE['runs that stood there twice'] += 1
        else: o.append([d, t, p])
    return o if len(o) <= 12 else []


def daysof(L, R):
    """The days on which a club runs without saying the hour: each once, and not where a run with its hour stands."""
    o = {}
    for x in L:
        if not (isinstance(x, list) and len(x) == 3 and isinstance(x[0], int) and 0 <= x[0] <= 6 and x[1] in ('', 'morning', 'afternoon', 'evening')) or any(r[0] == x[0] for r in R): DONE['days without an hour that are wrong or have their hour'] += 1; continue
        o.setdefault(x[0], [x[0], x[1], place(x[2])])
    return sorted(o.values()) if len(o) <= 5 else []


def events(L, R):
    """What comes up, without what is over, what is there twice, and the run of every week, which stands above it already."""
    o, seen, P = [], set(), {}
    for day, t, name, p, url in sorted(L):
        try: d = D.date.fromisoformat(day)
        except ValueError: continue
        name = re.sub(r'^(?:sign up|register|join us) (?:for|at) (?:the |our )?', '', name.replace('\u200b', '').strip(), flags=re.I); short = HELD.sub('', name)
        name = (short if len(short) >= 8 else name).rstrip(' .,:;!-–—'); short = TAIL.sub('', name)
        if short != name and len(short) >= 8 and EVENT.search(short) and not TOLD.search(short) and not CUT.search(short): name = short
        name = re.sub(r'^(?:all day\s+|home\s*[»>]\s*(?:events\s*[»>]\s*)?)', '', name, flags=re.I); name = name[:1].upper() + name[1:]
        if CUT.search(name) or WEEKLY.search(name) or LISTED.search(name) or OPENS.search(name) or (len(name.split()) >= 9 and TOLD.search(name)): DONE['lines that are no event'] += 1; continue
        if NOISE.search(name) or DATED.search(name) or stale(name) or len(name.split()) < 2 or len(DIST.findall(name)) >= 6 or (SPOT.search(name) and not EVENT.search(name) and not re.search(r'\brun\b', name, re.I)): DONE['lines that are no event'] += 1; continue
        if re.search(r'^(?:price|cost|if|when|click|please|note|deadline|from|view|read more|see (?:dates|all|more|our)|here|calendar|results|starting at|learn|check|visit|follow|join|contact|buy|shop)\b|\$\d|→|\bhere$|garmin|points will', name, re.I) or len(name) < 4: DONE['lines that are no event'] += 1; continue
        k = (day, plain(name)[:24])
        if day < TODAY or k in seen: DONE['events that are over or double'] += 1; continue
        seen.add(k); p = place(p); w = next((x for x in R if x[0] == d.weekday() and (not t or abs(mins(x[1]) - mins(t)) <= 15)), None)
        if w and not RACE.search(name): P.setdefault((w[0], w[1]), []).append(p); DONE['weekly runs that were also an event'] += 1; continue
        o.append([day, t, re.sub(r'\s*[|–-]\s*$', '', name), '' if plain(p) in plain(name) else p, url if url.startswith('http') else ''])
    for x in R:   # Twice at the same place is where it meets. Once may be an exception.
        q = [p for p in P.get((x[0], x[1]), []) if p]
        if q and not x[2] and (q.count(max(q, key=q.count)) > 1 or len(P[x[0], x[1]]) == 1): x[2] = max(q, key=q.count)
    return o


def clubs(folder, old):
    from clubs import key, private
    f = os.path.join(folder, 'seen.json'); X = json.load(open(f, encoding='utf8')); P = page(); C = {key(c[2], c[0]): c for c in P['clubs'] + X.get('new', [])}
    for part in ('clubs', 'events', 'runs', 'days', 'join', 'mail', 'social', 'how'):
        L = X.setdefault(part, {}); gone = [k for k in L if k not in C]; DONE['entries of clubs that are no longer there'] += len(gone); [L.pop(k) for k in gone]
    for k in list(X['runs']):
        X['runs'][k] = runs(X['runs'][k]); town = plain(C[k][1])
        for x in X['runs'][k]:
            if plain(x[2]) in (town, town + C[k][2].lower()): x[2] = ''   # The town alone is no meeting place.
    for k in list(X['days']): X['days'][k] = daysof(X['days'][k], X['runs'].get(k, []))
    for k in list(X['events']): X['events'][k] = events(X['events'][k], X['runs'].get(k, []))
    # An address or a page that the sweep found for several clubs belongs to a chain, and not to one of them.
    many = collections.Counter(X['mail'].values()); H = collections.Counter((n, h.lower()) for s in X['social'].values() for n, h in s.items())
    for i, n in ((6, 'i'), (7, 'f'), (8, 's'), (9, 'x')):
        for k, c in C.items():
            if c[i] and X['social'].get(k, {}).get(n, '').lower() != c[i].lower(): H[n, c[i].lower()] += 1
    for k, m in list(X['mail'].items()):
        if many[m] > 1 or private(m): del X['mail'][k]; DONE['addresses taken out'] += 1
    for k, s in X['social'].items():
        for n in [n for n, h in s.items() if H[n, h.lower()] > 1]: del s[n]; DONE['platform links of several clubs'] += 1
    for k, u in list(X['join'].items()):
        if not u.startswith('http') or u.rstrip('/') == C[k][4].rstrip('/'): del X['join'][k]; DONE['join links that only repeat the website'] += 1
    for part in ('runs', 'days', 'events', 'social'): X[part] = {k: v for k, v in X[part].items() if v}
    # The same club twice: the same name but for the common words, in the same metro, with the same page. The one with less on it is hidden.
    G, hide = collections.defaultdict(list), {}
    for k, c in C.items(): G[core(c[0]), c[3]].append(k)
    links = lambda c: {(i, c[i].lower().rstrip('/')) for i in (4, 6, 7, 8, 9) if c[i]}
    for (name, _), L in G.items():
        L.sort(key=lambda k: -len(links(C[k])))
        for i, k in enumerate(L):
            for other in L[:i]:
                if other in hide or k in hide: continue
                if links(C[k]) & links(C[other]): hide[k] = other; DONE['clubs that are there twice'] += 1
                elif name and C[k][1] == C[other][1] and not links(C[k]) and links(C[other]): hide[k] = other; DONE['clubs that are there twice'] += 1   # Without any link it only repeats the other.
    BLOCK = {l.split('|')[0].strip() for l in open(os.path.join(HERE, 'not-clubs.txt'), encoding='utf8') if l.strip() and l[0] != '#'}
    for k in C:
        if k not in hide and plain(C[k][0]) in BLOCK and (k.endswith('austinstriders') or C[k] in X.get('new', [])): hide[k] = k; DONE['no clubs for adults'] += 1
    X['hide'] = sorted(hide); LOOK.extend(f'Hidden, because it is there twice: {C[a][0]}, as {C[b][0]}, {C[a][1]} {C[a][2]}' for a, b in hide.items())
    # A website that was gone for a week is not shown, and comes back by itself when it answers again.
    try: X['dead'] = sorted(k for k, b in json.load(open(os.path.join(folder, 'bad.json'))).items() if b[0] >= 7 and k in C and C[k][4].rstrip('/') == b[2].rstrip('/'))
    except Exception: X['dead'] = []
    # And the ones that somebody looked at and that are not the club's: a rental, a shop, a site that was sold.
    WRONG = {l.strip().lower() for l in open(os.path.join(HERE, 'gone-sites.txt'), encoding='utf8') if l.strip() and l[0] != '#'}
    X['dead'] = sorted(set(X['dead']) | {k for k, c in C.items() if c[4] and any(w in c[4].lower() for w in WRONG)})
    DONE['websites that are gone'] = len(X['dead'])
    # A bad day of the sweep must not empty the page: a part that lost more than 40% keeps what it had.
    try: O = json.load(open(old, encoding='utf8'))
    except Exception: O = {}
    for part in ('runs', 'days', 'join', 'mail', 'social', 'how'):
        a, b = len(O.get(part, {})), len(X[part])
        if O.get('clean') and a > 50 and b < a * .6: X[part] = {k: v for k, v in O[part].items() if k in C}; LOOK.append(f'The sweep found only {b} instead of {a} for "{part}", so the last ones stay')
    X['clean'] = 1; json.dump(X, open(f, 'w', encoding='utf8'), separators=(',', ':'), ensure_ascii=False)
    return {k: len(X[k]) for k in ('runs', 'days', 'events', 'join', 'mail', 'social', 'how')}


JUNK = re.compile(r'\b(vendor|booth|sponsor\w*|coupon|gift card|season pass|race pass|t-?shirt only|donat\w+|volunteer\w*|parking|test event)\b', re.I)


def races(folder, old):
    names = [f for f in os.listdir(folder) if re.fullmatch(r'(?:races|soon|in-[A-Z]{2})\.json', f)]; full = json.load(open(os.path.join(folder, 'races.json'), encoding='utf8')); bad = set(); B = {}
    def one(r, count):
        """False for what is no race. Else the race, with its wrong parts taken out."""
        if r[1] < TODAY or not r[2] or JUNK.search(r[2]): DONE['entries that are no race or over'] += count; return False
        E, seen = [], set()
        for e in r[12]:
            k = (e[0], e[1], e[3], *e[6:7], *e[8:9])
            if JUNK.search(e[0]) or k in seen: DONE['lines in a race that are junk or double'] += count; continue
            seen.add(k)
            if e[3] is not None and not 0 <= e[3] <= 2500: e[3] = None; e[4] = ''; DONE['impossible prices'] += count
            E.append(e)
        r[12] = E; return bool(E)
    for f in sorted(names, key=lambda f: f != 'races.json'):
        p = os.path.join(folder, f); d = full if f == 'races.json' else json.load(open(p, encoding='utf8')); first = f == 'races.json'
        d['races'] = [r for r in d['races'] if one(r, first)]
        if first:
            for r in d['races']: B.setdefault((plain(r[2])[:40], r[1], r[5]), []).append(r)
            for L in B.values():
                L.sort(key=lambda r: (-len(r[12]), -r[11], -int(r[0])))
                for r in L[1:]:
                    if plain(r[6])[:8] == plain(L[0][6])[:8] or not r[6]: bad.add((r[0], r[1])); DONE['races that are there twice'] += 1
        d['races'] = [r for r in d['races'] if (r[0], r[1]) not in bad]; json.dump(d, open(p, 'w', encoding='utf8'), separators=(',', ':'), ensure_ascii=False)
    try: was = len(json.load(open(old, encoding='utf8'))['races'])
    except Exception: was = 0
    if len(full['races']) < was * .6: raise SystemExit(f"Only {len(full['races'])} races instead of {was}, so the last list stays.")
    return {'races': len(full['races'])}


if __name__ == '__main__':
    what, folder = sys.argv[1:3]; old = sys.argv[3] if len(sys.argv) > 3 else ''; sys.argv = sys.argv[:1]
    n = {'clubs': clubs, 'races': races}[what](folder, old); R = {'day': TODAY, 'now': n, 'cleaned': {k: v for k, v in DONE.items() if v}, 'look': LOOK[:200]}
    json.dump(R, open(os.path.join(folder, 'report.json'), 'w', encoding='utf8'), indent=1, ensure_ascii=False); print(json.dumps(R, indent=1, ensure_ascii=False)[:6000])
