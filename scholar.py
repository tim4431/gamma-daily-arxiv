"""Google Scholar profiles of the followed people. Google keeps programs off its
search and lets them read single profiles (``robots.txt``). Each shows its
owner's latest papers and up to 20 colleagues with their profiles. So from the
profiles that are known, a walk along shared papers leads to the others.

What it learned is the ``graph``, kept for the next time:

- ``seen``: ``{profile: {name, about, photo, by}}``, where ``by`` has the
  profiles that list this one, and ``photo`` says whether there is one,
- ``read``: the profiles whose page was read, with the day,
- ``trails``: ``{name: {with, titles}}``, the colleagues of somebody whose
  profile is missing, with the number of papers they share, and their titles.
  ``names`` are the other names they sign with, ``weak`` is a page with some
  of the titles, and ``silent`` says that Wikidata didn't answer.

The times of this hour's pages and the end of Google's break are kept with it
(``recall``, ``pace``), as wall-clock times, so that a restart resets neither.
Each account has its own graph, so after a restart it knows its own pages."""

import re
import time
from collections import Counter, defaultdict, deque
from html.parser import HTMLParser
from itertools import chain
from math import ceil
from zlib import crc32

if __package__:
    from . import people
    from .ranking import _fold, _matches, _name, follows
else:
    import people
    from ranking import _fold, _matches, _name, follows

PROFILE = "https://scholar.google.com/citations?user="
PAGES, HOUR = 40, 3600   # pages an hour for this whole server. After a hundred in six minutes, Google refused every one
PACE = 5                 # seconds between two
STEP = 6                 # pages in one look, about half a minute
SHARED = 2               # papers with a colleague that prove who somebody is
CROWD = 30               # with more authors, a paper doesn't say who works together
_asked, _closed, _failed = deque(), [0.0], [0]   # the times of pages, the end of a break, and failures in a row


class _Profile(HTMLParser):
    """One profile page: whose it is, their latest papers and their colleagues."""

    TEXTS = {"gsc_prf_in": "name", "gsc_a_at": "title", "gsc_prf_il": "about", "gsc_rsb_a_ext": "place"}

    def __init__(self, raw):
        super().__init__()
        self.name = self.about = self.site = self._uid = ""
        self.photo, self.titles, self.others, self._part = False, [], {}, None
        self.feed(raw.decode(errors="replace"))
        self.close()

    def handle_starttag(self, tag, attrs):
        at = {key: value or "" for key, value in attrs}
        marks = [at.get("id", ""), *at.get("class", "").split()]
        if tag == "img":
            pictured = "_photo&" in at.get("data-src", at.get("src", ""))
            if "gsc_prf_pup-img" in marks:
                self.photo = pictured
            elif listed := re.fullmatch(rf"gsc_rsb-({people.SCHOLAR.pattern})-img", marks[0]):
                self._uid = listed[1]
                self.others[self._uid] = {"name": "", "about": "", "photo": pictured}
        elif self._part and self._part[0] == tag:
            self._part[2] += 1
        elif not self._part:
            href = at.get("href", "")
            part = next((self.TEXTS[mark] for mark in marks if mark in self.TEXTS), "")
            if self._uid and tag == "a" and href.startswith(f"/citations?user={self._uid}"):
                part = "colleague"
            if part:
                self._part = [tag, part, 0, []]
        if tag == "a" and self._part and self._part[1] == "about" and at.get("href", "").startswith("http"):
            self.site = self.site or at["href"]

    def handle_data(self, data):
        if self._part:
            self._part[3].append(data)

    def handle_endtag(self, tag):
        if not self._part or tag != self._part[0]:
            return
        if self._part[2]:
            self._part[2] -= 1
            return
        (_, part, _, texts), self._part = self._part, None
        text = " ".join("".join(texts).split())[:300]
        if part == "title":
            self.titles.append(text)
        elif part in ("name", "about"):
            setattr(self, part, getattr(self, part) or text)
        elif self._uid:
            person, key = self.others[self._uid], "name" if part == "colleague" else "about"
            person[key] = person[key] or text


def room():
    """How many pages Google may be asked for now, and else in how many seconds again."""
    now = time.time()
    while _asked and _asked[0] <= now - HOUR:
        _asked.popleft()
    if now < _closed[0]:
        return 0, ceil(_closed[0] - now)
    free = PAGES - len(_asked)
    # One page at a time would be no progress. So wait for a few.
    return max(0, free), 0 if free > 0 else ceil(_asked[min(STEP, len(_asked)) - 1] + HOUR - now)


