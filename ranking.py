"""Local ranking of arXiv submissions. All evidence belongs to one refresh."""

import re
import unicodedata
from bisect import bisect_left
from collections import Counter, defaultdict
from heapq import nlargest
from itertools import islice
from math import log, sqrt
from typing import NamedTuple

LIMIT = 25         # papers the feed of a day starts with
OUTSIDE = 5        # every fifth of them comes from outside what the reader follows
FOLLOWING = 0.5    # what a followed author adds to the rank in the feed
AUTHOR_BOOST = 0.15
CLOSE = 0.12       # the least similarity of a discovery
BYLINE = 20
# What a score of the reader's AI model adds, from unrelated (0) to central (3).
# Central counts nearly as much as a followed author, related as a keyword in
# the title or a close paper, and nearby less than a shared author: it only
# orders the rest. From related on, the model recommends a paper.
RATED = (0, 0.1, 0.25, 0.45)
RECOMMENDS = 2


def _fold(value):
    if value.isascii():
        return value.casefold()
    return "".join(c for c in unicodedata.normalize("NFKD", value.casefold())
                   if not unicodedata.combining(c))


_LETTERS = {"ss": "ß", "ae": "æ", "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å",
            "o": "ø", "O": "Ø", "l": "ł", "L": "Ł", "i": "i", "j": "j"}


def _bare(value):
    """A name without its TeX, as in Tom\\'as, M{\\"u}ller, Toma\\v{z} or So{\\l}tan, and without the affiliation of Ada Li (Some Lab)."""
    value = re.sub(r"\\(ss|ae|AE|oe|OE|aa|AA|[oOlLij])(?![A-Za-z])\s*", lambda sign: _LETTERS[sign[1]], value)
    value = re.sub(r"""\\(?:['"^`~=.]|[vucHkr](?![A-Za-z]))\s*""", "", value)
    return re.sub(r"\([^()]*\)", " ", value.replace("{", "").replace("}", ""))


def _name(value):
    return tuple(re.findall(r"[^\W_]+", _fold(_bare(value))))


def _matches(wanted, person):
    if not wanted or not person or wanted[-1] != person[-1]:
        return False
    given, other = wanted[:-1], person[:-1]
    # Jian-Wei Pan also signs as Jianwei Pan.
    if "".join(given) == "".join(other):
        return True
    # A paper can leave out the middle initial of Eric Y. Ma.
    if len(given) > len(other):
        given = given[:1] + tuple(part for part in given[1:] if len(part) > 1)
    return len(given) <= len(other) and all(a == b or (min(len(a), len(b)) == 1 and a[0] == b[0])
                                            for a, b in zip(given, other))


def follows(followed, name):
    """Whether following ``followed`` covers a paper signed ``name``."""
    return _matches(_name(followed), _name(name))


def distinct(names):
    """Each author once, whether typed as Vladan Vuletić or Vladan Vuletic."""
    kept = {}
    for name in names:
        *given, surname = _name(name) or ("", name)
        kept.setdefault(("".join(given), surname), name)
    return list(kept.values())


class Follows:
    """The followed authors by surname, as a long list meets every name of every
    paper. ``others`` holds more names that some of them sign with."""

    def __init__(self, authors=(), others=None):
        self.authors = authors
        self.surnames = defaultdict(list)
        for place, author in enumerate(authors):
            for name in filter(None, map(_name, [author, *(others or {}).get(author, ())])):
                self.surnames[name[-1]].append((place, name))

    def _places(self, name):
        person = _name(name) if self.surnames else ()
        return [place for place, want in self.surnames.get(person[-1], ()) if _matches(want, person)] if person else []

    def among(self, names):
        """The followed authors who sign as one of these, in the reader's order."""
        return [self.authors[place] for place in sorted({place for name in names for place in self._places(name)})]

    def byline(self, names):
        """A list of reasonable size, even for huge collaborations. The people
        this reader follows stay on it, and so does the last author, who often
        leads the group."""
        if len(names) <= BYLINE:
            return names
        keep = {len(names) - 1, *(i for i, name in enumerate(names) if self._places(name))}
        keep.update(islice((i for i in range(len(names)) if i not in keep), max(0, BYLINE - len(keep))))
        return [names[i] for i in sorted(keep)]


