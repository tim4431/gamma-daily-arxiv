"""Daily arXiv for Gamma. The selected categories leave the server and, once
the reader asks for it, the library papers to find on arXiv, an author's name
for Wikidata, and what the reader's own AI model gets to read."""

import json
import re
from datetime import date, datetime, time, timedelta, timezone
from itertools import chain
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

if __package__:  # Gamma loads the entry point as a package.
    from . import pairing, people, writing
    from .ranking import Follows, cards, follows, history_examples, shortlist
else:  # Standalone tests.
    import pairing
    import people
    import writing
    from ranking import Follows, cards, follows, history_examples, shortlist

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
DC = "{http://purl.org/dc/elements/1.1/}"
SEARCH = "{http://a9.com/-/spec/opensearch/1.1/}"
DEFAULT_CATEGORIES = ["quant-ph", "physics.atom-ph", "cond-mat.quant-gas", "physics.optics"]
CATEGORY = re.compile(r"[a-z][a-z-]{0,24}(?:\.[a-zA-Z][\w-]{0,23})?", re.ASCII)
# Year and month, then four digits until 2014 and five since. arXiv answers
# a whole request with an error when one number can't exist.
BASE_ID = r"(?:0[7-9]|1[0-4])(?:0[1-9]|1[0-2])\.\d{4}|(?:1[5-9]|[2-9]\d)(?:0[1-9]|1[0-2])\.\d{5}|[a-z.-]+/\d{7}"
PAPER_ID = re.compile(rf"(?:oai:arXiv\.org:|https?://arxiv\.org/abs/)({BASE_ID})(?:v\d+)?", re.I)
DAY = re.compile(r"\d{4}-\d{2}-\d{2}")
LANGUAGE = re.compile(r"[A-Za-z]{2,3}(-[A-Za-z0-9]{2,8})*")
HISTORY = 60
# Gamma keeps 1 MiB in one value and 32 MiB in all. A list leaves room for the
# summary and figure of each paper, and all lists for the liked and saved papers.
MIB = 1024 * 1024
LIST, NOTES = MIB - 32 * 1024, 1024
LISTS, ALL = 24 * MIB, 30 * MIB
ANSWER = 18_000   # characters. Gamma cuts what the chat gets at 20,000
PAGE = 2000   # what the feed holds at most, and as many from the search
MARKS = ("liked", "saved")
SNAPSHOT = {"id": str, "title": str, "abstract": str, "authors": list, "authorCount": int, "categories": list,
            "followed": list, "matches": list}


def _terms(value, field):
    if not isinstance(value, list) or any(not isinstance(term, str) for term in value):
        raise ValueError(f"Use a list of names or phrases for {field}.")
    return list(dict.fromkeys(" ".join(term.split()) for term in value if term.strip()))


def _switch(settings, name, default):
    value = settings.get(name, default)
    if type(value) is not bool:
        raise ValueError(f"Choose on or off for {name}.")
    return value


def validate(settings):
    categories = _terms(settings.get("categories", DEFAULT_CATEGORIES), "categories")
    if not categories or not all(CATEGORY.fullmatch(cat) for cat in categories):
        raise ValueError("Enter arXiv categories such as quant-ph or cs.LG, separated by commas.")
    figures = settings.get("figures", "first")
    if figures not in ("off", "first", "ai"):
        raise ValueError("Choose off, first or ai for figures.")
    language = settings.get("language", "en")
    if not isinstance(language, str) or not LANGUAGE.fullmatch(language):
        raise ValueError("Enter a language code such as en or zh.")
    return {
        "categories": categories,
        "authors": _terms(settings.get("authors", []), "authors"),
        "topics": _terms(settings.get("topics", []), "keywords"),
        "exclude": _terms(settings.get("exclude", []), "muted phrases"),
        "personalized": _switch(settings, "personalized", True),
        "libraryTitles": _terms(settings.get("libraryTitles", []), "library titles"),   # from before version 0.7
        "figures": figures,
        "summaries": _switch(settings, "summaries", False),
        "saveOnAdd": _switch(settings, "saveOnAdd", False),
        "language": language,
    }


# ------------------------------------------------------------------ arXiv

def _feed(raw):
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("arXiv returned an unreadable feed. Try again later.") from exc
    if root.tag != ATOM + "feed" or not root.findtext(ATOM + "updated"):
        raise ValueError("The response wasn't an arXiv feed.")
    return root


