"""Who the followed authors are. A name alone can't tell, as many people share
one. So the papers signed with it lead to the ORCID record that claims them, and
its number to Wikidata, which knows Google Scholar profiles and other spellings.
Google Scholar has no interface for programs, so nothing here asks it."""

import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

if __package__:
    from .ranking import Follows, _bare, _fold, _name, distinct, follows
else:
    from ranking import Follows, _bare, _fold, _name, distinct, follows

BATCH = 10      # names in one look, about a minute
RECENT = 100    # papers of each to ask arXiv for
PROOF = 25      # papers that stand for a person
FEW = 5         # with fewer papers, the name may be spelled in another way
COMMON = 3      # with more ORCID records of the same name, one shared paper proves little
SMALL = {"and", "at", "de", "der", "des", "di", "for", "für", "in", "la", "of", "the"}   # left out of NIST
SCHOLAR = re.compile(r"[A-Za-z0-9_-]{12}")
ORCID = re.compile(r"(?:\d{4}-){3}\d{3}[\dX]")
RECORDS = "https://pub.orcid.org/v3.0/"
SEARCH = "{http://www.orcid.org/ns/expanded-search}"
COMMON_NS = "{http://www.orcid.org/ns/common}"
ASK = "Paste the link to a Google Scholar or ORCID profile."
# Given names whose short form isn't their beginning.
SHORT = {tuple(pair.split(":")) for pair in (
    "bob:robert tom:thomas mike:michael misha:mikhail bill:william jim:james joe:joseph dave:david steve:steven "
    "steve:stephen andy:andrew tony:anthony ed:edward ted:theodore larry:lawrence kate:katherine nate:nathaniel "
    "pete:peter charlie:charles sasha:alexander jake:jacob").split()}


# ------------------------------------------------------- What the page sends

def _person(value):
    """A person as the page sends one back, checked."""
    if isinstance(value, str):   # from before version 0.7. Nobody looked for other names yet
        if not SCHOLAR.fullmatch(value):
            raise ValueError(ASK)
        return {"scholar": value}
    if not isinstance(value, dict):
        raise ValueError(ASK)
    names = value.get("names", [])
    kept = {key: value.get(key) or "" for key in ("scholar", "orcid", "name", "about")}
    if (any(not isinstance(text, str) for text in kept.values()) or kept["scholar"] and not SCHOLAR.fullmatch(kept["scholar"])
            or kept["orcid"] and not ORCID.fullmatch(kept["orcid"])
            or not isinstance(names, list) or any(not isinstance(name, str) for name in names)):
        raise ValueError(ASK)
    kept |= {"name": kept["name"][:200], "about": kept["about"][:200], "names": [name[:200] for name in names[:50] if name.strip()]}
    return {**{key: part for key, part in kept.items() if part}, "state": "reader"}


def read(links):
    """``{name: person}`` as the page or a file gives it. An empty one is forgotten."""
    if not isinstance(links, dict) or not links or any(not name.strip() for name in links):
        raise ValueError("Name an author.")
    return {" ".join(name.split()): _person(person) if person != "" else None for name, person in links.items()}


# ------------------------------------------------------------ Papers on arXiv

def _forms(name):
    """How to ask arXiv for a name. It takes a hyphen at its word."""
    words = re.findall(r"[^\W_]+(?:-[^\W_]+)*", _fold(_bare(name)))
    if not words or not any(word.isascii() for word in words):
        return []
    short = [word for i, word in enumerate(words) if len(word) > 1 or i in (0, len(words) - 1)]
    return list(dict.fromkeys(" ".join(form).replace("-", mark) for form in (words, short) for mark in ("-", "")))


def _within(categories):
    return " AND (" + " OR ".join("cat:" + category for category in categories) + ")"