def _regular_noun(word):
    # Only handle a simple trailing s. Keep endings such as analysis,
    # physics and glass intact, as well as numbers and chemical symbols.
    if not re.fullmatch("[a-z]{3,}", word):
        return False
    if word.endswith("s") and len(word) == 3:
        return False
    return not word.endswith(("ss", "is", "us", "ics", "ies", "ous", "as"))


def _phrase_key(phrase):
    words = re.split(r"[ ‐–—-]", _fold(phrase))
    if _regular_noun(words[-1]):
        words[-1] = words[-1].removesuffix("s")
    return " ".join(words)


class _Phrase(NamedTuple):
    term: str
    required: str
    regex: re.Pattern

    def matches(self, text):
        # Most abstracts miss most keywords. Test a mandatory literal
        # before asking the regex engine to check every word boundary.
        return self.required in text and bool(self.regex.search(text))


def _phrases(terms, variants=False):
    # A short term such as "AI" shouldn't match "pair".
    patterns = []
    for term in terms:
        required = folded = _fold(term)
        value = re.escape(folded)
        # Keep punctuation in technical terms such as C++ and U(1) literal.
        if variants and re.fullmatch(r"\w+(?:[ ‐–—-]\w+)*", folded):
            words = re.split(r"[ ‐–—-]", folded)
            last = words[-1]
            if re.fullmatch(r"[A-Z]{3,8}s?", term):
                words[-1] = term.removesuffix("s").lower() + "s?"
            elif _regular_noun(last):
                words[-1] = last.removesuffix("s") + "s?"
            required = max((word.removesuffix("s?") for word in words), key=len)
            value = r"[ ‐–—-]".join(words)
        patterns.append(_Phrase(term, required, re.compile(r"(?<!\w)" + value + r"(?!\w)")))
    return patterns


# Ignore common abstract boilerplate. Other frequent terms are downweighted
# from this particular pool of papers (e.g. "quantum" in a quant-ph feed).
STOP = set("""
a about above across after all also an and are as at be been between both by can could
do each for from has have here how in into is it its may more most new no of on or our
over show shows such than that the their these this those through to under use used using
we when where which will with without work paper present propose study results based
""".split())


def _features(paper):
    """Saturate abstract repetitions. Titles and adjacent title words carry more weight."""
    terms = {}
    for field in ("abstract", "title"):
        previous = None
        for word in re.findall(r"[^\W_]+", _fold(paper.get(field, "")[:5000])):
            if word in STOP or len(word) < 2 or word.isnumeric():
                previous = None
                continue
            if field == "title":
                terms[word] = 4
                if previous:
                    terms[previous + " " + word] = 3
            else:
                terms[word] = min(2, terms.get(word, 0.5) + 0.5)
            previous = word
    return terms


def history_examples(marks, settings, past):
    """Rebuild from this account on refresh. Removing a mark needs no model update."""
    # Past follows and imported titles are weaker evidence than a deliberate mark.
    marked = sorted(marks, key=lambda row: row[:2], reverse=True)
    examples = [(paper, source, weight) for _, _, paper, source, weight in marked]
    ids = {paper["id"] for paper, _, _ in examples}
    # Check today's follows against the original byline. Old follow
    # badges can refer to an author the reader has since unfollowed.
    wanted, _ = _wanted(settings)
    examples.extend((paper, "followed", 0.6) for paper in past if paper["id"] not in ids and paper.get("title")
                    and wanted.among(paper.get("authors", [])))
    titles = {_fold(paper["title"]) for paper, _, _ in examples}
    for title in settings["libraryTitles"]:
        folded = _fold(title)
        if folded not in titles:
            titles.add(folded)
            examples.append(({"title": title}, "library", 0.7))
    return examples


