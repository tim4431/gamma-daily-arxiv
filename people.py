"""Google Scholar profiles of followed authors. Scholar has no interface for
programs, so suggestions come from Wikidata, whose data anyone may use."""

import json
import re

if __package__:
    from .ranking import follows
else:
    from ranking import follows

PROFILE = re.compile(r"[A-Za-z0-9_-]{12}")
MOST = 200


def read(links):
    """``{name: profile}`` as the page or a file gives it. An empty profile takes one back."""
    if (not isinstance(links, dict) or not 0 < len(links) <= MOST or any(
            not name.strip() or len(name) > 100 or not isinstance(profile, str) or profile and not PROFILE.fullmatch(profile)
            for name, profile in links.items())):
        raise ValueError("Paste the link to a Google Scholar profile.")
    return {" ".join(name.split()): profile for name, profile in links.items()}


def candidates(ask, name, language):
    """People of this name with a profile, as ``{profile, name, about}``.
    ``ask`` sends a query to Wikidata."""
    words = [word for word in re.findall(r"[^\W_]+(?:-[^\W_]+)*", name) if len(word) > 1]
    if not words:
        return []
    try:
        hits = ask(action="query", list="search", srlimit=5, srsearch=" ".join(words) + " haswbstatement:P1960")["query"]["search"]
        if not hits:
            return []
        entities = ask(action="wbgetentities", ids="|".join(hit["title"] for hit in hits), props="labels|aliases|descriptions|claims",
                       languages="|".join(dict.fromkeys([language.split("-")[0], "en", "mul"])))["entities"]
        found = []
        for hit in hits:
            person = entities[hit["title"]]
            labels = [label["value"] for label in (person.get("labels") or {}).values()]
            aliases = [alias["value"] for group in (person.get("aliases") or {}).values() for alias in group]
            profiles = [claim["mainsnak"].get("datavalue", {}).get("value") for claim in person["claims"]["P1960"]]
            profile = next((value for value in profiles if isinstance(value, str) and PROFILE.fullmatch(value)), "")
            if profile and any(follows(name, other) or follows(other, name) for other in [*labels, *aliases]):
                about = next((text["value"] for text in (person.get("descriptions") or {}).values()), "")
                found.append({"profile": profile, "name": (labels or aliases)[0], "about": about[:200]})
        return found
    except (AttributeError, KeyError, TypeError, json.JSONDecodeError) as exc:
        raise ValueError("Wikidata gave no usable answer. Try again later, or paste the link.") from exc
