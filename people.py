"""Who the followed authors are. A name alone can't tell, as many people share
one. So the papers signed with it lead to the ORCID record that claims them, and
its number to Wikidata, which knows Google Scholar profiles and other spellings.
``scholar.py`` finds the profiles that Wikidata doesn't have."""

import json
import re
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import chain, islice
from urllib.parse import urlencode
from xml.etree import ElementTree as ET

if __package__:
    from . import writing
    from .ranking import Follows, _bare, _fold, _matches, _name, distinct, follows
else:
    import writing
    from ranking import Follows, _bare, _fold, _matches, _name, distinct, follows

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
WEB = re.compile(r"https?://[^\s\"'<>\\]{4,2000}")
PHOTO = re.compile(WEB.pattern + r"|data:image/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]{4,90000}")
WIKIDATA = {"P496": "orcids", "P1960": "scholar", "P18": "photo", "P856": "site", "label": "label", "altLabel": "alias", "description": "about"}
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
    names, wrong = value.get("names", []), value.get("not", [])   # ``not``: Google Scholar profiles that are somebody else's
    kept = {key: value.get(key) or "" for key in ("scholar", "orcid", "name", "about", "photo", "site")}
    if (any(not isinstance(text, str) for text in kept.values()) or kept["scholar"] and not SCHOLAR.fullmatch(kept["scholar"])
            or kept["orcid"] and not ORCID.fullmatch(kept["orcid"])
            or kept["photo"] and not PHOTO.fullmatch(kept["photo"]) or kept["site"] and not WEB.fullmatch(kept["site"])
            or not isinstance(names, list) or any(not isinstance(name, str) for name in names)
            or not isinstance(wrong, list) or any(not isinstance(uid, str) or not SCHOLAR.fullmatch(uid) for uid in wrong)):
        raise ValueError(ASK)
    kept |= {"names": [name for name in names if name.strip()], "not": list(dict.fromkeys(wrong))}
    # An empty photo says that Google Scholar has none.
    return {**{key: part for key, part in kept.items() if part or key == "photo" and value.get(key) == ""}, "state": "reader"}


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
            if getattr(exc, "kind", None) != "too_large" or len(some) == 1 and most < 5:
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
        if getattr(exc, "kind", None) != "too_large":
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


def _wikidata(web, language, names=(), colleagues=(), retry=True, **ids):
    """People on Wikidata, with their ids, names, a short description, a picture
    and a website: those with these ``ids`` (as ``P496=[...]``), those called one
    of these ``names``, and of the ``colleagues`` those with a Google Scholar
    profile. All of it is one request to the query service. The other interface
    takes ten a minute and needs four."""
    called = lambda some: " ".join(json.dumps(name, ensure_ascii=False) + "@" + tag for name in some for tag in ("en", "mul"))
    either = "?p rdfs:label|skos:altLabel ?key . FILTER EXISTS { ?p %s ?id }"
    parts = [(" ".join(map(json.dumps, values)), f"?p wdt:{kind} ?key") for kind, values in ids.items()]
    parts += [(called(names), either % "wdt:P496|wdt:P1960"), (called(colleagues), either % "wdt:P1960")]
    if not (parts := ["{ VALUES ?key { " + values + " } " + rule + " }" for values, rule in parts if values]):
        return []
    tags = dict.fromkeys(["en", "mul", language.split("-")[0]])
    query = ('SELECT DISTINCT ?p ?what ?value WHERE { hint:Query hint:optimizer "None" . ' + " UNION ".join(parts)
             + " VALUES ?what { wdt:P496 wdt:P1960 wdt:P18 wdt:P856 rdfs:label skos:altLabel schema:description } ?p ?what ?value . "
             + 'FILTER(!isLiteral(?value) || LANG(?value) IN ("", ' + ", ".join(map(json.dumps, tags)) + ")) }")
    url = "https://query.wikidata.org/sparql?" + urlencode({"format": "json", "query": query})
    try:
        raw = web.read(url, "wikidata.org", 1.5)
    except ValueError:
        if not retry:
            raise
        raw = web.read(url, "wikidata.org", 15)   # one refusal would cost ten people their profile
    try:
        found = {}
        for row in json.loads(raw)["results"]["bindings"]:
            person = found.setdefault(row["p"]["value"], {part: [] for part in WIKIDATA.values()})
            person[WIKIDATA[re.split("[/#]", row["what"]["value"])[-1]]].append((row["value"].get("xml:lang", ""), row["value"]["value"]))
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("Wikidata gave no usable answer. Try again later.") from exc
    people = []
    for person in found.values():
        texts = lambda part: [text for tag in tags for at, text in person[part] if at == tag]
        plain = lambda part, form: [text for _, text in person[part] if form.fullmatch(text)]
        about = next(reversed(texts("about")), "")
        people.append({
            "orcids": plain("orcids", ORCID), "scholar": next(iter(plain("scholar", SCHOLAR)), ""), "site": next(iter(plain("site", WEB)), ""),
            "photo": next((text.replace("http://", "https://", 1) + "?width=256" for text in plain("photo", WEB)), ""),
            "about": "" if "ORCID" in about or about == "researcher" else about[:200],   # what a program wrote
            "names": texts("label") + texts("alias")})
    return people


def _fits(one, two):
    """Whether two names can be one person's. Someone who signs J. Ignacio Cirac is called Ignacio."""
    one, two = _name(one), _name(two)
    called = lambda parts: parts[1:] if len(parts) > 2 and len(parts[0]) == 1 < len(parts[1]) else parts
    return any(_matches(a, b) for a, b in ((one, two), (two, one), (one, called(two)), (two, called(one))))