def _evidence(overlap, similarity, author):
    """Distinguish weak ranking signals from matches that can widen a filter."""
    words = sorted((word for word in overlap if " " not in word), key=overlap.get, reverse=True)
    # Require a second substantial word or a full name. An incidental word
    # in two abstracts shouldn't turn a one-word overlap into a discovery.
    supported = len(words) >= 2 and overlap[words[1]] >= 0.15 * overlap[words[0]]
    strong = similarity >= CLOSE and (supported or bool(author))
    if author and similarity < AUTHOR_BOOST:
        return strong, {"author": author}
    terms = words[:2] if supported else words[:1]
    # Show an actual shared phrase in its original order when possible.
    if supported:
        for phrase in (" ".join(terms), " ".join(reversed(terms))):
            if phrase in overlap:
                return strong, {"terms": [phrase]}
    return strong, {"terms": terms}


def _vectors(papers, seeds):
    # Estimate rarity from the feed alone. Liking many papers about a
    # subject should never make its vocabulary less distinctive. Process
    # one abstract at a time to keep large announcements inexpensive.
    counts = Counter(term for paper in papers for term in _features(paper))
    size = len(papers)
    idf = [1 + log((1 + size) / (1 + max(1, n))) for n in range(size + 1)]

    def normalized(paper):
        weighted = {term: tf * idf[counts[term]] for term, tf in _features(paper).items()}
        norm = sqrt(sum(value * value for value in weighted.values()))
        return {term: value / norm for term, value in weighted.items()}

    index = defaultdict(list)
    for i, paper in enumerate(seeds):
        for term, value in normalized(paper).items():
            index[term].append((i, value))
    return index, map(normalized, papers)


def _submission_month(paper):
    """The original YYYYMM, including older identifiers like hep-th/9901001."""
    key = paper["id"]
    month = key.rsplit("/", 1)[-1][:4]
    return ("19" if "/" in key and month.startswith("9") else "20") + month


def _recommendations(papers, examples, disliked):
    """Find the closest positive examples and the strongest textual match to a dislike.

    Keep interests separate: one good match on an occasional topic can beat
    many weak matches on a more common one. Only compare pairs sharing a
    feature, and never let a paper recommend itself on a same-day refresh.
    """
    seeds = [paper for paper, _, _ in examples]
    seeds.extend(paper for paper in disliked if paper.get("dislikeReason") != "already_read")
    if not papers or not seeds:
        return {}, {}
    index, candidates = _vectors(papers, seeds)

    # Unlike an explicit follow, a surname or initials alone are too
    # ambiguous to infer a preference. Limit the effect of large collaborations.
    def names(paper):
        for author in Follows().byline(paper.get("authors", [])):
            parts = _name(author)
            if len(parts) >= 2 and len(parts[0]) > 1:
                yield parts, author

    def senior(paper):
        return _name(paper["authors"][-1]) if paper.get("authors") else ()

    authors = defaultdict(list)
    library_titles = {}
    for i, (seed, source, _) in enumerate(examples):
        if source == "library":
            library_titles[i] = _fold(seed["title"])
        for parts, _ in names(seed):
            authors[parts].append(i)

    def overlap(features, i):
        """What a paper shares with one example. The index lists the examples in order."""
        for term, value in features.items():
            found = index.get(term, ())
            at = bisect_left(found, (i,))
            if at < len(found) and found[at][0] == i:
                yield term, value * found[at][1]

    recommendations, penalties = {}, {}
    for paper, features in zip(papers, candidates):
        # Years of saved papers make a long list of examples. So add up the
        # similarities first, and look closer only at the best ones.
        similarities = [0.0] * len(seeds)
        for term, value in features.items():
            for i, other in index.get(term, ()):
                similarities[i] += value * other
        people = {i: author for parts, author in names(paper) for i in authors.get(parts, ())}
        title = _fold(paper["title"]) if library_titles else ""
        neighbors = []
        for i, (seed, _, weight) in enumerate(examples):
            similarity = similarities[i]
            boost = 0
            if i in people:
                # The same last author on both is most often the same group.
                boost = AUTHOR_BOOST * (1.5 if senior(paper) == senior(seed) else 1)
            score = weight * (similarity + boost)
            if score >= 0.08 and paper["id"] != seed.get("id") and title != library_titles.get(i):
                neighbors.append((score, i))
        neighbors.sort(key=lambda row: row[0], reverse=True)

        # A dislike needs two substantial shared words, even for a shared
        # author. Several near-identical dislikes still count just once.
        penalty = 0
        for i in range(len(examples), len(seeds)):
            similarity = similarities[i]
            if similarity < CLOSE:
                continue
            choice = seeds[i].get("dislikeReason")
            # Age feedback only concerns revisions as old as the rejected
            # paper. New work on the same subject carries no penalty.
            if choice == "too_old" and (not paper.get("revised") or _submission_month(paper) > _submission_month(seeds[i])):
                continue
            amount = similarity * (1.5 if choice == "not_relevant" else 1)
            if amount > penalty and _evidence(dict(overlap(features, i)), similarity, None)[0]:
                penalty = amount
        if penalty:
            penalties[paper["id"]] = penalty

        def reason(i):
            strong, evidence = _evidence(dict(overlap(features, i)), similarities[i], people.get(i))
            return strong, {"source": examples[i][1], **evidence}

        close = list(islice(((score, i) for score, i in neighbors if similarities[i] >= CLOSE and reason(i)[0]), 2))
        if close:
            # A second close example corroborates the best one. Bound the
            # bonus so a large collection on one topic can't swamp the rest.
            score, i = close[0]
            score += sum(0.2 * other for other, _ in close[1:])
        elif neighbors:
            # A single word can account for most of a very short title.
            # Give it at most the same influence as an author match.
            score, i = max(((min(score, examples[i][2] * AUTHOR_BOOST), i) for score, i in neighbors),
                           key=lambda row: (row[0], -row[1]))
        else:
            continue
        recommendations[paper["id"]] = (score, bool(close), reason(i)[1])
    return recommendations, penalties


