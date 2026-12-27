"""Photos of people from their websites, for those without one on Google Scholar.
The reader's own AI model picks the portrait, by what a page says about its
pictures. Without a model, a picture counts that is called like the person."""

import re
import time
from base64 import b64encode
from html import unescape
from html.parser import HTMLParser
from urllib.parse import quote, unquote, urldefrag, urljoin, urlsplit

if __package__:
    from . import people as persons
    from . import scholar, writing
    from .people import WEB
    from .ranking import _fold, _matches, _name
else:
    import people as persons
    import scholar
    import writing
    from people import WEB
    from ranking import _fold, _matches, _name

# The reader's browser waits for a look, and Gamma's proxy may cut a call at about 100 s. So a look
# takes a few people, and the page sends the others in the next ones.
BATCH = 3        # people in one look, which share the requests to the AI
# The search has to end for somebody with no portrait anywhere, so that they count as searched.
TURNS = 3        # times to follow links after the first pages, so TURNS + 1 rounds
PATIENCE = 45    # seconds after which nothing new begins. Whom it leaves out is still to do
LEADS = re.compile(r"people|team|member|staff|group|about|profile|faculty", re.I)
# Of the path only: a semiconductor group or the University of Gifu has portraits too.
NOISE = re.compile(r"logo|(?<![a-z])(?:fav)?icon|banner|sprite|placeholder|avatar_scholar|\.(?:svg|gif)$", re.I)
SAFE = "%/:?#[]@!$&()*+,;=~|"   # what a browser leaves as it is in a path or a query
# These need an account, keep programs out or have no portrait.
ELSEWHERE = re.compile(r"//(?:[\w-]+\.)*(?:scholar\.google\.[a-z.]+|(?:linkedin|twitter|x|facebook|scopus|publons|webofscience|github)\.com|researchgate\.net|orcid\.org)(?:[/?#]|$)", re.I)
# Google's pictures of its profiles. The reader's browser loads them, as it does those on Google Scholar, and
# the server asks Google only at scholar.py's pace. So it never reads from there.
GOOGLE = re.compile(r"https?://scholar\.googleusercontent\.com(?::\d+)?(?:[/?#]|$)", re.I)
LINKED = "the picture a link to this page shows"
# Where an img has its picture. A page that loads it late has a placeholder or nothing in src.
SOURCES = ("src", "data-src", "data-lazy-src", "data-original", "srcset", "data-srcset", "data-lazy-srcset")
# 60 KB is 80,000 characters as base64, within the 90,000 that people.PHOTO takes.
FLEETING, SMALL = re.compile(r"[?&](?:X-Amz-|Expires=|Signature=|token=)|/active_storage/", re.I), 60_000
# A picture with this in its description or file name shows more than the person.
GROUPS = re.compile(r"(?<![a-z])(?:group|gruppe|lab|labor|laboratory|team|members|family|alumni)s?(?![a-z])")
# Words before a surname that aren't a given name: a photo of Dr Li can be Ada Li's.
BEFORE = {"dr", "prof", "professor", "mr", "mrs", "ms", "miss", "sir", "of", "the", "by", "and", "with",
          "photo", "foto", "picture", "portrait", "image", "img", "pic", "headshot"}


def https(address):
    return re.sub("^http:", "https:", address)


def _sent(address):
    """The address as a browser sends it, with a space, an apostrophe or an ü in percent signs."""
    parts = urlsplit(address)
    return parts._replace(path=quote(parts.path, safe=SAFE), query=quote(parts.query, safe=SAFE)).geturl()


def _decoded(raw):
    """Older pages name their charset, or name none and are in Windows' Latin.
    One wrong byte doesn't make a UTF-8 page that: it has letters such as ü in two bytes elsewhere."""
    if named := re.search(rb"""<meta[^>]+charset\s*=\s*["']?([\w.:-]+)""", raw[:2048], re.I):
        try:
            return raw.decode(named[1].decode(), errors="replace")
        except (LookupError, UnicodeError):   # one Python doesn't know, or not for text
            return raw.decode(errors="replace")
    try:
        return raw.decode()
    except UnicodeDecodeError:
        return raw.decode("utf-8" if re.search(rb"[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}", raw) else "cp1252", errors="replace")


def _source(at):
    """The address of an img's picture. A page for many screens may name it only in srcset,
    where the first address comes before its width, and may itself have a comma."""
    for key in SOURCES:
        value = at.get(key) or ""
        if key.endswith("srcset"):
            value = re.match(r"[\s,]*(\S*)", value)[1].rstrip(",")
        if value.strip() and not value.strip().lower().startswith("data:"):
            return value
    return ""


