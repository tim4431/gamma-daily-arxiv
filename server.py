"""Daily arXiv for Gamma. Only the selected categories leave the server."""

import re
from datetime import datetime
from xml.etree import ElementTree as ET

if __package__:  # Gamma loads the entry point as a package.
    from .ranking import history_examples, shortlist
else:  # Standalone tests.
    from ranking import history_examples, shortlist

ATOM = "{http://www.w3.org/2005/Atom}"
ARXIV = "{http://arxiv.org/schemas/atom}"
DC = "{http://purl.org/dc/elements/1.1/}"
DEFAULT_CATEGORIES = ["quant-ph", "physics.atom-ph", "cond-mat.quant-gas", "physics.optics"]
CATEGORY = re.compile(r"[a-z][a-z-]{0,24}(?:\.[a-zA-Z][\w-]{0,23})?", re.ASCII)
BASE_ID = r"\d{4}\.\d{4,5}|[a-z.-]+/\d{7}"
PAPER_ID = re.compile(rf"oai:arXiv\.org:({BASE_ID})(?:v\d+)?", re.I)
HISTORY = 30
MARKS = ("liked", "saved")
SNAPSHOT = {"id": str, "title": str, "abstract": str, "authors": list, "authorCount": int, "categories": list,
            "followed": list, "matches": list}


def _terms(value, field, limit=50, length=100):
    if not isinstance(value, list) or any(not isinstance(term, str) or len(term) > length for term in value):
        raise ValueError(f"Use a list of short names or phrases for {field}.")
    clean = list(dict.fromkeys(" ".join(term.split()) for term in value if term.strip()))
    if len(clean) > limit:
        raise ValueError(f"Choose up to {limit} {field}.")
    return clean


def validate(settings):
    categories = _terms(settings.get("categories", DEFAULT_CATEGORIES), "categories", 10)
    if not categories or not all(CATEGORY.fullmatch(cat) for cat in categories):
        raise ValueError("Enter arXiv categories such as quant-ph or cs.LG, separated by commas.")
    personalized = settings.get("personalized", True)
    if type(personalized) is not bool:
        raise ValueError("Choose whether to personalize recommendations.")
    return {
        "categories": categories,
        "authors": _terms(settings.get("authors", []), "authors"),
        "topics": _terms(settings.get("topics", []), "keywords"),
        "exclude": _terms(settings.get("exclude", []), "muted phrases"),
        "personalized": personalized,
        "libraryTitles": _terms(settings.get("libraryTitles", []), "library titles", 100, 400),
    }


def parse_feed(raw):
    try:
        root = ET.fromstring(raw)
    except ET.ParseError as exc:
        raise ValueError("arXiv returned an unreadable feed. Try again later.") from exc
    if root.tag != ATOM + "feed" or not root.findtext(ATOM + "updated"):
        raise ValueError("The response wasn't an arXiv feed.")
    papers = {}
    entries = root.findall(ATOM + "entry")
    for entry in entries:
        kind = entry.findtext(ARXIV + "announce_type", "")
        if kind in ("replace", "replace-cross"):
            continue
        match = PAPER_ID.fullmatch(entry.findtext(ATOM + "id", "").strip())
        title = " ".join(entry.findtext(ATOM + "title", "").split())
        if not match or not title or kind not in ("new", "cross"):
            raise ValueError("Unexpected arXiv entry. Check the categories or try again later.")
        key = match[1]
        summary = entry.findtext(ATOM + "summary", "")
        summary = re.sub(r"^arXiv:\S+\s+Announce Type:.*?\s+Abstract:\s*", "", summary, count=1, flags=re.S)
        creators = entry.findtext(DC + "creator", "")
        # Some names come with an affiliation, which can hold commas and brackets itself.
        while (bare := re.sub(r"\s*\([^()]*\)", "", creators)) != creators:
            creators = bare
        authors = [name.strip() for name in creators.split(",") if name.strip()]
        categories = [cat.get("term") for cat in entry.findall(ATOM + "category") if cat.get("term")]
        if key in papers:
            previous = papers[key]["categories"]
            previous.extend(cat for cat in categories if cat not in previous)
        else:
            papers[key] = {"id": key, "title": title, "abstract": " ".join(summary.split()),
                           "authors": authors, "categories": categories}
    return list(papers.values()), len(entries) >= 2000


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


