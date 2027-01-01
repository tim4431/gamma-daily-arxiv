"""Find papers close to one the reader picked, without changing the feed."""

import re
from heapq import nlargest
from itertools import combinations

if __package__:
    from . import ranking
else:
    import ranking


def _query(title, categories):
    """Search for at least two title words. Only plain tokens enter arXiv's query language."""
    words = [word for word in ranking._features({"title": title})
             if re.fullmatch(r"[a-z][a-z0-9]{1,39}", word) and word not in ("not", "andnot")]
    pairs = combinations(nlargest(4, words, key=len), 2)
    titles = " OR ".join(f"(ti:{a} AND ti:{b})" for a, b in pairs)
    if not titles:
        return ""
    scope = " OR ".join("cat:" + category for category in categories)
    # Bound the URL even for a reader following hundreds of categories.
    # The returned papers are checked against the full list in either case.
    return f"({scope}) AND ({titles})" if len(scope) <= 800 else titles


def _nearest(seed, papers):
    """Use the feed's evidence threshold, with no boost for shared authors."""
    index, vectors = ranking._vectors(papers, [seed])
    for paper, vector in zip(papers, vectors):
        overlap = {term: weight * index[term][0][1] for term, weight in vector.items() if term in index}
        score = sum(overlap.values())
        strong, reason = ranking._evidence(overlap, score, None)
        if strong:
            yield score, paper, reason["terms"]


def find(ctx, args):
    """Search retained lists and marks locally. Only an explicit online request
    adds a page of arXiv results. Only categories and title words go to arXiv."""
    if __package__:  # Gamma loads server.py itself as the package.
        from . import SNAPSHOT, _days, _feedback, _preferences, _search, _shelf, _snapshot, _switch
    else:
        from server import SNAPSHOT, _days, _feedback, _preferences, _search, _shelf, _snapshot, _switch

    seed = _snapshot(args.get("paper"))
    settings = _preferences(ctx)
    query = _query(seed["title"], settings["categories"])
    online = _switch(args, "online", False) and bool(query)
    positive, disliked = _feedback(ctx.storage)
    marked = {key: paper for _, key, paper, _, _ in positive}
    pool, listed, revisions = {}, {}, set()
    for day in _days(ctx.storage):
        for paper in ctx.storage[day]["papers"]:
            key = paper["id"]
            if paper.get("revised") and not settings["includeUpdates"]:
                revisions.add(key)
                continue
            # Days are newest first. Prefer the list's byline and date to a saved copy.
            pool.setdefault(key, paper)
            listed.setdefault(key, day)
    for key, paper in marked.items():
        if paper.get("revised") and not settings["includeUpdates"]:
            revisions.add(key)
            continue
        pool.setdefault(key, paper)
    if online:
        page, _, _ = _search(ctx, search_query=query, sortBy="relevance", sortOrder="descending", max_results=100)
        categories = set(settings["categories"])
        for paper in page:
            if not categories.isdisjoint(paper["categories"]):
                pool.setdefault(paper["id"], paper)

    # A revision alone cannot reappear via a mark or a search result.
    blocked = {seed["id"], *disliked} | (revisions - listed.keys())
    papers = [paper for paper, *_ in ranking.unseen(pool.values(), settings, blocked)]
    best = nlargest(8, _nearest(seed, papers), key=lambda row: row[0])
    cards = ranking.cards([paper for _, paper, _ in best], settings)
    results = []
    for card, (_, _, terms) in zip(cards, best):
        key = card["id"]
        marks = ctx.storage.get(_shelf(key), {}).get("papers", {}).get(key, {}) if key in marked else {}
        snapshot = {field: card[field] for field in (*SNAPSHOT, "version", "revised", "announced") if field in card}
        source = "list" if key in listed else "library" if key in marked else "arxiv"
        results.append({**snapshot, "terms": terms, "listed": listed.get(key, ""), "source": source,
                        "liked": bool(marks.get("liked")), "saved": bool(marks.get("saved"))})
    return {"papers": results, "online": online, "canSearch": bool(query)}
