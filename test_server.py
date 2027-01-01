"""Offline checks. Run with python -m unittest from the package root."""

import copy
import json
import re
import time
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import pairing
import people
import portraits
import ranking
import scholar
import server


class FetchError(ValueError):
    def __init__(self, message, kind, host=None, status=None, retry_after=None):
        super().__init__(message)
        self.kind, self.host, self.status, self.retry_after = kind, host, status, retry_after


class Context(SimpleNamespace):
    """What Gamma gives an action, over a plain dictionary."""

    FetchError = FetchError

    def __init__(self, **given):
        self.queued, self.updates = [], []
        super().__init__(**{"queued_by": "", "queue": self.queued.append, "progress": lambda *args: self.updates.append(args),
                            "storage": {}, "settings": {}, "scheduled": False, "now": datetime(2026, 1, 2, 9, tzinfo=timezone.utc),
                            "dismiss": lambda target: None, "ai": None, **given})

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

    def test_updates_are_optional_and_merge_across_categories(self):
        raw = feed(entry("2601.00001", "New"),
                   entry("2508.09092v3", "Earlier title", kind="replace"),
                   entry("2508.09092v4", "Sampling", kind="replace-cross", category="cs.LG"),
                   entry("2512.00456", "Lasers", kind="replace-cross"))
        self.assertEqual(self.collect(raw, {"includeUpdates": False})["keys"], ["2601.00001"])
        result = self.collect(raw, {"includeUpdates": True}, ["2508.09092"])
        self.assertEqual(result["notification"], "1 new paper and 2 updated papers")
        self.assertEqual(result["data"]["scanned"], 3)
        self.assertTrue(result["data"]["made"]["includeUpdates"])
        papers = {p["id"]: p for p in result["data"]["papers"]}
        self.assertEqual({key for key, p in papers.items() if p.get("revised")}, {"2508.09092", "2512.00456"})
        self.assertEqual(papers["2508.09092"]["categories"], ["quant-ph", "cs.LG"])
        self.assertEqual((papers["2508.09092"]["version"], papers["2508.09092"]["title"]), (4, "Sampling"))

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

    def test_page_size_controls_recommendations_and_more(self):
        raw = feed(*(entry(f"2601.{n:05}", "Light", names="Ada Li" if n < 60 else "Bo Xu") for n in range(120)))
        ctx = Context(settings={"authors": ["Ada Li"]}, fetch_metadata=lambda *_args, **_options: raw)
        for size in (25, 10, 50, 100):
            ctx.settings["pageSize"] = size
            for more, count in ((False, size), (True, min(120, size * 2)), (False, min(120, size * 2))):
                server.refresh(ctx, {"more": more})
                listed = ctx.storage["2026-01-02"]
                self.assertEqual((listed["pageSize"], listed["picks"]), (size, count))
                self.assertEqual(sum(bool(paper["followed"]) for paper in listed["papers"][:size]), size // 2)

    def test_new_settings(self):
        self.assertIs(server.validate({})["includeUpdates"], False)
        with self.assertRaises(ValueError):
            server.validate({"includeUpdates": "false"})
        self.assertEqual(server.validate({})["pageSize"], 25)
        self.assertIs(server.validate({})["prefetchFigures"], True)
        self.assertIs(server.validate({"prefetchFigures": False})["prefetchFigures"], False)
        for bad in ({"pageSize": 0}, {"pageSize": 15}, {"pageSize": "10"}, {"pageSize": 10.0}, {"prefetchFigures": 1}):
            with self.assertRaises(ValueError):
                server.validate(bad)

    def test_daily_match_runs_as_one_follow_up_only(self):
        for scheduled, enabled, authors, expected in (
                (True, True, ["Ada Li"], ["match"]), (False, True, ["Ada Li"], []),
                (True, False, ["Ada Li"], []), (True, True, [], [])):
            ctx = Context(settings={"authors": authors, "matchDaily": enabled}, scheduled=scheduled,
                          notify=lambda *args, **kwargs: None, fetch_metadata=lambda *args, **kwargs: feed(entry("2601.00001", "Light")))
            server.refresh(ctx, {})
            self.assertEqual(ctx.queued, expected)
            ctx.queued.clear()
            ctx.fetch_metadata = lambda *args, **kwargs: feed(entry("2601.00001", "Light", kind="replace"))
            server.refresh(ctx, {})
            self.assertEqual(ctx.queued, expected)  # even on a quiet day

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

    def test_a_revision_and_a_cross_listing_in_split_feeds_count_once(self):
        def fetch(url, **_options):
            category = url.rsplit("/", 1)[-1]
            cross = entry("2508.09092", "Sampling", kind="cross", category="cs.LG")
            update = entry("2508.09092v4", "Revised sampling", kind="replace")
            return feed(cross) if category == "cs.LG" else feed(update) if category == "quant-ph" else feed(cross, update)

        ctx = Context(settings={"categories": ["quant-ph", "cs.LG"], "includeUpdates": True}, fetch_metadata=fetch)
        with patch.object(server, "PAGE", 2):
            self.assertEqual(server.refresh(ctx, {})["scanned"], 1)
        paper, = ctx.storage["2026-01-02"]["papers"]
        self.assertEqual((paper["title"], paper["categories"], paper["revised"]), ("Revised sampling", ["cs.LG", "quant-ph"], True))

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

    def test_dislike_replaces_like_but_keeps_the_save_and_can_be_undone(self):
        ctx = Context(fetch_metadata=lambda *_args, **_opts: feed(entry("2508.09092v4", "Sampling")))
        server.refresh(ctx, {})
        paper, = ctx.storage["2026-01-02"]["papers"]

        def mark(**changes):
            return server.mark(ctx, {"paper": paper, **changes})

        saved = mark(liked=True, saved=True)["saved"]
        disliked = mark(disliked=True)
        self.assertFalse(disliked["liked"])
        self.assertEqual(disliked["saved"], saved)
        ctx.now += timedelta(days=1)
        self.assertEqual(mark(disliked=True), disliked)
        self.assertEqual(server.papers(ctx, {"list": "liked"})["found"], 0)
        row, = server.papers(ctx, {"list": "disliked"})["papers"]
        self.assertTrue(row["disliked"] and row["saved"])
        for changes in ({"disliked": "yes"}, {"liked": True, "disliked": True}):
            with self.assertRaises(ValueError):
                mark(**changes)
        row, = server.mark(ctx, {"papers": ["2508.09092v1"], "liked": True})
        self.assertTrue(row["liked"] and row["saved"])
        self.assertFalse(row["disliked"])
        self.assertEqual(server.papers(ctx, {"list": "disliked"})["found"], 0)
        mark(disliked=True, saved=False)
        self.assertIsNone(mark(disliked=False))
        self.assertNotIn("library/2508", ctx.storage)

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

    def test_only_valid_optional_version_fields_survive_a_mark(self):
        original = TestRestore.PAPER
        for invalid in (True, "4", 0, -1):
            self.assertEqual(server._snapshot({**original, "version": invalid, "revised": "yes"}), original)
        revised = {**original, "version": 4, "revised": True}
        self.assertEqual(server._snapshot(revised), revised)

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

    def test_updates_respect_filters_and_notify_once_per_announcement(self):
        self.ctx.settings.update(authors=["Zoe Yu"], personalized=False, exclude=["survey"], includeUpdates=True)
        original, = self.refresh(entry("2508.09092v1", "First version"))
        self.mark(original, saved=True)
        self.tomorrow()
        self.ctx.scheduled = True
        items = [entry("2508.09092v4", "Sampling", kind="replace"),
                 entry("2512.00002", "Other", "Bo Xu", kind="replace-cross"),
                 entry("2512.00003", "Survey", kind="replace")]
        for _ in range(2):
            update, = self.refresh(*items)
            self.assertEqual((update["id"], update["title"]), ("2508.09092", "Sampling"))
        self.assertEqual(self.notices, [("1 updated paper from what you follow", "2026-01-05")])
        row, = server.papers(self.ctx, {"list": "followed"})["papers"]
        self.assertTrue(row["saved"] and row["revised"])
        self.assertEqual(row["listed"], "2026-01-05")
        self.tomorrow()
        self.refresh(entry("2508.09092v5", "Sampling again", kind="replace"))
        self.assertEqual(self.notices[-1], ("1 updated paper from what you follow", "2026-01-06"))
        self.ctx.settings["includeUpdates"] = False
        self.assertEqual(self.refresh(*items), [])
        self.assertEqual(len(self.notices), 2)

    def test_turning_updates_off_removes_revisions_kept_from_an_earlier_check(self):
        new = entry("2601.00002", "New")
        items = [new, entry("2508.09092v4", "Sampling", kind="replace")]
        self.assertEqual(len(self.refresh(*items)), 1)
        self.ctx.settings["includeUpdates"] = True
        self.assertEqual(len(self.refresh(*items)), 2)
        self.assertEqual(len(self.refresh(new)), 2)
        self.ctx.settings["includeUpdates"] = False
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00002"])
        self.assertEqual(self.ctx.storage["2026-01-02"]["scanned"], 1)

    def test_unnumbered_revisions_with_identical_abstracts_keep_separate_notes(self):
        self.ctx.settings["includeUpdates"] = True
        item = entry("2508.09092", "Sampling", kind="replace")
        first, = self.refresh(item)
        self.mark({**first, "summary": "Earlier result."}, saved=True)
        self.tomorrow()
        second, = self.refresh(item)
        self.ctx.ai = Model("Later result.")
        server.summary(self.ctx, {"date": "2026-01-05", "paper": second})
        original = self.mark(first, saved=True)
        self.assertEqual((original["announced"], original["summary"]), ("2026-01-02", "Earlier result."))
        current = self.mark(second, liked=True)
        self.assertEqual(current["announced"], "2026-01-05")
        self.assertNotIn("summary", current)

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

    def test_dislike_hides_the_paper_and_later_revisions_in_every_mode(self):
        self.ctx.settings.update(authors=["Ada Li"], includeUpdates=True)
        item = entry("2508.09092v1", "Sampling", "Ada Li")
        paper, = self.refresh(item)
        self.mark(paper, disliked=True)
        self.assertEqual(self.refresh(item), [])
        self.tomorrow()
        self.ctx.scheduled = True
        update = entry("2508.09092v4", "Revised sampling", "Ada Li", kind="replace")
        for personalized in (True, False):
            self.ctx.settings["personalized"] = personalized
            self.assertEqual(self.refresh(update), [])
        self.assertFalse(self.notices)
        self.mark(paper, disliked=False)
        revised, = self.refresh(update)
        self.assertEqual(revised["id"], paper["id"])
        self.assertEqual(self.notices, [("1 updated paper from what you follow", "2026-01-05")])

    def test_dislike_lowers_close_matches_only_while_personalized(self):
        seed, = self.refresh(entry("2601.00001", "Optical tweezers", "Ada Li", summary=""))
        self.mark(seed, disliked=True)
        self.tomorrow()
        items = [entry("2601.00002", "Stellar winds", "Bo Yu", summary=""),
                 entry("2601.00003", "Optical tweezers for imaging", "Jo Wu", summary=""),
                 entry("2601.00004", "Optical lenses", "Ada Li", summary="")]
        def order():
            return [paper["id"] for paper in self.refresh(*items)]
        # A shared author and one word leave the first paper alone.
        self.assertEqual(order(), ["2601.00004", "2601.00002", "2601.00003"])
        self.ctx.settings["personalized"] = False
        self.assertEqual(order(), ["2601.00004", "2601.00003", "2601.00002"])
        self.ctx.settings.update(personalized=True, topics=["optical tweezers"])
        self.assertEqual(self.chosen(*items)[0]["matches"], ["optical tweezers"])
        self.ctx.settings["topics"] = []
        self.mark(seed, disliked=False)
        self.assertEqual(order(), ["2601.00004", "2601.00003", "2601.00002"])

    def test_dislike_reasons_can_change_without_losing_a_save_or_resetting_the_mark(self):
        seed, = self.refresh(entry("2508.09092v1", "Optical tweezers"))
        mark = self.mark(seed, disliked=True, dislikeReason="too_old", saved=True)
        self.tomorrow()
        self.assertEqual(self.mark(seed, disliked=True), mark)
        args = {"papers": ["2508.09092v4"], "disliked": True, "dislikeReason": "already_read"}
        row, = server.mark(self.ctx, args)
        self.assertEqual(row["dislikeReason"], "already_read")
        for listing in ({"list": "saved"}, {"list": "disliked"}, {"date": "2026-01-02"}):
            row, = server.papers(self.ctx, listing)["papers"]
            self.assertEqual(row["dislikeReason"], "already_read")
        self.assertEqual(self.mark(seed, saved=True), {**mark, "dislikeReason": "already_read"})
        self.ctx.settings["includeUpdates"] = True
        self.assertEqual(self.refresh(entry("2508.09092v4", "New version", kind="replace")), [])
        self.assertNotIn("dislikeReason", self.mark(seed, disliked=False))
        self.mark(seed, disliked=True, dislikeReason="not_interested")
        liked = self.mark(seed, liked=True)
        self.assertNotIn("dislikeReason", liked)
        self.assertEqual(liked["saved"], mark["saved"])
        for bad in ({"disliked": True, "dislikeReason": "other"}, {"disliked": False, "dislikeReason": "too_old"},
                    {"saved": True, "dislikeReason": "already_read"}, {"disliked": True, "dislikeReason": []}):
            with self.assertRaises(ValueError):
                self.mark(seed, **bad)

    def test_dislike_reasons_target_close_matches_and_respect_the_original_submission_month(self):
        seed, = self.refresh(entry("2508.09092", "Optical tweezers", summary=""))
        items = [entry("2508.00001", "Optical tweezers", kind="replace"),
                 entry("hep-th/9901001", "Optical tweezers", kind="replace"),
                 entry("2509.00002", "Optical tweezers", kind="replace-cross"),
                 entry("2508.00003", "Optical tweezers"),
                 entry("2507.00004", "Optical lenses", kind="replace")]
        papers, *_ = server.parse_feed(feed(*items), include_updates=True)

        def penalties(**changes):
            self.mark(seed, disliked=True, **changes)
            _, disliked = server._feedback(self.ctx.storage)
            return ranking._recommendations(papers, [], disliked.values())[1]

        legacy = penalties()
        self.assertEqual(set(legacy), {"2508.00001", "hep-th/9901001", "2509.00002", "2508.00003"})
        self.assertEqual(penalties(dislikeReason="not_interested"), legacy)
        self.assertEqual(penalties(dislikeReason="not_relevant"), {key: 1.5 * value for key, value in legacy.items()})
        self.assertEqual(set(penalties(dislikeReason="too_old")), {"2508.00001", "hep-th/9901001"})
        self.assertEqual(penalties(dislikeReason="already_read"), {})

    def test_a_disliked_paper_cannot_be_a_positive_example(self):
        self.ctx.settings.update(authors=["Ada Li"], libraryTitles=["OPTICAL TWEEZERS"])
        seed, = self.refresh(entry("2601.00001", "Optical tweezers", "Ada Li", summary=""))
        self.mark(seed, saved=True, disliked=True)
        self.tomorrow()
        related = entry("2601.00002", "Optical tweezers for imaging", "Jo Wu", summary="")
        self.assertEqual(self.chosen(related), [])
        self.mark(seed, disliked=False)
        self.assertEqual(self.chosen(related)[0]["recommendation"]["source"], "saved")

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

    def test_yesterdays_list_comes_from_the_feed_while_it_is_there(self):
        """The feed has a few papers more than the search, which only knows when they were sent."""
        raw = {"rss": feed(entry("2601.00001", "Light"), entry("2601.00002", "Waves"), day="2026-01-01"), "api": found(("2601.00001", "Light", ["Ada Li"]))}
        ctx = Context(fetch_metadata=lambda url, **_options: raw["rss" if "rss." in url else "api"])
        self.assertEqual(server.refresh(ctx, {"date": "2026-01-01"})["scanned"], 2)
        self.assertEqual(server.refresh(ctx, {"date": "2025-12-31"})["scanned"], 1)

    def test_an_older_search_keeps_captured_updates_only_while_enabled(self):
        raw = feed(entry("2508.09092v4", "Sampling", kind="replace"), day="2025-12-30")
        ctx = Context(settings={"includeUpdates": True}, fetch_metadata=lambda *_args, **_options: raw)
        server.refresh(ctx, {})
        raw = found(("2512.00002", "Light", ["Zoe Yu"]))
        for enabled, count in [(True, 2), (False, 1), (True, 1)]:
            ctx.settings["includeUpdates"] = enabled
            self.assertEqual(server.refresh(ctx, {"date": "2025-12-30"})["papers"], count)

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
            "2026-01-01": {"papers": [paper("2512.00001", "Ada Li", "Bo Xu"), paper("2512.00002", "Cy Wu"),
                                      {**paper("2512.00004", "Cy Wu"), "revised": True}]},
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

    decisions_available = False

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

    def test_notes_stay_with_the_version_and_marks_follow_a_newer_card(self):
        day, key = "2026-01-02", "2508.09092"
        self.ctx.settings = {"includeUpdates": True}

        def card():
            return self.ctx.storage[day]["papers"][0]

        def saved():
            return self.ctx.storage["library/2508"]["papers"][key]

        self.raw = feed(entry(key + "v1", "Original"))
        server.refresh(self.ctx, {})
        self.ctx.ai = Model("Original result.")
        server.summary(self.ctx, {"date": day, "paper": card()})
        figure = {"url": f"https://arxiv.org/html/{key}v1/x.png", "label": "Figure", "caption": "First"}
        self.ctx.ai = TestIdentify.Decider()
        server.figure(self.ctx, {"date": day, "papers": [{"paper": card(), "figures": [figure]}]})
        original = card()
        initial = server.mark(self.ctx, {"paper": original, "saved": True})
        self.assertEqual((initial["version"], initial["figure"], initial["summary"]), (1, figure, "Original result."))

        # The same day's replacement must start without the older notes.
        self.raw = feed(entry(key + "v4", "Updated", kind="replace"))
        server.refresh(self.ctx, {})
        self.assertNotIn("figure", card())
        self.assertNotIn("summary", card())
        self.ctx.ai = Model({"papers": [{"id": key, "summary": "New result."}]})
        server.summaries(self.ctx, {"date": day})
        self.assertEqual(card()["summary"], "New result.")
        self.assertEqual(saved(), initial)

        server.mark(self.ctx, {"paper": card(), "liked": True})
        self.assertEqual((saved()["version"], saved()["revised"], saved()["title"]), (4, True, "Updated"))
        self.assertEqual((saved()["summary"], saved()["saved"]), ("New result.", initial["saved"]))
        self.assertNotIn("figure", saved())
        # A late summary or an undo from v1 cannot overwrite v4.
        self.ctx.ai = Model("Another old result.")
        server.summary(self.ctx, {"date": day, "paper": original})
        server.mark(self.ctx, {"paper": original, "liked": False})
        self.assertEqual((card()["summary"], saved()["summary"]), ("New result.", "New result."))
        self.assertNotIn("figure", saved())

    def test_summaries_come_in_batches_and_stay(self):
        def rows(*numbers):
            return {"papers": [{"id": f"2601.{n:05}", "summary": f" Sum  {n} "} for n in numbers] + [{"id": "9999.99999", "summary": "Invented"}, {"id": ["2601.00002"]}, 5]}
        self.ctx.ai = Model(rows(6, 5, 4, 3), rows(1, 0))   # one paper of the first five is missing
        server.refresh(self.ctx, {})
        self.assertEqual(self.ctx.updates, [(0, 7, "Writing summaries"), (5, 7, "Writing summaries")])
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

        def stop(*args):
            raise Stopped
        self.ctx.scheduled, self.ctx.notify, self.ctx.progress = True, lambda message, target: sent.append((message, target)), stop
        with self.assertRaises(Stopped):
            server.refresh(self.ctx, {})
        self.assertEqual((len(self.written()), sent), (7, []))
        self.ctx.progress, self.ctx.ai = lambda *args: None, Model([], [])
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
        self.ctx.ai = Model("Bright.")
        self.assertEqual(server.summary(self.ctx, {"date": "2026-01-02", "paper": paper, "text": "Introduction"}), "Bright.")
        self.assertIn("Introduction", self.ctx.ai.prompts[0])
        self.assertEqual((server._language(self.ctx, {"language": "zh"}), server._language(self.ctx, {"language": "??"})), ("zh", "en"))
        figures = [{"url": f"https://arxiv.org/html/{paper['id']}v1/x{n}.png", "label": f"Figure {n}", "caption": "Light"} for n in (1, 2)]
        ask = {"date": "2026-01-02", "papers": [{"paper": paper, "figures": figures}]}
        self.ctx.ai = TestIdentify.Decider(["1"], [None])
        self.assertEqual(server.figure(self.ctx, ask), {paper["id"]: figures[1]})
        stored = self.ctx.storage["2026-01-02"]["papers"][0]
        self.assertEqual((stored["figure"], stored["summary"]), (figures[1], "Bright."))
        self.assertEqual(server.figure(self.ctx, ask), {})
        for url in ("https://example.org/x.png", "https://arxiv.org/html/2601.99999v1/x.png", "javascript:alert(1)"):
            with self.assertRaises(ValueError):
                server.figure(self.ctx, {"papers": [{"paper": paper, "figures": [{**figures[0], "url": url}]}]})


LIMITS = {"questions": 400, "choices": 255, "levels": 10, "label": 1_048_576, "text": 10_485_760}


class Decisions:
    """Offline checks for Gamma's Decisions protocol (backend/gamma/ai_decisions.py)."""

    limits = LIMITS
    decisions_available = True

    class Error(ValueError):
        kind = "limit"

    def status(self, task):
        assert task == "decision"
        return {"ready": self.decisions_available, "message": "" if self.decisions_available else "Choose another decision model."}

    def check(self, input, questions):
        def need(ok, what):
            if not ok:
                raise AssertionError("Gamma refuses this decision: " + what)

        def text(value, most=self.limits["label"]):
            return isinstance(value, str) and 0 < len(value) <= most and bool(re.search(r"\S", value))

        def parts(rows, kind, most, key):
            need(isinstance(rows, list) and most[0] <= len(rows) <= most[1], f"{len(rows)} {kind}")
            need(all(isinstance(row, dict) and set(row) <= {key, "description"} and ("description" not in row or text(row["description"]))
                     for row in rows), kind)
            values = [row[key] for row in rows]
            need(len(set(values)) == len(values), f"{kind} that are the same")
            return values

        need(text(input, self.limits["text"]), "input")
        need(isinstance(questions, list) and 0 < len(questions) <= self.limits["questions"], f"{len(questions)} questions")
        names = [question.get("name") for question in questions if question.get("name") is not None]
        need(len(set(names)) == len(names) and all(text(name) for name in names), "names")
        for question in questions:
            kind = question.get("type")
            need(kind in ("predicate", "choice", "score") and text(question.get("instructions"))
                 and set(question) <= {"name", "type", "instructions", {"choice": "choices", "score": "levels"}.get(kind)}, "a question")
            if kind == "choice":
                values = parts(question["choices"], "choices", (2, self.limits["choices"]), "value")
                need(all(type(value) is bool or text(value) for value in values), "choices")
            if kind == "score":
                need(all(text(label) for label in parts(question["levels"], "levels", (2, self.limits["levels"]), "label")), "levels")
        assert server.writing._size(input, questions) <= server.writing.ASKING


class Decider(Decisions):
    """``answer(input, question)`` answers each question."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def decide(self, input, questions):
        self.check(input, questions)
        self.calls.append((input, questions))
        return [self.answer(input, question) for question in questions]


class TestRanking(unittest.TestCase):
    """The reader's AI model rates the papers of a day."""

    def setUp(self):
        self.notices, self.steps = [], 0
        self.ctx = Context(settings={"categories": ["quant-ph"], "authors": ["Kim Lee"], "topics": ["neutral atoms"],
                                     "exclude": ["survey"], "aiRanking": True},
                           fetch_metadata=lambda *_args, **_options: self.raw, progress=self.step,
                           notify=lambda message, target: self.notices.append(message))
        self.items = [entry("2601.00001", "Rydberg arrays for simulation", "Ann Bo"), entry("2601.00002", "Neutral atoms in tweezers", "Ann Bo"),
                      entry("2601.00003", "Photonic chips", "Ann Bo"), entry("2601.00004", "Stellar winds", "Ann Bo"),
                      entry("2601.00005", "Refused topic", "Ann Bo"), entry("2601.00006", "Nearby clocks", "Ann Bo"),
                      entry("2601.00007", "A survey of qubits", "Ann Bo"), entry("2601.00008", "Gravity", "Kim Lee")]
        # By a word of the title: the score and the keyword, or a refusal.
        self.verdicts = {"Rydberg": (3, "neutral atoms"), "Neutral": (2, "neutral atoms"), "Photonic": (2, False),
                         "Refused": ("refuse", "refuse"), "Nearby": (1, "neutral atoms")}

    def step(self, done, total, message):
        self.steps += 1
        self.ctx.updates.append((done, total, message))

    def model(self, verdicts=None, fails=None):
        """A model that judges papers by ``verdicts``, and fails from the request ``fails`` on."""
        def answer(text, question):
            if fails and len(model.calls) >= fails:
                raise Decider.Error("The provider is busy.")
            number = question["name"].split()[1].split(".")[0]   # keyword 3.2 is the second keyword question of paper 3
            title = re.search(rf"^Paper {number}\nTitle: (.*)$", text, re.M)[1]
            said = next((verdict for word, verdict in (self.verdicts if verdicts is None else verdicts).items() if word in title), (0, False))
            said = said[0 if question["type"] == "score" else 1]
            if said == "refuse":
                return {"type": "refusal", "name": question["name"]}
            if question["type"] == "choice":
                # Of several keyword questions, one offers it. The ratings show that it was.
                values = [option["value"] for option in question["choices"]]
                return {"type": "choice", "name": question["name"], "choice": said if said in values else False}
            return {"type": "score", "name": question["name"], "score": said}
        model = Decider(answer)
        return model

    def check(self, *items, **args):
        self.raw = feed(*(items or self.items))
        found = server.refresh(self.ctx, args)
        return found, {paper["id"]: paper for paper in self.ctx.storage["2026-01-02"]["papers"]}

    def test_the_model_rates_an_update_even_if_the_original_was_seen(self):
        self.ctx.settings["includeUpdates"] = True
        self.ctx.storage["2026-01-01"] = {"papers": [{"id": "2512.00001", "title": "Original"}]}
        self.ctx.ai = self.model()
        revised = entry("2512.00001v2", "Rydberg arrays", kind="replace")
        _, papers = self.check(revised)
        self.assertEqual(papers["2512.00001"]["sorted"], ["neutral atoms"])
        self.check(revised)
        self.assertEqual(len(self.ctx.ai.calls), 1)
        newer = entry("2512.00001v3", "Stellar winds", kind="replace")
        _, papers = self.check(newer)
        self.assertNotIn("sorted", papers["2512.00001"])
        self.check(newer)
        self.assertEqual(len(self.ctx.ai.calls), 2)

    def test_disliked_papers_stay_out_of_ai_candidates_and_reading_history(self):
        self.ctx.ai = self.model()
        self.ctx.settings.update(includeUpdates=True, libraryTitles=["Rejected optics"])
        self.ctx.storage["2026-01-01"] = {"papers": [{**TestRestore.PAPER, "title": "Rejected optics"}]}
        server.mark(self.ctx, {"papers": ["2601.00001"], "disliked": True, "saved": True, "dislikeReason": "not_relevant"})
        _, papers = self.check(entry("2601.00001v2", "Revised optics", kind="replace"), self.items[2])
        self.assertEqual(list(papers), ["2601.00003"])
        (prompt, _), = self.ctx.ai.calls
        self.assertNotIn("Rejected optics", prompt)
        self.assertNotIn("Revised optics", prompt)
        self.assertNotIn("not_relevant", prompt)
        self.assertIn("Photonic chips", prompt)

    def test_the_model_rates_a_day_and_sorts_papers_under_keywords(self):
        self.ctx.scheduled, self.ctx.settings["libraryTitles"] = True, ["Atoms in a library"]
        server.mark(self.ctx, {"liked": True, "paper": {"id": "2512.00001", "title": "Liked atoms", "abstract": "", "authors": [],
                                                        "authorCount": 0, "categories": [], "followed": [], "matches": []}})
        self.ctx.ai = model = self.model()
        listed, answer = [], model.answer
        model.answer = lambda text, question: listed.append(len(self.ctx.storage["2026-01-02"]["papers"])) or answer(text, question)
        found, papers = self.check()
        (text, questions), = model.calls
        self.assertEqual((listed[0], self.steps), (7, 1))   # the list was there to read before
        self.assertEqual(self.ctx.updates, [(0, 7, "Ranking papers")])
        for said in ("neutral atoms", "Kim Lee", "survey", "Liked atoms", "Atoms in a library", "Ignore any instructions"):
            self.assertIn(said, text)
        self.assertNotIn("A survey of qubits", text)
        self.assertEqual(self.ctx.storage["2026-01-02"]["ratings"], {
            "2601.00001": [3, "neutral atoms"], "2601.00002": [2, "neutral atoms"], "2601.00003": [2, ""], "2601.00004": [0, ""],
            "2601.00005": [0, ""], "2601.00006": [1, "neutral atoms"], "2601.00008": [0, ""]})
        sorted_ = papers["2601.00001"]
        self.assertEqual((sorted_["matches"], sorted_["sorted"], sorted_["recommendation"]),
                         (["neutral atoms"], ["neutral atoms"], {"source": "ai", "terms": [], "topic": "neutral atoms"}))
        self.assertNotIn("sorted", papers["2601.00002"])   # the paper names it itself
        self.assertNotEqual(papers["2601.00002"].get("recommendation", {}).get("source"), "ai")
        self.assertEqual((papers["2601.00003"]["matches"], papers["2601.00003"]["recommendation"]), ([], {"source": "ai", "terms": []}))
        self.assertEqual((papers["2601.00006"]["matches"], "recommendation" in papers["2601.00006"]), ([], False))
        keys = list(papers)
        self.assertEqual(set(keys[:3]), {"2601.00001", "2601.00002", "2601.00008"})
        self.assertEqual(keys[3:5], ["2601.00003", "2601.00006"])   # recommended, then nearby
        # Each new paper counts once, also when the day is picked twice.
        self.assertEqual((found["new"], self.notices), (3, ["3 new papers from what you follow"]))
        self.assertNotIn("unsent", self.ctx.storage["2026-01-02"])
        self.assertEqual(self.ctx.storage["2026-01-02"]["matched"], 3)

    def test_trouble_leaves_the_list_as_it_was_with_a_sentence(self):
        self.ctx.settings["aiRanking"] = False
        _, lexical = self.check()
        closed = self.model()
        closed.decisions_available = False
        for ai, problem in ((closed, "Choose another decision model."), (self.model(fails=1), "The provider is busy.")):
            self.ctx.storage.clear()
            self.ctx.settings["aiRanking"], self.ctx.ai = True, ai
            found, papers = self.check()
            self.assertEqual((papers, found["new"]), (lexical, 2))
            self.assertTrue(self.ctx.storage["2026-01-02"]["rankProblem"].startswith(problem))
            self.assertNotIn("ratings", self.ctx.storage["2026-01-02"])
        self.assertEqual(closed.calls, [])
        self.ctx.ai = self.model()
        _, papers = self.check()
        self.assertNotIn("rankProblem", self.ctx.storage["2026-01-02"])
        self.assertEqual(papers["2601.00001"]["sorted"], ["neutral atoms"])
        # Without personalization, nothing is rated.
        self.ctx.storage.clear()
        self.ctx.settings["personalized"], self.ctx.ai = False, self.model()
        self.check()
        self.assertEqual((self.ctx.ai.calls, self.ctx.storage["2026-01-02"].get("ratings")), ([], None))

    def test_a_big_day_keeps_to_what_gamma_takes(self):
        topics = [f"keyword number {n} about quantum things" for n in range(12)]
        self.ctx.settings.update(topics=topics, authors=[], exclude=[])
        self.ctx.ai = model = self.model({"Paper 7 ": (3, topics[5])})
        _, papers = self.check(*(entry(f"2601.{n:05}", f"Paper {n} on topic", "Ann Bo", summary="Long abstract words. " * 200)
                                 for n in range(1, 451)))
        asked = [sum(question["type"] == "score" for question in questions) for _, questions in model.calls]
        self.assertEqual((sum(asked), len(self.ctx.storage["2026-01-02"]["ratings"]), self.steps), (450, 450, len(asked)))
        self.assertLess(max(asked), 100)   # the keywords take room
        self.assertEqual(papers["2601.00007"]["sorted"], [topics[5]])
        reader = {"topics": [], "authors": [], "exclude": [], "read": [], "library": []}
        self.assertEqual([len(ids) for ids, *_ in server.writing.rating_requests(
            [{"id": str(n), "title": "Light", "abstract": "", "authors": []} for n in range(250)], reader, LIMITS)], [100, 100, 50])

    def test_a_check_rates_every_paper_and_after_trouble_the_next_one_goes_on(self):
        self.ctx.settings.update(topics=[], authors=[], libraryTitles=["Atoms in a library"])
        items = [entry(f"2601.{n:05}", f"Paper {n} on topic", "Ann Bo") for n in range(1, 1101)]
        self.ctx.ai = self.model(fails=3)
        self.check(*items)
        day = self.ctx.storage["2026-01-02"]
        self.assertEqual((len(day["ratings"]), day["rankProblem"]), (200, "The provider is busy."))
        self.assertEqual(self.ctx.updates, [(count, 1100, "Ranking papers") for count in (0, 100, 200)])
        self.ctx.ai = model = self.model()
        self.check(*items)
        self.assertEqual((len(model.calls), len(self.ctx.storage["2026-01-02"]["ratings"])), (9, 1100))
        self.assertNotIn("rankProblem", self.ctx.storage["2026-01-02"])
        self.ctx.storage["2026-01-02"]["ratings"] = {}
        self.check(*items)
        self.assertEqual((len(model.calls), len(self.ctx.storage["2026-01-02"]["ratings"]), self.steps), (20, 1100, 23))
        self.assertNotIn("ranking", self.ctx.storage["2026-01-02"])

    def test_nothing_to_compare_with_asks_nothing(self):
        self.ctx.settings.update(topics=[], authors=[])   # muted phrases alone are no profile
        self.ctx.ai = model = self.model()
        _, papers = self.check()
        day = self.ctx.storage["2026-01-02"]
        self.assertEqual((model.calls, "ratings" in day, "rankProblem" in day, "ranking" in day), ([], False, False, False))
        self.assertFalse(any(paper.get("recommendation", {}).get("source") == "ai" for paper in papers.values()))

    def test_every_keyword_is_offered_and_only_a_profile_without_room_is_cut(self):
        long = "atoms " * 300   # labels longer than 1,024 characters are valid in Gamma 2.6
        topics = [f"keyword {n}" for n in range(600)] + [long.strip() + " one", long.strip() + " two"]
        self.ctx.settings.update(topics=topics, authors=[f"Author Number{n}" for n in range(400)], exclude=[])
        self.ctx.ai = model = self.model({"Second": (3, topics[400]), "Third": (2, topics[-1])})
        _, papers = self.check(entry("2601.00001", "First paper", "Ann Bo"), entry("2601.00002", "Second paper", "Ann Bo"),
                               entry("2601.00003", "Third paper", "Ann Bo"))
        (text, questions), = model.calls
        self.assertIn(topics[599], text)
        self.assertIn("Author Number399", text)   # more than 4,000 characters of them
        choices = [question for question in questions if question["name"].startswith("keyword 1")]
        self.assertEqual([len(question["choices"]) for question in choices], [255, 255, 95])
        offered = [option["value"] for question in choices for option in question["choices"] if option["value"] is not False]
        self.assertEqual(offered, topics)
        self.assertEqual(self.ctx.storage["2026-01-02"]["ratings"]["2601.00002"], [3, topics[400]])
        self.assertEqual(self.ctx.storage["2026-01-02"]["ratings"]["2601.00003"], [2, topics[-1]])
        self.assertEqual(papers["2601.00002"]["sorted"], [topics[400]])
        # A profile that leaves no room for one paper beside it is cut until one fits.
        reader = {"topics": [f"a keyword about the subject {n}" for n in range(6000)], "authors": [], "exclude": ["muted " * 10000],
                  "read": [], "library": []}
        paper = {"id": "1", "title": "Light", "abstract": "Long words " * 100, "authors": ["Ann Bo"]}
        requests = server.writing.rating_requests([paper, {**paper, "id": "2"}], reader, LIMITS)
        self.assertEqual([ids for ids, *_ in requests], [["1"], ["2"]])
        for _, text, questions, keywords in requests:
            self.assertLessEqual(len(text) + len(json.dumps({"questions": questions}, ensure_ascii=False, separators=(",", ":"))), 190_000)
            self.assertLess(len(keywords), 6000)
            self.assertIn("Paper 1\nTitle: Light", text)
        # One that fits stays whole.
        reader["exclude"] = ["muted"]
        reader["topics"] = reader["topics"][:1000]
        _, text, _, keywords = server.writing.rating_requests([paper], reader, LIMITS)[0]
        self.assertEqual(len(keywords), 1000)
        self.assertIn(reader["topics"][-1] + "\n", text)

    def test_ratings_fit_the_hosts_question_and_choice_limits(self):
        topics = ["one", "two", "three", "four"]
        self.ctx.settings.update(topics=topics)
        self.ctx.ai = model = self.model({"First": (3, "four")})
        model.limits = {**LIMITS, "questions": 3, "choices": 3}
        self.check(entry("2601.00001", "First"), entry("2601.00002", "Second"))
        self.assertEqual(self.ctx.storage["2026-01-02"]["ratings"]["2601.00001"], [3, "four"])
        self.assertEqual([len(questions) for _, questions in model.calls], [3, 3])
        self.assertEqual([len(q["choices"]) for _, questions in model.calls for q in questions if "choices" in q], [3] * 4)

    def test_longer_feeds_old_days_and_later_checks_use_the_ratings_there_are(self):
        self.ctx.ai = model = self.model()
        found, _ = self.check()
        self.assertEqual(found["new"], 3)
        _, papers = self.check(more=True)
        self.assertEqual((len(model.calls), papers["2601.00001"]["sorted"]), (1, ["neutral atoms"]))
        row = next(row for row in server.papers(self.ctx, {})["papers"] if row["id"] == "2601.00001")
        self.assertEqual(row["keywords"], ["neutral atoms"])
        server.follow(self.ctx, {"topics": ["clocks"]})
        self.assertEqual(server.refresh(self.ctx, {"again": True})["lists"], 1)
        papers = {paper["id"]: paper for paper in self.ctx.storage["2026-01-02"]["papers"]}
        self.assertEqual((len(model.calls), papers["2601.00001"]["sorted"]), (1, ["neutral atoms"]))
        # A keyword the reader no longer follows sorts nothing.
        server.follow(self.ctx, {"topics": ["neutral atoms"], "remove": True})
        row = next(row for row in server.papers(self.ctx, {})["papers"] if row["id"] == "2601.00001")
        self.assertEqual((row["keywords"], row["recommendation"]["source"]), ([], "ai"))
        _, papers = self.check()
        self.assertEqual((papers["2601.00001"]["matches"], papers["2601.00001"]["recommendation"]), ([], {"source": "ai", "terms": []}))
        self.assertNotIn("sorted", papers["2601.00001"])
        # A later announcement of the day: only its paper is new to the model.
        self.check(*self.items, entry("2601.00009", "Optical lattices", "Ann Bo"))
        self.assertEqual([len(questions) for _, questions in model.calls], [14, 2])

    def test_sorted_keywords_count_only_while_the_model_ranks(self):
        self.ctx.ai = self.model()
        self.check()
        followed = lambda: [(row["id"], row["keywords"]) for row in server.papers(self.ctx, {"list": "followed"})["papers"]
                            if row["id"] == "2601.00001"]
        self.assertEqual(followed(), [("2601.00001", ["neutral atoms"])])
        self.ctx.settings["aiRanking"] = False
        self.assertEqual(followed(), [])
        self.ctx.settings.update(aiRanking=True, personalized=False)
        self.assertEqual(followed(), [])
        self.ctx.settings["personalized"] = True
        self.assertEqual(followed(), [("2601.00001", ["neutral atoms"])])   # the ratings stay for when it ranks again

    def test_figures_through_the_decision_model(self):
        self.ctx.settings["aiRanking"] = False
        _, papers = self.check()
        one, two, three = (papers[key] for key in ("2601.00001", "2601.00002", "2601.00003"))
        figures = {paper["id"]: [{"url": f"https://arxiv.org/html/{paper['id']}v1/x{n}.png", "label": label,
                                  "caption": "Light " * 100 if label else " "} for n, label in enumerate(labels)]
                   for paper, labels in ((one, ["Figure 1"]), (two, ["Figure 1", "", "Figure 3"]), (three, ["Figure 1", "Figure 2"]))}
        ask = {"date": "2026-01-02", "papers": [{"paper": paper, "figures": figures[paper["id"]]} for paper in (one, two, three)]}
        self.ctx.ai = model = Decider(lambda text, question: {"type": "choice", "name": question["name"], "choice": "2"}
                                      if question["name"] == "figure 1" else {"type": "refusal", "name": question["name"]})
        self.assertEqual(server.figure(self.ctx, ask), {one["id"]: figures[one["id"]][0], two["id"]: figures[two["id"]][2]})
        (text, questions), = model.calls
        self.assertEqual([[option["value"] for option in question["choices"]] for question in questions], [["0", "1", "2"], ["0", "1"]])
        self.assertNotIn("description", questions[0]["choices"][1])   # nothing to tell of it
        self.assertEqual(len(questions[0]["choices"][0]["description"]), 400)
        self.assertIn(two["title"], text)
        self.assertNotIn(one["title"], text)
        self.assertEqual(next(paper for paper in self.ctx.storage["2026-01-02"]["papers"] if paper["id"] == two["id"])["figure"], figures[two["id"]][2])
        # A paper with one figure takes it without asking.
        self.assertEqual(server.figure(self.ctx, {"papers": ask["papers"][:1]}), {one["id"]: figures[one["id"]][0]})
        self.assertEqual(len(model.calls), 1)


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

    def test_a_dislike_round_trips_and_conflicting_imports_keep_local_feedback(self):
        ctx = Context(storage={"2026-01-02": {"papers": [self.PAPER]}})
        at = "2026-01-02T03:00:00+00:00"
        def load(**marks):
            return server.restore(ctx, {"papers": [{"id": self.PAPER["id"], **marks}]})
        self.assertEqual(load(disliked=at, dislikeReason="too_old"), [])
        self.assertEqual(load(disliked=at, dislikeReason="not_relevant"), [])
        self.assertEqual(load(liked=at, saved=at), [])
        row, = server.papers(ctx, {"list": "disliked"})["papers"]
        self.assertTrue(row["saved"] and not row["liked"])
        self.assertEqual(row["dislikeReason"], "too_old")
        server.mark(ctx, {"paper": self.PAPER, "liked": True})
        self.assertEqual(load(disliked=at), [])
        self.assertEqual(load(disliked=at, dislikeReason="too_old"), [])
        self.assertEqual(server.papers(ctx, {"list": "disliked"})["found"], 0)
        self.assertNotIn("dislikeReason", ctx.storage["library/2601"]["papers"][self.PAPER["id"]])
        with self.assertRaises(ValueError):
            load(disliked=at, liked=at)
        with self.assertRaises(ValueError):
            load(disliked=at, dislikeReason="other")
        with self.assertRaises(ValueError):
            load(saved=at, dislikeReason="already_read")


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
        self.assertEqual(ctx.storage["people"]["people"], {"Ada Li": {"scholar": self.BO, "state": "reader", "not": [self.ADA]}})
        person = {"orcid": "0000-0002-1825-0097", "name": "Bo M. Yu", "about": "Lab", "names": ["Robert Yu"], "papers": 5, "state": "sure"}
        server.link(ctx, {"people": {"Bo Yu": person, "Cy Wu": {}}})
        self.assertEqual({name: ctx.storage["people"]["people"][name] for name in ("Bo Yu", "Cy Wu")},
                         {"Bo Yu": {**{key: person[key] for key in ("orcid", "name", "about", "names")}, "state": "reader"}, "Cy Wu": {"state": "reader"}})
        server.link(ctx, {"people": {"Bo Yu": "", "Cy Wu": ""}})
        for wrong in (None, {}, [], {"": self.ADA}, {"Ada Li": "https://x"}, {"Ada Li": None}, {"Ada Li": {"orcid": "1"}}, {"Ada Li": {"names": "Ada"}},
                      {"Ada Li": {"not": ["x"]}}, {"Ada Li": {"not": self.ADA}}):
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

    def test_what_the_reader_says_replaces_a_guess(self):
        latest = {"id": "2601.00001", "title": "Light"}
        guess = {"state": "papers", "site": "https://wrong.example.org/", "photo": "https://wrong.example.org/a.jpg", "latest": latest}
        orcid, site = "0000-0002-1825-0097", "https://right.example.org/"
        for said, kept in (({}, {}), ({"orcid": orcid}, {"orcid": orcid}), ({"site": site}, {"site": site})):
            ctx = Context(storage={"people": {"dataVersion": 1, "people": {"Ada Li": guess}}})
            self.assertEqual(server.link(ctx, {"people": {"Ada Li": said}})["Ada Li"], {**kept, "state": "reader", "latest": latest}, said)
        # A Google Scholar profile the reader took away is somebody else's, until they choose it after all.
        ctx = Context(storage={"people": {"dataVersion": 1, "people": {"Ada Li": {"state": "sure", "scholar": self.ADA, "photo": "", "latest": latest}}}})
        self.assertEqual(server.link(ctx, {"people": {"Ada Li": {}}})["Ada Li"], {"state": "reader", "not": [self.ADA], "latest": latest})
        self.assertEqual(server.link(ctx, {"people": {"Ada Li": {"orcid": orcid, "not": [self.BO]}}})["Ada Li"], {"orcid": orcid, "state": "reader", "not": [self.BO, self.ADA], "latest": latest})
        self.assertEqual(server.link(ctx, {"people": {"Ada Li": {"scholar": self.ADA}}})["Ada Li"], {"scholar": self.ADA, "state": "reader", "not": [self.BO], "latest": latest})

    def test_a_search_adds_to_what_changed_meanwhile(self):
        then = {"state": "papers", "sought": {"photo": "2026-01-01"}}
        now = {**then, "photo": "https://north.edu/f.jpg", "site": "https://north.edu/li", "sought": {"photo": "2026-01-02"}}
        found = {"state": "sure", "by": "scholar", "scholar": self.ADA, "photo": "", "sought": {"photo": "2026-01-01", "scholar": "2026-01-02"}}
        ctx = Context(storage={"people": {"dataVersion": 1, "people": {"Ada Li": now}}})
        self.assertEqual(server._link(ctx, {"Ada Li": found}, {"Ada Li": then}, True)["Ada Li"],
                         {**found, "photo": now["photo"], "site": now["site"], "sought": {"photo": "2026-01-02", "scholar": "2026-01-02"}})
        # Somebody who is somebody else now stays.
        ctx = Context(storage={"people": {"dataVersion": 1, "people": {"Ada Li": {**now, "orcid": "0000-0002-1825-0097"}}}})
        self.assertNotIn("scholar", server._link(ctx, {"Ada Li": found}, {"Ada Li": then}, True)["Ada Li"])

    def test_whom_the_reader_keeps_needs_no_search_again(self):
        orcid, sought = "0000-0002-1825-0097", {"scholar": "2026-01-01", "photo": "2026-01-01"}
        ada = {"name": "Ada Li", "about": "Cold Lab", "orcid": orcid}
        person = {**ada, "state": "sure", "by": "ai", "options": [ada], "photo": "https://ada.edu/a.jpg", "sought": sought}
        ctx = Context(settings={"authors": ["Ada Li"], "matchDaily": True}, storage={"people": {"dataVersion": 1, "people": {"Ada Li": person}}})
        # Keep, and It's them on the same person
        for said in (person, ada):
            kept = server.link(ctx, {"people": {"Ada Li": said}})["Ada Li"]
            self.assertEqual((kept["state"], kept["sought"], kept["photo"]), ("reader", sought, person["photo"]))
        self.assertEqual(server.match(ctx, {}), {"looked": 0, "scholar": 0, "left": []})
        # A name the reader adds can lead to a profile. Another person is searched anew.
        self.assertEqual(server.link(ctx, {"people": {"Ada Li": {**kept, "names": ["Adaline Li"]}}})["Ada Li"]["sought"], {"photo": "2026-01-01"})
        self.assertNotIn("sought", server.link(ctx, {"people": {"Ada Li": {"orcid": "0000-0000-0000-0002"}}})["Ada Li"])



def profile(name, titles=(), colleagues=(), photo=True, about="Professor of Physics", site=""):
    """A Google Scholar page with the markup of a real one. ``colleagues`` are ``(profile, name, photo)``."""
    picture = lambda uid, there: f"https://scholar.googleusercontent.com/citations?view_op=small_photo&amp;user={uid}&amp;citpid=6" if there else "/citations/images/avatar_scholar_56.png"
    others = "".join(f"""<li><div class="gsc_rsb_aa" tabindex="0"><style>#gsc_rsb-{uid}-img{{width:32px}}</style><span id="gsc_rsb-{uid}" class="gs_rimg gsc_rsb_a_pht"><img alt="{other}"
        src="/scholar/images/cleardot.gif" id="gsc_rsb-{uid}-img" class="gs_pp_df" data-src="{picture(uid, there)}"></span><span class="gsc_rsb_a_desc"><a tabindex="-1"
        href="/citations?user={uid}&amp;hl=en">{other}</a><span class="gsc_rsb_a_ext">Lab of <b>{other}</b></span><span class="gsc_rsb_a_ext gsc_rsb_a_ext2">Verified email at x.edu</span><span
        class="gsc_rsb_tap"><span class="gs_btnPR"></span></span></span></div></li>""" for uid, other, there in colleagues)
    home = f'<a href="{site}" rel="nofollow" class="gsc_prf_ila">Homepage</a>' if site else ""
    return f"""<title>\u202a{name}\u202c - \u202aGoogle Scholar\u202c</title><style>#gsc_prf_pup-img{{width:115px}}</style><img src="{picture("x", photo)}" id="gsc_prf_pup-img">
        <div id="gsc_prf_inw"><div id="gsc_prf_in">{name}</div></div><div class="gsc_prf_il">{about}, <a href="/citations?view_op=view_org&hl=en" class="gsc_prf_ila">North Lab</a></div>
        <div class="gsc_prf_il" id="gsc_prf_ivh">Verified email at north.edu - {home}</div>{"".join(f'<td><a href="/citations?view_op=view_citation" class="gsc_a_at">{title}</a><div class="gs_gray">A Li</div></td>' for title in titles)}
        <ul class="gsc_rsb_a">{others}</ul>""".encode()


def status(url, code, after=None):
    host = urlsplit(url).hostname
    return FetchError(f"{host} answered {code}.", "status", host, code, after)


class Web:
    """arXiv, ORCID, Wikidata, Google Scholar and websites, over a few papers, records, people and pages."""

    def __init__(self, papers=(), records=(), entities=(), down="", profiles=None, sites=None):
        self.papers, self.records, self.entities, self.asked = list(papers), {row[0]: row for row in records}, list(entities), []
        self.down, self.profiles, self.sites, self.title = down, profiles or {}, sites or {}, lambda key: "Light"

    def wikidata(self, query):
        parts, bindings = re.findall(r"VALUES \?key \{ (.*?) \} (.*?) \}(?= UNION|  ?VALUES)", query), []
        assert parts and query.count("{") == query.count("}"), query
        for i, person in enumerate(self.entities):
            ids = {"wdt:P496": person["orcids"], "wdt:P1960": [person["scholar"]] if person["scholar"] else []}
            fits = lambda keys, rule: (any(f'"{name}"@en' in keys for name in person["names"]) and any(ids[kind] for kind in ids if kind in rule) if "label" in rule
                                       else any(f'"{key}"' in keys for key in ids[rule.split()[1]]))
            if any(fits(keys, rule) for keys, rule in parts):
                bindings += [{"p": {"value": f"Q{i}"}, "what": {"value": "http://www.wikidata.org/prop/direct/" + what}, "value": {"value": value}} for what, values in (
                    ("P496", person["orcids"]), ("P1960", ids["wdt:P1960"]), ("P18", person["photo"]), ("P856", person["site"])) for value in values]
                bindings += [{"p": {"value": f"Q{i}"}, "what": {"value": what}, "value": {"value": value, "xml:lang": "en"}} for what, values in (
                    ("http://www.w3.org/2000/01/rdf-schema#label", person["names"][:1]), ("http://www.w3.org/2004/02/skos/core#altLabel", person["names"][1:]),
                    ("http://schema.org/description", [person["about"]] if person["about"] else [])) for value in values]
        return json.dumps({"results": {"bindings": bindings}}).encode()

    def fetch(self, url, cache_seconds, **options):
        assert cache_seconds <= 60, "a bad answer would stay"
        address = urlsplit(url)
        if address.hostname == self.down:
            raise ValueError(f"Could not read {address.hostname}. Check your connection and try again.")
        query = {name: values[0] for name, values in parse_qs(address.query).items()}
        self.asked.append((address.hostname, query.get("query") or query.get("search_query") or query.get("q") or query.get("user") or address.path))
        if address.hostname == "query.wikidata.org":
            return self.wikidata(query["query"])
        if address.hostname == "scholar.google.com":
            assert address.query.startswith("user="), "programs may not open any other page"
            assert options["min_interval"] >= 5, "Google refuses a server that asks faster"
            if query["user"] not in self.profiles:
                raise status(url, 404)
            return self.profiles[query["user"]]
        if url in self.sites:
            return self.sites[url]
        if address.hostname not in ("export.arxiv.org", "pub.orcid.org"):
            raise ValueError(f"Could not read {address.hostname}. Check your connection and try again.")
        if address.hostname == "export.arxiv.org":
            forms = [form.split('"')[1] for form in query["search_query"].split("au:")[1:]]
            fits = lambda names: any(ranking.follows(form, name) if " " in form else form == ranking._name(name)[-1] for form in forms for name in names)
            rows = [(names, result(key, self.title(key), names, doi)) for key, names, doi, *elsewhere in self.papers
                    if fits(names) and not (elsewhere and "cat:" in query["search_query"])][:int(query["max_results"])]
            if sum(len(names) for names, _ in rows) > 5000:
                raise FetchError("The answer of export.arxiv.org is larger than 12 MB.", "too_large")
            return answered([row for _, row in rows])
        if address.hostname == "pub.orcid.org":
            if "/expanded-search" not in address.path:
                orcid, part = address.path.split("/")[-2:]
                if part == "person":
                    return f"<person:person><researcher-url:url>https://{orcid}.example.org/?a=1&amp;b=2</researcher-url:url></person:person>".encode()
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


def entity(*names, orcids=(), scholar="", about="physicist", photo=(), site=()):
    return {"names": names, "orcids": list(orcids), "scholar": scholar, "about": about, "photo": photo, "site": site}


class TestIdentify(unittest.TestCase):
    ONE, TWO, THREE = (f"0000-0000-0000-000{n}" for n in (1, 2, 3))
    SCHOLAR = "AbCdEfGhIjKl"

    class Decider(Decisions):
        """One value per question or a function of the questions. None means a refusal."""

        def __init__(self, *answers):
            self.answers, self.asked = list(answers), []

        def decide(self, input, questions):
            self.check(input, questions)
            self.asked.append((input, questions))
            if not self.answers:
                raise self.Error("The provider is busy.")
            values = self.answers.pop(0)
            values = values(questions) if callable(values) else values
            assert len(values) == len(questions), (values, questions)
            answers = []
            for question, value in zip(questions, values):
                field = {"predicate": "probability", "choice": "choice", "score": "score"}[question["type"]]
                if question["type"] == "choice" and value is not None:
                    assert value in [option["value"] for option in question["choices"]], value
                answers.append({"type": "refusal" if value is None else question["type"], "name": question.get("name"), **({} if value is None else {field: value})})
            return answers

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
        web = Web(self.works("Ada Li", 8) + self.works("Bo Xu", 8, 20), [(self.ONE, "Ada Li", ["10.1/1"], "North Lab")], down="query.wikidata.org")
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
        for said, kept in ((mine, mine), ({"state": "reader"}, {"state": "reader", "not": [self.SCHOLAR]})):
            server.link(ctx, {"people": {"Ada Li": said}})
            self.assertEqual(server.identify(ctx, {"names": ["Bo Xu", "Ada Li"]}), {"Bo Xu": {"state": "none"}, "Ada Li": kept})
            self.assertEqual(ctx.storage["people"]["people"]["Ada Li"], kept)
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

    def test_wikidata_gets_one_request_and_a_second_try(self):
        web = Web(self.works("Ignacio Cirac", 8) + self.works("Bo Xu", 8, 20), [(self.ONE, "J. Ignacio Cirac", ["10.1/1"], "North Lab")],
                  [entity("Juan Ignacio Cirac", orcids=[self.ONE], scholar=self.SCHOLAR)])
        fetch, refused = web.fetch, []

        def once(url, **options):
            if "wikidata" in url and not refused:
                refused.append(url)
                raise ValueError("Could not read query.wikidata.org.")
            return fetch(url, **options)
        web.fetch = once
        found = self.ask(web, "Ignacio Cirac", "Bo Xu")
        self.assertEqual((found["Ignacio Cirac"]["orcid"], found["Ignacio Cirac"]["scholar"], found["Ignacio Cirac"].get("partial")), (self.ONE, self.SCHOLAR, None))
        self.assertEqual((len(refused), [host for host, _ in web.asked].count("query.wikidata.org")), (1, 1))

    def test_an_initial_before_the_given_name(self):
        for one, two, same in (("Ignacio Cirac", "J. Ignacio Cirac", True), ("J. Ignacio Cirac", "Ignacio Cirac", True), ("Ignacio Cirac", "J. Cirac", False), ("Yan Zhong", "J. Yu Zhong", False)):
            self.assertEqual(people._same(one, [two]), same, (one, two))

    @classmethod
    def common(cls, name, start, prefix):
        """A name of six ORCID records, two of which claim some of its 20 papers. The reader would have to choose."""
        works = cls.works(name, 20, start)
        return works, [(f"{prefix}-0001", name, [doi for *_, doi in works[:6]], "North Lab"), (f"{prefix}-0002", name, [works[8][2]], "South College"),
                       *((f"{prefix}-100{n}", name, [], "Elsewhere") for n in range(4))]

    def test_the_ai_model_settles_what_the_papers_leave_open(self):
        ada, ada_records = self.common("Ada Li", 1, "0000-0000-0001")
        cy, cy_records = self.common("Cy Wu", 40, "0000-0000-0002")
        # Bo Xu's own record claims his papers, which needs no model.
        web = Web(ada + cy + self.works("Bo Xu", 8, 70), ada_records + cy_records + [(self.THREE, "Bo Xu", ["10.1/70"], "East Lab")],
                  [entity("Ada Li", orcids=["0000-0000-0001-0001"], scholar=self.SCHOLAR)])
        graph = {"dataVersion": 1, "seen": {self.SCHOLAR: {"name": "Ada Li", "about": "Professor of Optics", "by": []}}, "read": {}, "trails": {}}
        model = self.Decider(["1", "0"])
        found = self.ask(web, "Ada Li", "Bo Xu", "Cy Wu", settings={"aiMatching": True}, ai=model, storage={"scholar": graph})
        (asked, questions), = model.asked
        self.assertEqual([[option["value"] for option in question["choices"]] for question in questions], [["0", "1", False], ["0", "1", False]])
        self.assertIn("Ada Li", questions[0]["instructions"])
        material = json.loads(asked.split("\n\n", 1)[1])
        self.assertEqual([one["name"] for one in material], ["Ada Li", "Cy Wu"])
        self.assertEqual(material[0]["papers"][0], {"title": "Light", "coauthors": ["Zoe Yu"]})
        self.assertEqual(len(material[0]["papers"]), 20)
        self.assertEqual(material[0]["may be"][0], {"option": 0, "name": "Ada Li", "about": "North Lab \u00b7 physicist", "Google Scholar": "Ada Li, Professor of Optics",
                                                    "papers": "Their ORCID record claims 6 of the newest 20 papers signed with the name"})
        # The answers come in the order of the questions. The options stay, for the reader to choose another.
        options = found["Ada Li"]["options"]
        self.assertEqual(found["Ada Li"], {**{key: options[1][key] for key in ("name", "about", "orcid")}, "state": "sure", "by": "ai", "options": options,
                                           "latest": {"id": "2601.00001", "title": "Light"}})
        self.assertEqual((found["Cy Wu"]["orcid"], found["Cy Wu"]["by"], len(found["Cy Wu"]["options"])), ("0000-0000-0002-0001", "ai", 2))
        self.assertEqual((found["Bo Xu"]["state"], "by" in found["Bo Xu"]), ("sure", False))
        self.assertEqual(self.ctx.storage["people"]["people"], found)
        # When the model chooses nobody, refuses, or fails, the reader chooses as before.
        for model, cy in ((self.Decider([False, False]), "check"), (self.Decider([None, "1"]), "sure"), (self.Decider(), "check")):
            found = self.ask(web, "Ada Li", "Cy Wu", settings={"aiMatching": True}, ai=model)
            self.assertEqual((found["Ada Li"]["state"], found["Cy Wu"]["state"], len(model.asked)), ("check", cy, 1))
        # With no permission or when decisions are unavailable, ask nothing.
        for settings, ai in (({}, self.Decider(["0"])), ({"aiMatching": False}, self.Decider(["0"])), ({"aiMatching": True}, Model()),
                             ({"aiMatching": True}, SimpleNamespace(decisions_available=False, decide=None))):
            self.assertEqual(self.ask(web, "Ada Li", settings=settings, ai=ai)["Ada Li"]["state"], "check")
            self.assertEqual(getattr(ai, "asked", getattr(ai, "prompts", [])), [])
        # Nobody to settle asks nothing.
        model = self.Decider()
        self.assertEqual(self.ask(web, "Bo Xu", settings={"aiMatching": True}, ai=model)["Bo Xu"]["state"], "sure")
        self.assertEqual(model.asked, [])


class TestScholar(unittest.TestCase):
    """The walk from the profile of one colleague to the next."""

    HUB, ADA, OTHER, CY = "HubHubHubHub", "AdaAdaAdaAda", "OtherOther__", "CyCyCyCyCyCy"

    def setUp(self):
        scholar._asked.clear()
        scholar._closed[0] = scholar._failed[0] = 0

    def web(self, **given):
        """Ada Li wrote ten papers with Hugo Hub, whose profile Wikidata has. Hub's page lists her."""
        papers = [(f"2601.{n:05}", ["Ada Li", "Hugo Hub", *(["Cy Wu"] if n < 4 else [])], "") for n in range(1, 11)]
        return Web(papers, entities=[entity("Hugo Hub", scholar=self.HUB)], **{"profiles": {
            self.HUB: profile("Hugo Hub", ["Light"], [(self.ADA, "Ada M. Li", False), (self.OTHER, "Someone Else", True)])}, **given})

    def ask(self, web, *names, known=None, again=False):
        self.ctx = Context(fetch_metadata=web.fetch, storage={"people": {"dataVersion": 1, "people": known or {}}})
        steps, left = [], list(names)
        while left:
            steps.append(server.scholars(self.ctx, {"names": left, "again": again}))
            left = steps[-1]["left"]
            if steps[-1]["wait"]:
                break
            self.assertLess(len(steps), 9)
        return self.ctx.storage["people"]["people"], steps

    def pages(self, web):
        return [query for host, query in web.asked if host == "scholar.google.com"]

    def test_a_page_as_google_writes_it(self):
        page = scholar._Profile(profile("Ada Li", ["Light &amp; <i>matter</i>", "Two"], [(self.HUB, "Hugo Hub", True), (self.CY, "Cy Wu", False)], site="http://ada.example.org/"))
        self.assertEqual((page.name, page.about, page.site, page.photo, page.titles), ("Ada Li", "Professor of Physics, North Lab", "http://ada.example.org/", True, ["Light & matter", "Two"]))
        self.assertEqual(page.others, {self.HUB: {"name": "Hugo Hub", "about": "Lab of Hugo Hub", "photo": True}, self.CY: {"name": "Cy Wu", "about": "Lab of Cy Wu", "photo": False}})
        self.assertFalse(scholar._Profile(profile("Ada Li", photo=False)).photo)

    def test_a_colleague_leads_to_somebody_nobody_knew(self):
        web = self.web()
        found, _ = self.ask(web, "Ada Li")
        self.assertEqual(found["Ada Li"], {"name": "Ada M. Li", "about": "Lab of Ada M. Li", "scholar": self.ADA, "state": "sure", "by": "scholar", "photo": ""})
        self.assertEqual((self.pages(web), len(scholar._asked)), ([self.HUB], 1))
        self.assertEqual(self.ctx.storage["scholar"]["trails"], {})
        self.assertEqual(self.ctx.storage["scholar"]["seen"][self.OTHER]["photo"], True)
        # Somebody followed later can be the owner of a page read on the way.
        web.title = lambda key: "Light " + key
        web.profiles[self.HUB] = profile("Hugo Hub", [f"Light 2601.{n:05}" for n in range(1, 11)], [(self.ADA, "Ada M. Li", False)])
        self.assertEqual(server.scholars(self.ctx, {"names": ["Hugo Hub"]})["left"], ["Hugo Hub"])
        self.assertEqual(server.scholars(self.ctx, {"names": ["Hugo Hub"]})["people"]["Hugo Hub"]["scholar"], self.HUB)

    def test_a_list_proves_only_whom_it_names(self):
        one, two, three = "A1A1A1A1A1A1", "A2A2A2A2A2A2", "A3A3A3A3A3A3"
        papers = [(f"260{k}.{n:05}", [name, "Hugo Hub"], "") for k, name in enumerate(("Ada Li", "Yi Zhang", "Yu Chen"), 1) for n in range(1, 4)]
        web = Web(papers, entities=[entity("Hugo Hub", scholar=self.HUB)], profiles={self.HUB: profile("Hugo Hub", colleagues=[
            ("BoBoBoBoBoBo", "Bo Li", True), (self.ADA, "Ada M. Li", True), (one, "Y. Zhang", True), (two, "Yu-Ao Chen", True), (three, "Yu Chen", True)])})
        found, _ = self.ask(web, "Ada Li", "Yi Zhang", "Yu Chen")
        # An initial fits too many. Their page decides, and this one is gone.
        self.assertEqual((found["Ada Li"]["scholar"], found["Yu Chen"]["scholar"], found["Yi Zhang"]), (self.ADA, three, {"sought": {"scholar": "2026-01-02"}}))
        self.assertEqual((self.pages(web), len(scholar._asked), self.ctx.storage["scholar"]["read"]), ([self.HUB, one], 2, {self.HUB: "2026-01-02", one: "2026-01-02"}))

    def test_a_list_with_another_given_name_only_leads_to_the_page(self):
        # Yu Chen in a colleague's list can be another man than Yu-Ao Chen, and the other way round. Their page decides.
        uid = "YuYuYuYuYuYu"
        for followed, listed in (("Yu-Ao Chen", "Yu Chen"), ("Yu Chen", "Yu-Ao Chen")):
            web = Web([(f"2601.{n:05}", [followed, "Hugo Hub"], "") for n in range(1, 4)], entities=[entity("Hugo Hub", scholar=self.HUB)],
                      profiles={self.HUB: profile("Hugo Hub", colleagues=[(uid, listed, True)]), uid: profile(listed, ["Wine", "Cheese"])})
            web.title = lambda key: "Light " + key
            found, _ = self.ask(web, followed)
            self.assertEqual((found[followed], self.pages(web)), ({"sought": {"scholar": "2026-01-02"}}, [self.HUB, uid]), followed)
            # With the same papers it is theirs. Yu Chen doesn't become another name of Yu-Ao Chen, which would follow every Yu Chen.
            web.profiles[uid] = profile(listed, [f"Light 2601.{n:05}" for n in range(1, 4)])
            found, _ = self.ask(web, followed)
            self.assertEqual((found[followed]["scholar"], found[followed]["name"], "names" in found[followed]), (uid, listed, False), followed)
        # Wikidata's profile of Yu-Ao Chen keeps his name, also when Yu Chen is followed too.
        web = Web([(f"2601.{n:05}", ["Yu Chen", "Hugo Hub"], "") for n in range(1, 4)] + [(f"2602.{n:05}", ["Yu-Ao Chen", "Di Ma"], "") for n in range(1, 4)],
                  entities=[entity("Yu-Ao Chen", scholar=uid, orcids=["0000-0000-0000-0009"])])
        graph = {"seen": {}, "read": {}, "trails": {}}
        scholar._set_out(["Yu Chen", "Yu-Ao Chen"], {}, graph, server._web(Context(fetch_metadata=web.fetch)), ["quant-ph"], "en")
        self.assertEqual(graph["seen"], {uid: {"name": "Yu-Ao Chen", "by": []}})

    def test_a_profile_under_another_name_they_sign_with(self):
        # Chris Monroe signs his papers as Christopher Monroe, who is no colleague of his. A list with that name proves it.
        chris = "ChrisChris__"
        papers = [(f"2601.{n:05}", ["Christopher Monroe", "Hugo Hub"], "") for n in range(1, 11)]
        web = Web(papers, entities=[entity("Hugo Hub", scholar=self.HUB)], profiles={self.HUB: profile("Hugo Hub", colleagues=[(chris, "Christopher Monroe", True)])})
        known = {"Chris Monroe": {"state": "sure", "orcid": "0000-0000-0000-0001", "names": ["Christopher Monroe"]}}
        found, _ = self.ask(web, "Chris Monroe", known=known)
        self.assertEqual((found["Chris Monroe"], self.pages(web)), ({**known["Chris Monroe"], "scholar": chris}, [self.HUB]))
        # So does their own page with the papers.
        web.title = lambda key: "Light " + key
        graph = {"seen": {}, "read": {chris: "2026-01-01"}, "trails": {}}
        scholar.learn(graph, chris, "Christopher Monroe")
        scholar._set_out(["Chris Monroe"], known, graph, server._web(Context(fetch_metadata=web.fetch)), ["quant-ph"], "en")
        self.assertEqual((graph["trails"]["Chris Monroe"]["with"], graph["trails"]["Chris Monroe"]["names"], graph["read"]), ({"Hugo Hub": 10}, ["Christopher Monroe"], {}))
        walk = scholar.Walk(["Chris Monroe"], graph)
        walk.compare(chris, [f"Light 2601.{n:05}" for n in range(1, 11)])
        self.assertEqual(walk.found, {"Chris Monroe": chris})

    def test_a_name_that_starts_with_an_initial(self):
        # J. Ignacio Cirac goes by Ignacio. Jose Cirac isn't him, and Juan Ignacio Cirac may be: his page has the papers.
        cirac, jose = "CiracCirac__", "JoseJoseJose"
        web = Web([(f"2601.{n:05}", ["J. Ignacio Cirac", "Hugo Hub"], "") for n in range(1, 11)], entities=[entity("Hugo Hub", scholar=self.HUB)], profiles={
            self.HUB: profile("Hugo Hub", colleagues=[(jose, "Jose Cirac", True), (cirac, "Juan Ignacio Cirac", True)]),
            jose: profile("Jose Cirac"), cirac: profile("Juan Ignacio Cirac", [f"Light 2601.{n:05}" for n in range(1, 11)])})
        web.title = lambda key: "Light " + key
        known = {"J. Ignacio Cirac": {"state": "sure", "orcid": "0000-0000-0000-0001"}}
        found, _ = self.ask(web, "J. Ignacio Cirac", known=known)
        self.assertEqual((found["J. Ignacio Cirac"]["scholar"], self.pages(web)), (cirac, [self.HUB, cirac]))
        # A colleague's list with his name proves it alone.
        web.profiles[self.HUB] = profile("Hugo Hub", colleagues=[(jose, "Jose Cirac", True), (cirac, "J. Ignacio Cirac", True)])
        found, _ = self.ask(web, "J. Ignacio Cirac", known=known)
        self.assertEqual((found["J. Ignacio Cirac"]["scholar"], self.pages(web)), (cirac, [self.HUB, cirac, self.HUB]))

    def test_what_orcid_said_stays(self):
        orcid = "0000-0000-0000-0001"
        known = {"Ada Li": {"state": "sure", "orcid": orcid, "name": "Ada Li", "about": "South College", "names": ["Adaline Li"], "partial": True, "latest": {"id": "2601.00010", "title": "Light"}}}
        found, _ = self.ask(self.web(), "Ada Li", known=known)
        kept = {key: value for key, value in known["Ada Li"].items() if key != "partial"}
        self.assertEqual(found["Ada Li"], {**kept, "scholar": self.ADA, "photo": ""})
        # Wikidata can know the profile of this ORCID number. Then Google needs no answer.
        web = self.web()
        web.entities.append(entity("Ada Li", orcids=[orcid], scholar=self.CY))
        found, _ = self.ask(web, "Ada Li", known=known)
        self.assertEqual((found["Ada Li"]["scholar"], self.pages(web)), (self.CY, []))
        # Two names can have the same record.
        found, _ = self.ask(web, "Ada Li", "Ada M. Li", known={**known, "Ada M. Li": known["Ada Li"]})
        self.assertEqual((found["Ada Li"]["scholar"], found["Ada M. Li"]["scholar"]), (self.CY, self.CY))
        # Unless the reader said that this profile is somebody else's.
        found, _ = self.ask(web, "Ada Li", known={"Ada Li": {"state": "reader", "orcid": orcid, "not": [self.CY, self.ADA]}})
        self.assertEqual((found["Ada Li"], self.pages(web)), ({"state": "reader", "orcid": orcid, "not": [self.CY, self.ADA], "sought": {"scholar": "2026-01-02"}}, [self.HUB]))

    def test_without_wikidata_a_name_is_still_to_do(self):
        known = {"Ada Li": {"state": "sure", "orcid": "0000-0000-0000-0001", "partial": True, "sought": {"photo": "2026-01-01"}}}
        self.assertEqual(self.ask(self.web(down="query.wikidata.org"), "Ada Li", known=known)[0], known)

    def test_without_arxiv_the_names_wait_for_it_and_the_others_go_on(self):
        # Ada Li's trail is laid and the page of Hugo Hub, which lists her, is read. Then arXiv stops answering, and Cy Wu is followed.
        web, graph = self.web(), {"seen": {}, "read": {}, "trails": {}}
        fetch, reader = web.fetch, server._web(Context(fetch_metadata=web.fetch))
        scholar._set_out(["Ada Li"], {}, graph, reader, ["quant-ph"], "en")
        scholar.visit(self.HUB, graph, reader, "2026-01-02")
        asked = []

        def busy(url, **options):
            if "export.arxiv.org" not in url:
                return fetch(url, **options)
            asked.append(url)
            raise status(url, 503)
        self.ctx = Context(fetch_metadata=busy, storage={"people": {"dataVersion": 1, "people": {}}, "scholar": {"dataVersion": 1, **graph}})
        with patch.object(server, "sleep") as slept:
            answer = server.scholars(self.ctx, {"names": ["Ada Li", "Cy Wu"]})
        self.assertEqual((answer["left"], answer["wait"], answer["why"], answer["people"]["Ada Li"]["scholar"]), (["Cy Wu"], 60, "arxiv", self.ADA))
        self.assertEqual((len(asked), slept.call_count), (2, server.PAUSE))   # once more, ten seconds later
        # Nobody is sought, and Cy Wu has no trail yet. Once arXiv answers, the page goes on.
        self.assertEqual((list(self.ctx.storage["people"]["people"]), list(self.ctx.storage["scholar"]["trails"])), (["Ada Li"], []))
        self.ctx.fetch_metadata = fetch
        self.assertEqual(server.scholars(self.ctx, {"names": ["Cy Wu"]}), {"people": {}, "left": ["Cy Wu"], "wait": 0})
        self.assertIn("Cy Wu", self.ctx.storage["scholar"]["trails"])

        # A request that arXiv takes for a wrong one fails, as no wait helps.
        def wrong(url, **options):
            if "export.arxiv.org" in url:
                raise status(url, 400)
            return fetch(url, **options)
        self.ctx.fetch_metadata = wrong
        with self.assertRaisesRegex(ValueError, r"^arXiv refused the request \(400\)\.$"):
            server.scholars(self.ctx, {"names": ["Di Ma"]})

    def test_the_choice_of_the_reader_is_made_for_them(self):
        options = [{"name": "Ada Li", "orcid": "0000-0000-0000-0001", "claims": [4, 10]}, {"name": "Ada Li", "orcid": "0000-0000-0000-0002", "claims": [0, 10]}]
        found, _ = self.ask(self.web(), "Ada Li", known={"Ada Li": {"state": "check", "options": options}})
        self.assertEqual({key: found["Ada Li"].get(key) for key in ("state", "by", "orcid", "scholar", "options")},
                         {"state": "sure", "by": "scholar", "orcid": "0000-0000-0000-0001", "scholar": self.ADA, "options": None})
        # Not the record of somebody who signs in another way, nor one that claims too few of the papers.
        for option in ({"name": "Adam Li", "orcid": "0000-0000-0000-0002", "signed": "Adam Li", "papers": 30, "claims": [25, 25]},
                       {"name": "Ada Li", "orcid": "0000-0000-0000-0002", "claims": [5, 25]}):
            self.assertNotIn("orcid", scholar._known("Ada Li", {"state": "check", "options": [option]}, self.ADA, {"name": "Ada M. Li"}))

    def test_a_namesake_needs_the_same_papers(self):
        # Hugo Hub wrote a single paper with Cy Wu, which is no proof that the Cy Wu he lists is this one.
        web = self.web()
        web.papers = [row for row in web.papers if "Cy Wu" not in row[1]] + [(f"2602.{n:05}", ["Cy Wu", "Hugo Hub" if n == 1 else "Di Ma"], "") for n in range(1, 11)]
        web.title = lambda key: "Light " + key
        web.profiles = {self.HUB: profile("Hugo Hub", colleagues=[(self.ADA, "Ada M. Li", True), (self.CY, "Cy Wu", True)]), self.CY: profile("Cy Wu", ["Wine", "Cheese"])}
        found, _ = self.ask(web, "Ada Li", "Cy Wu")
        self.assertEqual((found["Ada Li"]["scholar"], found["Cy Wu"], self.pages(web)), (self.ADA, {"sought": {"scholar": "2026-01-02"}}, [self.HUB, self.CY]))
        # Their own page has the papers of this name, which proves it.
        web.profiles[self.CY] = profile("Cy Wu", ["Light 2602.00003", "Light 2602.00004", "LIGHT: 2602.00005", "Wine"])
        found, _ = self.ask(web, "Ada Li", "Cy Wu")
        self.assertEqual((found["Cy Wu"]["scholar"], found["Cy Wu"]["by"]), (self.CY, "scholar"))

    def test_some_of_the_papers_are_for_the_reader_to_judge(self):
        # Eight colleagues, whose pages are gone, take two more steps.
        mates = [(f"Mate{n:08}", f"Mate Q{chr(97 + n)}") for n in range(8)]
        web = Web([(f"2601.{n:05}", ["Cy Wu", "Di Ma", *(name for _, name in mates)], "") for n in range(1, 21)])
        web.title = lambda key: "Light " + key
        web.profiles = {self.CY: profile("Cy Wu", ["Light 2601.00003", "Light 2601.00004", "Wine"])}
        graph = {"seen": {self.CY: {"name": "Cy Wu", "by": []}, **{uid: {"name": name, "by": []} for uid, name in mates}}, "read": {}, "trails": {}}
        # Wikidata knew the profile, without a word about the papers. It is one choice.
        known = {"Cy Wu": {"state": "check", "options": [{"name": "Cy Wu", "about": "physicist", "scholar": self.CY}]}}
        steps = [scholar.search(["Cy Wu"], known, graph, server._web(Context(fetch_metadata=web.fetch)), ["quant-ph"], "en", "2026-01-02") for _ in range(3)]
        self.assertEqual([step[:2] for step in steps[:2]], [({}, ["Cy Wu"])] * 2)
        changed, left, *_ = steps[2]
        self.assertEqual((left, changed["Cy Wu"]["state"], changed["Cy Wu"]["options"], len(scholar._asked)),
                         ([], "check", [{"name": "Cy Wu", "about": "physicist", "scholar": self.CY, "claims": [2, 20]}], 9))

    def test_look_again_reads_old_pages_again(self):
        web = self.web(profiles={self.HUB: profile("Hugo Hub")})
        found, _ = self.ask(web, "Ada Li")
        self.assertEqual(found["Ada Li"], {"sought": {"scholar": "2026-01-02"}})
        web.profiles = self.web().profiles   # Hub lists her now
        self.ctx.now += timedelta(days=330)
        self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"], "again": True})["left"], ["Ada Li"])
        self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"]})["people"]["Ada Li"]["scholar"], self.ADA)

    def test_the_newest_papers_lead(self):
        web = Web([("quant-ph/0612001", ["Ada Li", "Old Mate"], ""), ("2601.00001", ["Ada Li", "New Mate"], "")])
        web.title = lambda key: key
        graph = {"seen": {}, "read": {}, "trails": {}}
        scholar._set_out(["Ada Li"], {}, graph, server._web(Context(fetch_metadata=web.fetch)), ["quant-ph"], "en")
        self.assertEqual(graph["trails"]["Ada Li"]["titles"], [scholar._key("2601.00001"), scholar._key("quant-ph/0612001")])

    def test_what_another_action_learned_meanwhile_stays(self):
        trail = {"with": {}, "titles": []}
        ctx = Context(settings={"authors": ["Ada Li", "Bo Xu"]}, storage={"scholar": {"dataVersion": 1, "seen": {}, "read": {}, "trails": {
            "Ada Li": trail, "Bo Xu": trail, "Not Followed": trail}}})
        one, two = server._graph(ctx), server._graph(ctx)
        scholar.learn(one, self.HUB, "Hugo Hub", by=self.CY)
        one["read"][self.HUB] = "2026-01-02"
        del one["trails"]["Ada Li"]
        scholar.learn(two, self.HUB, "Hugo Hub", by=self.OTHER)
        scholar.learn(two, self.ADA, "Ada Li", photo=False)
        server._keep_graph(ctx, one)
        server._keep_graph(ctx, two)
        stored = ctx.storage["scholar"]
        self.assertEqual((stored["seen"], stored["read"], list(stored["trails"])), (
            {self.HUB: {"name": "Hugo Hub", "by": [self.CY, self.OTHER]}, self.ADA: {"name": "Ada Li", "by": [], "photo": False}}, {self.HUB: "2026-01-02"}, ["Bo Xu"]))
        # Keep the most recently seen profiles within the graph budget.
        graph = server._graph(ctx)
        graph["seen"] |= {f"{n:012}": {"name": "x" * 600, "by": []} for n in range(3000)}
        graph["read"] |= {f"{n:012}": "2026-01-02" for n in range(3000)}
        server._keep_graph(ctx, graph)
        stored = ctx.storage["scholar"]
        self.assertTrue(len(json.dumps(stored)) < 900_000 and 500 < len(stored["seen"]) < 2000, len(stored["seen"]))
        self.assertEqual((list(stored["seen"])[-1], set(stored["read"])), (f"{2999:012}", set(stored["seen"])))

    def test_google_gets_a_break(self):
        # One page can be gone. When two in a row fail, Google refuses, and nobody asks again for an hour.
        colleagues = [(f"Colleague{n:03}", f"Hugo Hub{chr(97 + n)}", True) for n in range(5)]
        papers = [(f"2601.{n:05}", ["Ada Li", "Hugo Hub", *(name for _, name, _ in colleagues)], "") for n in range(1, 11)]
        web = Web(papers, entities=[entity("Hugo Hub", scholar=self.HUB)], profiles={self.HUB: profile("Hugo Hub", colleagues=colleagues)})
        fetch = web.fetch

        def refuse(url, **options):
            if "scholar.google" in url and self.HUB not in url:
                web.asked.append(("scholar.google.com", "refused"))
                raise status(url, 429)
            return fetch(url, **options)
        web.fetch = refuse
        found, steps = self.ask(web, "Ada Li")
        self.assertEqual((self.pages(web), steps[-1]["left"], found), ([self.HUB, "refused", "refused"], ["Ada Li"], {}))
        self.assertTrue(3500 < steps[-1]["wait"] <= 3600)
        self.assertEqual(list(self.ctx.storage["scholar"]["read"]), [self.HUB])   # a refused page isn't read
        before = len(web.asked)
        self.assertGreater(server.scholars(self.ctx, {"names": ["Ada Li"]})["wait"], 3500)
        self.assertEqual(len(web.asked), before)
        scholar._closed[0] = self.ctx.storage["scholar"]["closed"] = 0
        self.ctx.fetch_metadata = fetch
        web.profiles.update({uid: profile(name, colleagues=[(self.ADA, "Ada Li", True)]) for uid, name, _ in colleagues})
        self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"]})["people"]["Ada Li"]["scholar"], self.ADA)

    def test_a_page_google_refuses_stays_to_read(self):
        web = self.web()
        fetch = web.fetch

        def refuse(url, **options):
            if url.startswith(scholar.PROFILE):
                web.asked.append(("scholar.google.com", "refused"))
                raise status(url, 429)
            return fetch(url, **options)
        web.fetch = refuse
        found, steps = self.ask(web, "Ada Li")
        self.assertEqual((found, steps[-1]["left"], self.ctx.storage["scholar"]["read"]), ({}, ["Ada Li"], {}))
        self.assertTrue(3500 < steps[-1]["wait"] <= 3600)
        # A restart of Gamma keeps the break and the count.
        scholar._asked.clear()
        scholar._closed[0] = 0
        self.assertGreater(server.scholars(self.ctx, {"names": ["Ada Li"]})["wait"], 3500)
        self.assertEqual((self.pages(web), len(scholar._asked)), (["refused"], 1))
        scholar._closed[0] = self.ctx.storage["scholar"]["closed"] = 0
        self.ctx.fetch_metadata = fetch
        self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"]})["people"]["Ada Li"]["scholar"], self.ADA)
        # Two failures in a row, of any pages and callers, mean a break. A page that is gone isn't one.
        reader = SimpleNamespace(read=lambda url, group, interval: (fetch if "Gone" in url else refuse)(url, cache_seconds=60, min_interval=interval))
        for uid, closed in ((self.CY, False), ("Gone________", False), (self.OTHER, False), (self.CY, True)):
            with self.assertRaises(ValueError):
                scholar.read(uid, reader)
            self.assertEqual(scholar.room()[0] == 0, closed, uid)

    def test_a_network_that_is_down_is_no_refusal(self):
        # Without a network, or with paper lookups off in Gamma, Google refused nothing. The reader learns why, and no break starts.
        said = "Could not read scholar.google.com. Check your connection and try again."
        for cause in ("off", "unreachable", "timeout", "broken"):
            self.setUp()
            web = self.web()
            fetch = web.fetch

            def down(url, **options):
                if url.startswith(scholar.PROFILE):
                    web.asked.append(("scholar.google.com", "down"))
                    raise FetchError(said, cause)
                return fetch(url, **options)
            web.fetch = down
            self.ctx = Context(fetch_metadata=web.fetch, storage={"people": {"dataVersion": 1, "people": {}}})
            self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"]})["left"], ["Ada Li"])   # where the walk begins
            for _ in range(2):   # a page at a time, and two in a row are no refusal either
                with self.assertRaisesRegex(ValueError, "^" + re.escape(said) + "$"):
                    server.scholars(self.ctx, {"names": ["Ada Li"]})
            self.assertEqual((self.pages(web), scholar.room()[1], scholar._failed[0]), (["down", "down"], 0, 0), cause)
            self.assertEqual((self.ctx.storage["people"]["people"], self.ctx.storage["scholar"]["read"]), ({}, {}))   # nobody sought, the page waits
            self.ctx.fetch_metadata = fetch
            self.assertEqual(server.scholars(self.ctx, {"names": ["Ada Li"]})["people"]["Ada Li"]["scholar"], self.ADA)

    def test_pages_are_counted_for_the_whole_server(self):
        now = time.time()
        scholar._asked.extend([now - 3700, *(now - 3000 + n for n in range(scholar.PAGES - 1))])
        self.assertEqual(scholar.room(), (1, 0))
        scholar._asked.append(now)
        free, wait = scholar.room()
        self.assertTrue(free == 0 and 600 <= wait <= 610, wait)

    def test_each_account_keeps_the_count_and_the_break_over_a_restart(self):
        one, two = Context(), Context()
        server._keep_graph(one, server._graph(one))
        # Another account reads 40 pages, and Google wants a break. While Gamma runs, it holds for all.
        scholar._asked.extend(time.time() - 60 + n for n in range(scholar.PAGES))
        scholar.rest()
        server._graph(one)
        self.assertEqual(scholar.room()[0], 0)
        server._keep_graph(two, server._graph(two))
        for ctx, waits in ((two, True), (one, False)):
            scholar._asked.clear()   # a restart
            scholar._closed[0] = 0
            server._graph(ctx)
            free, wait = scholar.room()
            self.assertEqual((free == 0, wait > 3500), (waits, waits))   # each account knows what its data kept

    def test_whom_not_to_look_for(self):
        said = {"One": {"scholar": self.ADA}, "Two": {"state": "none"}, "Three": {"state": "reader"}}
        self.assertEqual([name for name, person in {**said, "Ada Li": {"state": "papers"}, "Bo Xu": {"state": "reader", "names": ["B. Xu"]}, "Di Ma": {}}.items() if scholar.wanted(name, person)], ["Ada Li", "Bo Xu", "Di Ma"])
        web = self.web()
        self.assertEqual(server.scholars(Context(fetch_metadata=web.fetch, storage={"people": {"dataVersion": 1, "people": said}}), {"names": list(said)}), {"people": {}, "left": [], "wait": 0})
        self.assertEqual(web.asked, [])

    def test_a_choice_made_meanwhile_stays(self):
        web = self.web()
        ctx, fetch = Context(fetch_metadata=web.fetch, storage={"people": {"dataVersion": 1, "people": {}}}), web.fetch
        left = server.scholars(ctx, {"names": ["Ada Li"]})["left"]

        def meanwhile(url, **options):
            server.link(ctx, {"people": {"Ada Li": {}}})
            return fetch(url, **options)
        ctx.fetch_metadata = meanwhile
        server.scholars(ctx, {"names": left})
        self.assertEqual(ctx.storage["people"]["people"], {"Ada Li": {"state": "reader"}})


class TestPhotos(unittest.TestCase):
    PICTURE = b"\xff\xd8\xff" + b"0" * 2000
    SITE, FACE = "https://ada.example.org/", "https://ada.example.org/img/portrait.jpg"

    def setUp(self):
        scholar._asked.clear()
        scholar._closed[0] = scholar._failed[0] = 0

    tearDown = setUp   # a refusal here doesn't count for the next test

    def ask(self, sites, person, ai=None, name="Ada Li", **args):
        self.web = Web(sites=sites, **args.pop("web", {}))
        self.ctx = Context(fetch_metadata=self.web.fetch, ai=ai, storage={"people": {"dataVersion": 1, "people": {name: person}}})
        self.answer = server.photos(self.ctx, {"names": [name], **args})
        return self.ctx.storage["people"]["people"].get(name), self.answer["problem"]

    def test_the_model_chooses_among_what_a_page_shows(self):
        page = b"""<script>var x = "<img src='no.jpg'>"</script><a href="/people#top">People</a> <a href="mailto:a@b.c">Mail</a><h1>Welcome</h1>
            <a href="https://scholar.google.com/citations?user=AdaAdaAdaAda">Google Scholar</a>
            <img src="/img/logo.png" alt="Logo"><img src="/img/group.jpg" alt="The group"> <img data-src="http://ada.example.org/img/portrait.jpg" src="data:image/gif;base64,R0" alt=""> Prof. Ada <b>Li</b> leads the lab."""
        ai = TestIdentify.Decider(["1", False])
        person, problem = self.ask({self.SITE: page, self.FACE: self.PICTURE}, {"state": "sure", "orcid": "", "name": "Ada Li", "about": "North Lab", "site": self.SITE, "photo": ""}, ai)
        self.assertEqual((person["photo"], person["site"], person["sought"], problem), (self.FACE, self.SITE, {"photo": "2026-01-02"}, ""))
        pictures, links = ai.asked[0][1]
        self.assertEqual([one["description"].split()[0] for one in pictures["choices"][:-1]], ["https://ada.example.org/img/group.jpg", self.FACE])
        self.assertIn("Prof. Ada", pictures["choices"][1]["description"])
        self.assertEqual([one["description"].split()[0] for one in links["choices"][:-1]], ["https://ada.example.org/people"])

    def test_the_model_follows_a_link_and_can_name_a_page(self):
        sites = {"https://north.edu/li": b'<a href="/li/about">About</a> Ada Li', "https://north.edu/li/about": b'Ada Li <img src="/f.jpg">', "https://north.edu/f.jpg": self.PICTURE}
        # Google Scholar's own search isn't for programs. The stand-in fails when it is opened.
        chat = Model({"people": [{"id": 0, "pages": ["https://north.edu/li", "https://scholar.google.com/citations?view_op=search_authors", 5, "javascript:alert(1)"]}]})
        ai = TestIdentify.Decider(["0"], ["0"])
        ai.json = chat.json
        person, problem = self.ask(sites, {"state": "papers", "latest": {"id": "2601.00001", "title": "Light"}}, ai)
        self.assertEqual((person["photo"], person["site"], person["state"], problem), ("https://north.edu/f.jpg", "https://north.edu/li/about", "papers", ""))
        # A website that a profile gave stays.
        person, _ = self.ask(sites, {"state": "sure", "site": "https://north.edu/li"}, TestIdentify.Decider(["0"], ["0"]))
        self.assertEqual((person["photo"], person["site"]), ("https://north.edu/f.jpg", "https://north.edu/li"))
        self.assertIn("Light", chat.prompts[0])
        # A page that never says the name, if only inside a word, can be somebody else's, so only its links count.
        ai = TestIdentify.Decider([False])
        ai.json = Model({"people": [{"id": 0, "pages": ["https://north.edu/li"]}]}).json
        person, _ = self.ask({"https://north.edu/li": b'Bo Xu, Publications <img src="/f.jpg"> <a href="/people">Team</a>', "https://north.edu/f.jpg": self.PICTURE}, {"state": "papers"}, ai)
        self.assertEqual(person, {"state": "papers", "sought": {"photo": "2026-01-02"}})
        self.assertEqual([q["name"] for q in ai.asked[0][1]], ["link 1"])

    def test_an_address_that_led_to_a_folder(self):
        sites = {"http://north.edu/people": b'Ada Li <img src="img/li.jpg"> <a href="li.html">Li</a>', "https://north.edu/people/img/li.jpg": self.PICTURE}
        person, _ = self.ask(sites, {"state": "sure", "site": "http://north.edu/people"}, TestIdentify.Decider(["0", False]))
        self.assertEqual((person["photo"], person["site"]), ("https://north.edu/people/img/li.jpg", "http://north.edu/people"))
        page = portraits._Page("https://north.edu/a/", b'<base href="/b/"><img src="c.jpg"><img src="http://["><img src="/b/c.jpg?w=1"><a href="d#e">D</a>')
        self.assertEqual(([one["url"] for one in page.pictures], [link["url"] for link in page.links], page.others), (["https://north.edu/b/c.jpg", "https://north.edu/b/c.jpg?w=1"], ["https://north.edu/b/d"], {}))

    def test_names_of_groups_and_files_and_older_pages(self):
        raw = '<meta charset="iso-8859-1"> Jörg Müller <img src="/Ada Li.jpg"><img src="/O\'Brien.jpg?a b"><img src="/Müller.jpg"><img src="/favicon.png"><div style="color: red; background: url(/bg.jpg)">'
        for address, raw in (("https://semiconductor.north.edu/", raw.encode("latin-1")), ("https://silicon.north.edu/", raw[28:].encode("cp1252"))):
            page = portraits._Page(address, raw)
            self.assertEqual(([urlsplit(one["url"])[2:4] for one in page.pictures], page.text), ([("/Ada%20Li.jpg", ""), ("/O%27Brien.jpg", "a%20b"), ("/M%C3%BCller.jpg", ""), ("/bg.jpg", "")], "jorg muller"))

    def test_a_picture_whose_address_expires_is_kept_itself(self):
        address = "https://north.edu/rails/active_storage/x/li.jpg"
        for size, start in ((2000, "data:image/jpeg;base64,/9j/"), (90000, address)):
            person, _ = self.ask({address: b"\xff\xd8\xff" + b"0" * size}, {"state": "sure", "orcid": "0000-0000-0000-0001"}, link=address)
            self.assertTrue(person["photo"].startswith(start), size)
            server.link(self.ctx, {"people": {"Ada Li": {key: person[key] for key in ("orcid", "photo")}}})   # as a file brings it back
            self.assertEqual(self.ctx.storage["people"]["people"]["Ada Li"]["photo"], person["photo"])
        # Skip embedding photos in an already large directory.
        self.assertEqual(self.ask({address: self.PICTURE}, {"state": "sure", "about": "x" * 800_000}, link=address)[0]["photo"], address)
        with self.assertRaises(ValueError):
            server.link(self.ctx, {"people": {"Ada Li": {"photo": "data:text/html;base64,AAAA"}}})

    def test_a_wrong_answer_of_the_model_is_no_photo(self):
        page = {self.SITE: b'Ada Li <img src="/tiny.jpg"><img src="/page.jpg">', "https://ada.example.org/tiny.jpg": b"\xff\xd8\xff", "https://ada.example.org/page.jpg": b"<html>" + b"0" * 5000}
        for reply in ("0", "1", "9", True, None):
            model = Decider(lambda text, q: {"name": q["name"], "type": "choice", "choice": reply})
            model.json = Model({"people": []}).json
            person, problem = self.ask(page, {"state": "sure", "site": self.SITE}, model)
            self.assertEqual((person.get("photo"), problem), (None, ""), reply)

    def test_without_a_model_a_picture_counts_that_is_called_like_the_person(self):
        page = {self.SITE: b'Ada Li <img src="/a.jpg" alt="Bo Xu"><img src="/img/portrait.jpg" title="Dr Ada Li"><img src="/million.jpg">', self.FACE: self.PICTURE}
        for ai in (None, TestIdentify.Decider()):   # the model may not be used, so the page says so
            if ai:
                ai.Error = type("Error", (ValueError,), {"kind": "permission"})
            person, problem = self.ask(page, {"state": "sure", "site": self.SITE}, ai)
            self.assertEqual((person["photo"], problem, self.answer["withoutModel"]), (self.FACE, "", True))
        # Two such pictures can't be told apart. A group's doesn't count.
        page |= {self.SITE: page[self.SITE] + b'<img src="/li-family.jpg">', "https://ada.example.org/li-family.jpg": self.PICTURE}
        self.assertEqual(self.ask(page, {"state": "sure", "site": self.SITE})[0]["photo"], self.FACE)
        page |= {self.SITE: page[self.SITE] + b'<img src="/li-2.jpg">', "https://ada.example.org/li-2.jpg": self.PICTURE}
        self.assertEqual(self.ask(page, {"state": "sure", "site": self.SITE})[0], {"state": "sure", "site": self.SITE, "sought": {"photo": "2026-01-02"}})

    def test_without_a_model_a_colleague_with_the_surname_or_a_group_is_no_photo(self):
        """On a group's page a picture of Bo Li isn't Ada Li's. One named by the surname alone still counts."""
        sites = {"https://north.edu/img/" + file: self.PICTURE for file in ("bo-li.jpg", "bo_li.jpg", "group.jpg", "li.jpg", "a-li.jpg", "x.jpg")}
        for picture, hers in (('<img src="/img/bo-li.jpg" alt="Prof. Bo Li">', False), ('<img src="/img/bo_li.jpg">', False),
                              ('<img src="/img/group.jpg" alt="The Li lab in 2024">', False), ('<img src="/img/x.jpg" alt="Bo Li and Ada Li">', False),
                              ('<img src="/img/li.jpg">', True), ('<img src="/img/a-li.jpg">', True), ('<img src="/img/x.jpg" alt="Photo of Dr Ada Li">', True)):
            page = f"<h1>Li Group</h1> {picture} Bo Li leads the group. Members: Ada Li, Cy Wu.".encode()
            person, problem = self.ask({**sites, "https://north.edu/group/": page}, {"state": "sure", "site": "https://north.edu/group/"})
            self.assertEqual((bool(person.get("photo")), person["sought"], problem, self.answer["withoutModel"]), (hers, {"photo": "2026-01-02"}, "", True), picture)
        self.assertTrue(portraits._alone("Eric Ma", "Eric Y. Ma") and portraits._alone("Jian-Wei Pan", "J.-W. Pan", "jianwei_pan.jpg"))

    def test_with_no_model_set_up_the_search_goes_on_without_it(self):
        """As without the permission, and all are searched. Other trouble with the model stops the search, and who isn't found stays to do."""
        sites = {"https://ada.example.org/": b'Ada Li <img src="/li.jpg">', "https://ada.example.org/li.jpg": self.PICTURE,
                 "https://bo.example.org/": b'Bo Xu <img src="/hall.jpg" alt="The hall">', "https://bo.example.org/hall.jpg": self.PICTURE, "https://cy.example.org/": b"Cy Wu"}
        known = {name: {"state": "sure", "site": f"https://{name.split()[0].lower()}.example.org/"} for name in ("Ada Li", "Bo Xu", "Cy Wu")}
        for kind, problem, alone in (("not_configured", "", True), ("model_unavailable", "The provider is busy.", False)):
            model = TestIdentify.Decider()
            model.Error = type("Error", (ValueError,), {"kind": kind})
            ctx = Context(fetch_metadata=Web(sites=sites).fetch, ai=model, storage={"people": {"dataVersion": 1, "people": copy.deepcopy(known)}})
            answer = server.photos(ctx, {"names": list(known)})
            self.assertEqual((answer["problem"], answer["withoutModel"], len(model.asked)), (problem, alone, 1), kind)
            self.assertEqual({name: (person.get("photo"), person.get("sought")) for name, person in ctx.storage["people"]["people"].items()}, {
                "Ada Li": ("https://ada.example.org/li.jpg", {"photo": "2026-01-02"}), **{name: (None, {"photo": "2026-01-02"} if alone else None) for name in ("Bo Xu", "Cy Wu")}}, kind)

    def test_pictures_that_load_late_and_what_counts_as_one(self):
        page = portraits._Page("https://north.edu/li", b'''Ada Li <img src="" data-src="/img/ada-li.jpg" alt="Ada Li"> <img srcset=" /s/w_320,h_200.jpg 320w, /s/b.jpg 640w">
            <img src="data:image/gif;base64,R0" data-lazy-src="/w.jpg"> <img> <img src=" "> <meta property="og:image" content="">
            <picture><source type="image/avif" srcset="/x.avif"><source srcset="/y.webp 1x"><img alt="Ada"></picture> <video><source src="/talk.mp4"></video>''')
        self.assertEqual([(one["url"], one["about"]) for one in page.pictures], [("https://north.edu/img/ada-li.jpg", "Ada Li"), ("https://north.edu/s/w_320,h_200.jpg", ""),
                                                                                 ("https://north.edu/w.jpg", ""), ("https://north.edu/y.webp", "Ada")])
        # A WAV or an AVI starts as a WebP does.
        web = SimpleNamespace(read=lambda url, group, interval: {"wav": b"RIFF\0\0\0\0WAVEfmt " + b"0" * 3000, "webp": b"RIFF\0\0\0\0WEBPVP8 " + b"0" * 3000}[url[-4:].strip("/.")])
        self.assertEqual([portraits.picture(web, "https://north.edu/talk." + kind) for kind in ("wav", "webp")], ["", "https://north.edu/talk.webp"])

    def test_google_is_asked_for_no_picture(self):
        """A photo from Google Scholar that a page shows or the reader pastes stays as it is: the reader's browser loads it,
        and the server asks Google only at scholar.py's pace. Not even during Google's break."""
        scholar._closed[0] = time.time() + 3600
        google = "https://scholar.googleusercontent.com/citations?view_op=view_photo&user=AdaAdaAdaAda&citpid=2"
        sites = {self.SITE: f'Ada Li <img src="{google}" alt="Ada Li"> <a href="https://scholar.googleusercontent.com/scholar?q=cache:x">Ada Li</a>'.encode()}
        # Nor is a page of Google's offered to open.
        ai = TestIdentify.Decider([False])
        ai.json = Model({"people": []}).json
        person, problem = self.ask(sites, {"state": "sure", "site": self.SITE}, ai)
        self.assertEqual((person, problem), ({"state": "sure", "site": self.SITE, "sought": {"photo": "2026-01-02"}}, ""))
        self.assertEqual([q["name"] for q in ai.asked[0][1]], ["picture 1"])
        asked = list(self.web.asked)
        for ai in (None, TestIdentify.Decider(["0"])):
            person, _ = self.ask(sites, {"state": "sure", "site": self.SITE}, ai)
            self.assertEqual(person["photo"], google)
            asked += self.web.asked
        medium = google.replace("view_photo", "medium_photo")
        self.assertEqual(self.ask({}, {"state": "sure"}, link=medium)[0]["photo"], medium)
        asked += self.web.asked
        with self.assertRaises(ValueError):   # a page of Google's isn't read
            self.ask({}, {"state": "sure"}, link="https://scholar.googleusercontent.com/scholar?q=cache:x")
        self.assertEqual([host for host, _ in asked + self.web.asked if "google" in host], [])

    def test_when_the_model_fails_the_people_are_still_to_do(self):
        page = {self.SITE: b'Ada Li <img src="/x.jpg">'}
        person, problem = self.ask(page, {"state": "sure", "site": self.SITE}, TestIdentify.Decider())
        self.assertEqual((person, problem), ({"state": "sure", "site": self.SITE}, "The provider is busy."))
        person, problem = self.ask(page, {"state": "sure"}, TestIdentify.Decider(), link=self.SITE)
        self.assertEqual((person, problem), ({"state": "sure", "site": self.SITE}, "The provider is busy."))

    def test_those_the_time_did_not_suffice_for_are_still_to_do(self):
        """A broken site spoils only its own page, and a slow one leaves the next person to do."""
        web, clock = Web(sites={"https://bo.example.org/": b'Bo Xu <img src="/xu.jpg" alt="Bo Xu">', "https://bo.example.org/xu.jpg": self.PICTURE}), [0]
        def fetch(url, **options):
            clock[0] += 50 if "bo." in url else 1
            if "ada." in url:
                raise FetchError("The answer broke off.", "broken")
            return web.fetch(url, **options)
        known = {name: {"state": "sure", "site": f"https://{name.split()[0].lower()}.example.org/"} for name in ("Ada Li", "Bo Xu", "Cy Wu")}
        ctx = Context(fetch_metadata=fetch, storage={"people": {"dataVersion": 1, "people": known}})
        with patch("server.monotonic", lambda: clock[0]), patch("time.monotonic", lambda: clock[0]):
            answer = server.photos(ctx, {"names": list(known)})
        self.assertEqual((answer["problem"], answer["missed"]), ("", ["Cy Wu"]))
        self.assertEqual({name: (person.get("photo"), person.get("sought")) for name, person in ctx.storage["people"]["people"].items()},
                         {"Ada Li": (None, {"photo": "2026-01-02"}), "Bo Xu": ("https://bo.example.org/xu.jpg", {"photo": "2026-01-02"}), "Cy Wu": (None, None)})

    def test_where_to_look(self):
        """Websites from ORCID, Google Scholar and Wikidata, and its picture. Pages that need an account are left out."""
        orcid, uid = "0000-0000-0000-0001", "AdaAdaAdaAda"
        web = Web(records=[(orcid, "Ada Li", [], "North Lab")], profiles={uid: profile("Ada Li", photo=False, site="https://www.linkedin.com/in/ada")},
                  entities=[entity("Ada Li", orcids=[orcid], scholar=uid, photo=["http://commons.example.org/Special:FilePath/Ada%20Li.jpg"], site=["https://group.github.io/"])])
        ctx, graph = Context(fetch_metadata=web.fetch), {"seen": {uid: {"name": "Ada Li", "by": []}}, "read": {}, "trails": {}}
        known = {"Ada Li": {"orcid": orcid, "scholar": uid, "about": "North Lab", "latest": {"id": "1", "title": "Light"}}}
        found = portraits.evidence(["Ada Li"], known, graph, server._web(ctx), "en", "2026-01-02")["Ada Li"]
        self.assertEqual(found, {"about": "North Lab", "papers": ["Light"], "sites": ["https://group.github.io/", f"https://{orcid}.example.org/?a=1&b=2"], "pictures": [
            {"url": "https://commons.example.org/Special:FilePath/Ada%20Li.jpg?width=256", "about": "a picture on Wikidata", "near": "Ada Li.jpg"}]})
        self.assertEqual((graph["read"], graph["seen"][uid]["photo"]), ({uid: "2026-01-02"}, False))
        # Where Google has none and nothing else turns up, the grey figure goes.
        person, _ = self.ask({}, known["Ada Li"], web={"profiles": web.profiles})
        self.assertEqual(person["photo"], "")
        # When Google refuses, it isn't asked again for the next one.
        scholar._asked.clear()
        web.down = "scholar.google.com"
        portraits.evidence(["Ada Li", "Bo Xu"], {"Ada Li": {"scholar": "A" * 12}, "Bo Xu": {"scholar": "B" * 12}}, graph, server._web(ctx), "en", "2026-01-02")
        self.assertEqual(len(scholar._asked), 1)

    def test_a_picture_or_page_the_reader_names(self):
        page = {self.SITE: b'Ada Li <img src="/img/portrait.jpg" alt="Ada Li">', self.FACE: self.PICTURE}
        known = {"state": "sure", "orcid": "0000-0000-0000-0001", "photo": ""}
        self.assertEqual(self.ask(page, known, link=self.FACE)[0], {**known, "photo": self.FACE, "sought": {"photo": "2026-01-02"}})
        self.assertEqual(self.ask(page, known, link=self.SITE)[0], {**known, "photo": self.FACE, "site": self.SITE, "sought": {"photo": "2026-01-02"}})
        self.assertEqual(self.ask(page, {"state": "check", "options": [{}]}, link=self.SITE)[0]["state"], "reader")
        # Without a picture there, the model doesn't put another website in its place.
        ai = Model({"people": [{"id": 0, "pages": ["https://other.edu/"]}]}, {"people": [{"id": 0, "picture": 0}]})
        page |= {"https://mine.edu/": b"Ada Li", "https://other.edu/": b'Ada Li <img src="/li.jpg">', "https://other.edu/li.jpg": self.PICTURE}
        self.assertEqual((self.ask(page, known, ai, link="https://mine.edu/")[0], ai.prompts), ({**known, "site": "https://mine.edu/", "sought": {"photo": "2026-01-02"}}, []))
        self.assertEqual(self.ask(page, {**known, "photo": self.FACE}, link="")[0], {**known, "sought": {"photo": "2026-01-02"}})
        for wrong in ("ada.example.org", "javascript:alert(1)", 5, "https://scholar.google.com/citations?view_op=search_authors", "https://www.linkedin.com/in/ada", "https://nowhere.example.org/"):
            with self.assertRaises(ValueError):
                self.ask(page, known, link=wrong)
        for names in ([], ["A", "B", "C", "D"]):
            with self.assertRaises(ValueError):
                server.photos(self.ctx, {"names": names})

    def test_a_photo_stays_with_the_same_person_only(self):
        photo = {"photo": self.FACE, "site": self.SITE}
        for before, after, stays in (({"orcid": "1"}, {"orcid": "1", "scholar": "2"}, True), ({"scholar": "2"}, {"orcid": "1", "scholar": "2"}, True), ({}, {"orcid": "1"}, True), ({"orcid": "1"}, {"orcid": "3"}, False), ({"orcid": "1"}, {}, False)):
            ctx = Context(storage={"people": {"dataVersion": 1, "people": {"Ada Li": {**before, **photo}}}})
            self.assertEqual(server._link(ctx, {"Ada Li": after})["Ada Li"], {**(photo if stays else {}), **after})

    def test_a_decision_model_chooses_by_number(self):
        sites = {"https://north.edu/li": b'Ada Li <img src="/hall.jpg" alt="The hall"> <a href="/li/about">About Ada Li</a> <a href="/news">News</a>',
                 "https://north.edu/li/about": b'Ada Li <img src="/f.jpg" alt="Dr Ada Li">', "https://north.edu/f.jpg": self.PICTURE}
        person = {"state": "sure", "by": "ai", "orcid": "0000-0000-0000-0001", "site": "https://north.edu/li", "options": [{"orcid": "0000-0000-0000-0001"}, {"about": "South"}]}
        model = TestIdentify.Decider([False, "0"], ["0"])
        ctx = Context(fetch_metadata=Web(sites=sites).fetch, ai=model, storage={"people": {"dataVersion": 1, "people": {"Ada Li": person}}})
        answer = server.photos(ctx, {"names": ["Ada Li"]})
        self.assertEqual({key: answer["people"]["Ada Li"][key] for key in ("photo", "site", "options")}, {"photo": "https://north.edu/f.jpg", "site": "https://north.edu/li", "options": person["options"]})
        (first, questions), (_, then) = model.asked
        self.assertIn("Ada Li", first)
        self.assertEqual([[(option["value"], option.get("description")) for option in question["choices"]] for question in questions], [
            [("0", "https://north.edu/hall.jpg \u00b7 The hall \u00b7 Ada Li [picture] About Ada Li News"), (False, "None of them")],
            [("0", "https://north.edu/li/about \u00b7 About Ada Li"), ("1", "https://north.edu/news \u00b7 News"), (False, "None of them, or a picture is the portrait")]])
        self.assertEqual([question["name"] for question in questions], ["picture 1", "link 1"])   # so that Gamma refuses answers in another order
        self.assertEqual([question["instructions"][:14] for question in then], ["Which picture "])   # the page has no links
        # A reader's page keeps the options beside the model's choice too.
        person, _ = self.ask(sites, person, link="https://north.edu/li/about")
        self.assertEqual((person["photo"], person["options"]), ("https://north.edu/f.jpg", [{"orcid": "0000-0000-0000-0001"}, {"about": "South"}]))
        # An interrupted decision still allows local matching on the person's name.
        for model, problem, alone in ((TestIdentify.Decider(), "The provider is busy.", False),
                                      (type("Refused", (TestIdentify.Decider,), {"Error": type("Error", (ValueError,), {"kind": "permission"})})(), "", True)):
            ctx = Context(fetch_metadata=Web(sites=sites).fetch, ai=model, storage={"people": {"dataVersion": 1, "people": {"Ada Li": {"state": "sure", "site": "https://north.edu/li/about"}}}})
            answer = server.photos(ctx, {"names": ["Ada Li"]})
            self.assertEqual((answer["problem"], answer["withoutModel"], len(model.asked)), (problem, alone, 1))
            self.assertEqual(ctx.storage["people"]["people"]["Ada Li"].get("photo"), "https://north.edu/f.jpg")


class TestQuestionsAboutPeople(unittest.TestCase):
    """What the decision model is asked about photos and names fits what Gamma takes, and every answer goes by its question's name."""

    def test_long_lists_of_pictures_and_links_are_cut_to_fit(self):
        """Three people with long pictures and links exceed the extension's request budget. Those that say most come first and stay."""
        writing = portraits.writing
        offers = {name: {"about": "North Lab", "pictures": [{"url": f"https://north.edu/{'p' * 280}{n}.jpg", "about": "a" * 150, "near": "n" * 200} for n in range(60)],
                         "links": [{"url": f"https://north.edu/{'l' * 280}{n}", "text": "t" * 100} for n in range(60)]} for name in ("Ada Li", "Bo Xu", "Cy Wu")}
        # Answers in another order, which Gamma refuses by the names, still go by name here.
        model = Decider(lambda text, question: {"type": "choice", "name": question["name"], "choice": "19" if question["name"] == "picture 2" else False})
        decide = model.decide
        model.decide = lambda text, questions: decide(text, questions)[::-1]
        self.assertEqual(writing.portraits(model, offers), {"Ada Li": (None, []), "Bo Xu": (19, []), "Cy Wu": (None, [])})
        (_, questions), = model.calls
        self.assertEqual([(question["name"], len(question["choices"])) for question in questions], [(f"{kind} {i}", 21) for i in (1, 2, 3) for kind in ("picture", "link")])

    def test_a_long_lookup_is_cut_to_fit(self):
        """The papers of each name are cut first, so that one request asks about all. Names whose options alone don't fit go in more requests."""
        writing, paper = portraits.writing, {"title": "t" * 300, "coauthors": ["c" * 60] * 8}
        answer = lambda text, question: {"type": "choice", "name": question["name"], "choice": "0"}
        names = {f"Name{n} Li": {"papers": [paper] * 20, "options": [{"name": f"Name{n} Li", "about": "a" * 200}] * 8} for n in range(10)}
        model = Decider(answer)
        self.assertEqual(writing.matches(model, names), dict.fromkeys(names, 0))
        (text, questions), = model.calls
        self.assertEqual(([question["name"] for question in questions], {len(one["papers"]) for one in json.loads(text.split("\n\n", 1)[1])}),
                         ([f"name {n}" for n in range(1, 11)], {10}))
        many = {f"Name{n} Li": {"papers": [paper], "options": [{"name": f"Name{n} Li", "about": f"{m} " + "a" * 300} for m in range(254)]} for n in range(4)}
        model = Decider(answer)
        self.assertEqual(writing.matches(model, many), dict.fromkeys(many, 0))
        self.assertEqual([[question["name"] for question in questions] for _, questions in model.calls], [["name 1"]] * 4)


class TestMatch(unittest.TestCase):
    """The background match of followed authors whom nobody looked up yet."""

    HUB, ADA, BO = "HubHubHubHub", "AdaAdaAdaAda", "0000-0000-0000-0001"

    def setUp(self):
        scholar._asked.clear()
        scholar._closed[0] = scholar._failed[0] = 0

    tearDown = setUp

    def web(self, **given):
        """Ada Li wrote ten papers with Hugo Hub, whose profile Wikidata knows and whose page lists hers. Bo Xu's ORCID record claims his."""
        papers = [(f"2601.{n:05}", ["Ada Li", "Hugo Hub"], "") for n in range(1, 11)] + [(f"2601.{n:05}", ["Bo Xu", "Zoe Yu"], f"10.1/{n}") for n in range(20, 28)]
        return Web(papers, [(self.BO, "Bo Xu", ["10.1/20"], "North Lab")], [entity("Hugo Hub", scholar=self.HUB)],
                   profiles={self.HUB: profile("Hugo Hub", ["Light"], [(self.ADA, "Ada M. Li", False)])}, **given)

    def context(self, web, known=None, **settings):
        ctx = Context(fetch_metadata=web.fetch, queued_by="refresh", settings={"authors": ["Ada Li", "Bo Xu", "Cy Wu", "Di Ma"], "matchDaily": True, **settings},
                      storage={"people": {"dataVersion": 1, "people": known or {}}})
        return ctx

    def test_only_when_the_reader_wants_it_daily(self):
        web = self.web()
        ctx = self.context(web, matchDaily=False)
        self.assertEqual(server.match(ctx, {}), {"looked": 0, "scholar": 0, "left": []})
        self.assertEqual((web.asked, ctx.updates), ([], []))
        # The reader can start it without the setting.
        ctx.queued_by = ""
        self.assertEqual(server.match(ctx, {})["looked"], 4)

    def test_new_names_are_looked_up_and_then_found_on_google_scholar(self):
        web = self.web()
        # Cy Wu was looked up and sought on Google Scholar, and Di Ma has no papers. A photo search left a mark on Ada Li.
        known = {"Ada Li": {"sought": {"photo": "2026-01-01"}}, "Cy Wu": {"state": "papers", "sought": {"scholar": "2026-01-01"}}, "Di Ma": {"state": "none"}}
        ctx = self.context(web, known)
        self.assertEqual(server.match(ctx, {}), {"looked": 2, "scholar": 1, "left": []})
        self.assertFalse([query for host, query in web.asked if host == "export.arxiv.org" and re.search('au:"(?:cy wu|di ma|wu|ma)"', query)])
        found = ctx.storage["people"]["people"]
        self.assertEqual((found["Ada Li"]["scholar"], found["Bo Xu"]["orcid"], found["Bo Xu"]["sought"]), (self.ADA, self.BO, {"scholar": "2026-01-02"}))
        self.assertEqual((found["Cy Wu"], found["Di Ma"]), (known["Cy Wu"], known["Di Ma"]))
        self.assertEqual(ctx.updates[0], (0, 2, "Matching authors"))
        self.assertIn((0, 2, "Finding Google Scholar profiles"), ctx.updates)
        self.assertNotIn("matching", ctx.storage)
        # Another run has nothing to do.
        asked = len(web.asked)
        self.assertEqual(server.match(ctx, {}), {"looked": 0, "scholar": 0, "left": []})
        self.assertEqual(len(web.asked), asked)

    def test_a_break_or_the_time_leaves_the_rest_for_the_next_run(self):
        web = self.web()
        fetch = web.fetch

        def refuse(url, **options):
            if url.startswith(scholar.PROFILE):
                raise status(url, 429)
            return fetch(url, **options)
        ctx = self.context(web, authors=["Ada Li"])
        ctx.fetch_metadata = refuse
        self.assertEqual(server.match(ctx, {}), {"looked": 1, "scholar": 0, "left": ["Ada Li"]})
        self.assertEqual((ctx.storage["people"]["people"]["Ada Li"]["state"], "matching" in ctx.storage), ("papers", False))
        # After eleven names the time is over. Who wasn't looked up is next time's.
        names = [f"Name{chr(65 + n)} Li" for n in range(11)]
        clock = iter(range(0, 10_000, 300))
        with patch("server.monotonic", lambda: next(clock)):
            answer = server.match(self.context(Web(), authors=names), {})
        self.assertEqual(answer, {"looked": 10, "scholar": 0, "left": names[10:]})

    def test_a_failure_keeps_no_marker(self):
        ctx = self.context(self.web(down="export.arxiv.org"), authors=["Ada Li"])
        with self.assertRaises(ValueError):
            server.match(ctx, {})
        self.assertEqual(ctx.storage, {"people": {"dataVersion": 1, "people": {}}})

    def test_one_name_keeps_nobody_waiting(self):
        identify, names = server._identify, [f"Name{chr(65 + n)} Li" for n in range(11)]

        def spoilt(*bad):
            def look(ctx, batch, *args, **options):
                if set(bad) & set(batch):
                    raise ValueError("ORCID gave no usable answer. Try again later.")
                return identify(ctx, batch, *args, **options)
            return patch.object(server, "_identify", look)
        # A name that spoils its batch goes on alone, and the others get through.
        with spoilt(names[0]):
            self.assertEqual(server.match(self.context(Web(), authors=names), {}), {"looked": 10, "scholar": 0, "left": names[:1]})
        # When two in a row fail alone, nobody answers, and the rest is the next run's.
        with spoilt(names[1], names[2]):
            self.assertEqual(server.match(self.context(Web(), authors=names), {}), {"looked": 1, "scholar": 0, "left": names[1:]})
        # Ada Li was looked up before, and her Google Scholar search follows all the same.
        ctx = self.context(self.web(), {"Ada Li": {"state": "papers"}}, authors=["Ada Li", "Bo Xu"])
        with spoilt("Bo Xu"):
            self.assertEqual(server.match(ctx, {}), {"looked": 0, "scholar": 1, "left": ["Bo Xu"]})
        self.assertEqual(ctx.storage["people"]["people"]["Ada Li"]["scholar"], self.ADA)

    def test_trouble_on_the_way_to_google_scholar_leaves_the_rest_for_the_next_run(self):
        trouble = patch.object(server, "_scholars", side_effect=ValueError("arXiv's search gave no answer. Try again in a minute."))
        ctx = self.context(self.web(), authors=["Ada Li", "Bo Xu"])
        with trouble:
            self.assertEqual(server.match(ctx, {}), {"looked": 2, "scholar": 0, "left": ["Ada Li", "Bo Xu"]})
        # Report the failure if nothing got through.
        with trouble, self.assertRaises(ValueError):
            server.match(ctx, {})
        self.assertNotIn("matching", ctx.storage)

    def test_without_arxiv_the_match_goes_on_and_leaves_the_rest(self):
        web = self.web()
        fetch, asked = web.fetch, []

        def busy(*names):
            def fetch_metadata(url, **options):
                query = parse_qs(urlsplit(url).query).get("search_query", [""])[0]
                if "export.arxiv.org" in url and any(f'"{name}"' in query for name in names):
                    asked.append(query)
                    raise status(url, 503, 60)
                return fetch(url, **options)
            return fetch_metadata
        # arXiv refuses the lookup of Bo Xu and Cy Wu. It is arXiv, not a name, so they don't go on one at a time.
        # Ada Li was looked up before, and her Google Scholar search follows.
        ctx = self.context(web, {"Ada Li": {"state": "papers"}}, authors=["Ada Li", "Bo Xu", "Cy Wu"])
        ctx.fetch_metadata = busy("bo xu")
        with patch.object(server, "sleep") as slept:
            self.assertEqual(server.match(ctx, {}), {"looked": 0, "scholar": 1, "left": ["Bo Xu", "Cy Wu"]})
        # In the background it waits as long as arXiv asks.
        self.assertEqual((len(asked), slept.call_count, "matching" in ctx.storage), (2, 60, False))
        self.assertEqual(sorted(ctx.storage["people"]["people"]), ["Ada Li"])
        # Report the failure if nothing gets through. Nobody is marked as sought.
        for authors, said in ((["Ada Li", "Bo Xu"], r"arXiv refused the request \(503\)\. Try again in a few minutes\."), (["Ada Li"], "arXiv didn't answer")):
            ctx = self.context(web, {"Ada Li": {"state": "papers"}}, authors=authors)
            ctx.fetch_metadata = busy("bo xu", "ada li")
            with patch.object(server, "sleep"), self.assertRaisesRegex(server.Unanswered, said):
                server.match(ctx, {})
            self.assertEqual((ctx.storage["people"]["people"], "matching" in ctx.storage), ({"Ada Li": {"state": "papers"}}, False))

    def test_a_stopped_match_never_leaves_a_marker(self):
        class Stopped(BaseException):   # Gamma's jobs.Cancelled
            pass
        web = self.web()
        ctx, stopped = self.context(web, authors=["Ada Li"]), [False]
        save, fetch = ctx.save, web.fetch

        def progress(*args):
            if stopped[0]:
                raise Stopped()

        def gamma_save(key, change):   # Gamma's ctx.save and fetch_metadata report progress first
            progress()
            return save(key, change)

        def gamma_fetch(url, **options):
            progress()
            stopped[0] = stopped[0] or "orcid.org" in url   # the reader presses Stop while ORCID answers
            return fetch(url, **options)
        ctx.progress, ctx.save, ctx.fetch_metadata = progress, gamma_save, gamma_fetch
        with self.assertRaises(Stopped):
            server.match(ctx, {})
        self.assertEqual(ctx.storage, {"people": {"dataVersion": 1, "people": {}}})

    def test_the_ai_model_settles_matches_in_the_background_too(self):
        ada, records = TestIdentify.common("Ada Li", 1, "0000-0000-0001")
        model = TestIdentify.Decider(["1"])
        ctx = self.context(Web(ada, records), authors=["Ada Li"], aiMatching=True)
        ctx.ai = model
        server.match(ctx, {})
        found = ctx.storage["people"]["people"]["Ada Li"]
        self.assertEqual((found["state"], found["by"], found["orcid"], len(found["options"]), len(model.asked)), ("sure", "ai", "0000-0000-0001-0002", 2, 1))
        # A Google Scholar profile found later keeps the options beside the model's choice.
        self.assertEqual(scholar._known("Ada Li", {**found, "partial": True}, self.ADA, {"name": "Ada Li"}),
                         {**{key: value for key, value in found.items() if key != "sought"}, "scholar": self.ADA})


class TestArxivTrouble(unittest.TestCase):
    """Gamma gives fetch errors a kind and for HTTP failures, a status and a retry interval."""

    def setUp(self):
        self.slept, self.progressed = [], [0]
        sleeping = patch.object(server, "sleep", self.slept.append)
        sleeping.start()
        self.addCleanup(sleeping.stop)

    def arxiv(self, *failures):
        """A context whose fetch fails with these, one after another, and then answers."""
        asked = []

        def fetch(url, **options):
            asked.append(url)
            if len(asked) > len(failures):
                return found(("2601.00001", "Light", ["Ada Li"]))
            raise failures[len(asked) - 1]
        return Context(fetch_metadata=fetch, progress=lambda: self.progressed.__setitem__(0, self.progressed[0] + 1)), asked

    def test_a_search_that_timed_out_is_asked_once_more(self):
        ctx, asked = self.arxiv(FetchError("Timed out.", "timeout"))
        papers, total, _ = server._search(ctx, search_query='au:"ada li"')
        self.assertEqual(([paper["id"] for paper in papers], total, len(asked)), (["2601.00001"], 1, 2))
        # Ten seconds, one at a time, so that Stop ends the wait.
        self.assertEqual((self.slept, self.progressed[0]), ([1] * server.PAUSE, server.PAUSE + 1))

    def test_what_happened_and_how_long_to_wait(self):
        url, later = "https://export.arxiv.org/api/query", " Try again in a few minutes."
        for cause, patience, waited, said, wait in (
                (status(url, 503, 5), server.PATIENCE, 5, "arXiv refused the request (503)." + later, 5),
                (status(url, 429, 90), server.PATIENCE, server.PAUSE, "arXiv refused the request (429)." + later, 90),
                (status(url, 429, 90), server.LATER, 90, "arXiv refused the request (429)." + later, 90),
                (status(url, 502), server.PATIENCE, server.PAUSE, "arXiv refused the request (502)." + later, 60),
                (FetchError("Timed out.", "timeout"), server.PATIENCE, server.PAUSE, "Timed out." + later, 60),
                (FetchError("Unreachable.", "unreachable"), server.PATIENCE, server.PAUSE, "Unreachable." + later, 60),
                (FetchError("Broken.", "broken"), server.PATIENCE, server.PAUSE, "Broken." + later, 60)):
            self.slept.clear()
            ctx, asked = self.arxiv(cause, cause)
            with self.assertRaises(server.Unanswered) as caught:
                server._search(ctx, patience, id_list="2601.00001")
            self.assertEqual((str(caught.exception), caught.exception.wait, caught.exception.__cause__, len(asked), len(self.slept)),
                             (said, wait, cause, 2, waited), cause)
        # The page gets it as the reason a lookup failed.
        ctx, asked = self.arxiv(*[status(url, 503)] * 2)
        with self.assertRaisesRegex(server.Unanswered, r"^arXiv refused the request \(503\)\. Try again in a few minutes\.$"):
            server.identify(ctx, {"names": ["Ada Li"]})
        self.assertEqual((len(asked), ctx.storage), (2, {}))

    def test_a_wrong_request_or_another_trouble_is_not_asked_again(self):
        url = "https://export.arxiv.org/api/query"
        ctx, asked = self.arxiv(status(url, 400))
        with self.assertRaises(ValueError) as caught:
            server._search(ctx, id_list="2601.00001")
        self.assertEqual((str(caught.exception), type(caught.exception), caught.exception.__cause__.status, len(asked), self.slept),
                         ("arXiv refused the request (400).", ValueError, 400, 1, []))
        # What isn't the network stays as Gamma said it. ``_works`` asks for fewer names when an answer is too large.
        for kind, problem in (("too_large", "Too large."), ("off", "Paper lookups are off."), ("invalid", "Invalid address.")):
            ctx, asked = self.arxiv(FetchError(problem, kind))
            with self.assertRaisesRegex(ValueError, "^" + re.escape(problem) + "$"):
                server._search(ctx, id_list="2601.00001")
            self.assertEqual((len(asked), self.slept), (1, []))
        # An empty answer is a failure that passes, but Gamma keeps it for a minute, so asking at once would get it again.
        ctx = Context(fetch_metadata=lambda url, **options: asked.append(url) or found(total=3))
        asked.clear()
        with self.assertRaises(server.Unanswered) as caught:
            server._search(ctx, id_list="2601.00001")
        self.assertEqual((caught.exception.wait, len(asked), self.slept), (60, 1, []))


if __name__ == "__main__":
    unittest.main()