def _paper(entry, abstract, authors):
    match = PAPER_ID.fullmatch(entry.findtext(ATOM + "id", "").strip())
    title = " ".join(entry.findtext(ATOM + "title", "").split())
    if not match or not title:
        raise ValueError("Unexpected arXiv entry. Check the categories or try again later.")
    return {"id": match[1], "title": title, "abstract": " ".join(abstract.split()), "authors": authors,
            "categories": [cat.get("term") for cat in entry.findall(ATOM + "category") if cat.get("term")]}


def _add(papers, paper):
    """A paper can be listed in several categories."""
    known = papers.setdefault(paper["id"], paper)
    known["categories"].extend(cat for cat in paper["categories"] if cat not in known["categories"])


def parse_feed(raw):
    """Today's announcement: its papers, whether it was cut off, and arXiv's date for it."""
    papers, day = {}, ""
    entries = _feed(raw).findall(ATOM + "entry")
    for entry in entries:
        day = max(day, entry.findtext(ATOM + "published", "")[:10])
        kind = entry.findtext(ARXIV + "announce_type", "")
        if kind in ("replace", "replace-cross"):
            continue
        if kind not in ("new", "cross"):
            raise ValueError("Unexpected arXiv entry. Check the categories or try again later.")
        summary = entry.findtext(ATOM + "summary", "")
        summary = re.sub(r"^arXiv:\S+\s+Announce Type:.*?\s+Abstract:\s*", "", summary, count=1, flags=re.S)
        creators = entry.findtext(DC + "creator", "")
        # Some names come with an affiliation, which can hold commas and brackets itself.
        while (bare := re.sub(r"\s*\([^()]*\)", "", creators)) != creators:
            creators = bare
        _add(papers, _paper(entry, summary, [name.strip() for name in creators.split(",") if name.strip()]))
    return list(papers.values()), len(entries) >= PAGE, day if DAY.fullmatch(day) else ""


def _announced(ctx, categories):
    """The newest list. arXiv cuts off a long feed, so categories that fill one are read in two halves."""
    url = "https://rss.arxiv.org/atom/" + "+".join(categories)
    papers, capped, day = parse_feed(ctx.fetch_metadata(url, cache_seconds=900, min_interval=3, rate_group="arxiv.org"))
    if not capped or len(categories) == 1:
        return papers, capped, day
    half, together = len(categories) // 2, {}
    parts = [_announced(ctx, some) for some in (categories[:half], categories[half:])]
    for paper in chain.from_iterable(papers for papers, *_ in parts):
        _add(together, paper)
    return list(together.values()), any(capped for _, capped, _ in parts), max(day for *_, day in parts)


def parse_search(raw):
    """One page of an answer, how many papers there are in all, and their DOIs."""
    root = _feed(raw)
    entries = root.findall(ATOM + "entry")
    total = int(root.findtext(SEARCH + "totalResults") or 0)
    # The search answers with nothing now and then although it knows better.
    if total and not entries:
        raise ValueError("arXiv's search gave no answer. Try again in a minute.")
    papers = [_paper(entry, entry.findtext(ATOM + "summary", ""),
                     [" ".join(name.text.split()) for name in entry.iterfind(f"{ATOM}author/{ATOM}name") if name.text])
              for entry in entries]
    return papers, total, {paper["id"]: " ".join(entry.findtext(ARXIV + "doi", "").split())
                           for paper, entry in zip(papers, entries)}


def _search(ctx, **query):
    url = "https://export.arxiv.org/api/query?" + urlencode({"start": 0, "max_results": PAGE, **query})
    # A day is kept as a list. A longer cache would only keep a bad answer.
    return parse_search(ctx.fetch_metadata(url, cache_seconds=60, min_interval=3, rate_group="arxiv.org"))


def _weekday_before(day):
    day -= timedelta(days=1)
    return day - timedelta(days=max(0, day.weekday() - 4))


def window(day):
    """The submissions behind the list of one weekday. arXiv closes at 14:00
    in New York and lists on the next weekday what came in until then. It
    doesn't list on its holidays, whose papers follow a day later."""
    end = _weekday_before(day)
    zone = ZoneInfo("America/New_York")
    return tuple(datetime.combine(at, time(14), zone).astimezone(timezone.utc) for at in (_weekday_before(end), end))


