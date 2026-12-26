"""Which arXiv paper a library paper is: by its number, its DOI, or its title
and authors. A pair that only looks right is left for the reader to check."""

import re
from difflib import SequenceMatcher

if __package__:
    from .ranking import STOP, _fold, _matches, _name
else:
    from ranking import STOP, _fold, _matches, _name

BATCH = 10        # papers in one search. The address of a longer one gets too long
RESULTS = 100     # a common title brings many others along
LIKELY = 0.75
FIELDS = {"key": 200, "title": 1000, "doi": 300, "arxiv": 40}


GREEK = dict(zip("αβγδεζηθικλμνξοπρστυφχψω", (
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi omicron pi rho sigma tau "
    "upsilon phi chi psi omega").split()))
SYMBOLS = frozenset(GREEK.values())


def _words(title, symbols=True):
    """The words of a title. Registries put markup into it, and arXiv has TeX.
    A Greek letter can be all that sets two papers apart, so it becomes a word."""
    def named(command):
        name = command[1].casefold()
        return f" {name} " if symbols and name in SYMBOLS else " "

    title = re.sub(r"\\(?:var(?=[a-z]))?([a-zA-Z]+)", named, re.sub(r"</?[a-zA-Z][^<>]*>", " ", title))
    title = "".join(f" {GREEK[letter]} " * symbols if letter in GREEK else letter for letter in _fold(title))
    return re.findall(r"[^\W_]+", title)


def _people(authors):
    # "Rui Campos, Jr." signs with his surname too.
    return [name for name in (_name(re.sub(r",?\s(?:Jr\.?|Sr\.?|I{2,3}|IV)$", "", author.strip())) for author in authors) if name]


def _surnames(authors):
    return [name[-1] for name in _people(authors)]


def ends(authors, most=200):
    """Enough of a large collaboration to compare it by, with its last author."""
    return authors if len(authors) <= most else [*authors[:most - 1], authors[-1]]


def read(papers, limit=100):
    """The papers of a request, checked."""
    if not isinstance(papers, list) or not 0 < len(papers) <= limit:
        raise ValueError(f"Send 1 to {limit} papers.")
    for paper in papers:
        if (not isinstance(paper, dict) or any(not isinstance(paper.get(field, ""), str) for field in FIELDS)
                or not paper.get("key") or not isinstance(paper.get("authors", []), list)
                or any(not isinstance(name, str) for name in paper.get("authors", []))):
            raise ValueError("Send papers with a title and authors.")
    return [{**{field: paper.get(field, "").strip()[:most] for field, most in FIELDS.items()},
             "authors": [name[:200] for name in ends(paper.get("authors", []))]} for paper in papers]


def clause(paper):
    """One paper in arXiv's query language, or "" if there is nothing to go by.
    A published title can differ from the one on arXiv, so the first and last
    author with one word of it are enough to look at."""
    words = sorted({word for word in _words(paper["title"], symbols=False) if re.fullmatch("[a-z]{3,}", word) and word not in STOP},
                   key=lambda word: (-len(word), word))[:6]
    people = [name for name in _surnames(paper["authors"]) if re.fullmatch("[a-z]{2,}", name)]
    ways = []
    if re.fullmatch(r'10\.\d{4,9}/[^\s"\\]+', paper["doi"]):
        ways.append(f'doi:"{paper["doi"]}"')
    if words:
        # A short title alone would match too many papers.
        ways.append(" AND ".join([f"ti:{word}" for word in words] + [f"au:{name}" for name in people[:1] if len(words) < 4]))
        if len(people) > 1:
            ways.append(f"au:{people[0]} AND au:{people[-1]} AND (" + " OR ".join(f"ti:{word}" for word in words) + ")")
    return "(" + " OR ".join(f"({way})" for way in ways) + ")" if ways else ""


def _likeness(paper, other):
    """How alike two papers are, whether the title is the same, and whether an author is too."""
    words, others = _words(paper["title"]), _words(other["title"])
    mine, theirs = "".join(words), "".join(others)
    people, authors = _surnames(paper["authors"]), _surnames(other["authors"])
    shared = not people or bool(set(people) & set(authors))
    alike = SequenceMatcher(None, mine, theirs, autojunk=False).ratio() if mine else 0
    if not shared and alike < 0.9:
        return 0, False, False
    if len(people) > 1 and authors and (people[0], people[-1]) == (authors[0], authors[-1]):
        # The same group. Journals often have it change the title.
        one, two = set(words) - STOP, set(others) - STOP
        both = len(one & two)
        alike = 0.35 + max(alike, both / min(len(one), len(two)) if both > 1 else 0)
    same = bool(mine) and mine == theirs
    return alike, same, same and any(_matches(one, two) or _matches(two, one)
                                     for one in _people(paper["authors"]) for two in _people(other["authors"]))


def numbered(paper, other):
    """A number is taken at its word unless it leads to quite another paper."""
    alike, *_ = _likeness(paper, other)
    return {"paper": other, "by": "number", "sure": alike >= 0.5 or not paper["title"]}


def best(paper, found):
    """The one of ``found`` that this paper is, or None."""
    doi, chosen, highest = paper["doi"].casefold(), None, LIKELY
    for other in found:
        if doi and other.get("doi", "").casefold() == doi:
            return {"paper": other, "by": "doi", "sure": True}
        alike, same, sure = _likeness(paper, other)
        alike += same + sure
        if alike > highest:
            highest, chosen = alike, {"paper": other, "by": "title" if same else "likeness", "sure": sure}
    return chosen