def refresh(ctx, args):
    settings = validate(ctx.settings)
    url = "https://rss.arxiv.org/atom/" + "+".join(sorted(settings["categories"]))
    raw = ctx.fetch_metadata(url, cache_seconds=900, min_interval=3, rate_group="arxiv.org")
    papers, capped = parse_feed(raw)

    # Another check today picks again. Only older editions count towards
    # deduplication, including editions from the first API.
    day = ctx.now.date().isoformat()
    dates = {key for key in ctx.storage if re.fullmatch(r"\d{4}-\d{2}-\d{2}", key)}
    past = [paper for date in sorted(dates, reverse=True) if date < day for paper in ctx.storage[date]["papers"]]
    seen = {paper["id"] for paper in past}
    examples = history_examples(_marked(ctx.storage), settings, past) if settings["personalized"] else ()
    # The feed holds one announcement. Keep what a check found in the one before.
    today, listed = ctx.storage.get(day, {}), {paper["id"] for paper in papers}
    previous = [paper for paper in today.get("papers", ()) if paper["id"] not in listed
                and today.get("categories") == settings["categories"]]
    picked, matched = shortlist(papers, settings, seen, examples, previous, past)
    ctx.storage[day] = {"papers": picked, "scanned": len(papers) + len(previous), "matched": matched,
                        "capped": capped, "categories": settings["categories"]}
    for expired in sorted(dates | {day}, reverse=True)[HISTORY:]:
        del ctx.storage[expired]
        ctx.dismiss(expired)
    count = sum(paper["id"] in listed for paper in picked)
    if ctx.scheduled and count:
        ctx.notify(f"{count} new paper{'s' if count != 1 else ''}", target=day)


def _snapshot(paper):
    """Keep what a card shows. The page supplies the paper, because the list it came from may have expired."""
    if (not isinstance(paper, dict) or any(type(paper.get(key)) is not kind for key, kind in SNAPSHOT.items())
            or not re.fullmatch(BASE_ID, paper["id"], re.I)
            or any(not isinstance(value, str) for key, kind in SNAPSHOT.items() if kind is list for value in paper[key])):
        raise ValueError("Choose a paper from your lists.")
    return {key: paper[key] for key in SNAPSHOT}


def mark(ctx, args):
    """Like or save a paper, or take either back. Return the entry this leaves, or None.
    Repeating a call changes nothing, so it is safe to retry."""
    paper = _snapshot(args.get("paper"))
    changes = {name: args[name] for name in MARKS if name in args}
    if not changes or any(type(value) is not bool for value in changes.values()):
        raise ValueError("Choose whether to like or save this paper.")
    # An id starts with its year and month. A value per month keeps years of
    # papers within the size limit of one value and the number of keys.
    shelf = "library/" + paper["id"].rsplit("/", 1)[-1][:4]
    data = ctx.storage.get(shelf, {"dataVersion": 1, "papers": {}})
    if data.get("dataVersion") != 1:
        raise ValueError("A newer Daily arXiv wrote this list. Update the extension to change it.")
    before = data["papers"].get(paper["id"])
    entry = dict(before or {**paper, "liked": "", "saved": ""})
    for name, on in changes.items():
        # The first time counts, also when two devices send the same change.
        entry[name] = (entry[name] or ctx.now.isoformat(timespec="seconds")) if on else ""
    after = entry if any(entry[name] for name in MARKS) else None
    if after == before:
        return after
    papers = {key: value for key, value in data["papers"].items() if key != paper["id"]}
    if after:
        papers[paper["id"]] = after
    if papers:
        ctx.storage[shelf] = {**data, "papers": papers}
    else:
        del ctx.storage[shelf]
    return after


actions = {"refresh": refresh, "mark": mark}