def _listed_on(ctx, day, categories):
    start, end = (f"{at:%Y%m%d%H%M}" for at in window(day))
    anywhere = " OR ".join("cat:" + category for category in categories)
    papers, read, total = {}, 0, 1
    while read < total:
        page, total, _ = _search(ctx, search_query=f"({anywhere}) AND submittedDate:[{start} TO {end}]",
                                 sortBy="submittedDate", sortOrder="descending", start=read)
        read += len(page)
        papers |= {paper["id"]: paper for paper in page}
    return list(papers.values())


# ------------------------------------------------------------------- Lists

def _asked_day(value, today):
    """An earlier weekday, or None for the newest list."""
    if value in (None, ""):
        return None
    try:
        day = date.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Enter a date such as 2026-01-30.") from exc
    if day > today:
        raise ValueError("Choose today or an earlier day.")
    if day == today:
        return None
    if day.weekday() > 4:
        raise ValueError("arXiv publishes no list on weekends. Choose a weekday.")
    return day


def _days(storage):
    return sorted((key for key in storage if DAY.fullmatch(key)), reverse=True)


def _titles(ctx):
    """The library titles the reader imported."""
    kept = ctx.storage.get("titles", {})
    return kept["titles"] if kept.get("dataVersion") == 1 else []


def _fitting(papers):
    """As many of these as one list holds, some 300. They come in the order of their rank."""
    room = LIST
    for count, paper in enumerate(papers):
        room -= len(json.dumps(paper)) + NOTES
        if room < 0:
            return papers[:count]
    return papers


def _expired(storage, new, edition):
    """The lists to let go for the one of the day ``new``. An old day someone
    asked for yesterday is as fresh as yesterday's list."""
    size = {key: len(json.dumps(storage[key])) for key in storage if key != new}
    lists = {day: storage[day].get("checked", day) for day in _days(storage) if day != new}
    room = min(LISTS, ALL - sum(size[key] for key in size if key not in lists)) - len(json.dumps(edition))
    for count, day in enumerate(sorted(lists, key=lambda day: (lists[day], day), reverse=True), 1):
        room -= size[day]
        if count >= HISTORY or room < 0:
            yield day


def refresh(ctx, args):
    settings = validate(ctx.settings)
    settings["libraryTitles"] += _titles(ctx)
    categories = sorted(settings["categories"])
    today = ctx.now.date()
    asked = _asked_day(args.get("date"), today)
    if asked:
        papers, capped, day = _listed_on(ctx, asked, categories), False, asked.isoformat()
    else:
        papers, capped, day = _announced(ctx, categories)
        day = day or today.isoformat()   # nothing new, as on weekends

    # Another check of a day picks again. Only older editions count towards
    # deduplication, including editions from the first API.
    past = [paper for other in _days(ctx.storage) if other < day for paper in ctx.storage[other]["papers"]]
    seen = {paper["id"] for paper in past}
    examples = history_examples(_marked(ctx.storage), settings, past) if settings["personalized"] else ()
    # The feed holds one announcement. Keep what a check found in the one before.
    before, listed = ctx.storage.get(day, {}), {paper["id"] for paper in papers}
    # A check that was interrupted has kept its list but sent no notice.
    known = {paper["id"] for paper in before.get("papers", ())} - set(before.get("unsent", ()))
    previous = [paper for paper in before.get("papers", ()) if paper["id"] not in listed
                and before.get("categories") == settings["categories"]]
    picked, matched = shortlist(papers, settings, seen, examples, previous, past)
    picked = _fitting(picked)
    new = [paper["id"] for paper in picked if paper["id"] in listed and paper["id"] not in known]
    unsent = {"unsent": new} if ctx.scheduled and new else {}

    def edition(old):
        notes = {paper["id"]: _notes(paper) for paper in (old or {}).get("papers", ())}
        return {"papers": [{**paper, **notes.get(paper["id"], {})} for paper in picked],
                "scanned": len(papers) + len(previous), "matched": matched, "capped": capped,
                "categories": settings["categories"], "checked": ctx.now.isoformat(timespec="seconds"), **unsent}

    for expired in list(_expired(ctx.storage, day, edition(before))):
        ctx.save(expired, lambda _: None)
        ctx.dismiss(expired)
    # The list is there to read while the summaries are still on their way.
    ctx.save(day, edition)
    if settings["summaries"]:
        _summarize(ctx, day, settings["language"])
    if unsent:   # Gamma sends the notice when this action ends
        ctx.notify(f"{len(new)} new paper{'s' if len(new) != 1 else ''}", target=day)
        ctx.save(day, lambda old: old and {key: value for key, value in old.items() if key != "unsent"})
    return {"date": day, "papers": len(picked), "new": len(new), "scanned": len(papers)}


