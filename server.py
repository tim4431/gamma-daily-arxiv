"""Daily arXiv for Gamma. The selected categories leave the server and, once
the reader asks for it, the library papers to find on arXiv, the followed names
for arXiv, ORCID and Wikidata, and what the reader's own AI model gets to read."""

import json
import re
from datetime import date, datetime, time, timedelta, timezone
from itertools import chain
from types import SimpleNamespace
from urllib.parse import urlencode
from xml.etree import ElementTree as ET
from zoneinfo import ZoneInfo

if __package__:  # Gamma loads the entry point as a package.
    from . import pairing, people, writing
    from .ranking import LIMIT, Follows, cards, distinct, history_examples, shortlist
else:  # Standalone tests.
    import pairing
    import people
    import writing
    from ranking import LIMIT, Follows, cards, distinct, history_examples, shortlist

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
HISTORY = 60      # lists to keep. arXiv has the older ones
NEWYORK = ZoneInfo("America/New_York")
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
        "authors": distinct(_terms(settings.get("authors", []), "authors")),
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
    return tuple(datetime.combine(at, time(14), NEWYORK).astimezone(timezone.utc) for at in (_weekday_before(end), end))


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

def _asked_day(value, now):
    """An earlier weekday, or None for the newest list. That one can be of
    tomorrow for a reader in California, and of yesterday for one in Shanghai."""
    today = max(now.date(), now.astimezone(NEWYORK).date())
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


def _versioned(data, **empty):
    """A stored value, or a new one."""
    if data and data.get("dataVersion") != 1:
        raise ValueError("A newer Daily arXiv wrote this list. Update the extension to change it.")
    return data or {"dataVersion": 1, **empty}


def _kept(storage, key):
    """A stored value that this version can read, or nothing."""
    data = storage.get(key, {})
    return data.get(key, {}) if data.get("dataVersion") == 1 else {}


def _preferences(ctx):
    """The settings, with the other names that the followed people sign with."""
    settings, known = validate(ctx.settings), _kept(ctx.storage, "people")
    return {**settings, "names": {name: known[name]["names"] for name in settings["authors"] if known.get(name, {}).get("names")}}


def _since(storage, days):
    """These lists, the oldest first. An old day someone asked for yesterday is as fresh as yesterday's list."""
    since = {day: storage[day].get("since") or storage[day].get("checked", day) for day in days}
    return sorted(days, key=lambda day: (since[day], day))


def _save(ctx, key, change):
    """Keep one value. Gamma 0.5.7 and older keep 32 MiB in all. There the
    oldest list makes room, as arXiv still has it. The reader's papers stay."""
    while True:
        try:
            return ctx.save(key, change)
        except ValueError as exc:
            lists = [day for day in _days(ctx.storage) if day != key]
            if "storage is full" not in str(exc) or not lists:
                raise
            _drop(ctx, _since(ctx.storage, lists)[0])


def _drop(ctx, day):
    ctx.save(day, lambda _: None)
    ctx.dismiss(day)


def _submissions(ctx, categories, asked=None):
    """The papers of one day, whether arXiv cut the list off, and the day. The
    feed holds the newest list. It is empty when arXiv published nothing, as on
    weekends and holidays. Then the list before is the newest. No day at all
    means that these categories got nothing for a week."""
    today = ctx.now.astimezone(NEWYORK).date()
    if not asked or (today - asked).days < 2:
        papers, capped, day = _announced(ctx, categories)
        if day == asked.isoformat() if asked else day and (papers or day in ctx.storage):
            return papers, capped, day
    if asked:
        return _listed_on(ctx, asked, categories), False, asked.isoformat()
    day = today
    for _ in range(5):
        day = _weekday_before(day)
        if ctx.scheduled and day.isoformat() in ctx.storage:
            return [], False, day.isoformat()   # nothing new since the last check
        if papers := _listed_on(ctx, day, categories):
            return papers, False, day.isoformat()
    return [], False, ""