# Tracked keywords and the phrases associated with them.

def _topic_hits(title, abstract, topics):
    """Count the two fields independently. Never join a title to the first abstract word."""
    hits = {}
    for topic in topics:
        in_title = topic.matches(title)
        mentions = list(islice(topic.regex.finditer(abstract), 4)) if topic.required in abstract else []
        if in_title or mentions:
            hits[topic.term] = (in_title, len(mentions), mentions[0].start() if mentions else None)
    return hits


def _topic_scores(candidates, hits):
    """BM25-style phrase ranking with separate title and abstract weights."""
    frequency = Counter(topic for paper in candidates for topic in paper["matches"])
    if not frequency:
        return {}
    size = len(candidates)
    lengths = {p["id"]: len(p["abstract"].split()) for p in candidates}
    average = max(1, sum(lengths.values()) / size)
    # Bound the rarity adjustment. A broad keyword is still an explicit choice.
    weights = {term: 0.24 + 0.10 * log((size + 1) / (n + 1)) / log(size + 1)
               for term, n in frequency.items()}
    scores = {}
    for paper in candidates:
        key = paper["id"]
        fields = hits[key]
        if not fields:
            continue
        length = 0.65 + 0.35 * lengths[key] / average
        values = []
        for term, (title, count, start) in fields.items():
            tf = 5 * title + count / length
            score = weights[term] * tf / (tf + 1.2) + 0.05 * title
            values.append((score, start))
        values.sort(key=lambda item: item[0], reverse=True)
        # Additional keywords help, but a list of passing mentions shouldn't dominate.
        scores[key] = sum(factor * score for factor, (score, _) in zip((1, 0.35, 0.15), values))
        if values[0][1] is not None:
            paper["abstractFocus"] = values[0][1]
    return scores


# Short phrases recurring near a tracked term can identify related papers
# even before the reader has liked one. Avoid common academic boilerplate.
CONTEXT_STOP = STOP | set("""
first time high low large small recent different several many approach method methods
result experimental theoretical demonstrate consider provide performance important
""".split())


def _pairs(text):
    previous = None
    for word in re.findall(r"[^\W_]+|[.,;:!?]", text):
        if len(word) < 3 or word in CONTEXT_STOP or word.isnumeric():
            previous = None
            continue
        if previous and previous != word:
            yield previous + " " + word
        previous = word