class _Page(HTMLParser):
    """The pictures and links of a page, with the text around them. The address
    /people may have led to /people/, which nobody tells. Relative addresses mean
    something else there: ``others`` has these."""

    def __init__(self, address, raw):
        super().__init__()
        self.others = {}
        # By address, as a hostile page can have a hundred thousand.
        self.address, self.texts, self.pictures, self.links, self._link, self._quiet = address, [], {}, {}, None, 0
        self._sources = None   # of the <picture> it is in
        self.feed(_decoded(raw))
        self.close()
        self.pictures, self.links = list(self.pictures.values()), list(self.links.values())
        for picture in self.pictures:
            at = picture.pop("at")
            picture["near"] = " ".join(self.texts[max(0, at - 3):at])[-90:] + " [picture] " + " ".join(self.texts[at:at + 4])[:110]
        self.text = _fold(" ".join(self.texts))

    def _whole(self, address):
        try:
            url, other = (_sent(urldefrag(urljoin(base, address.strip()))[0]) for base in (self.address, self.address + "/"))
        except ValueError:   # no address at all
            return ""
        if other != url and re.fullmatch(r"https?://[^/]+/(?:[^?]*/)?[^/.?]+", self.address):
            self.others[https(url)] = other
        return url

    def _add(self, address, about):
        """A picture. A browser shows only an encrypted one on an encrypted page."""
        if not address.strip():   # else the page itself would be the picture
            return
        url = https(self._whole(address))
        # Where it stands on the page says more than that a link shows it.
        if WEB.fullmatch(url) and not NOISE.search(urlsplit(url).path) and self.pictures.get(url, {"about": LINKED})["about"] == LINKED:
            self.pictures.pop(url, None)
            self.pictures[url] = {"url": url, "about": " ".join(about.split())[:150], "at": len(self.texts)}

    def handle_starttag(self, tag, attrs):
        at = {key: value or "" for key, value in attrs}
        if tag in ("script", "style", "noscript"):
            self._quiet += 1
        elif tag == "picture":
            self._sources = []
        elif tag == "source" and self._sources is not None and at.get("type", "").lower() in ("", "image/jpeg", "image/png", "image/webp"):
            self._sources.append(_source({"srcset": at.get("srcset") or at.get("data-srcset", "")}))
        elif tag == "img":
            self._add(_source(at) or next(filter(None, self._sources or ()), ""), " ".join([at.get("alt", ""), at.get("title", "")]))
        elif tag == "meta" and at.get("property") == "og:image" and not self.pictures:
            self._add(at.get("content", ""), LINKED)
        elif tag == "base" and at.get("href"):
            self.address = urljoin(self.address, at["href"])
        elif tag == "a" and at.get("href"):
            url = self._whole(at["href"])
            self._link = {"url": url, "text": ""} if WEB.fullmatch(url) else None
        # Part by part, as a search through the whole would take long for a long one.
        if drawn := next(filter(None, (re.match(r"\s*background(?:-image)?\s*:.*?url\(['\"]?([^'\")]+)", part, re.S) for part in at.get("style", "").split(";"))), None):
            self._add(drawn[1], at.get("aria-label", ""))

    def handle_data(self, data):
        if not self._quiet and (text := " ".join(data.split())):
            self.texts.append(text)
            if self._link:
                self._link["text"] = (self._link["text"] + " " + text).strip()[:100]

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript"):
            self._quiet = max(0, self._quiet - 1)
        elif tag == "picture":
            self._sources = None
        elif tag == "a" and self._link:
            if self._link["text"]:
                self.links.setdefault(self._link["url"], self._link)
            self._link = None


def _read(web, address):
    address = _sent(address)
    if GOOGLE.match(address):
        raise ValueError("Google is asked only for its profiles, at their pace.")
    return web.read(address, urlsplit(address).hostname, 1)