def _sought(settings):
    """What a list was made for. It is good for as long as nothing joins that."""
    return {"authors": [*settings["authors"], *chain.from_iterable(settings["names"].values())],
            "topics": settings["topics"], "exclude": settings["exclude"]}


def _covers(listed, settings):
    """Whether a list has all that the reader follows now."""
    made, sought = listed.get("made"), _sought(settings)
    return bool(made) and (set(settings["categories"]) == set(listed.get("categories", ()))
                           and all(set(sought[key]) <= set(made[key]) for key in ("authors", "topics"))
                           and set(made["exclude"]) <= set(sought["exclude"]))


def _pick(ctx, settings, papers, capped, day, more=False):
    """Choose from the papers of a day and keep them as its list."""
    # Another check of a day picks again. Only older editions count towards
    # deduplication, including editions from the first API.
    past = [paper for other in _days(ctx.storage) if other < day for paper in ctx.storage[other]["papers"]]
    seen = {paper["id"] for paper in past}
    # A followed author's paper of this very day shows what else could fit, too.
    examples = history_examples(_marked(ctx.storage), settings, [*past, *papers]) if settings["personalized"] else ()
    # The feed holds one announcement. Keep what a check found in the one before.
    before, listed = ctx.storage.get(day, {}), {paper["id"] for paper in papers}
    # A check that was interrupted has kept its list but sent no notice.
    known = {paper["id"] for paper in before.get("papers", ())} - set(before.get("unsent", ()))
    previous = [paper for paper in before.get("papers", ()) if paper["id"] not in listed
                and before.get("categories") == settings["categories"]]
    room = before.get("room", LIMIT)
    if more:   # than there is to see, also in a list from before the feed had an end
        room = max(room, before.get("picks", len(before.get("papers", ())))) + LIMIT
    picked, rest, left = shortlist([*papers, *previous], settings, seen, examples, past, room)
    followed = settings["authors"] or settings["topics"]
    now = ctx.now.isoformat(timespec="seconds")
    facts = {"picks": len(picked), "left": left, "room": room, "scanned": len(papers) + len(previous), "capped": capped,
             "matched": sum(bool(paper["followed"] or paper["matches"]) for paper in [*picked, *rest]),
             "categories": settings["categories"], "made": _sought(settings), "checked": now,
             "since": before.get("since") or before.get("checked") or now}

    while True:
        kept = [*picked, *rest]
        new = [paper["id"] for paper in kept if paper["id"] in listed and paper["id"] not in known
               and (paper["followed"] or paper["matches"] or not followed)]

        def edition(old):
            notes = {paper["id"]: _notes(paper) for paper in (old or {}).get("papers", ())}
            return {"papers": [{**paper, **notes.get(paper["id"], {})} for paper in kept], **facts,
                    **({"unsent": new} if ctx.scheduled and new else {})}
        try:
            _save(ctx, day, edition)
            break
        except ValueError as exc:
            # Gamma 0.5.7 and older keep 1 MiB in one value, some 400 papers.
            if "size limit" not in str(exc) or not rest:
                raise
            rest = rest[:len(rest) // 2]
    return {"date": day, "papers": len(kept), "new": len(new), "scanned": len(papers)}


def refresh(ctx, args):
    """Get the newest list, or the one of ``date``. ``more`` makes the feed of
    that day longer. ``again`` goes through the lists from before the reader
    followed something else, the newest first."""
    settings = _preferences(ctx)
    settings["libraryTitles"] += _kept(ctx.storage, "titles") or []
    categories = sorted(settings["categories"])
    asked = _asked_day(args.get("date"), ctx.now)
    more, again = _switch(args, "more", False), _switch(args, "again", False)
    for day in _days(ctx.storage):
        # Older versions kept an empty list for each day of a weekend.
        if not ctx.storage[day]["papers"] and not ctx.storage[day].get("scanned"):
            _drop(ctx, day)
    if again:
        old = [day for day in _days(ctx.storage) if not _covers(ctx.storage[day], settings)]
        # A full Gamma drops the oldest lists on the way.
        found = [_pick(ctx, settings, *_submissions(ctx, categories, date.fromisoformat(day))) for day in old if day in ctx.storage]
        return {"lists": len(found), "new": sum(one["new"] for one in found)}

    papers, capped, day = _submissions(ctx, categories, asked)
    if not day and not ctx.scheduled:
        raise ValueError("arXiv got no papers in your categories for a week. Add another category, or choose an earlier day.")
    if ctx.scheduled and not papers and (not day or day in ctx.storage):
        return {"date": day, "papers": len(ctx.storage.get(day, {}).get("papers", ())), "new": 0, "scanned": 0}
    others = [other for other in _days(ctx.storage) if other != day]
    for old in _since(ctx.storage, others)[:max(0, len(others) + 1 - HISTORY)]:
        _drop(ctx, old)
    # The list is there to read while the summaries are still on their way.
    found = _pick(ctx, settings, papers, capped, day, more)
    if settings["summaries"]:
        _summarize(ctx, day, settings["language"])
    if ctx.storage[day].get("unsent"):   # Gamma sends the notice when this action ends
        one = found["new"] == 1
        ctx.notify(f"{found['new']} new paper{'' if one else 's'}" + (" from what you follow" if settings["authors"] or settings["topics"] else ""), target=day)
        _save(ctx, day, lambda old: old and {key: value for key, value in old.items() if key != "unsent"})
    return found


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
    """Keep what a card shows. The page supplies the paper, because the list it came from may be gone."""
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
        data = _versioned(data, papers={})
        result = change(data["papers"].get(key))
        papers = {other: value for other, value in data["papers"].items() if other != key}
        if result:
            papers[key] = result
        return {**data, "papers": papers} if papers else None

    _save(ctx, _shelf(key), shelf)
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
    found = _lookup(ctx, ids, _preferences(ctx))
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
    settings, pairs = _preferences(ctx), {}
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
    settings = _preferences(ctx)
    remove = args.get("remove", False)
    if type(remove) is not bool or not (args.get("authors") or args.get("topics")):
        raise ValueError("Name an author or a keyword.")
    for field, covers in (("authors", lambda have, name: Follows([have], settings["names"]).among([name])),
                          ("topics", lambda have, name: have.casefold() == name.casefold())):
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
    _save(ctx, "titles", lambda data: {**_versioned(data), "titles": chosen} if chosen else None)


def _link(ctx, people, known=None, again=False):
    """Keep who some authors are, and say who they are now. With ``known``,
    somebody who changed since then stays, and so does what the reader said,
    unless they asked for that name ``again``."""
    def change(data):
        data = _versioned(data, people={})
        kept = dict(data["people"])
        for name, person in people.items():
            if known is not None and (kept.get(name) != known.get(name) or not again and _said(kept.get(name))):
                continue
            latest = kept.pop(name, {}).get("latest")
            if person is not None:
                kept[name] = {**({"latest": latest} if latest else {}), **person}
        return {**data, "people": kept} if kept else None

    _save(ctx, "people", change)
    now = _kept(ctx.storage, "people")
    return {name: now.get(name) for name in people}


def _said(person):
    return (person or {}).get("state") == "reader"


def link(ctx, args):
    """Keep who an author is, as the reader says: ``{name: person}``."""
    return _link(ctx, people.read(args.get("people")))


def identify(ctx, args):
    """Find out who some followed names are, and keep it. arXiv, ORCID and
    Wikidata get the names. With a ``profile``, the reader says who one is.
    Whom the reader settled is left alone, unless they ask ``again``. The
    ``categories`` can be ones that aren't saved yet."""
    names, profile = _terms(args.get("names"), "names"), args.get("profile")
    if not 0 < len(names) <= people.BATCH:
        raise ValueError(f"Send 1 to {people.BATCH} names.")
    settings = validate({**ctx.settings, **({"categories": args["categories"]} if args.get("categories") else {})})
    language, again, known = _language(ctx, args), _switch(args, "again", False), _kept(ctx.storage, "people")
    # A bad answer that came through would be repeated for as long as it is cached.
    web = SimpleNamespace(
        arxiv=lambda **query: _search(ctx, **query),
        read=lambda url, group, interval: ctx.fetch_metadata(url, cache_seconds=60, min_interval=interval, rate_group=group))
    if profile is not None:
        return _link(ctx, {names[0]: people.look_up(names[0], profile, web, language)}, known, True)
    open_ = [name for name in names if again or not _said(known.get(name))]
    # Until version 0.7 the reader linked a profile, and nobody looked for other names.
    linked = {name: known[name]["scholar"] for name in open_ if known.get(name, {}).get("scholar") and not known[name].get("state")}
    found = {name: people.look_up(name, profile, web, language) for name, profile in linked.items()}
    if rest := [name for name in open_ if name not in linked]:
        found |= people.identify(rest, web, settings["categories"], language)
    now = _link(ctx, found, known, again) if found else {}
    return {name: now.get(name, known.get(name)) for name in names}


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
        once = {}
        for listed in [day] if day else days:
            for paper in ctx.storage[listed]["papers"]:
                once.setdefault(paper["id"], {**paper, "listed": listed})
        found = once.values()
    elif kind in MARKS:
        found = sorted((entry for entry in shelves if entry.get(kind)), key=lambda entry: entry[kind], reverse=True)
    else:
        raise ValueError("Choose day, followed, saved or liked.")
    # What the reader follows now, not when a list was made.
    found = [paper for paper in cards(found, _preferences(ctx)) if kind != "followed" or paper["followed"] or paper["matches"]]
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
            **{name: bool(marks.get(paper["id"], {}).get(name)) for name in MARKS},
            **{key: paper[key] for key in ("recommendation", "listed") if paper.get(key)}})
        size += len(json.dumps(rows[-1], ensure_ascii=False))
        if size > ANSWER and len(rows) > 1:   # whole papers only. The rest follows with ``skip``
            rows.pop()
            break
    return {**result, "found": len(found), "papers": rows}