def _marked(storage):
    for key in storage:
        if not key.startswith("library/"):
            continue
        shelf = storage[key]
        if not isinstance(shelf, dict) or shelf.get("dataVersion") != 1 or not isinstance(shelf.get("papers"), dict):
            continue
        for entry in shelf["papers"].values():
            try:
                paper = _snapshot(entry)
                times = [datetime.fromisoformat(entry[field]).timestamp() for field in MARKS if entry.get(field)]
            except (TypeError, ValueError, OverflowError, OSError):
                continue
            if times:
                source = "liked" if entry.get("liked") else "saved"
                # A paper marked both ways is still only one example.
                weight = 1.15 if len(times) == 2 else (1 if source == "liked" else 0.85)
                yield max(times), paper["id"], paper, source, weight


# --------------------------------------------------------- Liked and saved

def _notes(paper):
    """What the AI added to a paper: a summary and the figure it chose."""
    found = {}
    if isinstance(paper.get("summary"), str) and paper["summary"].strip():
        found["summary"] = paper["summary"][:writing.LONGEST]
    if writing.is_figure(paper.get("figure"), paper["id"]):
        found["figure"] = {key: paper["figure"][key] for key in ("url", "label", "caption")}
    return found


def _snapshot(paper):
    """Keep what a card shows. The page supplies the paper, because the list it came from may have expired."""
    if (not isinstance(paper, dict) or any(type(paper.get(key)) is not kind for key, kind in SNAPSHOT.items())
            or not re.fullmatch(BASE_ID, paper["id"], re.I)
            or any(not isinstance(value, str) for key, kind in SNAPSHOT.items() if kind is list for value in paper[key])):
        raise ValueError("Choose a paper from your lists.")
    return {**{key: paper[key] for key in SNAPSHOT}, **_notes(paper)}


def _shelf(key):
    # An id starts with its year and month. A value per month keeps years of
    # papers within the size limit of one value and the number of keys.
    return "library/" + key.rsplit("/", 1)[-1][:4]


def _on_shelf(ctx, key, change):
    """Change one liked or saved paper. ``change`` gets its entry or None."""
    result = None

    def shelf(data):
        nonlocal result
        data = data or {"dataVersion": 1, "papers": {}}
        if data.get("dataVersion") != 1:
            raise ValueError("A newer Daily arXiv wrote this list. Update the extension to change it.")
        result = change(data["papers"].get(key))
        papers = {other: value for other, value in data["papers"].items() if other != key}
        if result:
            papers[key] = result
        return {**data, "papers": papers} if papers else None

    ctx.save(_shelf(key), shelf)
    return result


def _lookup(ctx, ids, settings):
    """Papers by their ids, from the lists and shelves or else from arXiv.
    An id that arXiv doesn't know is left out."""
    ids, found = set(ids), {}
    lists = (ctx.storage[day]["papers"] for day in _days(ctx.storage))
    shelves = (ctx.storage.get(key, {}).get("papers", {}).values() for key in sorted(map(_shelf, ids)))
    for paper in chain.from_iterable(chain(lists, shelves)):
        if paper["id"] in ids:
            found.setdefault(paper["id"], paper)
    missing = sorted(ids - found.keys())
    for start in range(0, len(missing), 100):
        papers, *_ = _search(ctx, id_list=",".join(missing[start:start + 100]))
        found |= {paper["id"]: paper for paper in cards(papers, settings)}
    return found


def _papers_by_id(ctx, ids):
    ids = [re.sub(r"^(?:https?://arxiv\.org/(?:abs|pdf|html)/|arxiv:)|v\d+$", "", key.strip(), flags=re.I) for key in ids]
    if not ids or any(not re.fullmatch(BASE_ID, key, re.I) for key in ids):
        raise ValueError("Give arXiv ids such as 2601.12345.")
    found = _lookup(ctx, ids, validate(ctx.settings))
    unknown = [key for key in ids if key not in found]
    if unknown:
        raise ValueError("arXiv has no paper " + ", ".join(unknown) + ".")
    return [found[key] for key in ids]