def _definitions(text):
    """Extract unambiguous spelling evidence such as 'surface code decoding (SCD)'."""
    for match in re.finditer(r"\(([A-Z]{3,8})s?\)", text):
        short = match[1]
        words = re.findall(r"[a-zA-Z]+", text[max(0, match.start() - 100):match.start()])[-len(short):]
        if "".join(word[0] for word in words).upper() == short:
            yield short, _phrase_key(" ".join(words))
    for match in re.finditer(r"\b([A-Z]{3,8})s? \(([A-Za-z -]{5,100})\)", text):
        words = re.findall(r"[a-zA-Z]+", match[2])
        if "".join(word[0] for word in words).upper() == match[1]:
            yield match[1], _phrase_key(" ".join(words))


def _nearby_pairs(title, abstract, term, in_title, start):
    # Keep the window in the same sentence. A passing mention in a survey
    # says little about the terminology several sentences later.
    phrases = set(_pairs(title)) if in_title else set()
    if start is None:
        nearby = abstract[:160].split(". ")[0]
    else:
        left = abstract[max(0, start - 100):start].rsplit(". ", 1)[-1]
        right = abstract[start:start + len(term) + 100].split(". ")[0]
        nearby = left + right
    phrases.update(_pairs(nearby))
    return {_phrase_key(p) for p in phrases} - {_phrase_key(p) for p in _pairs(_fold(term))}


def _topic_vocabulary(candidates, hits, past, topics, exclude):
    """Learn from direct mentions only. Inferred matches never train the next refresh."""
    contexts = defaultdict(Counter)
    definitions = defaultdict(set)
    anchors = defaultdict(set)
    for paper in [*sorted(candidates, key=lambda p: p["id"]), *past]:
        # A paper with another meaning of the same acronym matters even
        # if that paper doesn't match any keyword.
        title, abstract = paper.get("title", ""), paper.get("abstract", "")
        fields = hits.get(paper["id"])
        if fields is None:
            folded_title, folded_abstract = _fold(title), _fold(abstract)
            text = folded_title + "\n" + folded_abstract
            if any(muted.matches(text) for muted in exclude):
                continue
            fields = _topic_hits(folded_title, folded_abstract, topics)
        for field in (title, abstract):
            if "(" in field:
                for short, long in _definitions(field):
                    definitions[short].add(long)

        if not fields:
            continue
        title, abstract = _fold(title), _fold(abstract)
        for term, (in_title, _, start) in fields.items():
            if title in anchors[term]:
                continue
            anchors[term].add(title)
            contexts[term].update(_nearby_pairs(title, abstract, term, in_title, start))

    # Bound expansions and require independent evidence. A single explicit
    # definition is enough for an acronym, unless there are competing senses.
    links = defaultdict(list)
    for topic, counts in contexts.items():
        for pair, n in nlargest(12, counts.items(), key=lambda item: (item[1], item[0])):
            if n >= 2:
                links[pair].append((n, len(anchors[topic]), topic))
    tracked = {_phrase_key(t.term): t.term for t in topics}
    aliases = []
    for short, meanings in definitions.items():
        if len(meanings) != 1:
            continue
        long, = meanings
        if long in tracked:
            aliases.append((tracked[long], re.compile(r"\b" + short + r"s?\b")))
        if short.lower() in tracked:
            phrase = _phrases([long], variants=True)[0]
            aliases.append((tracked[short.lower()], re.compile(phrase.regex.pattern, re.I)))
    return links, aliases


def _topic_links(candidates, hits, past, topics, exclude):
    outside = [p for p in candidates if not p["matches"]]
    if not topics or not outside:
        return {}
    links, aliases = _topic_vocabulary(candidates, hits, past, topics, exclude)
    if not links and not aliases:
        return {}

    evidence = defaultdict(list)
    inferred = []
    frequency = Counter()
    for paper in outside:
        key = paper["id"]
        title, abstract = paper["title"], paper["abstract"]
        for topic, pattern in aliases:
            if match := pattern.search(title + "\n" + abstract):
                evidence[key].append((0.23 if match.start() < len(title) else 0.14, topic, match[0]))
        # Require a shared phrase in the title or repeated in the abstract.
        if not links:
            continue
        pairs = Counter(_pairs(_fold(abstract)))
        titles = set(_pairs(_fold(title)))
        observed = set()
        for phrase in titles | pairs.keys():
            pair = _phrase_key(phrase)
            if pair not in links:
                continue
            observed.add(pair)
            if phrase in titles or pairs[phrase] >= 2:
                inferred.append((key, pair, phrase, phrase in titles))
        frequency.update(observed)

    # Ignore phrases just as common outside the topic. Leave this paper
    # out of its own comparison group.
    for key, pair, phrase, in_title in inferred:
        background = (frequency[pair] - 1) / max(1, len(outside) - 1)
        for n, total, topic in links[pair]:
            if n / total > background:
                score = (0.14 if in_title else 0.10) + 0.01 * min(6, n)
                evidence[key].append((score, topic, phrase))
    related = {}
    for key, options in evidence.items():
        score, topic, phrase = max(options)
        related[key] = (score, True, {"source": "topic", "topic": topic, "terms": [phrase]})
    return related