def rest():
    """Google doesn't answer any more. Whoever goes on asking is shut out for longer, and so are the browsers next to them."""
    _closed[0] = time.time() + HOUR


def recall(kept):
    """Add the pages and the break that the stored graph knows, as another run of this server may have asked."""
    now = time.time()
    _closed[0] = max(_closed[0], kept.get("closed") or 0)
    times = sorted({*_asked, *(at for at in kept.get("asked") or () if at > now - HOUR)})
    _asked.clear()
    _asked.extend(times)


def pace():
    """What ``recall`` takes back."""
    room()
    return {"asked": list(_asked), "closed": _closed[0]}


def gone(exc):
    """Whether Google said that there is no such profile."""
    return getattr(exc.__cause__, "code", None) in (404, 410)


class Unusable(ValueError):
    """A page that isn't a profile, as Google's test for robots is."""


def refused(exc):
    """Whether Google turned the page down, by its answer or with a page that isn't a profile. A network that is
    down, an answer that broke off or paper lookups that are off in Gamma are no refusal, and start no break."""
    return isinstance(exc, Unusable) or getattr(exc.__cause__, "code", None) not in (None, 404, 410)


def read(uid, web):
    """The page of one profile, the latest papers first. An address with ``user=`` first is open to programs.
    Two refusals in a row, also of different callers, mean that Google refuses."""
    _asked.append(time.time())
    try:
        page = _Profile(web.read(f"{PROFILE}{uid}&hl=en&oe=utf8&sortby=pubdate&pagesize=100", "scholar.google.com", PACE))
        if not page.name:
            raise Unusable("Google Scholar gave no usable page.")
    except ValueError as exc:
        if refused(exc):
            _failed[0] += 1
            if _failed[0] >= 2:
                rest()
        elif gone(exc):
            _failed[0] = 0
        raise
    _failed[0] = 0
    return page


def _key(title):
    return crc32(re.sub(r"[\W_]+", "", _fold(title)).encode())


def trail(name, works, others=()):
    """What leads from somebody's papers to their profile. ``others`` are the other names they sign with, which are no colleagues."""
    # The 100 newest, as a profile page shows, and of them the 40 closest colleagues, an hour of Google's pages
    recent, own = [paper for paper, _ in works[:100]], [name, *others]
    shared = Counter(author for paper in recent if len(paper["authors"]) <= CROWD for author in dict.fromkeys(paper["authors"])
                     if not any(follows(one, author) or follows(author, one) for one in own))
    return {"with": dict(shared.most_common(40)), "titles": [_key(paper["title"]) for paper in recent], **({"names": list(others)} if others else {})}


def _called(name):
    """The name that tells somebody apart: Ignacio Cirac for J. Ignacio Cirac. None for A. B. Cirac, as initials fit too many."""
    parts = _name(name)
    parts = parts[1:] if len(parts) > 2 and len(parts[0]) == 1 < len(parts[1]) else parts
    return " ".join(parts) if parts and len(parts[0]) > 1 else ""


def _may_be(own, listed):
    """Whether a profile called ``listed`` can be of somebody who signs ``own``, as Ada M. Li and Ada Li are.
    J. Ignacio Cirac goes by Ignacio, since the J. alone would fit Jose Cirac too."""
    called = _called(own)
    return bool(called) and (follows(own, listed) or people._same(called, [listed]))


def _alike(own, listed):
    """The same name up to initials, as Ada M. Li for Ada Li, and Jianwei for Jian-Wei. Not Yu Chen for Yu-Ao Chen, who may be another."""
    full = lambda parts: "".join(part for part in parts[:-1] if len(part) > 1)
    one, two = _name(own), _name(listed)
    return one[-1:] == two[-1:] and full(one) == full(two) != "" and people._fits(own, listed)


def learn(graph, uid, name, about="", photo=None, by=""):
    """Somebody has this profile. ``by`` is the colleague whose page says so."""
    person = graph["seen"].setdefault(uid, {"name": name, "by": []})
    person.update({key: value for key, value in (("about", about[:200]), ("photo", photo)) if value not in ("", None)})
    if by and by not in person["by"]:
        person["by"].append(by)


def visit(uid, graph, web, day):
    """Read a page and keep what it says about its owner and the colleagues."""
    page = read(uid, web)
    graph["read"][uid] = day
    learn(graph, uid, page.name, page.about, page.photo)
    graph["seen"][uid] |= {"name": page.name, **({"site": page.site} if page.site else {})}
    for other, person in page.others.items():
        if person["name"]:
            learn(graph, other, **person, by=uid)
    return page


