"""Offline checks. Run with python -m unittest from the package root."""

import copy
import json
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pairing
import people
import ranking
import server


class Context(SimpleNamespace):
    """What Gamma gives an action, over a plain dictionary."""

    def __init__(self, **given):
        super().__init__(**{"storage": {}, "settings": {}, "scheduled": False, "now": datetime(2026, 1, 2, 9, tzinfo=timezone.utc),
                            "dismiss": lambda target: None, "progress": lambda: None, "ai": None, **given})

    def save(self, key, change):
        value = change(copy.deepcopy(self.storage.get(key)))
        if value is None:
            self.storage.pop(key, None)
        else:
            self.storage[key] = json.loads(json.dumps(value))

    def configure(self, settings):
        self.settings = server.validate(settings)


def entry(key, title, names="Zoe Yu", kind="new", category="quant-ph", summary="Wave mechanics."):
    return f"""<entry>
        <id>oai:arXiv.org:{key}</id>
        <title>{title}</title><category term="{category}"/>
        <arxiv:announce_type>{kind}</arxiv:announce_type>
        <dc:creator>{names}</dc:creator>
        <summary>arXiv:{key} Announce Type: {kind}
Abstract: {summary}</summary>
    </entry>"""


def feed(*items, day="2026-01-02"):
    items = [item.replace("</id>", f"</id><published>{day}T00:00:00-05:00</published>") for item in items]
    return f"""<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <updated>2026-01-02T06:30:00+00:00</updated>{"".join(items)}</feed>""".encode()


