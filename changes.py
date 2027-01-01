"""Compare adjacent, explicitly identified arXiv versions. Only the optional
comparison of the reader's two HTML extracts asks their AI model for help."""

import re

FIELDS = ("title", "authors", "abstract", "comment", "journal", "doi")
EXCERPT = 40_000  # characters from each version


def _key(value, pattern):
    if not isinstance(value, str) or not re.fullmatch(pattern, value, re.I | re.ASCII) or not value[0].isalnum():
        raise ValueError("Choose an arXiv paper from your lists.")
    return value


def _version(value):
    return type(value) is int and value > 0


def _complete(paper):
    """A card can have a shortened byline or abstract. Fetch those again."""
    authors = paper.get("authors", [])
    return (paper.get("title") and authors and len(authors) == paper.get("authorCount", len(authors))
            and "abstract" in paper and len(paper["abstract"]) < 5000)


def _link(paper):
    version = paper["version"]
    return {"version": version, "date": paper.get("updated", ""),
            "url": f"https://arxiv.org/abs/{paper['id']}v{version}"}


def _differences(before, after):
    def value(paper, field):
        text = ", ".join(paper[field]) if field == "authors" else paper.get(field, "")
        return " ".join(text.split())

    for field in FIELDS:
        old, new = value(before, field), value(after, field)
        if old != new:
            yield {"field": field, "before": old, "after": new}


def compare(ctx, args):
    """Read the version on the card, or ask arXiv for its latest if unnumbered.
    A list date alone never establishes the order of versions. Looking up an
    old day by submission date can give the paper as it stands today."""
    if __package__:  # Gamma loads server.py itself as the package.
        from . import BASE_ID, _days, _search
    else:
        from server import BASE_ID, _days, _search

    card = args.get("paper")
    key = _key(card.get("id") if isinstance(card, dict) else None, BASE_ID)
    version = card.get("version")
    if version is not None and not _version(version):
        raise ValueError("Choose a numbered arXiv version.")

    versions = {}
    for day in _days(ctx.storage):
        for paper in ctx.storage[day]["papers"]:
            if paper["id"] != key or not _version(paper.get("version")):
                continue
            # A refresh may have replaced an open, unnumbered card.
            if (version is None and day == args.get("date")
                    and all(card[k] == paper.get(k) for k in ("title", "abstract") if k in card)):
                version = paper["version"]
            if _complete(paper):
                versions.setdefault(paper["version"], paper)

    latest = version is None
    if latest:
        papers, *_ = _search(ctx, id_list=key, max_results=1)
        if len(papers) != 1 or papers[0]["id"] != key or not _version(papers[0].get("version")):
            raise ValueError("arXiv did not identify the latest version of this paper.")
        version = papers[0]["version"]
        versions[version] = papers[0]
    if version == 1:
        raise ValueError("This is the first version. There is no earlier version to compare.")

    prior = version - 1
    before, after = versions.get(prior), versions.get(version)
    # The announcement feed can omit optional fields. Check both records
    # before calling a missing field an addition or removal.
    source = "arxiv" if latest else "stored"
    if not before or not after or any((field in before) != (field in after) for field in FIELDS):
        source = "arxiv"
        wanted = [prior] if latest else [prior, version]
        ids = ",".join(f"{key}v{n}" for n in wanted)
        papers, *_ = _search(ctx, id_list=ids, max_results=len(wanted))
        found = {p["version"]: p for p in papers if p["id"] == key and _version(p.get("version"))}
        if any(n not in found for n in wanted):
            raise ValueError(f"arXiv did not return both v{prior} and v{version} for this paper.")
        before, after = found[prior], after if latest else found[version]

    return {"id": key, "before": _link(before), "after": _link(after), "latest": latest,
            "source": source, "changes": list(_differences(before, after))}


def compare_text(ctx, args):
    """A separate, explicit request. Neither extracts nor answers are stored."""
    if __package__:
        from . import BASE_ID, _language, writing
    else:
        from server import BASE_ID, _language, writing

    key = _key(args.get("id"), BASE_ID)
    before, after, texts = args.get("before"), args.get("after"), args.get("texts")
    if not _version(before) or not _version(after) or after != before + 1:
        raise ValueError("Choose two successive versions of one paper.")
    if (not isinstance(texts, list) or len(texts) != 2
            or any(not isinstance(text, str) or not text[:EXCERPT].strip() for text in texts)):
        raise ValueError("The text of both arXiv versions is needed for a comparison.")
    system = ("Explain substantive changes between two versions of a research paper in two or three short sentences. "
              "Compare methods, results and conclusions. Cite concrete evidence from both excerpts. "
              "These are partial HTML extracts that may be truncated and may omit sections, figures and equations. "
              "Do not infer a deletion or addition just because something is absent in one excerpt. "
              "If the excerpts show no clear change, say so. Keep formulas in TeX between $ signs. "
              f"Write in the language with the code {_language(ctx, args)}." + writing.MATERIAL)
    prompt = (f"What changed in arXiv:{key}?\n\nEarlier version v{before}\n{texts[0][:EXCERPT]}"
              f"\n\nLater version v{after}\n{texts[1][:EXCERPT]}")
    summary = writing._short(ctx.ai.text(prompt, system))
    if not summary:
        raise ValueError("The AI gave no comparison. Try again.")
    return {"summary": summary, "partial": True}