# --------------------------------------------------------------------- AI

def _add_notes(ctx, day, notes):
    """Keep what the AI wrote with the papers of a day, and with the liked and saved ones."""
    if DAY.fullmatch(day) and day in ctx.storage:
        _save(ctx, day, lambda old: old and {**old, "papers": [
            {**paper, **notes.get(paper["id"], {})} for paper in old["papers"]]})
    for key, note in notes.items():
        if key in ctx.storage.get(_shelf(key), {}).get("papers", {}):
            _on_shelf(ctx, key, lambda entry: entry and {**entry, **note})


def _language(ctx, args):
    """The view sends its own. Preferences from before version 0.5 have none."""
    value = args.get("language")
    return value if isinstance(value, str) and LANGUAGE.fullmatch(value) else validate(ctx.settings)["language"]


def _summarize(ctx, day, language):
    """Every paper in the feed of a day that has no summary yet, a few in one
    request. The list is worth having without them, so trouble only leaves a note."""
    listed = ctx.storage[day]
    waiting = [paper for paper in listed["papers"][:listed.get("picks")] if not paper.get("summary")]
    problem = ""
    for start in range(0, len(waiting), writing.BATCH):
        ctx.progress()
        try:
            texts = writing.summaries(ctx.ai, waiting[start:start + writing.BATCH], language)
            _add_notes(ctx, day, {key: {"summary": text} for key, text in texts.items()})
        except ValueError as exc:
            problem = str(exc)
            break
    if problem != ctx.storage[day].get("problem", ""):
        _save(ctx, day, lambda old: old and {**old, "problem": problem})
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
           "titles": titles, "link": link, "identify": identify}