class TestDailyArxiv(unittest.TestCase):
    def collect(self, raw, settings, seen=()):
        def fetch(url, cache_seconds, min_interval, rate_group):
            self.assertEqual(rate_group, "arxiv.org")
            if "/query" in url:   # after an empty feed
                return found()
            self.assertEqual(url, "https://rss.arxiv.org/atom/cs.LG+quant-ph")
            self.assertGreaterEqual(min_interval, 3)
            self.assertGreater(cache_seconds, 0)
            return raw

        storage = {"2026-01-01": {"papers": [{"id": key} for key in seen]}} if seen else {}
        notices = []
        ctx = Context(settings={"categories": ["quant-ph", "cs.LG"], **settings},
                              fetch_metadata=fetch, storage=storage, scheduled=True,
                              notify=lambda message, target: notices.append((message, target)))
        server.actions["refresh"](ctx, {})
        day = max(storage)
        data = storage[day]
        if notices:
            self.assertEqual(notices[0][1], day)
        return {"data": data, "keys": [p["id"] for p in data["papers"]],
                "notification": notices[0][0] if notices else ""}

    def test_refresh_retention_and_manual_delivery(self):
        storage = {(date(2025, 12, 2) + timedelta(n)).isoformat(): {"papers": []} for n in range(60)}
        dismissed = []
        for data in storage.values():
            data["scanned"] = 5   # the papers of that day, none of which matched
        storage["other"] = {"untouched": True}
        raw = feed(entry("2601.12345", "Matter"), day="2026-02-02")
        ctx = Context(settings={}, fetch_metadata=lambda *_args, **_opts: raw,
                              now=datetime(2026, 2, 2, 12), storage=storage, scheduled=False, dismiss=dismissed.append)
        server.refresh(ctx, {})
        server.refresh(ctx, {})
        self.assertEqual(dismissed, ["2025-12-02"])
        self.assertIn("other", storage)
        self.assertEqual(len(storage["2026-02-02"]["papers"]), 1)

    def test_a_later_announcement_keeps_the_papers_of_the_day(self):
        raw = feed(entry("2601.00001", "Morning"))
        ctx = Context(settings={"categories": ["quant-ph"]}, fetch_metadata=lambda *_args, **_opts: raw,
                              now=datetime(2026, 1, 2), storage={}, scheduled=False)
        keys = lambda: [paper["id"] for paper in ctx.storage["2026-01-02"]["papers"]]
        server.refresh(ctx, {})
        raw = feed(entry("2601.00002", "Evening"))
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00002", "2601.00001"])
        raw = feed(entry("2601.00009", "Revised", kind="replace"))
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00002", "2601.00001"])
        ctx.settings["exclude"] = ["evening"]
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00001"])
        # Other categories start over.
        ctx.settings["categories"] = ["cs.LG"]
        raw = feed(entry("2601.00003", "Night"))
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00003"])

    def test_cross_listings_versions_and_replacements(self):
        raw = feed(entry("2601.12345v1", "Matter"), entry("2601.12345v2", "Matter", kind="cross", category="cs.LG"),
                   entry("2601.12350v3", "Light", kind="replace"), entry("2601.12351v3", "Light", kind="replace-cross"))
        result = self.collect(raw, {})
        self.assertEqual(result["keys"], ["2601.12345"])
        self.assertEqual(result["notification"], "1 new paper")
        paper, = result["data"]["papers"]
        self.assertEqual(paper["abstract"], "Wave mechanics.")
        self.assertEqual(paper["categories"], ["quant-ph", "cs.LG"])
        self.assertFalse(self.collect(raw, {}, result["keys"])["notification"])

    def test_affiliations_are_not_authors(self):
        raw = feed(entry("2601.12345", "Matter", names="Zoe Yu (School of Software, North (Main) Campus), Ravi Anand, Mei Tanaka (USA)"))
        paper, = self.collect(raw, {})["data"]["papers"]
        self.assertEqual(paper["authors"], ["Zoe Yu", "Ravi Anand", "Mei Tanaka"])
        self.assertEqual(paper["authorCount"], 3)

    def test_followed_authors_title_abstract_and_exclusions(self):
        raw = feed(entry("2601.01004", "AI for light", summary="A quantum model"),
                   entry("2601.01003", "Review of AI", names="Tomás Levy"),
                   entry("2601.01001", "Atoms", names=r"Eva Stone, Tom\'as Levy"),
                   entry("2601.01002", "Correlations", summary="Quantum optics"),
                   entry("2601.01005", "Paired states", names="Todd Levy"))
        result = self.collect(raw, {"authors": ["Tomás Levy"], "topics": ["AI", "quantum"], "exclude": ["review"]})
        self.assertEqual(result["keys"], ["2601.01001", "2601.01004", "2601.01002", "2601.01005"])
        self.assertEqual((result["data"]["matched"], result["notification"]), (3, "3 new papers from what you follow"))
        author, title, abstract, _ = result["data"]["papers"]
        self.assertEqual(author["followed"], ["Tomás Levy"])
        self.assertEqual(title["matches"], ["AI", "quantum"])
        self.assertEqual(abstract["matches"], ["quantum"])
        initials = self.collect(raw, {"authors": ["E. Stone"]})
        self.assertEqual([paper["id"] for paper in initials["data"]["papers"] if paper["followed"]], ["2601.01001"])

    def test_limit_only_marks_visible_papers_seen(self):
        raw = feed(*(entry(f"2601.{index:05}", "Light") for index in range(31)))
        first = self.collect(raw, {})
        self.assertEqual((first["data"]["picks"], first["data"]["left"]), (25, 6))
        self.assertEqual(first["notification"], "25 new papers")
        second = self.collect(raw, {}, first["keys"])
        self.assertEqual(len(second["keys"]), 6)

    def test_the_feed_recommends_and_the_list_has_all_that_is_followed(self):
        raw = feed(*(entry(f"2601.{index:05}", "Light", names="Ada Li" if index < 40 else "Bo Xu") for index in range(80)))
        for personalized in (True, False):
            data = self.collect(raw, {"authors": ["Ada Li"], "topics": ["light"], "personalized": personalized})["data"]
            self.assertEqual((data["picks"], data["left"], data["matched"], len(data["papers"])), (25, 55, 80, 80))
        # Nothing here is followed, but there is still something to read.
        result = self.collect(raw, {"authors": ["Cy Wu"]})
        self.assertEqual((len(result["keys"]), result["data"]["matched"], result["notification"]), (25, 0, ""))
        self.assertEqual(self.collect(raw, {"authors": ["Cy Wu"], "personalized": False})["keys"], [])

    def test_a_feed_can_grow(self):
        raw = feed(*(entry(f"2601.{index:05}", "Light") for index in range(60)))
        ctx = Context(fetch_metadata=lambda *_args, **_options: raw)
        lengths = []
        for args in ({}, {"date": "2026-01-02", "more": True}, {}, {"more": True}):
            server.refresh(ctx, args)
            data = ctx.storage["2026-01-02"]
            lengths.append((data["picks"], data["left"]))
        self.assertEqual(lengths, [(25, 35), (50, 10), (50, 10), (60, 0)])

    def test_a_list_without_a_feed_grows_from_what_it_shows(self):
        raw = feed(*(entry(f"2601.{index:05}", "Light", names="Ada Li" if index < 40 else "Bo Xu") for index in range(80)))
        ctx = Context(settings={"authors": ["Ada Li"]}, fetch_metadata=lambda *_args, **_options: raw)
        server.refresh(ctx, {})
        ctx.storage["2026-01-02"] = {key: value for key, value in ctx.storage["2026-01-02"].items() if key not in ("picks", "room")}
        shown = len(ctx.storage["2026-01-02"]["papers"])
        server.refresh(ctx, {"date": "2026-01-02", "more": True})
        self.assertEqual((shown, ctx.storage["2026-01-02"]["picks"]), (53, 78))

    def test_an_older_gamma_with_too_little_room(self):
        # Gamma 0.5.7 and older refuse a large value and a full storage. The oldest list goes, never a liked paper.
        raw = feed(*(entry(f"2601.{index:05}", "Light", names="Ada Li") for index in range(80)))
        ctx = Context(settings={"authors": ["Ada Li"]}, fetch_metadata=lambda *_args, **_options: raw)
        server.refresh(ctx, {})
        size, paper = len(json.dumps(ctx.storage["2026-01-02"])), ctx.storage["2026-01-02"]["papers"][0]
        store = ctx.save

        def limited(value, everything):
            def save(key, change):
                before = copy.deepcopy(ctx.storage)
                store(key, change)
                size = lambda kept: len(json.dumps(kept))
                for text, refused in (("Extension data exceeds the size limit.", size(ctx.storage.get(key)) > value),
                                      ("Extension storage is full.", size(ctx.storage) > max(everything, size(before)))):
                    if refused:
                        ctx.storage.clear()
                        ctx.storage.update(before)
                        raise ValueError(text)
            ctx.save = save
        limited(0.7 * size, 9e9)
        server.refresh(ctx, {})
        self.assertEqual(len(ctx.storage["2026-01-02"]["papers"]), 25 + 55 // 2)
        # What didn't fit isn't new, today or at the next check.
        ctx.notify, ctx.scheduled = lambda *_args, **_options: self.fail("Nothing is new."), True
        self.assertEqual(server.refresh(ctx, {})["new"], 0)
        ctx.scheduled = False
        for day in ("2025-12-29", "2025-12-30", "2025-12-31"):
            ctx.storage[day] = {**ctx.storage["2026-01-02"], "since": day}
        limited(9e9, len(json.dumps(ctx.storage)) + 10)
        server.mark(ctx, {"paper": paper, "saved": True})
        self.assertEqual(sorted(ctx.storage), ["2025-12-30", "2025-12-31", "2026-01-02", "library/2601"])
        limited(9e9, 10)
        with self.assertRaisesRegex(ValueError, "storage is full"):
            server.mark(ctx, {"paper": paper, "liked": True})
        self.assertEqual(sorted(ctx.storage), ["library/2601"])

    def test_categories_that_fill_the_feed_are_read_in_parts(self):
        asked = []

        def fetch(url, **_options):
            asked.append(url.rsplit("/", 1)[-1].split("+"))
            if "/query" in url:
                return found()
            shared = entry("2601.00001", "Light", category=asked[-1][0])
            return feed(shared, *(entry(f"2601.{ord(name[-1]):05}", name, category=name) for name in asked[-1]))

        ctx = Context(settings={"categories": ["cs.D", "cs.A", "cs.C", "cs.B"]}, fetch_metadata=fetch)
        with patch.object(server, "PAGE", 4):
            server.refresh(ctx, {})
        self.assertEqual(asked, [["cs.A", "cs.B", "cs.C", "cs.D"], ["cs.A", "cs.B"], ["cs.C", "cs.D"]])
        data = ctx.storage["2026-01-02"]
        self.assertEqual((data["scanned"], data["capped"]), (5, False))
        self.assertEqual(next(paper["categories"] for paper in data["papers"] if paper["id"] == "2601.00001"), ["cs.A", "cs.C"])
        # One category alone can't be read in parts.
        ctx.settings["categories"] = ["cs.A"]
        with patch.object(server, "PAGE", 2):
            server.refresh(ctx, {})
        self.assertTrue(ctx.storage["2026-01-02"]["capped"])

    def test_empty_feed_and_failure_are_distinct(self):
        ctx = Context(fetch_metadata=lambda url, **_options: feed() if "rss." in url else found())
        with self.assertRaisesRegex(ValueError, "no papers in your categories for a week"):
            server.refresh(ctx, {})
        ctx.scheduled = True
        self.assertEqual((server.refresh(ctx, {})["new"], ctx.storage), (0, {}))
        for bad in (b"offline", b"<html/>", feed(entry("invalid", "Error"))):
            with self.assertRaises(ValueError):
                self.collect(bad, {})

    def test_likes_and_saves(self):
        paper = {"id": "2601.12345", "title": "Matter", "abstract": "Waves.", "authors": ["Zoe Yu"],
                 "authorCount": 1, "categories": ["quant-ph"], "followed": ["Zoe Yu"], "matches": []}
        ctx = Context(now=datetime(2026, 1, 2, 9, tzinfo=timezone.utc), storage={"2026-01-02": {"papers": []}})

        def mark(paper=paper, **changes):
            return server.actions["mark"](ctx, {"paper": paper, **changes})

        self.assertEqual(mark(liked=True), {**paper, "liked": "2026-01-02T09:00:00+00:00", "saved": ""})
        ctx.now = datetime(2026, 1, 3, 9, tzinfo=timezone.utc)
        mark(liked=True, saved=True)
        # A repeated save keeps its time and unknown fields are dropped.
        mark({**paper, "note": "light"}, saved=True)
        self.assertEqual(ctx.storage["library/2601"], {"dataVersion": 1, "papers": {"2601.12345": {
            **paper, "liked": "2026-01-02T09:00:00+00:00", "saved": "2026-01-03T09:00:00+00:00"}}})
        mark({**paper, "id": "quant-ph/9901002"}, saved=True)
        self.assertEqual(list(ctx.storage["library/9901"]["papers"]), ["quant-ph/9901002"])
        mark(liked=False)
        self.assertEqual(ctx.storage["library/2601"]["papers"]["2601.12345"]["liked"], "")
        self.assertIsNone(mark(saved=False))
        self.assertIsNone(mark(saved=False))
        self.assertEqual(sorted(ctx.storage), ["2026-01-02", "library/9901"])

    def test_marks_survive_expired_lists_and_refuse_bad_input(self):
        paper = {"id": "2601.12345", "title": "Matter", "abstract": "", "authors": [], "authorCount": 0, "categories": [],
                 "followed": [], "matches": []}
        storage = {(date(2025, 12, 2) + timedelta(n)).isoformat(): {"papers": [], "scanned": 5} for n in range(60)}
        ctx = Context(settings={}, fetch_metadata=lambda *_args, **_opts: feed(entry("2601.12346", "Light"), day="2026-02-02"), storage=storage,
                              now=datetime(2026, 2, 2, 12), scheduled=False, dismiss=lambda _target: None)
        server.mark(ctx, {"paper": paper, "saved": True})
        server.refresh(ctx, {})
        self.assertNotIn("2025-12-02", storage)
        self.assertIn("2601.12345", storage["library/2601"]["papers"])
        for args in ({}, {"paper": paper}, {"paper": paper, "liked": 1}, {"paper": {**paper, "id": "../x"}, "liked": True},
                     {"paper": {**paper, "authors": [None]}, "liked": True}, {"paper": {"id": paper["id"]}, "liked": True}):
            with self.assertRaises(ValueError):
                server.mark(ctx, args)
        # Leave a list from a newer release untouched.
        storage["library/2601"] = newer = {"dataVersion": 2, "entries": []}
        with self.assertRaises(ValueError):
            server.mark(ctx, {"paper": paper, "liked": True})
        self.assertEqual(storage["library/2601"], newer)

    def test_inputs(self):
        for invalid in ([], ["cs.LG?topic=foo"], ["../"], "cs.AI", [None], [" "]):
            with self.assertRaises(ValueError):
                server.validate({"categories": invalid})
        self.assertEqual(server.validate({"topics": [" optical tweezers ", "optical tweezers"]})["topics"],
                         ["optical tweezers"])
        self.assertEqual(server.validate({"authors": ["Vladan Vuletić", "Vladan Vuletic", "Jian-Wei Pan", "Jianwei Pan"]})["authors"], ["Vladan Vuletić", "Jian-Wei Pan"])
        # A list can be as long as the reader likes, and so can an entry.
        for field in ("categories", "authors", "topics", "exclude", "libraryTitles"):
            many = [f"cs.A{n}" for n in range(1500)]
            self.assertEqual(server.validate({field: many})[field], many)
        self.assertEqual(server.validate({"topics": ["x" * 500]})["topics"], ["x" * 500])


    def test_the_package_declares_every_action(self):
        manifest = json.loads((Path(__file__).parent / "gamma.json").read_text(encoding="utf-8"))
        self.assertEqual([action["id"] for action in manifest["actions"]], list(server.actions))


class TestRecommendations(unittest.TestCase):
    def setUp(self):
        self.notices = []
        self.ctx = Context(
            now=datetime(2026, 1, 2, 9, tzinfo=timezone.utc), storage={}, scheduled=False,
            settings={"categories": ["quant-ph"]}, fetch_metadata=self.fetch,
            notify=lambda message, target: self.notices.append((message, target)))

    def fetch(self, url, **_options):
        # The request is identical for every combination of interests.
        self.assertEqual(url, "https://rss.arxiv.org/atom/quant-ph")
        return self.raw

    def refresh(self, *items):
        day = self.ctx.now.date().isoformat()
        self.raw = feed(*items, day=day)
        server.refresh(self.ctx, {})
        return self.ctx.storage[day]["papers"]

    def chosen(self, *items):
        """The papers that are there for a reason. The others only fill the feed, after them."""
        papers = self.refresh(*items)
        found = [paper for paper in papers if paper["followed"] or paper["matches"] or "recommendation" in paper]
        self.assertEqual(papers[:len(found)], found)
        return found

    def mark(self, paper, **changes):
        return server.mark(self.ctx, {"paper": paper, **changes})

    def tomorrow(self):
        self.ctx.now += timedelta(3 if self.ctx.now.weekday() == 4 else 1)   # the next weekday

    def test_likes_saves_and_removals_change_the_next_refresh(self):
        first, second = self.refresh(entry("2601.00002", "Optical tweezers", summary=""),
                                     entry("2601.00001", "Stellar winds", summary=""))
        self.mark(first, liked=True)
        self.mark(second, saved=True)
        self.tomorrow()
        items = [entry("2601.00003", "Optical tweezers for imaging", "Jun Lee", summary=""),
                 entry("2601.00004", "Stellar winds in clusters", "Mei Li", summary=""),
                 entry("2601.00005", "Charge conservation", "Leo Diaz", summary="")]
        papers = self.refresh(*items)
        self.assertEqual([p["id"] for p in papers], ["2601.00003", "2601.00004", "2601.00005"])
        self.assertEqual(papers[0]["recommendation"], {"source": "liked", "terms": ["optical tweezers"]})
        self.assertEqual(papers[1]["recommendation"], {"source": "saved", "terms": ["stellar winds"]})
        self.assertNotIn("recommendation", papers[2])
        self.assertEqual(self.refresh(*reversed(items)), papers)

        self.mark(second, liked=True)
        self.assertEqual(self.refresh(*items)[0]["id"], "2601.00004")
        self.mark(second, liked=False, saved=False)
        self.mark(first, liked=False)
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00005", "2601.00004", "2601.00003"])

    def test_following_leads_and_back_catalog_tracks_current_follows(self):
        self.refresh(entry("2601.00001", "Optical tweezers", "Tomás Levy"))
        self.tomorrow()
        self.ctx.settings.update(authors=["T. Levy"], topics=["lattice"], exclude=["survey"])
        items = [entry("2601.00001", "Optical tweezers", "Tomás Levy"),
                 entry("2601.00002", "Entanglement", "Tomás Levy"),
                 entry("2601.00003", "Optical tweezers for imaging", "Jun Lee"),
                 entry("2601.00004", "Lattice vibrations", "Mei Li"),
                 entry("2601.00005", "Optical tweezers survey", "Tomás Levy"),
                 entry("2601.00006", "Optical lenses", "Jun Lee")]
        self.ctx.scheduled = True
        papers = self.chosen(*items)
        self.assertEqual(papers[0]["id"], "2601.00002")
        self.assertEqual({p["id"] for p in papers}, {"2601.00002", "2601.00003", "2601.00004"})
        discovery, = [p for p in papers if p["id"] == "2601.00003"]
        self.assertEqual(discovery["recommendation"]["source"], "followed")
        self.assertEqual(discovery["matches"], [])
        self.assertEqual(discovery["followed"], [])
        # The list has two that are followed, and one that only looks like it.
        self.assertEqual(self.notices, [("2 new papers from what you follow", "2026-01-05")])
        self.ctx.settings["authors"] = []
        self.assertEqual([p["id"] for p in self.chosen(*items)], ["2601.00004"])

    def test_a_second_close_paper_breaks_a_tie_without_hiding_other_interests(self):
        seed, other, extra = self.refresh(entry("2601.00003", "Optical tweezers", summary=""),
                                         entry("2601.00002", "Stellar winds", summary=""),
                                         entry("2601.00001", "Calibrating optical tweezers", summary=""))
        self.mark(seed, liked=True)
        self.mark(other, liked=True)
        self.tomorrow()
        candidates = [entry("2601.00004", "Imaging optical tweezers", "Jun Lee", summary=""),
                      entry("2601.00005", "Mapping stellar winds", "Vic Yu", summary="")]
        self.assertEqual(self.refresh(*candidates)[0]["id"], "2601.00005")
        self.mark(extra, saved=True)
        self.assertEqual([p["id"] for p in self.refresh(*candidates)], ["2601.00004", "2601.00005"])

    def test_all_marks_count_and_survive_expired_editions(self):
        paper, = self.refresh(entry("2601.00001", "Optical tweezers"))
        self.mark(paper, saved=True)
        del self.ctx.storage["2026-01-02"]
        self.tomorrow()
        for i in range(200):
            self.mark({**paper, "id": f"2512.{i:05}", "title": "Stellar dynamics"}, liked=True)
        candidate = entry("2601.00002", "Optical tweezers for imaging", "Ana Chen", summary="")
        self.ctx.settings["topics"] = ["lattice"]
        self.assertEqual(self.refresh(candidate)[0]["recommendation"]["source"], "saved")
        self.assertEqual(len(self.ctx.storage["library/2512"]["papers"]), 200)

    def test_title_and_distinctive_terms_outweigh_boilerplate_and_repetition(self):
        self.ctx.settings["libraryTitles"] = ["Quantum circuits with trapped ions"]
        results = self.refresh(
            entry("2601.00001", "Imaging trapped ions", summary="A new paper on quantum states."),
            entry("2601.00002", "Quantum sensors", summary="We study " + "quantum " * 200),
            entry("2601.00003", "Calibration of superconducting detectors", summary="Quantum circuits"),
            entry("2601.00004", "Quantum optics", summary=""),
            entry("2601.00005", "The", summary=""))
        self.assertEqual(results[0]["id"], "2601.00001")
        self.assertEqual(results[0]["recommendation"]["terms"], ["trapped ions"])
        self.assertNotIn("recommendation", next(p for p in results if p["id"] == "2601.00005"))

    def test_library_titles_opt_out_and_earlier_announcement(self):
        self.ctx.settings.update(topics=["traps"], libraryTitles=["Optical tweezers"])
        self.ctx.scheduled = True
        related = entry("2601.00001", "Optical tweezers for imaging")
        exact = entry("2601.00002", "Magnetic traps")
        paper, = self.refresh(related)
        self.assertEqual(paper["recommendation"]["source"], "library")
        # A snapshot of a marked paper doesn't retain a personalized explanation.
        self.assertNotIn("recommendation", self.mark(paper, saved=True))
        self.assertEqual(self.refresh(exact)[1], paper)
        self.assertEqual(self.notices, [("1 new paper from what you follow", "2026-01-02")])
        # What an earlier check of the day already listed is no news.
        self.refresh(exact)
        self.refresh(entry("2601.00009", "Revised", kind="replace"))
        self.assertEqual(len(self.notices), 1)
        self.ctx.settings["personalized"] = False
        self.assertEqual([p["id"] for p in self.refresh(related, exact)], ["2601.00002"])
        self.ctx.settings["topics"] = []
        cold = self.refresh(related, exact)
        self.assertEqual([p["id"] for p in cold], ["2601.00002", "2601.00001"])
        self.assertFalse(any("recommendation" in p for p in cold))

    def test_library_titles_have_a_place_beside_the_settings(self):
        self.ctx.settings["topics"] = ["lattice"]
        related = entry("2601.00001", "Optical tweezers for imaging")
        self.assertEqual(self.chosen(related), [])
        server.titles(self.ctx, {"titles": [f"Title {n}" for n in range(2000)] + [" Optical  tweezers "]})
        self.assertEqual(self.refresh(related)[0]["recommendation"]["source"], "library")
        self.assertNotIn("libraryTitles", self.ctx.settings)
        with self.assertRaises(ValueError):
            server.titles(self.ctx, {"titles": "Optical tweezers"})
        server.titles(self.ctx, {"titles": []})
        self.assertNotIn("titles", self.ctx.storage)
        self.ctx.storage["titles"] = newer = {"dataVersion": 2}
        self.refresh(related)
        with self.assertRaises(ValueError):
            server.titles(self.ctx, {"titles": ["A"]})
        self.assertEqual(self.ctx.storage["titles"], newer)

    def test_the_feed_leaves_room_for_discoveries_and_keeps_what_is_followed(self):
        seed, = self.refresh(entry("2601.00001", "Optical tweezers"))
        self.mark(seed, saved=True)
        self.tomorrow()
        self.ctx.settings["topics"] = ["lattice"]
        items = [entry(f"2601.{i:05}", "Optical tweezers for imaging", "Lee Kim") for i in range(2, 12)]
        items += [entry(f"2601.{i:05}", "Lattice review", "Li Yang") for i in range(12, 42)]
        result = self.refresh(*items)
        feed_of_day, rest = result[:25], result[25:]
        # Half of the places are for others, as long as there are any.
        self.assertEqual([i for i, p in enumerate(feed_of_day) if not p["matches"]], [4, 9, *range(14, 22)])
        self.assertTrue(all(p["matches"] for p in rest))
        self.assertEqual((len(rest), self.ctx.storage["2026-01-05"]["matched"], self.ctx.storage["2026-01-05"]["left"]), (15, 30, 15))

    def test_a_broad_keyword_leaves_half_of_the_feed_and_a_longer_feed_starts_the_same(self):
        self.ctx.settings["topics"] = ["light"]
        items = [entry(f"2601.{i:05}", f"Light {i}" if i < 80 else f"Matter {i}") for i in range(200)]
        first = [paper["id"] for paper in self.refresh(*items)[:25]]
        self.assertEqual(sum(bool(paper["matches"]) for paper in self.ctx.storage["2026-01-02"]["papers"][:25]), 12)
        server.refresh(self.ctx, {"more": True})
        papers = self.ctx.storage["2026-01-02"]["papers"][:50]
        self.assertEqual([paper["id"] for paper in papers[:25]], first)
        self.assertEqual(sum(bool(paper["matches"]) for paper in papers), 24)

    def test_unrelated_papers_cannot_ride_on_a_single_word_or_name(self):
        seed, = self.refresh(entry("2601.00001", "Optical tweezers", "René Ross", summary=""))
        self.mark(seed, liked=True)
        self.tomorrow()
        items = [entry("2601.00002", "Mineral deposits", "Rene Ross", summary=""),
                 entry("2601.00003", "Optical lenses", "Lin Bai", summary=""),
                 entry("2601.00004", "Surface tension", "R. Ross", summary=""),
                 entry("2601.00005", "Detectors", "Jin Li", summary="Optical tweezers")]
        papers = {p["id"]: p for p in self.refresh(*items)}
        self.assertEqual(papers["2601.00002"]["recommendation"], {"source": "liked", "author": "Rene Ross"})
        self.assertNotIn("recommendation", papers["2601.00004"])
        self.ctx.settings["topics"] = ["gravity"]
        self.assertEqual([p["id"] for p in self.chosen(*items)], ["2601.00005"])

    def test_same_day_self_match_and_unknown_shelves_are_ignored(self):
        item = entry("2601.00001", "Optical tweezers")
        paper, = self.refresh(item)
        self.mark(paper, liked=True)
        self.ctx.storage["library/2601"]["papers"]["bad"] = {"saved": True}
        self.ctx.storage["library/2602"] = {"dataVersion": 2, "entries": []}
        self.assertEqual(self.refresh(item), [paper])
        self.ctx.settings.update(topics=["lattice"], libraryTitles=["OPTICAL TWEEZERS"])
        self.assertEqual(self.chosen(item), [])
        self.assertEqual(self.ctx.storage["library/2602"]["dataVersion"], 2)

    def test_keyword_centrality_rarity_and_abstract_length(self):
        self.ctx.settings["topics"] = ["phonons", "Brillouin scattering"]
        results = self.refresh(
            entry("2601.00001", "Imaging phonons", summary=""),
            entry("2601.00002", "Detectors", summary="We measure phonons. Phonons reveal this signal."),
            entry("2601.00003", "Interferometry", summary="This optical signal comes from phonons."),
            entry("2601.00004", "Theory", summary="Background material. " * 30 + "We also discuss phonons."),
            entry("2601.00005", "Brillouin scattering", summary=""))
        self.assertEqual([p["id"] for p in results], [f"2601.0000{i}" for i in [5, 1, 2, 3, 4]])
        last = results[-1]
        self.assertEqual(last["abstract"][last["abstractFocus"]:], "phonons.")

    def test_keyword_variants_and_literal_opt_out(self):
        self.ctx.settings["topics"] = ["optical tweezers", "AI", "C++", "physics"]
        items = [entry("2601.00001", "Trapping", summary="Optical-tweezer arrays"),
                 entry("2601.00002", "Optical tweezers"),
                 entry("2601.00003", "Optical–tweezers"),
                 entry("2601.00004", "Pairing and physic models in C"),
                 entry("2601.00005", "AI for chemistry with C++"),
                 entry("2601.00006", "Optical", summary="tweezers")]
        matched = {p["id"]: p["matches"] for p in self.chosen(*items)}
        self.assertEqual(matched, {"2601.00001": ["optical tweezers"], "2601.00002": ["optical tweezers"],
                                   "2601.00003": ["optical tweezers"], "2601.00005": ["AI", "C++"]})
        self.ctx.settings["personalized"] = False
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00005", "2601.00002"])

    def test_context_learned_from_independent_abstracts_expires_with_the_keyword(self):
        self.ctx.settings.update(topics=["quantum error correction"], exclude=["survey"])
        self.refresh(
            entry("2601.00001", "Decoder design", summary="Syndrome decoding enables quantum error correction."),
            entry("2601.00002", "Noise models", summary="We study quantum error correction via syndrome decoding."),
            entry("2601.00003", "Repeated text", summary="Quantum error correction using optical control. " * 10))
        self.tomorrow()
        items = [entry("2601.00004", "Faster syndrome decoding"),
                 entry("2601.00005", "A survey of syndrome decoding"),
                 entry("2601.00006", "Optical control of atoms"),
                 entry("2601.00007", "Instruments", summary="We discuss syndrome decoding in passing.")]
        paper, = self.chosen(*items)
        self.assertEqual(paper["id"], "2601.00004")
        self.assertEqual(paper["matches"], [])
        self.assertEqual(paper["recommendation"], {"source": "topic", "topic": "quantum error correction",
                                                    "terms": ["syndrome decoding"]})
        self.ctx.settings["topics"] = ["other topic"]
        self.assertFalse(self.chosen(*items))

    def test_mutes_cover_keyword_variants_and_block_learning_from_hidden_papers(self):
        self.ctx.settings.update(topics=["quantum error correction"], exclude=["ion traps"])
        items = [entry("2601.00001", "Ion-trap devices", summary="Quantum error correction (QEC)."),
                 entry("2601.00002", "New QEC architectures")]
        self.assertEqual(self.chosen(*items), [])
        self.ctx.settings["exclude"] = []
        self.assertEqual(len(self.chosen(*items)), 2)

    def test_context_must_be_specific_and_close_to_the_keyword(self):
        self.ctx.settings["topics"] = ["ion traps"]
        items = [
            entry("2601.00001", "Cooling", summary="Laser beams in ion traps. Background on optical clocks."),
            entry("2601.00002", "Confinement", summary="Ion traps need laser beams. We compare optical clocks."),
            entry("2601.00003", "Laser beams in astrophysics"),
            entry("2601.00004", "Optical clocks", summary="Laser beams are used here too.")]
        self.assertEqual({p["id"] for p in self.chosen(*items)}, {"2601.00001", "2601.00002"})

    def test_explicit_acronym_evidence_can_work_in_either_direction(self):
        self.ctx.settings["topics"] = ["quantum error correction"]
        definition = entry("2601.00001", "Devices", summary="Quantum error correction (QEC) improves storage.")
        abbreviated = entry("2601.00002", "High fidelity QEC")
        self.assertFalse(self.chosen(abbreviated))
        papers = self.chosen(definition, abbreviated, entry("2601.00003", "Unknown qec string"))
        self.assertEqual(len(papers), 2)
        self.assertEqual(next(p for p in papers if not p["matches"])["recommendation"]["terms"], ["QEC"])
        # A second, conflicting expansion disqualifies QEC as an inferred link.
        conflict = entry("2601.00004", "Quantum energy conversion (QEC)")
        self.assertEqual([p["id"] for p in self.chosen(definition, abbreviated, conflict)], ["2601.00001"])
        self.ctx.settings["topics"] = ["LLM"]
        papers = self.chosen(entry("2601.00005", "Pilot study", summary="Large language models (LLMs) for text."),
                              entry("2601.00006", "Evaluating a large language model"))
        self.assertEqual(len(papers), 2)
        self.assertEqual(next(p for p in papers if not p["matches"])["recommendation"]["topic"], "LLM")

    def test_keyword_discoveries_come_after_the_direct_match_they_learned_from(self):
        self.ctx.settings["topics"] = ["quantum error correction"]
        items = [entry("2601.00001", "Introduction to quantum error correction (QEC)")]
        items += [entry(f"2601.{i:05}", f"QEC detectors {i}") for i in range(2, 12)]
        papers = self.refresh(*items)
        self.assertEqual(papers[0]["matches"], ["quantum error correction"])
        self.assertEqual({p["recommendation"]["source"] for p in papers[1:]}, {"topic"})
        self.assertEqual(papers, self.refresh(*reversed(items)))
        self.ctx.settings["personalized"] = False
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00001"])

    def test_equal_matches_cover_more_topics_and_avoid_near_duplicate_titles(self):
        self.ctx.settings["topics"] = ["lattice", "imaging"]
        titles = ["Imaging isolated ions", "Imaging trapped molecules", "Lattice spectroscopy", "Lattice vibrations"]
        papers = self.refresh(*(entry(f"2601.{i:05}", title) for i, title in enumerate(titles)))
        self.assertEqual([p["matches"][0] for p in papers[:2]], ["lattice", "imaging"])
        self.tomorrow()
        titles = ["Lattice spectroscopy with light", "Lattice vibrations in photonic crystals",
                  "Lattice vibrations in photonic crystals revisited"]
        items = [entry(f"2602.{i:05}", title) for i, title in enumerate(titles)]
        self.assertEqual([p["title"] for p in self.refresh(*items)], [titles[2], titles[0], titles[1]])
        self.ctx.settings["personalized"] = False
        self.assertEqual([p["title"] for p in self.refresh(*items)], list(reversed(titles)))

    def test_personalization_settings(self):
        self.assertTrue(server.validate({})["personalized"])
        self.assertEqual(server.validate({"libraryTitles": [" A, B ", "A, B"]})["libraryTitles"], ["A, B"])
        for bad in ({"personalized": 1}, {"libraryTitles": "titles"}, {"libraryTitles": [None]}):
            with self.assertRaises(ValueError):
                server.validate(bad)



def found(*papers, total=None):
    """What arXiv's search answers."""
    rows = "".join(f"""<entry><id>http://arxiv.org/abs/{key}v2</id><title>{title}</title><summary> Wave
      mechanics. </summary><category term="quant-ph"/>{"".join(f"<author><name>{name}</name></author>" for name in names)}</entry>"""
                   for key, title, names in papers)
    return f"""<feed xmlns="http://www.w3.org/2005/Atom" xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/">
      <updated>2026-01-02T06:30:00Z</updated><opensearch:totalResults>{len(papers) if total is None else total}</opensearch:totalResults>
      {rows}</feed>""".encode()


class TestDays(unittest.TestCase):
    def ask(self, raw, day, **given):
        self.urls = []   # the feed doesn't have that day
        ctx = Context(fetch_metadata=lambda url, **_options: self.urls.append(url) or raw, **given)
        return ctx, server.refresh(ctx, {"date": day})

    def test_an_earlier_day_comes_from_the_search(self):
        raw = found(("2512.00002", "Light", ["Ada Li"]), ("2512.00001", "Matter", ["Bo Xu", "Cy Wu"]))
        ctx, result = self.ask(raw, "2025-12-30", settings={"categories": ["quant-ph", "cs.LG"]}, scheduled=True,
                               notify=lambda *_args, **_options: None)
        self.assertEqual(result, {"date": "2025-12-30", "papers": 2, "new": 2, "scanned": 2})
        paper = ctx.storage["2025-12-30"]["papers"][1]
        self.assertEqual((paper["id"], paper["abstract"], paper["authors"]), ("2512.00001", "Wave mechanics.", ["Bo Xu", "Cy Wu"]))
        query = parse_qs(urlsplit(self.urls[0]).query)
        # Tuesday's list holds what came in from Friday to Monday, 14:00 in New York.
        self.assertEqual(query["search_query"], ["(cat:cs.LG OR cat:quant-ph) AND submittedDate:[202512261900 TO 202512291900]"])

    def test_a_long_day_is_read_page_by_page(self):
        pages = {"0": found(("2512.00003", "Light", ["Ada Li"]), ("2512.00002", "Matter", ["Ada Li"]), total=3),
                 "2": found(("2512.00001", "Waves", ["Ada Li"]), total=3)}
        ctx = Context(fetch_metadata=lambda url, **_options: pages[parse_qs(urlsplit(url).query)["start"][0]])
        self.assertEqual(server.refresh(ctx, {"date": "2025-12-30"})["scanned"], 3)
        self.assertFalse(ctx.storage["2025-12-30"]["capped"])

    def test_windows_over_weekends_and_summer_time(self):
        def hours(day):
            return [f"{at:%m-%d %H}" for at in server.window(date.fromisoformat(day))]
        self.assertEqual(hours("2026-01-05"), ["01-01 19", "01-02 19"])   # Monday
        self.assertEqual(hours("2026-01-06"), ["01-02 19", "01-05 19"])
        self.assertEqual(hours("2026-01-07"), ["01-05 19", "01-06 19"])
        self.assertEqual(hours("2026-07-08"), ["07-06 18", "07-07 18"])
        self.assertEqual(hours("2026-03-10"), ["03-06 19", "03-09 18"])   # the clocks change on the 8th

    def test_days_without_a_list(self):
        for day in ("2026-01-03", "2025-12-27", "2027-01-01", "yesterday", 5):
            with self.assertRaises(ValueError):
                self.ask(found(), day)
            self.assertFalse(self.urls)
        # The search sometimes knows of papers it doesn't send.
        with self.assertRaises(ValueError):
            self.ask(found(total=40), "2025-12-30")

    def test_the_feed_says_which_day_it_is(self):
        raw = feed(entry("2601.00001", "Light"), day="2026-01-01")
        ctx = Context(fetch_metadata=lambda *_args, **_options: raw)   # already 2 January further east
        self.assertEqual(server.refresh(ctx, {})["date"], "2026-01-01")
        self.assertEqual(list(ctx.storage), ["2026-01-01"])
        self.assertEqual(server.refresh(ctx, {})["new"], 0)

    def test_an_old_day_is_kept_as_long_as_a_new_one(self):
        storage = {(date(2025, 11, 3) + timedelta(n)).isoformat(): {"papers": [], "scanned": 5} for n in range(60)}
        ctx, _ = self.ask(found(("2501.00001", "Light", ["Ada Li"])), "2025-01-15", storage=storage)
        self.assertIn("2025-01-15", ctx.storage)
        self.assertNotIn("2025-11-03", ctx.storage)

    def test_a_weekend_leads_to_the_list_before(self):
        """arXiv's feed is empty then. An older version kept an empty list for each of these days."""
        asked = []

        def fetch(url, **_options):
            asked.append(url)
            return feed() if "rss." in url else found(("2601.00001", "Light", ["Ada Li"]))
        saturday = datetime(2026, 1, 3, 20, tzinfo=timezone.utc)
        ctx = Context(now=saturday, fetch_metadata=fetch, settings={"authors": ["Bo Xu"]},
                      storage={"2026-01-03": {"papers": [], "scanned": 0}, "2026-01-02": {"papers": [], "scanned": 133}})
        self.assertEqual(server.refresh(ctx, {})["date"], "2026-01-02")
        self.assertEqual(sorted(ctx.storage), ["2026-01-02"])
        self.assertIn("202512311900 TO 202601011900", parse_qs(urlsplit(asked[1]).query)["search_query"][0])
        # The daily check has nothing to do as long as nothing new is out.
        asked.clear()
        ctx.scheduled = True
        self.assertEqual(server.refresh(ctx, {})["new"], 0)
        self.assertEqual(len(asked), 1)

    def test_an_evening_in_california_is_the_next_day_in_new_york(self):
        monday = datetime(2026, 1, 5, 21, 30, tzinfo=timezone(timedelta(hours=-8)))
        raw = {"rss": feed(*(entry(f"2601.{i:05}", "Light") for i in range(60)), day="2026-01-06"),
               "api": found(*((f"2601.{i:05}", "Waves", ["Ada Li"]) for i in range(100, 160)))}
        ctx = Context(now=monday, fetch_metadata=lambda url, **_options: raw["rss" if "rss." in url else "api"])
        picks = lambda: {day: ctx.storage[day]["picks"] for day in server._days(ctx.storage)}
        self.assertEqual(server.refresh(ctx, {})["date"], "2026-01-06")
        self.assertEqual(server.refresh(ctx, {"date": "2026-01-05"})["date"], "2026-01-05")
        server.refresh(ctx, {"date": "2026-01-06", "more": True})
        self.assertEqual(picks(), {"2026-01-06": 50, "2026-01-05": 25})
        server.refresh(ctx, {"date": "2026-01-05", "more": True})
        self.assertEqual(picks(), {"2026-01-06": 50, "2026-01-05": 50})
        with self.assertRaises(ValueError):
            server.refresh(ctx, {"date": "2026-01-07"})

    def test_a_weekend_after_a_holiday_leads_to_the_last_list_there_was(self):
        def fetch(url, **_options):
            if "rss." in url:
                return feed()
            thursday = "TO 202512311900" in parse_qs(urlsplit(url).query)["search_query"][0]
            return found(*[("2512.00001", "Light", ["Ada Li"])] * thursday)
        for scheduled in (False, True):
            ctx = Context(now=datetime(2026, 1, 3, 20, tzinfo=timezone.utc), fetch_metadata=fetch, scheduled=scheduled, notify=lambda *_args, **_options: None)
            self.assertEqual(server.refresh(ctx, {})["date"], "2026-01-01")
            self.assertEqual(server.refresh(ctx, {})["new"], 0)
            self.assertEqual(sorted(ctx.storage), ["2026-01-01"])

    def test_a_first_list_without_new_papers_leads_to_the_one_before(self):
        raw = {"rss": feed(entry("2601.00009", "Revised", kind="replace")), "api": found(("2512.00001", "Light", ["Ada Li"]))}
        ctx = Context(fetch_metadata=lambda url, **_options: raw["rss" if "rss." in url else "api"])
        self.assertEqual(server.refresh(ctx, {})["date"], "2026-01-01")

    def test_a_list_dropped_on_the_way_does_not_come_back(self):
        ctx = Context(settings={"authors": ["Ada Li"]}, fetch_metadata=lambda url, **_options: found(("2512.00001", "Light", ["Ada Li"])))
        for day in ("2025-12-30", "2025-12-29", "2025-12-26"):
            server.refresh(ctx, {"date": day})
        store = ctx.save

        def save(key, change):
            if key == "2025-12-30" and "2025-12-26" in ctx.storage:
                raise ValueError("Extension storage is full.")
            store(key, change)
        ctx.save, ctx.settings["topics"] = save, ["light"]
        self.assertEqual(server.refresh(ctx, {"again": True})["lists"], 2)
        self.assertEqual(sorted(ctx.storage), ["2025-12-29", "2025-12-30"])

    def test_yesterdays_list_comes_from_the_feed_while_it_is_there(self):
        """The feed has a few papers more than the search, which only knows when they were sent."""
        raw = {"rss": feed(entry("2601.00001", "Light"), entry("2601.00002", "Waves"), day="2026-01-01"), "api": found(("2601.00001", "Light", ["Ada Li"]))}
        ctx = Context(fetch_metadata=lambda url, **_options: raw["rss" if "rss." in url else "api"])
        self.assertEqual(server.refresh(ctx, {"date": "2026-01-01"})["scanned"], 2)
        self.assertEqual(server.refresh(ctx, {"date": "2025-12-31"})["scanned"], 1)

    def test_older_lists_are_picked_again_for_what_is_followed_now(self):
        days = {"202512301900": "2512.00031", "202512291900": "2512.00030"}
        asked = []

        def fetch(url, **_options):
            if "rss." in url:
                return feed(entry("2601.00001", "Light", "Bo Xu"))
            asked.append(url)
            return found(*((key, "Light", ["Bo Xu"]) for end, key in days.items() if end + "]" in parse_qs(urlsplit(url).query)["search_query"][0]))
        ctx = Context(fetch_metadata=fetch, settings={"authors": ["Ada Li"], "exclude": ["survey"], "personalized": False})
        for day in ("2026-01-02", "2025-12-31", "2025-12-30"):
            server.refresh(ctx, {"date": day})
        kept = lambda: {day: [paper["id"] for paper in ctx.storage[day]["papers"]] for day in server._days(ctx.storage)}
        self.assertEqual(kept(), {"2026-01-02": [], "2025-12-31": [], "2025-12-30": []})
        self.assertEqual(server.refresh(ctx, {"again": True}), {"lists": 0, "new": 0})
        since = {day: ctx.storage[day]["since"] for day in kept()}
        ctx.settings["authors"], ctx.now = ["Ada Li", "Bo Xu"], ctx.now + timedelta(hours=1)
        self.assertEqual(server.refresh(ctx, {"again": True}), {"lists": 3, "new": 3})
        self.assertEqual(kept(), {"2026-01-02": ["2601.00001"], "2025-12-31": ["2512.00031"], "2025-12-30": ["2512.00030"]})
        self.assertEqual(since, {day: ctx.storage[day]["since"] for day in kept()})
        # Fewer names, or more muted, leave the lists as good as they are.
        asked.clear()
        ctx.settings.update(authors=["Bo Xu"], exclude=["survey", "review"])
        self.assertEqual(server.refresh(ctx, {"again": True})["lists"], 0)
        server.link(ctx, {"people": {"Bo Xu": {"names": ["Robert Xu"]}}})
        ctx.settings["exclude"] = ["survey"]
        self.assertEqual((server.refresh(ctx, {"again": True})["lists"], len(asked)), (3, 2))


class TestPeople(unittest.TestCase):
    def refresh(self, ctx, *items):
        ctx.fetch_metadata = lambda *_args, **_options: feed(*items)
        server.refresh(ctx, {})
        return ctx.storage["2026-01-02"]["papers"]

    def test_the_head_of_a_large_group_stays_on_the_byline(self):
        names = [f"Person {chr(65 + n // 26)}{chr(65 + n % 26)}" for n in range(28)] + ["Jian-Wei Pan", "Zoe Last"]
        ctx = Context(settings={"authors": ["J. Pan"]})
        paper, = self.refresh(ctx, entry("2601.00001", "Light", ", ".join(names)))
        self.assertEqual((len(paper["authors"]), paper["authorCount"]), (20, 30))
        self.assertEqual((paper["authors"][0], paper["authors"][-2:]), (names[0], ["Jian-Wei Pan", "Zoe Last"]))
        # All of them, also when there are more than the byline shows.
        ctx = Context(settings={"authors": names[:25]})
        paper, = self.refresh(ctx, entry("2601.00001", "Light", ", ".join(names)))
        self.assertEqual((paper["authors"], paper["followed"]), ([*names[:25], "Zoe Last"], names[:25]))
        ctx = Context(settings={"authors": ["J. Pan"]})
        self.refresh(ctx, entry("2601.00001", "Light", ", ".join(names)))
        # The feed moved on. The stored byline still shows why the paper is here.
        self.assertEqual([p["followed"] for p in self.refresh(ctx, entry("2601.00002", "Matter"))], [["J. Pan"], []])

    def test_names_as_authors_sign_them(self):
        for followed, name, same in (("Jian-Wei Pan", "Jianwei Pan", True), ("Eric Y. Ma", "Eric Ma", True), ("J. W. Pan", "Jian-Wei Pan", True),
                                     ("Eric Ma", "Eric Y. Ma", True), ("Eric Ma", "Emma Ma", False), ("E. Y. Ma", "Ma", False),
                                     ("Pan", "Jian-Wei Pan", True), ("Tomaž Prosen", r"Toma\v{z} Prosen", True), ("Piotr Sołtan", r"P. So{\l}tan", True),
                                     ("Søren Aas", r"S{\o}ren Aas", True), ("Mustafa Gündoğan", r"Mustafa G\"{u}ndo\u gan", True),
                                     ("Ada Li (Some Lab)", "Ada Li", True), ("(Some Lab)", "Ada Lab", False)):
            self.assertEqual(ranking.follows(followed, name), same, (followed, name))

    def test_follow_and_unfollow(self):
        ctx = Context(settings={"authors": ["J. Pan"], "exclude": ["survey"]})
        self.assertEqual(server.follow(ctx, {"authors": ["Jian-Wei Pan", "Ada Li"], "topics": ["Lattice"]}),
                         {"authors": ["J. Pan", "Ada Li"], "topics": ["Lattice"]})
        self.assertEqual(server.follow(ctx, {"authors": ["Jian-Wei Pan"], "topics": ["lattice"], "remove": True}),
                         {"authors": ["Ada Li"], "topics": []})
        self.assertEqual(ctx.settings["exclude"], ["survey"])
        # One entry if it is there, else those that bring in this person's papers.
        for name, left in (("J. Ye", ["Jing Ye", "Jun Ye"]), ("Jun K. Ye", ["Jing Ye"])):
            ctx.settings["authors"] = ["J. Ye", "Jing Ye", "Jun Ye"]
            self.assertEqual(server.follow(ctx, {"authors": [name], "remove": True})["authors"], left)
        with self.assertRaises(ValueError):
            server.follow(ctx, {})
        # Someone who also signs with another given name.
        ctx.settings["authors"] = ["Chris Monroe"]
        server.link(ctx, {"people": {"Chris Monroe": {"names": ["Christopher Monroe"]}}})
        self.assertEqual(server.follow(ctx, {"authors": ["Christopher R. Monroe"]})["authors"], ["Chris Monroe"])
        self.assertNotIn("names", ctx.settings)
        self.assertEqual(server.follow(ctx, {"authors": ["Christopher Monroe"], "remove": True})["authors"], [])

    def test_the_chat_marks_any_paper_by_id(self):
        asked = []
        ctx = Context()
        self.refresh(ctx, entry("2601.00001", "Light"))
        ctx.fetch_metadata = lambda url, **_options: asked.append(url) or found(("2401.00009", "Elsewhere", ["Bo Xu"]))
        marked = server.mark(ctx, {"papers": ["arXiv:2601.00001v3", "https://arxiv.org/abs/2401.00009"], "saved": True})
        self.assertEqual([(row["id"], row["saved"], row["liked"]) for row in marked], [("2601.00001", True, False), ("2401.00009", True, False)])
        self.assertEqual(parse_qs(urlsplit(asked[0]).query)["id_list"], ["2401.00009"])
        listed = server.papers(ctx, {"list": "saved"})
        self.assertEqual({row["id"] for row in listed["papers"]}, {"2601.00001", "2401.00009"})
        self.assertEqual([row["id"] for row in server.papers(ctx, {"search": "LIGHT"})["papers"]], ["2601.00001"])
        ctx.fetch_metadata = lambda *_args, **_options: found()
        for ids in (["2401.99999"], ["nonsense"], []):
            with self.assertRaises(ValueError):
                server.mark(ctx, {"papers": ids, "liked": True})
        with self.assertRaises(ValueError):
            server.papers(ctx, {"date": "2020-01-01"})

    def test_the_chat_marks_and_reads_as_many_papers_as_it_likes(self):
        asked = []

        def fetch(url, **_options):
            asked.append(parse_qs(urlsplit(url).query)["id_list"][0].split(","))
            return found(*((key, "Light", ["Bo Xu"]) for key in asked[-1]))
        ctx = Context(fetch_metadata=fetch)
        server.mark(ctx, {"papers": [f"2401.{n:05}" for n in range(1, 251)], "saved": True})
        self.assertEqual([len(ids) for ids in asked], [100, 100, 50])
        self.assertEqual(len(server.papers(ctx, {"list": "saved"})["papers"]), 20)
        # One answer holds whole papers up to its size. The next one goes on from there.
        read = []
        while len(read) < 250:
            answer = server.papers(ctx, {"list": "saved", "limit": 1000, "skip": len(read)})
            self.assertTrue(answer["papers"] and len(json.dumps(answer)) < 20_000 and answer["found"] == 250)
            read += [row["id"] for row in answer["papers"]]
        self.assertEqual(len(set(read)), 250)

    def test_papers_by_followed_authors_come_from_every_list(self):
        def paper(key, *authors):
            return {"id": key, "title": "Light", "abstract": "", "authors": list(authors), "authorCount": len(authors),
                    "categories": [], "followed": ["Someone Else"], "matches": []}
        ctx = Context(settings={"authors": ["B. Xu", "Ada Li"], "topics": ["wave"]}, storage={
            "2026-01-01": {"papers": [paper("2512.00001", "Ada Li", "Bo Xu"), paper("2512.00002", "Cy Wu")]},
            "2025-12-31": {"papers": [paper("2512.00001", "Ada Li", "Bo Xu"), paper("2512.00003", "Bo Xu"), {**paper("2512.00004", "Cy Wu"), "title": "Waves"}]}})
        rows = server.papers(ctx, {"list": "followed"})["papers"]
        self.assertEqual([(row["id"], row["followed"], row["keywords"], row["listed"]) for row in rows],
                         [("2512.00001", ["B. Xu", "Ada Li"], [], "2026-01-01"), ("2512.00003", ["B. Xu"], [], "2025-12-31"), ("2512.00004", [], ["wave"], "2025-12-31")])
        rows = server.papers(ctx, {"list": "followed", "date": "2026-01-01"})["papers"]
        self.assertEqual([row["id"] for row in rows], ["2512.00001"])
        with self.assertRaisesRegex(ValueError, "no list for 2025-01-01"):
            server.papers(ctx, {"list": "followed", "date": "2025-01-01"})
        ctx.settings.update(authors=[], topics=[])
        self.assertEqual(server.papers(ctx, {"list": "followed"})["found"], 0)


class Model:
    """Answers from a list, and fails when it is empty."""

    class Error(ValueError):
        kind = "limit"

    def __init__(self, *answers):
        self.answers, self.prompts = list(answers), []

    def text(self, prompt, system=""):
        self.prompts.append(prompt)
        if not self.answers:
            raise self.Error("Today's limit is reached.")
        return self.answers.pop(0)

    json = text


class TestWriting(unittest.TestCase):
    def setUp(self):
        self.raw = feed(*(entry(f"2601.{n:05}", f"Light {n}") for n in range(7)))
        self.ctx = Context(settings={"summaries": True}, fetch_metadata=lambda *_args, **_options: self.raw)

    def written(self):
        return {paper["id"]: paper.get("summary") for paper in self.ctx.storage["2026-01-02"]["papers"]}

    def test_summaries_come_in_batches_and_stay(self):
        def rows(*numbers):
            return {"papers": [{"id": f"2601.{n:05}", "summary": f" Sum  {n} "} for n in numbers] + [{"id": "9999.99999", "summary": "Invented"}, {"id": ["2601.00002"]}, 5]}
        self.ctx.ai = Model(rows(6, 5, 4, 3), rows(1, 0))   # one paper of the first five is missing
        server.refresh(self.ctx, {})
        self.assertEqual(self.written(), {**{f"2601.{n:05}": f"Sum {n}" for n in (6, 5, 4, 3, 1, 0)}, "2601.00002": None})
        kept = server.mark(self.ctx, {"papers": ["2601.00006", "2601.00002"], "liked": True}) and self.ctx.storage["library/2601"]["papers"]
        self.assertEqual(kept["2601.00006"]["summary"], "Sum 6")
        # The next check only asks for the missing one, which also reaches the liked copy.
        self.ctx.ai = Model(rows(2))
        server.refresh(self.ctx, {})
        self.assertEqual((self.written()["2601.00002"], self.written()["2601.00006"]), ("Sum 2", "Sum 6"))
        self.assertEqual(self.ctx.storage["library/2601"]["papers"]["2601.00002"]["summary"], "Sum 2")
        self.assertNotIn("2601.00006", self.ctx.ai.prompts[0])

    def test_a_check_that_was_interrupted_still_sends_its_notice(self):
        class Stopped(Exception):
            pass
        sent = []

        def stop():
            raise Stopped
        self.ctx.scheduled, self.ctx.notify, self.ctx.progress = True, lambda message, target: sent.append((message, target)), stop
        with self.assertRaises(Stopped):
            server.refresh(self.ctx, {})
        self.assertEqual((len(self.written()), sent), (7, []))
        self.ctx.progress, self.ctx.ai = lambda: None, Model([], [])
        server.refresh(self.ctx, {})
        server.refresh(self.ctx, {})
        self.assertEqual(sent, [("7 new papers", "2026-01-02")])
        self.assertNotIn("unsent", self.ctx.storage["2026-01-02"])

    def test_a_list_stays_when_the_ai_fails(self):
        self.ctx.ai = Model({"papers": [{"id": "2601.00006", "summary": "Sum"}]})
        server.refresh(self.ctx, {})
        self.assertEqual(self.written()["2601.00006"], "Sum")
        self.assertEqual(self.ctx.storage["2026-01-02"]["problem"], "Today's limit is reached.")
        with self.assertRaises(ValueError):
            server.summaries(self.ctx, {})
        self.ctx.ai = Model([], [])
        server.summaries(self.ctx, {"date": "2026-01-02"})
        self.assertEqual(self.ctx.storage["2026-01-02"]["problem"], "")

    def test_a_list_without_room_for_more_summaries_still_sends_its_notice(self):
        notices = []
        self.ctx.scheduled, self.ctx.notify = True, lambda message, target: notices.append(message)
        store = self.ctx.save

        def save(key, change):
            def small(old):
                value = change(old)
                if sum("summary" in paper for paper in (value or {}).get("papers", ())) > 5:
                    raise ValueError("Extension data exceeds the size limit.")
                return value
            store(key, small)
        self.ctx.save = save
        self.ctx.ai = Model(*({"papers": [{"id": f"2601.{n:05}", "summary": "Sum"} for n in numbers]} for numbers in ((6, 5, 4, 3, 2), (1, 0))))
        server.refresh(self.ctx, {})
        self.assertEqual(notices, ["7 new papers"])
        data = self.ctx.storage["2026-01-02"]
        self.assertEqual(sum("summary" in paper for paper in data["papers"]), 5)
        self.assertIn("size limit", data["problem"])

    def test_one_paper_and_its_figure(self):
        self.ctx.settings = {}
        server.refresh(self.ctx, {})
        paper = self.ctx.storage["2026-01-02"]["papers"][0]
        self.ctx.ai = Model("Bright.", {"papers": [{"id": paper["id"], "figure": 1}]}, {"papers": [{"id": paper["id"], "figure": 7}]})
        self.assertEqual(server.summary(self.ctx, {"date": "2026-01-02", "paper": paper, "text": "Introduction"}), "Bright.")
        self.assertIn("Introduction", self.ctx.ai.prompts[0])
        self.assertEqual((server._language(self.ctx, {"language": "zh"}), server._language(self.ctx, {"language": "??"})), ("zh", "en"))
        figures = [{"url": f"https://arxiv.org/html/{paper['id']}v1/x{n}.png", "label": f"Figure {n}", "caption": "Light"} for n in (1, 2)]
        ask = {"date": "2026-01-02", "papers": [{"paper": paper, "figures": figures}]}
        self.assertEqual(server.figure(self.ctx, ask), {paper["id"]: figures[1]})
        stored = self.ctx.storage["2026-01-02"]["papers"][0]
        self.assertEqual((stored["figure"], stored["summary"]), (figures[1], "Bright."))
        self.assertEqual(server.figure(self.ctx, ask), {})
        for url in ("https://example.org/x.png", "https://arxiv.org/html/2601.99999v1/x.png", "javascript:alert(1)"):
            with self.assertRaises(ValueError):
                server.figure(self.ctx, {"papers": [{"paper": paper, "figures": [{**figures[0], "url": url}]}]})


class TestRestore(unittest.TestCase):
    PAPER = {"id": "2601.00001", "title": "Light", "abstract": "", "authors": ["Ada Li"], "authorCount": 1, "categories": ["quant-ph"],
             "followed": [], "matches": [], "summary": "Bright."}

    def test_an_export_joins_what_is_here(self):
        ctx = Context()   # without a way to ask arXiv
        server.mark(ctx, {"paper": self.PAPER, "liked": True})
        ctx.storage["2026-01-01"] = {"papers": [{**self.PAPER, "id": "2601.00002", "recommendation": {}}]}
        early, late = "2025-12-01T08:00:00+00:00", "2026-01-02T01:30:00-08:00"
        # The like in the file is the later one, although its text sorts first.
        self.assertEqual(server.restore(ctx, {"papers": [{"id": "2601.00001", "title": "Other", "liked": late, "saved": early},
                                                         {"id": "2601.00002", "liked": "2025-12-01T08:00:00Z"},
                                                         {"id": "2601.00002", "liked": "2025-12-02T08:00:00Z", "saved": late},
                                                         {"id": "2601.00003", "liked": "", "saved": None}]}), [])
        self.assertEqual(ctx.storage["library/2601"]["papers"], {
            "2601.00001": {**self.PAPER, "liked": "2026-01-02T09:00:00+00:00", "saved": early},
            "2601.00002": {**self.PAPER, "id": "2601.00002", "liked": early, "saved": late}})
        for bad in ({}, {"papers": [{}] * 101}, *({"papers": [entry]} for entry in (
                None, {"id": "x", "liked": early}, {"id": 1, "liked": early}, {"id": "2601.00001", "liked": "soon"}, {"id": "2601.00001", "liked": 5}))):
            with self.assertRaises(ValueError):
                server.restore(ctx, bad)

    def test_the_other_papers_come_from_arxiv_at_once(self):
        names = [f"P{chr(97 + n % 26)}{chr(97 + n // 26)} One" for n in range(60)]
        names[40] = "Zoe Quark"
        asked = []
        raw = found(("2601.00005", "Light", names), ("hep-th/9901001", "Strings", ["Ada Li"]))
        ctx = Context(settings={"authors": ["Someone Else"]}, fetch_metadata=lambda url, **_options: asked.append(url) or raw)
        time = "2026-01-01T08:00:00+00:00"
        ids = ["2601.00005", "2601.99999", "hep-th/9901001"]
        # The preferences of the file aren't stored yet, but the cards follow them.
        self.assertEqual(server.restore(ctx, {"papers": [{"id": key, "saved": time} for key in [*ids, ids[1]]],
                                              "settings": {"authors": ["Zoe Quark"], "topics": ["light"]}}), ["2601.99999"])
        self.assertEqual([parse_qs(urlsplit(url).query)["id_list"] for url in asked], [[",".join(ids)]])
        kept = ctx.storage["library/2601"]["papers"]["2601.00005"]
        self.assertEqual((kept["saved"], kept["liked"], kept["authorCount"], len(kept["authors"])), (time, "", 60, 20))
        self.assertIn("Zoe Quark", kept["authors"])
        self.assertEqual((kept["followed"], kept["matches"], ctx.settings["authors"]), (["Zoe Quark"], ["light"], ["Someone Else"]))
        with self.assertRaises(ValueError):
            server.restore(ctx, {"papers": [], "settings": {"authors": "Zoe Quark"}})
        self.assertIn("hep-th/9901001", ctx.storage["library/9901"]["papers"])


def result(key, title, names, doi=""):
    authors = "".join(f"<author><name>{name}</name></author>" for name in names)
    return (f"<entry><id>http://arxiv.org/abs/{key}v2</id><title>{title}</title><summary>Text.</summary>{authors}"
            f"<arxiv:doi>{doi}</arxiv:doi></entry>")


def answered(rows):
    return found(total=len(rows)).replace(b"<feed ", b'<feed xmlns:arxiv="http://arxiv.org/schemas/atom" ').replace(b"</feed>", "".join(rows).encode() + b"</feed>")


class TestLibraryPapers(unittest.TestCase):
    """From a paper of the library to one on the saved list."""

    ARXIV = {
        "1806.00001": ("Control of Rydberg atom qubits", ["Ana Chen", "Bo Li", "Mei Yu"], "10.1103/PhysRevLett.1.2"),
        "1607.00002": ("Cold matter assembled atom-by-atom", ["Tom Diaz", "Bo Li", "Mei Yu"], ""),
        "1706.00003": ("Attention for everyone", ["Zoe Hall", "Leo Ortiz"], ""),
        "2305.00004": ("Midcircuit readout", ["Jun Park"], ""),
    }

    def setUp(self):
        self.asked = []
        self.ctx = Context(fetch_metadata=self.fetch)

    def fetch(self, url, **_options):
        query = {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
        self.asked.append(query)
        ids = query["id_list"].split(",") if "id_list" in query else self.ARXIV
        return feed(*(result(key, *self.ARXIV[key]) for key in ids if key in self.ARXIV))

    def pair(self, *papers):
        found = server.pair(self.ctx, {"papers": [{"key": str(i), **paper} for i, paper in enumerate(papers)]})
        return {int(key): (match["paper"]["id"], match["by"], match["sure"]) for key, match in found.items()}

    def test_a_number_a_doi_and_a_title_pair_papers_and_doubtful_ones_wait_for_the_reader(self):
        self.assertEqual(self.pair(
            {"title": "Attention for Everyone.", "authors": ["Z. Hall"], "arxiv": "1706.00003"},
            {"title": "Something else entirely", "authors": ["Ida Berg"], "arxiv": "2305.00004"},
            {"title": "Unknown", "authors": [], "arxiv": "2312.99999"},
            {"title": "", "authors": [], "arxiv": "2305.00004"},
            {"title": "Quantum control", "authors": [], "doi": "10.1103/physrevlett.1.2"},
            {"title": "Attention for <i>everyone</i>", "authors": ["Zoe Hall"]},
            {"title": "Atom-by-atom assembly of cold atom arrays", "authors": ["Tom Diaz", "Mei Yu"]},
            {"title": "Attention for everyone", "authors": ["Another Person"]},
            {"title": "Laser cooling", "authors": ["Hal Metz"]},
            {"title": "scan_0042.pdf", "authors": []},
        ), {0: ("1706.00003", "number", True), 1: ("2305.00004", "number", False), 3: ("2305.00004", "number", True),
            4: ("1806.00001", "doi", True), 5: ("1706.00003", "title", True), 6: ("1607.00002", "likeness", False),
            7: ("1706.00003", "title", False)})
        self.assertEqual([sorted(query) for query in self.asked],
                         [["id_list", "max_results", "start"], ["max_results", "search_query", "start"]])

    def best(self, title, authors, *found):
        found = [{"id": str(i), "title": other, "authors": names} for i, (other, names) in enumerate(found)]
        pair = pairing.best({"title": title, "authors": authors, "doi": ""}, found)
        return pair and (int(pair["paper"]["id"]), pair["by"], pair["sure"])

    def test_a_greek_letter_sets_titles_apart_in_tex_and_in_plain_text(self):
        both = ((r"Order in $\beta$-RuCl$_3$", ["Ana Chen"]), (r"Order in $\alpha$-RuCl$_3$", ["Ana Chen"]))
        for title in (r"Order in $\alpha$-RuCl$_3$", "Order in α-RuCl3", "Order in alpha-RuCl3", r"Order in \ensuremath{\alpha}-RuCl<sub>3</sub>"):
            self.assertEqual(self.best(title, ["Ana Chen"], *both), (1, "title", True), title)
        self.assertEqual(self.best(r"Order in $\varphi$", ["Ana Chen"], ("Order in ϕ", ["A. Chen"])), (0, "title", True))
        # What arXiv makes of a symbol isn't known, so no search asks for it.
        self.assertNotIn("alpha", pairing.clause({"title": "Order in α-RuCl3", "authors": ["Ana Chen"], "doi": ""}))

    def test_the_same_title_is_sure_only_with_an_author_who_agrees(self):
        steane = ("Quantum computing", ["Andrew Steane"])
        self.assertEqual(self.best("Quantum computing", ["A. Steane"], ("Quantum computing", ["Li Zhang"]), steane), (1, "title", True))
        self.assertEqual(self.best("Quantum computing", [], steane, steane), (0, "title", False))
        self.assertEqual(self.best("Quantum computing", ["Ian Steane"], steane), (0, "title", False))
        self.assertEqual(self.best("Quantum computing", ["Andrew Steane, Jr."], steane), (0, "title", True))

    def test_the_last_author_of_a_huge_collaboration_still_counts(self):
        names = [f"Person {n}x" for n in range(300)]
        paper, = pairing.read([{"key": "a", "title": "T", "authors": names}])
        self.assertEqual((len(paper["authors"]), paper["authors"][-1]), (200, names[-1]))

    def test_a_search_is_only_words_names_and_a_doi(self):
        self.pair({"title": 'Atoms") OR (all:"x', "authors": ["Ana (Chen"], "doi": '10.1/x" OR all:"y'},
                  {"title": "Cooling", "authors": []})
        query, = self.asked
        self.assertNotRegex(query["search_query"], r'all:|"')
        self.assertEqual(self.pair({"title": "123", "authors": ["Ana Chen"]}), {})
        self.assertEqual(len(self.asked), 1)   # nothing to search for

    def test_bad_requests(self):
        paper = {"key": "a", "title": "T", "authors": []}
        for papers in (None, [], ["a"], [{**paper, "key": ""}], [{**paper, "authors": "Ana"}], [{**paper, "authors": [1]}],
                       [{**paper, "title": None}], [{**paper, "key": str(i)} for i in range(11)], [{**paper, "arxiv": "../x"}], [{**paper, "arxiv": "2023.0415"}], [{**paper, "arxiv": "2613.12345"}], [{**paper, "arxiv": "2601.00001"}] * 101):
            with self.assertRaises(ValueError):
                server.pair(self.ctx, {"papers": papers})
        self.assertEqual(self.asked, [])

    def test_saving_pairs_keeps_likes_and_the_first_time(self):
        found = server.pair(self.ctx, {"papers": [{"key": "a", "arxiv": "1706.00003"}, {"key": "b", "arxiv": "2305.00004"}]})
        papers = [found[key]["paper"] for key in "ab"]
        server.mark(self.ctx, {"paper": papers[0], "liked": True})
        self.assertEqual(server.save(self.ctx, {"papers": papers}), 2)
        entry = self.ctx.storage["library/1706"]["papers"]["1706.00003"]
        self.assertTrue(entry["liked"] and entry["saved"])
        self.ctx.now += timedelta(days=1)
        server.save(self.ctx, {"papers": papers})
        self.assertEqual(self.ctx.storage["library/1706"]["papers"]["1706.00003"], entry)
        kept = copy.deepcopy(self.ctx.storage)
        for wrong in (None, [], papers * 51, [papers[0], {**papers[1], "id": "../x"}]):
            with self.assertRaises(ValueError):
                server.save(self.ctx, {"papers": wrong})
        self.assertEqual(self.ctx.storage, kept)


class TestProfiles(unittest.TestCase):
    ADA, BO = "AbCdEfGhIjKl", "0123456789-_"

    def test_links_are_kept_changed_and_removed(self):
        ctx = Context()
        server.link(ctx, {"people": {" Ada  Li ": self.ADA, "Bo Yu": self.BO}})
        self.assertEqual(ctx.storage["people"], {"dataVersion": 1, "people": {"Ada Li": {"scholar": self.ADA}, "Bo Yu": {"scholar": self.BO}}})
        server.link(ctx, {"people": {"Ada Li": {"scholar": self.BO}, "Bo Yu": ""}})
        self.assertEqual(ctx.storage["people"]["people"], {"Ada Li": {"scholar": self.BO, "state": "reader"}})
        person = {"orcid": "0000-0002-1825-0097", "name": "Bo M. Yu", "about": "Lab", "names": ["Robert Yu"], "papers": 5, "state": "sure"}
        server.link(ctx, {"people": {"Bo Yu": person, "Cy Wu": {}}})
        self.assertEqual({name: ctx.storage["people"]["people"][name] for name in ("Bo Yu", "Cy Wu")},
                         {"Bo Yu": {**{key: person[key] for key in ("orcid", "name", "about", "names")}, "state": "reader"}, "Cy Wu": {"state": "reader"}})
        server.link(ctx, {"people": {"Bo Yu": "", "Cy Wu": ""}})
        for wrong in (None, {}, [], {"": self.ADA}, {"Ada Li": "https://x"}, {"Ada Li": None}, {"Ada Li": {"orcid": "1"}}, {"Ada Li": {"names": "Ada"}}):
            with self.assertRaises(ValueError):
                server.link(ctx, {"people": wrong})
        server.link(ctx, {"people": {f"Name {i}": self.ADA for i in range(500)}})
        self.assertEqual(len(ctx.storage["people"]["people"]), 501)
        server.link(ctx, {"people": {name: "" for name in ctx.storage["people"]["people"]}})
        self.assertNotIn("people", ctx.storage)
        ctx.storage["people"] = newer = {"dataVersion": 2, "people": {}}
        with self.assertRaises(ValueError):
            server.link(ctx, {"people": {"Ada Li": self.ADA}})
        self.assertEqual(ctx.storage["people"], newer)



class Web:
    """arXiv, ORCID and Wikidata, over a few papers, records and people."""

    def __init__(self, papers=(), records=(), entities=(), down=""):
        self.papers, self.records, self.entities, self.asked = list(papers), {row[0]: row for row in records}, list(entities), []
        self.down = down

    def fetch(self, url, cache_seconds, **_options):
        assert cache_seconds <= 60, "a bad answer would stay"
        address = urlsplit(url)
        if address.hostname == self.down:
            raise ValueError(f"Could not read {address.hostname}. Check your connection and try again.")
        query = {name: values[0] for name, values in parse_qs(address.query).items()}
        self.asked.append((address.hostname, query.get("srsearch") or query.get("search_query") or query.get("q") or address.path))
        if address.hostname == "export.arxiv.org":
            forms = [form.split('"')[1] for form in query["search_query"].split("au:")[1:]]
            fits = lambda names: any(ranking.follows(form, name) if " " in form else form == ranking._name(name)[-1] for form in forms for name in names)
            rows = [(names, result(key, "Light", names, doi)) for key, names, doi, *elsewhere in self.papers
                    if fits(names) and not (elsewhere and "cat:" in query["search_query"])][:int(query["max_results"])]
            if sum(len(names) for names, _ in rows) > 5000:
                raise ValueError("The metadata response is too large.")
            return answered([row for _, row in rows])
        if address.hostname == "pub.orcid.org":
            if "/expanded-search" not in address.path:
                orcid, part = address.path.split("/")[-2:]
                _, _, works, employer = self.records[orcid]
                return " ".join(works).encode() if part == "works" else f"""<a:activities-summary xmlns:a="http://www.orcid.org/ns/activities"
                    xmlns:e="http://www.orcid.org/ns/employment" xmlns:common="http://www.orcid.org/ns/common"><e:employment-summary>
                    <common:organization><common:name>{employer}</common:name></common:organization></e:employment-summary></a:activities-summary>""".encode()
            if "family-name:" in query["q"]:
                hits = [row for row in self.records.values() if row[1].split()[-1] == query["q"].split('"')[1]]
            else:
                hits = [row for row in self.records.values() if row[0] in query["q"] or any(f'"{work}"' in query["q"] for work in row[2])]
            rows = "".join(f"<s:expanded-result><s:orcid-id>{row[0]}</s:orcid-id><s:given-names>{row[1].rsplit(' ', 1)[0]}</s:given-names>"
                           f"<s:family-names>{row[1].split()[-1]}</s:family-names><s:institution-name>{row[3]}</s:institution-name></s:expanded-result>" for row in hits)
            return f'<s:expanded-search xmlns:s="http://www.orcid.org/ns/expanded-search" num-found="{len(hits)}">{rows}</s:expanded-search>'.encode()
        if query["action"] == "query":
            hits = [i for i, person in enumerate(self.entities) if any(word in query["srsearch"] for word in (
                *(name for name in person["names"]), *(f"P496={key}" for key in person["orcids"]), "P1960=" + (person["scholar"] or "-")))]
            return json.dumps({"query": {"search": [{"title": f"Q{i}"} for i in hits]}}).encode()
        claims = lambda values: [{"mainsnak": {"datavalue": {"value": value}} if value else {}} for value in values]
        return json.dumps({"entities": {key: {
            "labels": {"en": {"value": person["names"][0]}}, "aliases": {"en": [{"value": name} for name in person["names"][1:]]} if person["names"][1:] else [],
            "descriptions": {"en": {"value": person["about"]}} if person["about"] else [], "claims": {"P496": claims(person["orcids"]), "P1960": claims([person["scholar"]])}}
            for key in query["ids"].split("|") for person in [self.entities[int(key[1:])]]}}).encode()


def entity(*names, orcids=(), scholar="", about="physicist"):
    return {"names": names, "orcids": list(orcids), "scholar": scholar, "about": about}


class TestIdentify(unittest.TestCase):
    ONE, TWO, THREE = (f"0000-0000-0000-000{n}" for n in (1, 2, 3))
    SCHOLAR = "AbCdEfGhIjKl"

    def ask(self, web, *names, **given):
        self.ctx = Context(fetch_metadata=web.fetch, **given)
        return server.identify(self.ctx, {"names": list(names)})

    @staticmethod
    def works(name, count, start=1, published=True):
        return [(f"2601.{n:05}", [name, "Zoe Yu"], f"10.1/{n}" if published else "") for n in range(start, start + count)]

    def test_papers_lead_to_the_person_and_to_the_scholar_profile(self):
        web = Web(self.works("Ada Li", 8), [(self.ONE, "Ada Li", ["10.1/1", "10.1/2"], "North Lab")],
                  [entity("Ada Li", "Ada Maria Li", "Adaline Li", orcids=[self.ONE], scholar=self.SCHOLAR)])
        found = self.ask(web, "Ada Li")["Ada Li"]
        self.assertEqual({key: found[key] for key in ("state", "name", "about", "orcid", "scholar", "names")}, {
            "state": "sure", "name": "Ada Li", "about": "North Lab · physicist", "orcid": self.ONE, "scholar": self.SCHOLAR, "names": ["Adaline Li"]})
        self.assertEqual(self.ctx.storage["people"], {"dataVersion": 1, "people": {"Ada Li": found}})
        self.assertFalse([host for host, _ in web.asked if "google" in host])

    def test_a_common_name_needs_most_papers_or_the_affiliation(self):
        def records(papers):
            return [(self.ONE, "Ada Li", [f"10.1/{n}" for n in range(1, papers + 1)], "North Lab"), (self.TWO, "Ada Li", ["10.1/9"], "South College"),
                    *((f"0000-0000-0000-10{n:02}", "Ada Li", [], "Elsewhere") for n in range(4))]
        options = self.ask(Web(self.works("Ada Li", 20), records(6)), "Ada Li")["Ada Li"]
        self.assertEqual((options["state"], [(row["about"], row["claims"]) for row in options["options"]]),
                         ("check", [("North Lab", [6, 20]), ("South College", [1, 20])]))
        self.assertEqual(options["latest"]["id"], "2601.00001")
        self.assertEqual(self.ask(Web(self.works("Ada Li", 20), records(12)), "Ada Li")["Ada Li"]["orcid"], self.ONE)
        found = self.ask(Web(self.works("Ada Li", 20), records(6)), "Ada Li (South College)")["Ada Li (South College)"]
        self.assertEqual((found["state"], found["orcid"]), ("sure", self.TWO))

    def test_another_spelling_is_a_question_for_the_reader(self):
        web = Web(self.works("Christopher Monroe", 9) + self.works("Chris Monroe", 1, 50), [(self.ONE, "Christopher Monroe", ["10.1/3"], "North Lab")],
                  [entity("Chris Monroe", scholar=self.SCHOLAR, about="singer")])
        found = self.ask(web, "Chris Monroe")["Chris Monroe"]
        self.assertEqual(found["state"], "check")
        self.assertEqual([(row["signed"], row["papers"], row["names"], row.get("orcid")) for row in found["options"] if "signed" in row],
                         [("Christopher Monroe", 9, ["Christopher Monroe"], self.ONE)])
        # Someone on Wikidata who signs like this is only a suggestion.
        self.assertIn((self.SCHOLAR, "singer"), [(row.get("scholar"), row["about"]) for row in found["options"]])

    def test_a_common_name_without_journals_needs_a_clear_lead(self):
        others = [(f"0000-0000-0000-10{n:02}", "Ada Li", [], "Elsewhere") for n in range(4)]
        def ask(*claimed):
            records = [(orcid, "Ada Li", [f"2601.{n:05}" for n in papers], lab) for orcid, papers, lab in zip((self.ONE, self.TWO), claimed, ("North Lab", "South College"))]
            return self.ask(Web(self.works("Ada Li", 25, published=False), records + others), "Ada Li")["Ada Li"]
        self.assertEqual([row["claims"] for row in ask(range(1, 4), range(4, 7))["options"]], [[3, 25], [3, 25]])
        self.assertEqual(ask(range(1, 9), range(9, 14))["state"], "check")
        self.assertEqual(ask(range(1, 13), range(13, 15))["orcid"], self.ONE)

    def test_a_namesake_with_the_same_initial_is_somebody_else(self):
        self.assertFalse(people._same("Yuxiang Zhong", ["Yan Zhong", "Y. Zhong"]))
        for name, names in (("Yan Zhong", ["Yan Zhong", "Y. Zhong"]), ("Y. Zhong", ["Yan Zhong"]), ("Yan Zhong", ["Y. Zhong"]), ("Bill Smith", ["William Smith", "Bill Smith"])):
            self.assertTrue(people._same(name, names), name)

    def test_a_place_is_a_name_or_its_initials(self):
        for place, text in (("nist", "National Institute of Standards and Technology"), ("mit", "Massachusetts Institute of Technology"), ("eth", "ETH Z\u00fcrich"),
                            ("google", "Google (United States)"), ("harvard", "Harvard University")):
            self.assertTrue(people._at(place, [text]), place)
        for place, text in (("nist", "Ministry of Education"), ("eth", "Netherlands"), ("mit", "Smithsonian"), ("ucl", "Nuclear Institute")):
            self.assertFalse(people._at(place, [text]), place)
        # Most papers say one, the place another.
        records = [(self.ONE, "Ada Li", [f"10.1/{n}" for n in range(1, 20)], "North Lab"), (self.TWO, "Ada Li", ["10.1/20"], "South College")]
        web = Web(self.works("Ada Li", 20), records)
        self.assertEqual(self.ask(web, "Ada Li (South College)")["Ada Li (South College)"]["state"], "check")
        for name in ("Ada Li", "Ada Li (North Lab)", "Ada Li (Elsewhere)"):
            self.assertEqual(self.ask(web, name)[name]["orcid"], self.ONE)

    def test_a_namesake_in_another_field_is_a_question(self):
        mine = self.works("Ada Li", 3)
        web = Web(mine + [(*row, "q-bio") for row in self.works("Ada Li", 30, 50)], [(self.ONE, "Ada Li", ["10.1/60"], "School of Nursing")])
        found = self.ask(web, "Ada Li")["Ada Li"]
        self.assertEqual((found["state"], found["latest"]["id"], found["options"][0]["about"]), ("check", "2601.00001", "School of Nursing"))
        web.records = {self.ONE: (self.ONE, "Ada Li", ["10.1/2", "10.1/60"], "North Lab")}
        self.assertEqual(self.ask(web, "Ada Li")["Ada Li"]["state"], "sure")
        web.papers = web.papers[3:]   # nothing in these categories, so no sign of anybody else
        self.assertEqual(self.ask(web, "Ada Li")["Ada Li"]["state"], "sure")

    def test_one_of_a_huge_collaboration_does_not_spoil_the_others(self):
        crowd = [(f"2602.{n:05}", ["Roel Aaij", *["Cy Wu"] * 999], "") for n in range(30)]
        web = Web(crowd + self.works("Ada Li", 8), [(self.ONE, "Ada Li", ["10.1/1"], "North Lab")])
        found = self.ask(web, "Ada Li", "Roel Aaij", "Bo Xu")
        self.assertEqual({name: person["state"] for name, person in found.items()}, {"Ada Li": "sure", "Roel Aaij": "papers", "Bo Xu": "none"})

    def test_without_wikidata_orcid_still_tells(self):
        web = Web(self.works("Ada Li", 8) + self.works("Bo Xu", 8, 20), [(self.ONE, "Ada Li", ["10.1/1"], "North Lab")], down="www.wikidata.org")
        found = self.ask(web, "Ada Li", "Bo Xu", "Cy Wu")
        self.assertEqual({name: (person["state"], person.get("partial")) for name, person in found.items()},
                         {"Ada Li": ("sure", True), "Bo Xu": ("papers", True), "Cy Wu": ("none", None)})
        self.assertEqual(found["Ada Li"]["orcid"], self.ONE)

    def test_unknown_people(self):
        found = self.ask(Web(self.works("Ada Li", 6, published=False)), "Ada Li", "Nobody Here", "\u674e\u96f7")
        self.assertEqual({name: person["state"] for name, person in found.items()}, {"Ada Li": "papers", "Nobody Here": "none", "\u674e\u96f7": "none"})

    def test_what_the_reader_says_stays(self):
        web = Web(self.works("Ada Li", 8), [(self.ONE, "Ada Li", ["10.1/1"], "North Lab")])
        ctx = Context(fetch_metadata=web.fetch)
        mine = {"scholar": self.SCHOLAR, "state": "reader"}
        search = server._search

        def meanwhile(*args, **query):
            server.link(ctx, {"people": {"Ada Li": {"scholar": self.SCHOLAR}}})
            return search(*args, **query)
        with patch.object(server, "_search", meanwhile):
            self.assertEqual(server.identify(ctx, {"names": ["Ada Li"]}), {"Ada Li": mine})
        self.assertEqual(ctx.storage["people"]["people"]["Ada Li"], mine)
        # A later search for many leaves it alone too, also when they said that it is nobody.
        for said in (mine, {"state": "reader"}):
            server.link(ctx, {"people": {"Ada Li": said}})
            self.assertEqual(server.identify(ctx, {"names": ["Bo Xu", "Ada Li"]}), {"Bo Xu": {"state": "none"}, "Ada Li": said})
            self.assertEqual(ctx.storage["people"]["people"]["Ada Li"], said)
        # Only when they ask again for this name, the search may answer.
        self.assertEqual(server.identify(ctx, {"names": ["Ada Li"], "again": True})["Ada Li"], ctx.storage["people"]["people"]["Ada Li"])
        found = ctx.storage["people"]["people"]["Ada Li"]
        self.assertEqual((found["state"], found["latest"]["id"]), ("sure", "2601.00001"))
        # The paper stays beside what the reader says next, to tell who this is.
        self.assertEqual(server.link(ctx, {"people": {"Ada Li": {"scholar": self.SCHOLAR}, "Bo Xu": ""}}), {"Ada Li": {**mine, "latest": found["latest"]}, "Bo Xu": None})

    def test_a_profile_from_before_version_07_leads_to_the_other_names(self):
        web = Web(self.works("Ada Li", 8), [(self.ONE, "Adaline Li", [], "North Lab"), (self.TWO, "Ada Li", ["10.1/1"], "South College")],
                  [entity("Ada Li", orcids=[self.ONE], scholar=self.SCHOLAR)])
        ctx = Context(fetch_metadata=web.fetch, storage={"people": {"dataVersion": 1, "people": {"Ada Li": {"scholar": self.SCHOLAR}}}})
        found = server.identify(ctx, {"names": ["Ada Li", "Bo Xu"]})
        self.assertEqual((found["Ada Li"]["scholar"], found["Ada Li"]["names"], found["Ada Li"]["state"]), (self.SCHOLAR, ["Adaline Li"], "reader"))
        self.assertEqual(found["Bo Xu"]["state"], "none")

    def test_categories_that_are_not_saved_yet(self):
        web = Web(self.works("Ada Li", 8))
        server.identify(Context(fetch_metadata=web.fetch), {"names": ["Ada Li"], "categories": ["cs.LG"]})
        self.assertIn("(cat:cs.LG)", web.asked[0][1])
        with self.assertRaises(ValueError):
            server.identify(Context(fetch_metadata=web.fetch), {"names": ["Ada Li"], "categories": ["?"]})

    def test_a_profile_the_reader_names(self):
        web = Web(records=[(self.ONE, "Adaline Li", [], "North Lab")], entities=[entity("Ada Li", orcids=[self.ONE], scholar=self.SCHOLAR)])
        ctx = Context(fetch_metadata=web.fetch)
        for profile in (self.ONE, self.SCHOLAR):
            person = server.identify(ctx, {"names": ["Ada Li"], "profile": profile})["Ada Li"]
            self.assertEqual((person["state"], person["orcid"], person["scholar"], person["names"]), ("reader", self.ONE, self.SCHOLAR, ["Adaline Li"]))
        # Without Wikidata the link alone counts.
        ctx.fetch_metadata = lambda url, **_options: b"offline"
        self.assertEqual(server.identify(ctx, {"names": ["Bo Xu"], "profile": self.SCHOLAR})["Bo Xu"],
                         {"name": "Bo Xu", "scholar": self.SCHOLAR, "state": "reader"})
        ctx.fetch_metadata = web.fetch
        for wrong in (self.THREE, "https://example.org", 5):
            with self.assertRaises(ValueError):
                server.identify(ctx, {"names": ["Ada Li"], "profile": wrong})

    def test_nothing_is_kept_after_a_failure_or_a_bad_request(self):
        ctx = Context(fetch_metadata=lambda url, **_options: answered([result("2601.00001", "Light", ["Ada Li"])]) if "export.arxiv.org" in url else b"offline")
        for names in (["Ada Li"], [], ["A"] * 0, [f"Name {n}" for n in range(11)], "Ada Li"):
            with self.assertRaises(ValueError):
                server.identify(ctx, {"names": names})
        self.assertEqual(ctx.storage, {})

    def test_forms_for_arxiv(self):
        self.assertEqual(people._forms("Jian-Wei Pan (Some Lab)"), ["jian-wei pan", "jianwei pan"])
        self.assertEqual(people._forms("Eric Y. Ma"), ["eric y ma", "eric ma"])
        self.assertEqual(people._forms("Vladan Vuleti\u0107"), ["vladan vuletic"])
        self.assertEqual(people._forms("\u674e\u96f7"), [])


if __name__ == "__main__":
    unittest.main()