FOLLOWED, RELATED, OTHER = 2, 1, 0


class _Candidate(NamedTuple):
    paper: dict
    group: int
    lead: int
    relevance: float
    title_hits: int


def _select(ranked, room, page_size):
    """The feed of a day, best first, reranked as it fills. Then the rest of
    what the reader follows, and how many papers the feed leaves out."""
    shown = Counter()
    redundancy = defaultdict(float)
    words = {item.paper["id"]: set(re.findall(r"[^\W_]+", _fold(item.paper["title"]))) - STOP
             for item in ranked if item.relevance}

    def priority(item):
        paper, relevance = item.paper, item.relevance
        # A small coverage bonus gives equally good work on a less represented
        # tracked topic a chance. Similar titles get diminishing returns.
        if relevance > 0:
            coverage = min((shown[t] for t in paper["matches"]), default=None)
            if coverage is not None:
                relevance += 0.04 / (1 + coverage)
            relevance *= 1 - 0.45 * redundancy[paper["id"]]
        return item.lead, relevance, item.title_hits, len(paper["matches"]), paper["id"]

    picked, followed = [], 0
    while ranked and len(picked) < room:
        outside = len(picked) % OUTSIDE == OUTSIDE - 1
        # Counted for each stretch of the feed, so a longer one starts like the short one.
        enough = followed >= page_size // 2 * (len(picked) // page_size + 1)

        def place(item):
            if item.group == FOLLOWED:
                return OTHER - 1 if enough else FOLLOWED
            return FOLLOWED + 1 if outside and item.group == RELATED else item.group
        position = max(range(len(ranked)), key=lambda i: (place(ranked[i]), priority(ranked[i])))
        item = ranked.pop(position)
        paper = item.paper
        followed += item.group == FOLLOWED
        picked.append(paper)
        shown.update(paper["matches"])
        title = words.pop(paper["id"], set())
        if len(title) >= 3:
            for key, other in words.items():
                common = len(title & other)
                if common >= 3:
                    similarity = common / (len(title) + len(other) - common)
                    redundancy[key] = max(redundancy[key], 2 * similarity - 1)
    rest = sorted((item for item in ranked if item.paper["followed"] or item.paper["matches"]), key=priority, reverse=True)
    return picked, [item.paper for item in rest], len(ranked)


def _wanted(settings):
    return (Follows(settings["authors"], settings.get("names")),
            _phrases(settings["topics"], variants=settings.get("personalized", True)))


def _card(paper, title, abstract, authors, topics):
    """What a card shows of a paper, and where it has the keywords."""
    fields = _topic_hits(title, abstract, topics)
    return {**paper, "authors": authors.byline(paper["authors"]),
            "authorCount": paper.get("authorCount", len(paper["authors"])),
            "followed": authors.among(paper["authors"]),
            "matches": list(fields), "abstract": paper["abstract"][:5000]}, fields


def _keywords(settings):
    """The followed keywords by how the reader's AI model may spell them."""
    return {topic.casefold(): topic for topic in settings["topics"]}