class Walk:
    """The way to the profiles of these ``names``. Each has a trail. ``own`` are the profiles that are known already,
    ``wrong`` the ones the reader said are somebody else's: ``{name: profiles}``."""

    def __init__(self, names, graph, own=(), wrong=None):
        self.graph, self.open, self.own, self.wrong = graph, list(names), own, wrong or {}
        # ``{name: profile}``, and ``{name: (profile, shared titles, titles)}``, which the trail keeps for the next step
        self.found = {}
        self.weak = {name: tuple(graph["trails"][name]["weak"]) for name in names if "weak" in graph["trails"][name]}
        # Each with the other names they sign with, as Christopher Monroe for Chris Monroe
        self.names = {name: [name, *graph["trails"][name].get("names", ())] for name in names}
        self.mates, self.called = defaultdict(list), defaultdict(list)
        self.lists, self.refused = defaultdict(set), set()   # profiles that a colleague's list proves, and pages Google didn't give now
        self.trouble, self.answered = None, False   # what kept the network from Google, and whether a page came
        for name in names:
            for surname in dict.fromkeys(_name(own)[-1:] for own in self.names[name]):
                self.called[surname].append(name)
            for mate, count in graph["trails"][name]["with"].items():
                self.mates[_name(mate)[-1:]].append((_name(mate), name, count))

    def shared(self, listed):
        """The recent papers of somebody called ``listed`` with each of those who are missing."""
        parts, papers = _name(listed), {}
        for mate, name, count in self.mates.get(parts[-1:], ()):
            if name in self.open and count > papers.get(name, 0) and (_matches(parts, mate) or _matches(mate, parts)):
                papers[name] = count
        return papers

    def maybe(self, uid):
        """Whose profile this can be by the name on it, under any of the names they sign with."""
        listed = self.graph["seen"][uid]["name"]
        return [name for name in self.called.get(_name(listed)[-1:], ()) if name in self.open
                and uid not in self.wrong.get(name, ()) and any(_may_be(own, listed) for own in self.names[name])]

    def settle(self, name, uid):
        self.found[name] = uid
        self.open.remove(name)

    def exact(self, name, uid):
        """The same given names as one of theirs, also when written together, as Jian-Wei and Jianwei."""
        listed = _name(self.graph["seen"][uid]["name"])
        return any(mine[-1:] == listed[-1:] and "".join(mine[:-1]) == "".join(listed[:-1]) for mine in map(_name, self.names[name]))

    def listed(self, profiles):
        """A colleague with shared papers lists them, which proves who it is when
        the name is theirs up to initials. A list with Y. Zhang or Zhang fits too
        many, and Yu Chen in one for Yu-Ao Chen can be another man, as can Yu-Ao
        Chen for Yu Chen. One with Yu-Ao Chen and Yu Chen proves only the one
        called so. Else their own pages tell."""
        seen = self.graph["seen"]
        for uid in profiles:
            parts = _name(seen[uid]["name"])
            if len(parts) < 2 or all(len(part) == 1 for part in parts[:-1]):
                continue
            for name in self.maybe(uid):
                if any(_alike(own, seen[uid]["name"]) for own in self.names[name]) and any(
                        self.shared(seen[by]["name"]).get(name, 0) >= SHARED for by in seen[uid]["by"] if by in seen):
                    self.lists[name].add(uid)
        exact = {name: [uid for uid in fits if self.exact(name, uid)] for name, fits in self.lists.items() if name in self.open}
        called = set(chain(*exact.values()))
        for name, same in exact.items():
            # Somebody's own name goes to them, not to another who could be called so.
            if len(same) == 1 or not same and len(self.lists[name]) == 1 and not self.lists[name] & called:
                self.settle(name, same[0] if same else next(iter(self.lists[name])))

    def compare(self, uid, titles):
        """Their own page has the same papers, which proves it too."""
        titles = set(map(_key, titles))
        for name in self.maybe(uid):
            signed = self.graph["trails"][name]["titles"]
            same = len(titles.intersection(signed))
            if same >= 3 and same >= 0.15 * len(signed) or same and same >= len(signed) / 2:
                self.settle(name, uid)
            elif same > self.weak.get(name, ("", 0))[1]:
                self.weak[name] = uid, same, len(signed)
                self.graph["trails"][name]["weak"] = list(self.weak[name])

    def next(self):
        """The page that says most about those who are missing, if any does."""
        best, most = None, SHARED - 1
        for uid, person in self.graph["seen"].items():
            if uid not in self.graph["read"] and uid not in self.refused:
                worth = 1000 if self.maybe(uid) else sum(self.shared(person["name"]).values())
                if worth > most:
                    best, most = uid, worth
        return best

    def unsure(self):
        """Somebody followed who may have no photo there, which only their page or a colleague's tells."""
        return next((uid for uid in self.own if uid not in self.graph["read"] and uid not in self.refused
                     and self.graph["seen"].get(uid, {}).get("photo") is None), None)

    def go(self, web, day, pages=STEP):
        """Look at what is known, then read some pages. A page that Google didn't give waits for the next step."""
        self.listed(list(self.graph["seen"]))
        for _ in range(pages):
            uid = (self.next() if self.open else None) or self.unsure()
            if not uid or not room()[0]:
                break
            try:
                page = visit(uid, self.graph, web, day)
            except ValueError as exc:
                if gone(exc):   # the profile was deleted
                    self.graph["read"][uid] = day
                elif refused(exc):
                    self.refused.add(uid)
                else:   # not Google's doing, and the next page would fare no better. This one waits
                    self.trouble = exc
                    break
                continue
            self.answered = True
            self.compare(uid, page.titles)
            self.listed([other for other in page.others if other in self.graph["seen"]])
        if self.refused and not self.answered:
            rest()