def _set_marks(ctx, paper, changes):
    def change(before):
        entry = {**(before or {**paper, "liked": "", "saved": ""}), **_notes(paper)}
        for name, on in changes.items():
            # The first time counts, also when two devices send the same change.
            entry[name] = (entry[name] or ctx.now.isoformat(timespec="seconds")) if on else ""
        return entry if any(entry[name] for name in MARKS) else None
    return _on_shelf(ctx, paper["id"], change)


def mark(ctx, args):
    """Like or save papers, or take either back. The page sends one ``paper``
    and gets the entry this leaves, or None. The chat sends ids as ``papers``.
    Repeating a call changes nothing, so it is safe to retry."""
    changes = {name: args[name] for name in MARKS if name in args}
    if not changes or any(type(value) is not bool for value in changes.values()):
        raise ValueError("Choose whether to like or save this paper.")
    chosen = [args["paper"]] if "paper" in args else _papers_by_id(ctx, args.get("papers") or [])
    left = [_set_marks(ctx, paper, changes) for paper in map(_snapshot, chosen)]
    if "paper" in args:
        return left[0]
    return [{"id": paper["id"], "title": paper["title"], **{name: bool(entry and entry[name]) for name in MARKS}}
            for paper, entry in zip(chosen, left)]


def pair(ctx, args):
    """Find papers of the reader's library on arXiv. Answers for the ones it
    finds, by the key the page gave them. Up to 100 papers with their arXiv
    number, of which up to ten without one: these take a search."""
    asked = pairing.read(args.get("papers"))
    named = [paper for paper in asked if paper["arxiv"]]
    others = {paper["key"]: paper for paper in asked if not paper["arxiv"]}
    if len(others) > pairing.BATCH or any(not re.fullmatch(BASE_ID, paper["arxiv"], re.I) for paper in named):
        raise ValueError(f"Send arXiv numbers such as 2601.12345, and up to {pairing.BATCH} papers without one.")
    settings, pairs = validate(ctx.settings), {}
    known = _lookup(ctx, [paper["arxiv"] for paper in named], settings)
    for paper in named:
        if paper["arxiv"] in known:
            pairs[paper["key"]] = pairing.numbered(paper, known[paper["arxiv"]])
    clauses = list(filter(None, map(pairing.clause, others.values())))
    if clauses:
        papers, _, dois = _search(ctx, search_query=" OR ".join(clauses), max_results=pairing.RESULTS)
        found = [{**paper, "doi": dois[paper["id"]]} for paper in cards(papers, settings)]
        pairs |= {key: match for key, paper in others.items() if (match := pairing.best(paper, found))}
    return {key: {**match, "paper": _snapshot(match["paper"])} for key, match in pairs.items()}


def save(ctx, args):
    """Save the papers the reader paired with the library, all at once."""
    asked = args.get("papers")
    if not isinstance(asked, list) or not 0 < len(asked) <= 100:
        raise ValueError("Send 1 to 100 papers.")
    for paper in [_snapshot(paper) for paper in asked]:   # none, if one of them is wrong
        _set_marks(ctx, paper, {"saved": True})
    return len(asked)


def follow(ctx, args):
    """Follow authors and keywords, or stop. Preferences stay the one place that lists them."""
    settings = validate(ctx.settings)
    remove = args.get("remove", False)
    if type(remove) is not bool or not (args.get("authors") or args.get("topics")):
        raise ValueError("Name an author or a keyword.")
    for field, covers in (("authors", follows), ("topics", lambda have, name: have.casefold() == name.casefold())):
        for name in _terms(args.get(field) or [], field):
            if remove:
                gone = [name] if name in settings[field] else [have for have in settings[field] if covers(have, name)]
                settings[field] = [have for have in settings[field] if have not in gone]
            elif not any(covers(have, name) for have in settings[field]):
                settings[field] = [*settings[field], name]
    ctx.configure(settings)
    return {"authors": settings["authors"], "topics": settings["topics"]}


def titles(ctx, args):
    """Keep the titles the reader imported from the library, in place of the ones before."""
    chosen = _terms(args.get("titles"), "library titles")

    def change(data):
        if data and data.get("dataVersion") != 1:
            raise ValueError("A newer Daily arXiv wrote this list. Update the extension to change it.")
        return {"dataVersion": 1, "titles": chosen} if chosen else None

    ctx.save("titles", change)