def _works(names, web, categories):
    """The newest papers signed with each name, as ``(paper, doi)``. Someone
    this reader follows works in these categories, a namesake most often not.
    So where papers from elsewhere join in, the ones from here come first, and
    ``near`` has their numbers."""
    found, near = {name: [] for name in names}, {}

    def ask(some, within, most=RECENT):
        clause = " OR ".join(f'au:"{form}"' for name in some for form in _forms(name))
        if not clause:
            return
        try:
            papers, total, dois = web.arxiv(search_query=f"({clause}){within}", max_results=most * len(some),
                                            sortBy="submittedDate", sortOrder="descending")
        except ValueError as exc:
            # Each paper of a huge collaboration comes with thousands of names.
            if "too large" not in str(exc) or len(some) == 1 and most < 5:
                raise
            for part in (some[:len(some) // 2], some[len(some) // 2:]) if len(some) > 1 else (some,):
                ask(part, within, most if len(some) > 1 else most // 5)
            return
        wanted, signed = Follows(some), {name: [] for name in some}
        for paper in papers:
            for name in wanted.among(paper["authors"]):
                signed[name].append((paper, dois[paper["id"]]))
        found.update({name: works for name, works in signed.items() if len(works) > len(found[name])})
        # People with many papers can fill the answer. Then ask for the others again.
        few = [name for name in some if len(found[name]) < PROOF]
        if total > len(papers) and 0 < len(few) < len(some):
            ask(few, within)

    ask(names, _within(categories))
    if rest := [name for name in names if len(found[name]) < FEW]:
        here = {name: found[name] for name in rest}
        ask(rest, "")
        for name, works in here.items():
            numbers = {paper["id"] for paper, _ in works}
            if works and len(found[name]) > len(works):
                found[name] = [*works, *(work for work in found[name] if work[0]["id"] not in numbers)]
                near[name] = numbers
    return found, near


def _akin(one, two, typo):
    """Whether two given names can be the same person's: Chris and Christopher, Tom and Thomas."""
    short, long = sorted((one, two), key=len)
    return len(short) > 1 and short != long and (len(short) > 2 and long.startswith(short) or (short, long) in SHORT
                                 or typo and len(short) > 3 and SequenceMatcher(None, short, long).ratio() >= 0.8)


def _spellings(name, own, web, categories):
    """Who else signs with this surname and a similar given name: ``{signature: works}``, most papers first."""
    mine = _name(name)
    if len(mine) < 2 or len(mine[0]) < 2 or not _forms(name):
        return {}
    try:
        papers, _, dois = web.arxiv(search_query=f'au:"{_forms(name)[0].split()[-1]}"' + _within(categories),
                                    max_results=300, sortBy="submittedDate", sortOrder="descending")
    except ValueError as exc:
        if "too large" not in str(exc):
            raise
        return {}
    works, signed = defaultdict(list), defaultdict(Counter)
    for paper in papers:
        for author in paper["authors"]:
            other = _name(author)
            if other and other[-1] == mine[-1] and _akin(mine[0], other[0], not own):
                works[other[0]].append((paper, dois[paper["id"]]))
                signed[other[0]][author] += 1
    best = sorted(works, key=lambda given: -len(works[given]))[:3]
    return {signed[given].most_common(1)[0][0]: works[given] for given in best if len(works[given]) > 2 * len(own)}


# ---------------------------------------------------------- ORCID and Wikidata

def _records(web, query, rows):
    """ORCID records, and how many there are."""
    raw = web.read(RECORDS + "expanded-search/?" + urlencode({"q": query, "rows": rows}), "orcid.org", 0.3)
    try:
        root = ET.fromstring(raw)
        found = []
        for result in root.iterfind(SEARCH + "expanded-result"):
            texts = lambda tag: [node.text for node in result.iterfind(SEARCH + tag) if node.text]
            found.append({"orcid": texts("orcid-id")[0], "places": texts("institution-name"),
                          "names": [" ".join([*texts("given-names"), *texts("family-names")]), *texts("credit-name"), *texts("other-name")]})
        return found, int(root.get("num-found") or 0)
    except (ET.ParseError, IndexError, ValueError) as exc:
        raise ValueError("ORCID gave no usable answer. Try again later.") from exc


def _wikidata(web, query, language):
    """People on Wikidata, with their ids, names and a short description."""
    def ask(**args):
        return json.loads(web.read("https://www.wikidata.org/w/api.php?" + urlencode({"format": "json", **args}), "wikidata.org", 2))
    try:
        hits = [hit["title"] for hit in ask(action="query", list="search", srlimit=50, srsearch=query)["query"]["search"]]
        if not hits:
            return []
        languages = dict.fromkeys(["en", "mul", language.split("-")[0]])
        entities = ask(action="wbgetentities", ids="|".join(hits), props="labels|aliases|descriptions|claims",
                       languages="|".join(languages))["entities"]
        texts = lambda group: [group[key] for key in languages if key in (group or {})]   # an empty one is a list
        found = []
        for person in (entities[hit] for hit in hits):
            ids = {kind: [value for claim in (person.get("claims") or {}).get(kind, ()) if isinstance(
                value := claim["mainsnak"].get("datavalue", {}).get("value"), str)] for kind in ("P496", "P1960")}
            about = next((text["value"] for text in reversed(texts(person.get("descriptions")))), "")
            found.append({
                "orcids": list(filter(ORCID.fullmatch, ids["P496"])), "scholar": next(filter(SCHOLAR.fullmatch, ids["P1960"]), ""),
                "about": "" if "ORCID" in about or about == "researcher" else about[:200],   # what a program wrote
                "names": [label["value"] for label in texts(person.get("labels"))]
                + [alias["value"] for group in texts(person.get("aliases")) for alias in group]})
        return found
    except (AttributeError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Wikidata gave no usable answer. Try again later.") from exc


def _same(name, names):
    """Whether somebody with these names can be ``name``. A record of Yan Zhong
    lists Y. Zhong too, which is no sign of Yuxiang. So full names decide where there are any."""
    full = [other for other in names if (parts := _name(other)) and (len(parts) == 1 or any(len(part) > 1 for part in parts[:-1]))]
    return any(follows(name, other) or follows(other, name) for other in full or names)


def _at(place, texts):
    """Whether one of these is the place: by its name, words of it or its initials, as in NIST."""
    for text in texts:
        words = re.findall(r"[^\W_]+", _fold(text))
        initials = ("".join(word[0] for word in words), "".join(word[0] for word in words if word not in SMALL))
        if re.search(rf"(?<!\w){re.escape(place)}(?!\w)", _fold(text)) or len(place) > 1 and place in initials:
            return True
    return False


def _proof(name, works, near, web):
    """The ORCID records of this name that claim some of these papers, best
    first, and whether the first one is beyond doubt. With a common name the
    papers can be by several people, so many of them have to be there, and far
    more than with anybody else. Papers that are ``near`` count for the person
    the reader follows. Someone who claims none of them may be a namesake."""
    # A record mostly lists what a journal published. The authors of a huge collaboration would fill the answer.
    chosen = sorted(works, key=lambda work: (work[0]["id"] not in near, len(work[0]["authors"]) > 50, not work[1]))[:PROOF]
    keys = [key for paper, doi in chosen for key in (doi, "10.48550/arXiv." + paper["id"]) if key and '"' not in key]
    clauses = [f'doi-self:"{key}"' for key in keys] + [f'arxiv-self:"{paper["id"]}"' for paper, _ in chosen]
    found = [record for record in _records(web, " OR ".join(clauses), 200)[0] if _same(name, record["names"])][:4]
    if not found:
        return [], False
    *given, surname = _bare(name).split()
    rare = len(found) == 1 and _records(web, f'family-name:"{surname}" AND given-names:"{given[0] if given else ""}"', 1)[1] <= COMMON
    if rare and not near:
        return found, True
    for record in found:
        claimed = web.read(RECORDS + record["orcid"] + "/works", "orcid.org", 0.3).decode(errors="replace").casefold()
        has = {paper["id"] for paper, doi in chosen if any(key.casefold() in claimed for key in (doi, paper["id"]) if key)}
        record["papers"], record["near"] = len(has), not near or bool(has & near)
    found.sort(key=lambda record: (-record["near"], -record["papers"]))
    best, *others = (record["papers"] for record in found)
    published = sum(bool(doi) for _, doi in chosen)
    return found, found[0]["near"] and (rare or best >= max(3, published / 2, len(chosen) / 4, 2 * max(others, default=0)))


def _employer(record, web):
    """Where somebody works now. The search mixes in who funds them."""
    if "employer" not in record:
        record["employer"] = ""
        try:
            jobs = ET.fromstring(web.read(RECORDS + record["orcid"] + "/employments", "orcid.org", 0.3)).iter("{http://www.orcid.org/ns/employment}employment-summary")
        except ET.ParseError:
            return ""
        jobs = [(job.find(COMMON_NS + "end-date") is None, job.findtext(f"{COMMON_NS}organization/{COMMON_NS}name") or "") for job in jobs]
        record["employer"] = max(jobs, key=lambda job: job[0])[1] if jobs else ""
    return record["employer"]


# ------------------------------------------------------------ Putting it together

def _described(name, record, entity, signed=()):
    """One person, with the names that following ``name`` alone would miss."""
    known = [other.title() if other in (other.upper(), other.lower()) else other
             for other in (*signed, *record.get("names", []), *entity.get("names", []))]
    surnames = {parts[-1] for parts in map(_name, [name, *signed]) if parts}
    others = []
    for other in distinct(known):
        parts = _name(other)
        if len(parts) > 1 and len(parts[0]) > 1 and parts[-1] in surnames and not any(follows(one, other) for one in [name, *others]):
            others.append(other)
    orcid = record.get("orcid") or next(iter(entity.get("orcids", ())), "")
    about = " · ".join(filter(None, [record.get("employer"), entity.get("about")]))[:200]
    person = {"name": next(iter(known), name), "about": about,
              "orcid": orcid, "scholar": entity.get("scholar", ""), "names": others}
    return {key: value for key, value in person.items() if value}


def _entity(record, entities):
    return next((entity for entity in entities if record["orcid"] in entity["orcids"]), {})


def identify(names, web, categories, language):
    """What can be found out about each name: ``{name: entry}``. Its ``state`` is

    - ``sure``: this person's ORCID record claims papers signed with the name,
    - ``check``: the reader has to say who of the ``options`` it is,
    - ``papers``: papers are signed like this, but nobody knows by whom,
    - ``none``: no paper on arXiv is signed like this.

    ORCID alone can tell who somebody is. Without an answer from Wikidata the
    entry is ``partial``, as a Google Scholar profile may be missing."""
    silent = False

    def wikidata(query):
        nonlocal silent
        try:
            return _wikidata(web, query, language)
        except ValueError:
            silent = True
            return []

    works, near = _works(names, web, categories)
    signed = {name: {name: works[name]} if len(works[name]) >= FEW else
              {**_spellings(name, works[name], web, categories), **({name: works[name]} if works[name] else {})} for name in names}
    # Every signature on its own, as Chris Monroe and Christopher Monroe may be two people.
    proofs = {(name, other): _proof(other, papers, near.get(other, set()), web) for name in names for other, papers in signed[name].items()}
    claimed = dict.fromkeys(record["orcid"] for found, _ in proofs.values() for record in found)
    entities = wikidata("haswbstatement:" + "|".join("P496=" + key for key in claimed)) if claimed else []
    unknown = [other for (_, other), (found, _) in proofs.items() if not found]
    namesakes = wikidata("(" + " OR ".join(f'"{" ".join(_bare(other).split())}"' for other in unknown)
                         + ") haswbstatement:P496|P1960") if unknown else []
    ids = {person["orcids"][0] for person in namesakes if person["orcids"]}
    records = {record["orcid"]: record for record in _records(web, "orcid:(" + " OR ".join(sorted(ids)) + ")", 50)[0]} if ids else {}

    entries = {}
    for name in names:
        place, options, sure = _fold(" ".join(re.findall(r"\(([^()]*)\)", name))).strip(), [], None
        for other, papers in signed[name].items():
            found, proven = proofs[name, other]
            spelled = [other] if other != name else []
            people = [(record, _entity(record, entities)) for record in found] or [
                (records.get(next(iter(entity["orcids"]), ""), {}), entity) for entity in namesakes if _same(other, entity["names"])][:5]
            for record, _ in people:
                if record:
                    _employer(record, web)
            here = [pair for pair in people if place and _at(place, [*pair[0].get("places", []), pair[1].get("about", "")])]
            at = here[0] if len(here) == 1 else None
            # The papers and the place name one person each. If these are two, the reader decides.
            best = at if not proven else people[0] if at in (None, people[0]) else None
            if other == name and len(_name(name)[0]) > 1 and best:
                sure = _described(name, *best)
            described = [{**_described(name, record, entity, spelled), **({"claims": [record["papers"], min(PROOF, len(papers))]} if "papers" in record else {})}
                         for record, entity in people]
            if spelled and not described:
                described = [_described(name, {}, {}, spelled)]
            options += [{**person, "signed": other, "papers": len(papers)} if spelled else person for person in described
                        if not any(person.get(key) and person[key] == one.get(key) for one in options for key in ("orcid", "scholar"))]
        latest = next(({"id": paper["id"], "title": paper["title"]} for paper, _ in works[name]), None)
        entries[name] = {**(sure or {}), "state": "sure" if sure else "check" if options else "papers" if works[name] else "none",
                         **({"partial": True} if silent and signed[name] else {}),
                         **({"options": options} if options and not sure else {}), **({"latest": latest} if latest else {})}
    return entries


def look_up(name, profile, web, language):
    """The person behind an ORCID or Google Scholar profile the reader names."""
    if not isinstance(profile, str) or not (ORCID.fullmatch(profile) or SCHOLAR.fullmatch(profile)):
        raise ValueError(ASK)
    return {**_behind(name, profile, web, language), "state": "reader"}


def _behind(name, profile, web, language):
    def known(query):
        """What Wikidata adds. The link counts without it too."""
        try:
            return next(iter(_wikidata(web, query, language)), {})
        except ValueError:
            return {}

    if ORCID.fullmatch(profile):
        found, _ = _records(web, "orcid:" + profile, 1)
        if not found:
            raise ValueError("ORCID has no record with this number.")
        _employer(found[0], web)
        return _described(name, found[0], {**known("haswbstatement:P496=" + profile), "orcids": [profile]})
    entity = known("haswbstatement:P1960=" + profile)
    found = _records(web, "orcid:" + entity["orcids"][0], 1)[0] if entity.get("orcids") else []
    for record in found:
        _employer(record, web)
    return _described(name, found[0] if found else {}, {**entity, "scholar": profile})