def _known(name, person, uid, seen):
    """Somebody whose profile turned up. What was known of them stays."""
    if person.get("state") == "check":
        # The reader need not choose any more. If one record alone claims a good part of these papers, it is theirs.
        # One of somebody who signs in another way is another person's.
        claiming = [one for one in person["options"] if (claims := one.get("claims", [0, 0]))[0] and claims[0] * 4 >= claims[1]
                    and not one.get("scholar") and "signed" not in one]
        one = next((one for one in person["options"] if one.get("scholar") == uid), claiming[0] if len(claiming) == 1 else {})
        person = {**person, **{key: value for key, value in one.items() if key not in ("claims", "papers", "signed")}, "state": "sure", "by": "scholar"}
    if person.get("state") != "reader" and not (person.get("orcid") or person.get("names")):
        described = people._described(name, {}, {"names": [seen["name"]], "about": seen.get("about", "")})
        if follows(seen["name"], name):   # Yu Chen on the profile of Yu-Ao Chen would make every Yu Chen's papers theirs
            described.pop("names", None)
        person = {**person, **described, "state": "sure", "by": "scholar"}
    # The reader may still choose another than the AI model did, which a profile of the name doesn't decide.
    return {**{key: value for key, value in person.items() if key not in ("partial", "sought") and (key != "options" or person.get("by") == "ai")}, "scholar": uid}


def wanted(name, person):
    """Whether to look for a profile. Someone without papers leaves no trail, and the reader may have said that it is nobody."""
    return bool(_name(name) and not person.get("scholar") and person.get("state") != "none"
                and (person.get("state") != "reader" or any(person.get(key) for key in ("orcid", "names", "site"))))


def _set_out(names, known, graph, web, categories, language):
    """Where the walk for a few names begins: their papers on arXiv, and which
    of them and of their colleagues Wikidata knows. ``{name: profile}`` for
    those whose ORCID number leads there at once."""
    spelled = {name: [name, *known.get(name, {}).get("names", [])] for name in names}
    signed, works = list(dict.fromkeys(chain(*spelled.values()))), {}
    for at in range(0, len(signed), people.BATCH):   # with all the other names, ten at a time keep arXiv's address short
        works |= people._works(signed[at:at + people.BATCH], web, categories)[0]
    for name, own in spelled.items():
        papers = {paper["id"]: (paper, doi) for other in own for paper, doi in works[other]}
        # The newest first. Numbers such as quant-ph/0612001 are older than any other.
        graph["trails"][name] = trail(name, [papers[key] for key in sorted(papers, key=lambda key: ("/" not in key, key), reverse=True)], own[1:])
    # A page read on the way to somebody else is to be read again for those it can be, by any of their names.
    wrong = {name: known.get(name, {}).get("not", ()) for name in names}
    surnames = defaultdict(list)
    for name, own in spelled.items():
        for one in own:
            surnames[_name(one)[-1:]].append((name, one))
    for uid in list(graph["read"]):
        listed = graph["seen"].get(uid, {}).get("name", "")
        if any(uid not in wrong[name] and _may_be(one, listed) for name, one in surnames.get(_name(listed)[-1:], ())):
            del graph["read"][uid]
    # The five closest colleagues of each keep the one request to Wikidata short. Their pages lead to the others
    mates = list(dict.fromkeys(chain(*(list(graph["trails"][name]["with"])[:5] for name in names))))
    numbers = {name: known[name]["orcid"] for name in names if known.get(name, {}).get("orcid")}
    signatures = dict.fromkeys(chain(*(people._signatures(name, works[name]) for name in names)))
    found = {}
    try:
        entities = people._wikidata(web, language, names=signatures, colleagues=mates, P496=list(dict.fromkeys(numbers.values())))
    except ValueError:
        for name in names:   # the colleagues who are known already may do, but a name without them isn't done
            graph["trails"][name]["silent"] = True
        return found
    asked = {*signatures, *mates}
    for entity in entities:
        if entity["scholar"] and entity["names"]:
            # By the name Wikidata knew. A followed one that fits can be another's, as Yu Chen is for Yu-Ao Chen's profile
            called = next((label for label in entity["names"] if label in asked), entity["names"][0])
            learn(graph, entity["scholar"], called)
            found.update((name, entity["scholar"]) for name, orcid in numbers.items() if orcid in entity["orcids"] and entity["scholar"] not in wrong[name])
    return found