def link(ctx, args):
    """Keep which Google Scholar profile belongs to an author."""
    links = people.read(args.get("people"))

    def change(data):
        data = data or {"dataVersion": 1, "people": {}}
        if data.get("dataVersion") != 1:
            raise ValueError("A newer Daily arXiv wrote this list. Update the extension to change it.")
        kept = {name: {"scholar": profile} for name, profile in links.items() if profile}
        kept = {name: entry for name, entry in data["people"].items() if name not in links} | kept
        return {**data, "people": kept} if kept else None

    ctx.save("people", change)


def profiles(ctx, args):
    """Suggest profiles for one author. Wikidata gets this name, once the reader asks."""
    name = args.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("Name an author.")

    def ask(**query):
        url = "https://www.wikidata.org/w/api.php?" + urlencode({"format": "json", **query})
        try:
            return json.loads(ctx.fetch_metadata(url, cache_seconds=3600, min_interval=1, rate_group="wikidata.org"))
        except json.JSONDecodeError:
            raise
        except ValueError as exc:   # Wikidata also refuses Gamma 0.5.6 and older
            raise ValueError(f"{exc} You can search Google Scholar and paste the link instead.") from exc

    return people.candidates(ask, name, _language(ctx, args))


def papers(ctx, args):
    """The lists as text for the chat."""
    days = _days(ctx.storage)
    kind, day = args.get("list") or "day", args.get("date") or ""
    shelves = [entry for key in ctx.storage if key.startswith("library/")
               for entry in (ctx.storage[key].get("papers") or {}).values()]
    marks = {entry["id"]: entry for entry in shelves}
    result = {"days": days}
    if kind == "day" and not day and days:
        day = days[0]
    if (kind == "day" or kind == "followed" and day) and day not in days:
        raise ValueError(f"There is no list for {day or 'today'} yet. Find papers first.")
    if kind == "day":
        found, result["date"] = ctx.storage[day]["papers"], day
    elif kind == "followed":
        wanted, once = Follows(validate(ctx.settings)["authors"]), {}
        for listed in [day] if day else days:
            for paper in ctx.storage[listed]["papers"]:
                once.setdefault(paper["id"], {**paper, "listed": listed, "followed": wanted.among(paper.get("authors", []))})
        found = [paper for paper in once.values() if paper["followed"]]
    elif kind in MARKS:
        found = sorted((entry for entry in shelves if entry.get(kind)), key=lambda entry: entry[kind], reverse=True)
    else:
        raise ValueError("Choose day, followed, saved or liked.")
    words = (args.get("search") or "").casefold().split()
    if words:
        found = [paper for paper in found if all(word in "\n".join(
            [paper["title"], paper["abstract"], *paper["authors"]]).casefold() for word in words)]
    start = max(0, args.get("skip") or 0)
    rows, size = [], 0
    for paper in found[start:start + max(1, args.get("limit") or 20)]:
        rows.append({
            "id": paper["id"], "title": paper["title"], "authors": writing.byline(paper), "category": (paper["categories"] or [""])[0],
            "summary": (paper.get("summary") or paper["abstract"])[:400], "followed": paper["followed"], "keywords": paper["matches"],
            **{name: bool(marks.get(paper["id"], {}).get(name)) for name in MARKS}, **({"listed": paper["listed"]} if kind == "followed" else {})})
        size += len(json.dumps(rows[-1], ensure_ascii=False))
        if size > ANSWER and len(rows) > 1:   # whole papers only. The rest follows with ``skip``
            rows.pop()
            break
    return {**result, "found": len(found), "papers": rows}


# --------------------------------------------------------------------- AI

def _add_notes(ctx, day, notes):
    """Keep what the AI wrote with the papers of a day, and with the liked and saved ones."""
    if DAY.fullmatch(day) and day in ctx.storage:
        ctx.save(day, lambda old: old and {**old, "papers": [
            {**paper, **notes.get(paper["id"], {})} for paper in old["papers"]]})
    for key, note in notes.items():
        if key in ctx.storage.get(_shelf(key), {}).get("papers", {}):
            _on_shelf(ctx, key, lambda entry: entry and {**entry, **note})


def _language(ctx, args):
    """The view sends its own. Preferences from before version 0.5 have none."""
    value = args.get("language")
    return value if isinstance(value, str) and LANGUAGE.fullmatch(value) else validate(ctx.settings)["language"]