def cards(papers, settings):
    """Papers with what the reader follows now. Nothing ranks or hides them.
    The keywords the AI model sorted a paper under count while they are
    followed and the model ranks. They stay stored, for when it ranks again."""
    ranks = settings.get("personalized", True) and settings.get("aiRanking")
    wanted, named = _wanted(settings), _keywords(settings) if ranks else {}
    found = []
    for paper in papers:
        card = _card(paper, _fold(paper["title"]), _fold(paper["abstract"]), *wanted)[0]
        given = card.pop("sorted", None)
        terms = [named.get(term.casefold()) for term in given if isinstance(term, str)] if isinstance(given, list) else []
        if terms := [term for term in dict.fromkeys(terms) if term and term not in card["matches"]]:
            card["matches"], card["sorted"] = [*card["matches"], *terms], terms
        found.append(card)
    return found


def unseen(papers, settings, seen):
    """The papers a feed chooses from, with their folded title and abstract:
    none that an earlier list had, and none with a muted phrase."""
    exclude = _phrases(settings["exclude"], variants=settings.get("personalized", True))
    for paper in papers:
        if paper["id"] in seen:
            continue
        title = _fold(paper["title"])
        abstract = _fold(paper["abstract"])
        text = title + "\n" + abstract
        if not any(muted.matches(text) for muted in exclude):
            yield paper, title, abstract


def shortlist(papers, settings, seen, examples=(), past=(), room=LIMIT, ratings=None, disliked=()):
    """The feed of a day, what else the reader follows in it, and how many
    papers are left for a longer feed. The feed recommends: at most half of it
    is what the reader follows, as long as there is something else. Without personalization it
    holds direct matches alone. ``ratings`` are what the reader's AI model
    said of some papers: ``{id: (score, keyword or "")}``."""
    personalized = settings.get("personalized", True)
    authors, topics = _wanted(settings)
    exclude = _phrases(settings["exclude"], variants=personalized)
    candidates, hits = [], {}
    for paper, title, abstract in unseen(papers, settings, seen):
        result, hits[paper["id"]] = _card(paper, title, abstract, authors, topics)
        for key in ("recommendation", "abstractFocus", "sorted"):
            result.pop(key, None)
        candidates.append(result)

    related, penalties = _recommendations(candidates, examples, disliked) if personalized else ({}, {})
    topic_scores = _topic_scores(candidates, hits) if personalized else {}
    if personalized:
        for key, link in _topic_links(candidates, hits, past, topics, exclude).items():
            if key not in related or not related[key][1] or related[key][0] < link[0]:
                related[key] = link
    rated, named = (ratings or {}) if personalized else {}, _keywords(settings)
    ranked = []
    for paper in candidates:
        in_title = sum(title for title, _, _ in hits[paper["id"]].values())
        followed, matches = paper["followed"], paper["matches"]
        affinity, strong, reason = related.get(paper["id"], (0, False, None))
        score, keyword = rated.get(paper["id"], (0, ""))
        if score >= RECOMMENDS:
            # The model can tell a keyword's subject where the paper words it otherwise.
            keyword = named.get(keyword.casefold())
            keyword = keyword if keyword not in matches else None
            if not (followed or matches) and (keyword or not strong):
                # Version 0.7 shows the terms of any reason, and goes back to it without them.
                reason = {"source": "ai", "terms": [], **({"topic": keyword} if keyword else {})}
            if keyword:
                matches.append(keyword)
                paper["sorted"] = [keyword]
            strong = True
        # A close dislike can outweigh an inferred recommendation. Explicit
        # author and keyword matches still belong in the Followed list.
        relevance = affinity + topic_scores.get(paper["id"], 0) + RATED[score] + (
            FOLLOWING * (0.8 + 0.2 * len(followed)) if personalized and followed else 0)
        if penalty := penalties.get(paper["id"]):
            relevance -= penalty
            if relevance <= 0:
                strong, reason = False, None
        # Without anything to follow, all papers compete on equal terms.
        group = FOLLOWED if followed or matches or not (settings["authors"] or topics) else RELATED if strong else OTHER
        if group == OTHER:
            if not personalized:
                continue
            reason = None   # one shared word orders the rest, but explains nothing
        if reason:
            paper["recommendation"] = reason
        # Turning personalization off restores the original literal title,
        # abstract and newest-first ordering, with followed authors on top.
        ranked.append(_Candidate(paper, group, 0 if personalized else len(followed), relevance, in_title))
    return _select(ranked, room, settings.get("pageSize", LIMIT))