def _kind(raw):
    """What picture a browser can show of these bytes. A WAV or an AVI starts with RIFF too."""
    return ("jpeg" if raw[:3] == b"\xff\xd8\xff" else "png" if raw[:4] == b"\x89PNG"
            else "webp" if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" else "")


def picture(web, address, room=True):
    """The address, if it has a picture that a browser can show, and not a tiny
    one. Some addresses are only good for a day. Then it is the picture itself,
    while there is ``room`` for it. A photo of Google's stays unread."""
    if GOOGLE.match(address) and re.search(r"[?&]view_op=\w*photo(?:[&#]|$)", address):
        return address
    try:
        raw = _read(web, address)
    except ValueError:
        return ""
    kind = _kind(raw)
    if not kind or len(raw) <= 1500:   # an icon or a spacer, not a portrait
        return ""
    return f"data:image/{kind};base64,{b64encode(raw).decode()}" if room and FLEETING.search(address) and len(raw) <= SMALL else address


def _says(person, *texts):
    """Whether one of these has the surname. File names are written with percent signs and underscores."""
    surname = _name(person)[-1]
    return any(re.search(rf"(?<![a-z]){re.escape(surname)}(?![a-z])", _fold(unquote(text))) for text in texts)


def _alone(person, *texts):
    """Whether these call a picture after this person alone: one has the surname, and
    none has another given name before it, as Bo Li for Ada Li, nor names a group. A
    surname alone counts, as in Dr Li or li.jpg. File names split at - _ . and %20."""
    wanted, said = _name(person), False
    for words in (_name(unquote(text)) for text in texts):
        if not wanted or GROUPS.search(" ".join(words)):
            return False
        for at, word in enumerate(words):
            if word != wanted[-1]:
                continue
            said, start = True, at
            while start and words[start - 1].isalpha() and words[start - 1] not in BEFORE and words[start - 1] != word:
                start -= 1
            # Photo of Ada Maria Li and A. Li are hers too.
            if start < at and not any(_matches(wanted, tuple(words[first:at + 1])) for first in range(start, at)):
                return False
    return said


def _called(person, pictures):
    """The one picture that is called after the person in its description or file name."""
    files = [urlsplit(one["url"]).path.rsplit("/", 1)[-1] for one in pictures]
    own = {file: i for i, file in reversed(list(enumerate(files))) if _alone(person, pictures[i]["about"], file)}   # one file can come in several sizes
    return next(iter(own.values())) if len(own) == 1 else None


def _failed(ai, exc):
    """Without the permission, or with no model set up, the search goes on without the model. Other trouble stops it."""
    return (None, "") if getattr(exc, "kind", "") in ("permission", "not_configured") else (ai, str(exc))


def find(people, web, ai=None, start=None, guess=True, room=True):
    """``{name: {"photo", "site"}}`` for those whose portrait turned up.
    ``people`` is ``{name: {"about", "papers", "sites", "pictures"}}``: what tells
    who it is, and the pages and pictures that are known. The model may ``guess``
    other websites. Gives back also what stopped the AI, whom the time didn't
    suffice for, and whether it went without the model. The reader's browser
    waits from ``start``."""
    start, found, trouble, missed = time.monotonic() if start is None else start, {}, "", set()
    late = lambda: time.monotonic() - start > PATIENCE
    ahead = {name: list(person.get("sites", ())) for name, person in people.items()}
    seen, guessed = {name: set() for name in people}, set() if guess else set(people)
    left = lambda: [name for name in people if name not in found]
    for turn in range(TURNS + 1):
        lost = [name for name in left() if not ahead[name] and name not in guessed and (turn or not people[name].get("pictures"))]
        if ai and not trouble and lost and late():
            missed.update([] if turn else lost)   # at first nobody looked for them. Later their own pages were read
        elif ai and not trouble and lost:
            guessed.update(lost)
            try:
                for name, pages in writing.websites(ai, {name: {key: people[name].get(key) for key in ("about", "papers")} for name in lost}).items():
                    ahead[name] = [page for page in pages if WEB.fullmatch(page) and not ELSEWHERE.search(page)]
            except ValueError as exc:
                ai, trouble = _failed(ai, exc)
        offers, homes, others = {}, {}, {}
        for name in left():
            offer = {"about": people[name].get("about", ""), "pictures": [] if turn else list(people[name].get("pictures", ())), "links": []}
            for address in [page for page in dict.fromkeys(ahead[name]) if page not in seen[name]]:
                if late():
                    missed.add(name)
                    break
                seen[name].add(address)
                try:
                    page = _Page(address, _read(web, address))
                except ValueError:
                    continue
                others |= page.others
                if _says(name, page.text):   # else it is somebody else's, or the first page of a group
                    for one in page.pictures:
                        homes.setdefault((name, one["url"]), address)
                    offered = {one["url"] for one in offer["pictures"]}
                    offer["pictures"] += [one for one in page.pictures if one["url"] not in offered]
                offer["links"] += [link for link in page.links if link["url"] not in seen[name] and not ELSEWHERE.search(link["url"]) and not GOOGLE.match(link["url"])]
            ahead[name] = []
            # Those that say most come first, as writing cuts the lists to fit what Gamma takes.
            offer["pictures"].sort(key=lambda one: not _says(name, one["about"], one["url"], one.get("near", "")))
            offer["links"].sort(key=lambda link: 0 if _says(name, link["text"], link["url"]) else 1 if LEADS.search(link["text"] + link["url"]) else 2)
            if offer["pictures"] or offer["links"]:
                offers[name] = offer
        if not offers:
            if turn or late():
                break
            continue
        chosen = {}
        if ai and not trouble and late():
            missed.update(offers)
        elif ai and not trouble:
            try:
                chosen = writing.portraits(ai, offers)
            except ValueError as exc:
                ai, trouble = _failed(ai, exc)
        for name, offer in offers.items():
            number, links = chosen.get(name, (None, [])) if ai and not trouble else (_called(name, offer["pictures"]), [])
            both = lambda url: [url, *([others[https(url)]] if https(url) in others else [])]
            address = offer["pictures"][number]["url"] if number is not None else ""
            if photo := next(filter(None, (picture(web, https(url), room) for url in both(address) if url)), ""):
                found[name] = {"photo": photo, **({"site": homes[name, address]} if (name, address) in homes else {})}
            ahead[name] = [url for link in links for url in both(offer["links"][link]["url"])]
    return found, trouble, [name for name in people if name in missed and name not in found], ai is None


def evidence(names, known, graph, web, language, day):
    """What may lead to a portrait: the websites on somebody's profiles, and a picture on Wikidata."""
    numbers = {kind: [known[name][key] for name in names if known.get(name, {}).get(key)] for kind, key in (("P496", "orcid"), ("P1960", "scholar"))}
    try:
        entities = persons._wikidata(web, language, retry=False, **numbers)   # its picture is only one more, and the reader waits
    except ValueError:
        entities = []
    result, asking = {}, True
    for name in names:
        person = known.get(name, {})
        uid, orcid, links = person.get("scholar"), person.get("orcid"), []
        entity = next((entity for entity in entities if uid and entity["scholar"] == uid or orcid in entity["orcids"]), {})
        if asking and uid and uid not in graph["read"]:
            # When Google refuses, asking on makes it worse. scholar.read counts the refusals.
            asking = scholar.room()[0] > 0
            try:
                if asking:
                    scholar.visit(uid, graph, web, day)
            except ValueError:
                asking = False
        try:
            if orcid:
                links = re.findall(r"<researcher-url:url>\s*([^<\s]+)", web.read(persons.RECORDS + orcid + "/person", "orcid.org", 0.3).decode(errors="replace"))
        except ValueError:
            pass
        sites = filter(None, [person.get("site"), graph["seen"].get(uid, {}).get("site"), entity.get("site"), *links])
        pictures = [{"url": entity["photo"], "about": "a picture on Wikidata", "near": unquote(urlsplit(entity["photo"]).path.rsplit("/", 1)[-1])}] if entity.get("photo") else []
        result[name] = {"about": person.get("about", ""), "papers": [person["latest"]["title"]] if person.get("latest") else [], "pictures": pictures,
                        "sites": [site for site in dict.fromkeys(map(unescape, sites)) if WEB.fullmatch(site) and not ELSEWHERE.search(site)]}
    return result


def named(name, person, link, web, ai=None, room=True):
    """Somebody whose picture or website the reader names. Without one, the photo
    goes. Gives back also what stopped the AI, and whether it went without the model."""
    if link == "":
        return {**person, "photo": ""}, "", False
    if not isinstance(link, str) or not WEB.fullmatch(link):
        raise ValueError("Paste the whole address, starting with https.")
    if ELSEWHERE.search(link):
        raise ValueError("This site keeps programs out. Paste the address of the picture itself, or of another website.")
    if photo := picture(web, https(link), room):
        return {**person, "photo": photo}, "", False
    try:
        _read(web, link)
    except ValueError as exc:
        raise ValueError("This page can't be read from here. Try the address of the picture itself.") from exc
    # The reader's page it is, so the model guesses no other.
    found, trouble, _, alone = find({name: {"about": person.get("about", ""), "sites": [link]}}, web, ai, guess=False, room=room)
    # The options go once the reader settles who it is. Those beside the AI model's choice stay to choose from.
    settled = {} if person.get("state") in ("sure", "reader") else {"state": "reader"}
    return {**{key: value for key, value in person.items() if key != "options" or not settled}, **settled, **found.get(name, {}), "site": link}, trouble, alone