def _same(name, names):
    """Whether somebody with these names can be ``name``. A record of Yan Zhong
    lists Y. Zhong too, which is no sign of Yuxiang. So full names decide where there are any."""
    full = [other for other in names if (parts := _name(other)) and (len(parts) == 1 or any(len(part) > 1 for part in parts[:-1]))]
    return any(_fits(name, other) for other in full or names)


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


def _signatures(name, works):
    """How a name is written, by the reader and on the papers. Wikidata compares every letter."""
    signed = Counter(author for paper, _ in works for author in paper["authors"] if follows(name, author))
    return list(dict.fromkeys(" ".join(_bare(other).split()) for other in (name, *(author for author, _ in signed.most_common(3)))))


def _entity(record, entities):
    return next((entity for entity in entities if record["orcid"] in entity["orcids"]), {})


def identify(names, web, categories, language, ai=None, seen=None):
    """What can be found out about each name: ``{name: entry}``. Its ``state`` is

    - ``sure``: this person's ORCID record claims papers signed with the name,
    - ``check``: the reader has to say who of the ``options`` it is,
    - ``papers``: papers are signed like this, but nobody knows by whom,
    - ``none``: no paper on arXiv is signed like this.

    ORCID alone can tell who somebody is. Without an answer from Wikidata the
    entry is ``partial``, as a Google Scholar profile may be missing. With the
    reader's ``ai`` model, it chooses among the options where it can tell, and
    ``seen`` are the Google Scholar profiles known so far."""
    works, near = _works(names, web, categories)
    signed = {name: {name: works[name]} if len(works[name]) >= FEW else
              {**_spellings(name, works[name], web, categories), **({name: works[name]} if works[name] else {})} for name in names}
    # Every signature on its own, as Chris Monroe and Christopher Monroe may be two people.
    proofs = {(name, other): _proof(other, papers, near.get(other, set()), web) for name in names for other, papers in signed[name].items()}
    claimed = dict.fromkeys(record["orcid"] for found, _ in proofs.values() for record in found)
    unknown = {other: _signatures(other, papers) for name in names for other, papers in signed[name].items() if not proofs[name, other][0]}
    try:
        entities, silent = _wikidata(web, language, names=dict.fromkeys(chain(*unknown.values())), P496=list(claimed)), False
    except ValueError:
        entities, silent = [], True
    namesakes = [entity for entity in entities if any(_same(other, entity["names"]) for other in unknown)]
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
    return _settle(entries, works, ai, seen or {}) if ai else entries


def _settle(entries, works, ai, seen):
    """Let the reader's AI model say who of the options somebody is, by the
    papers signed with the name. The options stay, so that the reader can
    choose another. Any trouble leaves the choice to the reader."""
    asked = {name: entry for name, entry in entries.items() if entry["state"] == "check"}
    if not asked:
        return entries
    material = {name: {"papers": [_paper(name, paper) for paper, _ in works[name][:20]], "options": [_facts(one, seen) for one in entry["options"]]}
                for name, entry in asked.items()}
    try:
        chosen = writing.matches(ai, material)
    except ValueError:   # ai.Error is one
        return entries
    for name, number in chosen.items():
        entry = asked[name]
        one = {key: value for key, value in entry["options"][number].items() if key not in ("claims", "papers", "signed")}
        entries[name] = {**one, "state": "sure", "by": "ai", **{key: entry[key] for key in ("partial", "options", "latest") if key in entry}}
    return entries


def _paper(name, paper):
    """A paper as the model sees it. A huge collaboration would fill the request with names."""
    others = list(islice((author for author in paper["authors"] if not follows(name, author)), 8))
    return {"title": paper["title"][:300], "coauthors": others, **({"authors": len(paper["authors"])} if len(paper["authors"]) > len(others) + 1 else {})}


def _facts(one, seen):
    """What tells the model who one of the options is."""
    claims, profile = one.get("claims"), seen.get(one.get("scholar") or "") or {}
    if "signed" in one:
        papers = f"Signs as {one['signed']}, with {one['papers']} papers on arXiv"
        papers += f". Their ORCID record claims {claims[0]} of the newest {claims[1]} of them" if claims else ""
    else:
        papers = f"Their ORCID record claims {claims[0]} of the newest {claims[1]} papers signed with the name" if claims else "Only the name is known to be the same"
    facts = {"name": one.get("name", ""), "about": one.get("about", ""), "other names": one.get("names", [])[:5], "papers": papers,
             "Google Scholar": ", ".join(filter(None, (profile.get("name"), profile.get("about"))))}
    return {key: value for key, value in facts.items() if value}


def look_up(name, profile, web, language):
    """The person behind an ORCID or Google Scholar profile the reader names."""
    if not isinstance(profile, str) or not (ORCID.fullmatch(profile) or SCHOLAR.fullmatch(profile)):
        raise ValueError(ASK)
    return {**_behind(name, profile, web, language), "state": "reader"}


def _behind(name, profile, web, language):
    def known(**ids):
        """What Wikidata adds. The link counts without it too."""
        try:
            return next(iter(_wikidata(web, language, **ids)), {})
        except ValueError:
            return {}

    if ORCID.fullmatch(profile):
        found, _ = _records(web, "orcid:" + profile, 1)
        if not found:
            raise ValueError("ORCID has no record with this number.")
        _employer(found[0], web)
        return _described(name, found[0], {**known(P496=[profile]), "orcids": [profile]})
    entity = known(P1960=[profile])
    found = _records(web, "orcid:" + entity["orcids"][0], 1)[0] if entity.get("orcids") else []
    for record in found:
        _employer(record, web)
    return _described(name, found[0] if found else {}, {**entity, "scholar": profile})