def _summarize(ctx, day, language):
    """Every paper of a day that has no summary yet, a few in one request.
    The list is worth having without them, so trouble only leaves a note."""
    waiting = [paper for paper in ctx.storage[day]["papers"] if not paper.get("summary")]
    problem = ""
    for start in range(0, len(waiting), writing.BATCH):
        ctx.progress()
        try:
            texts = writing.summaries(ctx.ai, waiting[start:start + writing.BATCH], language)
            _add_notes(ctx, day, {key: {"summary": text} for key, text in texts.items()})
        except ValueError as exc:   # the AI gave none, or a very long list has no room for more
            problem = str(exc)
            break
    if problem != ctx.storage[day].get("problem", ""):
        ctx.save(day, lambda old: old and {**old, "problem": problem})
    return problem


def summaries(ctx, args):
    """Write the missing summaries of one list."""
    days = _days(ctx.storage)
    day = args.get("date") or (days[0] if days else "")
    if day not in days:
        raise ValueError("There is no list for this day.")
    problem = _summarize(ctx, day, _language(ctx, args))
    if problem:
        raise ValueError(problem)
    return {"date": day, "summaries": sum(bool(paper.get("summary")) for paper in ctx.storage[day]["papers"])}


def _day_argument(args):
    day = args.get("date", "")
    if not isinstance(day, str):
        raise ValueError("Enter a date such as 2026-01-30.")
    return day


def summary(ctx, args):
    """One paper, with the text of its page when the browser could read it."""
    paper = _snapshot(args.get("paper"))
    text = args.get("text", "")
    if not isinstance(text, str):
        raise ValueError("Send the paper's text.")
    written = writing.summary(ctx.ai, paper, text, _language(ctx, args))
    _add_notes(ctx, _day_argument(args), {paper["id"]: {"summary": written}})
    return written


def figure(ctx, args):
    """Let the AI choose the most telling figure of each paper. The browser
    has read the pages on arXiv and sends their captions."""
    asked = args.get("papers")
    if not isinstance(asked, list) or not 0 < len(asked) <= writing.BATCH:
        raise ValueError(f"Send 1 to {writing.BATCH} papers.")
    choices = []
    for item in asked:
        paper = _snapshot(item.get("paper") if isinstance(item, dict) else None)
        figures = item.get("figures")
        if not isinstance(figures, list) or not all(writing.is_figure(entry, paper["id"]) for entry in figures):
            raise ValueError("Send the figures of these papers.")
        choices.append((paper, [{key: entry[key] for key in ("url", "label", "caption")} for entry in figures[:writing.FIGURES]]))
    chosen = writing.figures(ctx.ai, choices)
    _add_notes(ctx, _day_argument(args), {key: {"figure": entry} for key, entry in chosen.items()})
    return chosen


# -------------------------------------------------------------- Your data

def _marks(entry):
    """The id of a paper in an export, and when it was liked and saved."""
    try:
        if re.fullmatch(BASE_ID, entry["id"], re.I):
            times = {name: datetime.fromisoformat(entry[name]) for name in MARKS if entry.get(name)}
            return entry["id"], {name: (at if at.tzinfo else at.replace(tzinfo=timezone.utc)).isoformat(timespec="seconds")
                                 for name, at in times.items()}
    except (KeyError, TypeError, ValueError):
        pass
    raise ValueError("This file holds a paper Daily arXiv can't read.")


def restore(ctx, args):
    """Take in the liked and saved papers of an export. It names them, and what
    a card shows comes from here or from arXiv. A paper that is here stays, with
    the earlier time of each mark. ``settings`` are those of the export, which
    the page stores last. Gives back the ids that arXiv doesn't know."""
    settings = validate(args.get("settings") or ctx.settings)
    entries = args.get("papers")
    if not isinstance(entries, list) or len(entries) > 100:
        raise ValueError("Send up to 100 papers.")
    marked = [(key, times) for key, times in map(_marks, entries) if times]
    papers = _lookup(ctx, [key for key, _ in marked], settings)
    for key, times in marked:
        if key in papers:
            def merge(before):
                entry = before or {**_snapshot(papers[key]), "liked": "", "saved": ""}
                return {**entry, **{name: min(filter(None, (entry[name], at)), key=datetime.fromisoformat) for name, at in times.items()}}
            _on_shelf(ctx, key, merge)
    return list(dict.fromkeys(key for key, _ in marked if key not in papers))


actions = {"refresh": refresh, "papers": papers, "mark": mark, "follow": follow, "summaries": summaries,
           "summary": summary, "figure": figure, "restore": restore, "pair": pair, "save": save,
           "titles": titles, "link": link, "profiles": profiles}