def search(names, known, graph, web, categories, language, day):
    """One step for these names: ``({name: person}, names left, seconds to wait, why)``.
    ``why`` is ``google`` for Google's break, and ``arxiv`` when arXiv didn't answer."""
    names = [name for name in names if wanted(name, known.get(name, {}))]
    if not names:
        return {}, [], 0, ""
    for name, person in known.items():
        if person.get("scholar"):
            learn(graph, person["scholar"], person.get("name") or name)
    fresh, stalled = [name for name in names if name not in graph["trails"]][:people.BATCH], 0
    try:
        found = _set_out(fresh, known, graph, web, categories, language) if fresh else {}
    except ValueError as exc:   # arXiv didn't answer. These names wait for it without a trail, so nobody counts as sought
        if not getattr(exc, "wait", 0):
            raise
        found, stalled = {}, exc.wait
    own = [person["scholar"] for person in known.values() if person.get("scholar") and "photo" not in person]
    walk = Walk([name for name in names if name in graph["trails"] and name not in found], graph, own,
                {name: set(known.get(name, {}).get("not", ())) for name in names})
    walk.go(web, day, 0 if fresh else STEP)
    found |= walk.found
    ahead = any(name not in graph["trails"] for name in names)
    # A page that Google didn't give may be the one.
    lost = [] if ahead or walk.refused or walk.trouble or walk.next() else walk.open
    changed = {name: _known(name, known.get(name, {}), uid, graph["seen"][uid]) for name, uid in found.items()}
    if walk.trouble and not (walk.answered or changed):   # nothing came of this step, and the reader is to know why
        raise walk.trouble
    for name in lost:
        person = known.get(name, {})
        if graph["trails"][name].get("silent"):   # Wikidata may know the profile, so this isn't the end
            sought = {key: value for key, value in person.get("sought", {}).items() if key != "scholar"}
            changed[name] = {**{key: value for key, value in person.items() if key != "sought"}, **({"sought": sought} if sought else {}), "partial": True}
        else:
            changed[name] = {**{key: value for key, value in person.items() if key != "partial"}, "sought": {**person.get("sought", {}), "scholar": day}}
        if name in walk.weak and walk.weak[name][0] in graph["seen"] and person.get("state") not in ("sure", "reader"):
            uid, same, count = walk.weak[name]
            seen, options = graph["seen"][uid], person.get("options", [])
            # The same profile once, with the stronger of what says it is theirs
            there = next((one for one in options if one.get("scholar") == uid), {})
            claims = max(there.get("claims", [0, 0]), [same, count])
            changed[name] |= {"state": "check", "options": [*(one for one in options if one.get("scholar") != uid), {
                "name": seen["name"], "about": seen.get("about", ""), **there, "scholar": uid, "claims": claims}]}
    # Google shows a grey figure for those without a photo.
    for name, person in {**known, **changed}.items():
        if "photo" not in person and graph["seen"].get(person.get("scholar"), {}).get("photo") is False:
            changed[name] = {**person, "photo": ""}
    for name in [*found, *lost]:
        graph["trails"].pop(name, None)
    left = [name for name in names if name not in found and name not in lost]
    if stalled:
        return changed, left, stalled, "arxiv"
    wait = room()[1] if left and not ahead else 0
    return changed, left, wait, "google" if wait else ""
