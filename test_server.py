"""Offline checks. Run with python -m unittest from the package root."""

import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

import server


def entry(key, title, names="Zoe Yu", kind="new", category="quant-ph", summary="Wave mechanics."):
    return f"""<entry>
        <id>oai:arXiv.org:{key}</id>
        <title>{title}</title><category term="{category}"/>
        <arxiv:announce_type>{kind}</arxiv:announce_type>
        <dc:creator>{names}</dc:creator>
        <summary>arXiv:{key} Announce Type: {kind}
Abstract: {summary}</summary>
    </entry>"""


def feed(*items):
    return f"""<feed xmlns="http://www.w3.org/2005/Atom"
      xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns:dc="http://purl.org/dc/elements/1.1/">
      <updated>2026-01-02T06:30:00+00:00</updated>{"".join(items)}</feed>""".encode()


class TestDailyArxiv(unittest.TestCase):
    def collect(self, raw, settings, seen=()):
        def fetch(url, cache_seconds, min_interval, rate_group):
            self.assertEqual(rate_group, "arxiv.org")
            self.assertEqual(url, "https://rss.arxiv.org/atom/cs.LG+quant-ph")
            self.assertGreaterEqual(min_interval, 3)
            self.assertGreater(cache_seconds, 0)
            return raw

        storage = {"2026-01-01": {"papers": [{"id": key} for key in seen]}}
        notices = []
        ctx = SimpleNamespace(settings={"categories": ["quant-ph", "cs.LG"], **settings},
                              fetch_metadata=fetch, now=datetime(2026, 1, 2), storage=storage, scheduled=True,
                              notify=lambda message, target: notices.append((message, target)))
        server.actions["refresh"](ctx, {})
        data = storage["2026-01-02"]
        if notices:
            self.assertEqual(notices[0][1], "2026-01-02")
        return {"data": data, "keys": [p["id"] for p in data["papers"]],
                "notification": notices[0][0] if notices else ""}

    def test_refresh_retention_and_manual_delivery(self):
        storage = {f"2026-01-{day:02d}": {"papers": []} for day in range(1, 31)}
        storage["other"] = {"untouched": True}
        dismissed = []
        raw = feed(entry("2601.12345", "Matter"))
        ctx = SimpleNamespace(settings={}, fetch_metadata=lambda *_args, **_opts: raw,
                              now=datetime(2026, 1, 31), storage=storage, scheduled=False, dismiss=dismissed.append)
        server.refresh(ctx, {})
        server.refresh(ctx, {})
        self.assertEqual(dismissed, ["2026-01-01"])
        self.assertIn("other", storage)
        self.assertEqual(len(storage["2026-01-31"]["papers"]), 1)
        ctx.now = datetime(2026, 2, 1)
        server.refresh(ctx, {})
        self.assertFalse(storage["2026-02-01"]["papers"])

    def test_a_later_announcement_keeps_the_papers_of_the_day(self):
        raw = feed(entry("2601.00001", "Morning"))
        ctx = SimpleNamespace(settings={"categories": ["quant-ph"]}, fetch_metadata=lambda *_args, **_opts: raw,
                              now=datetime(2026, 1, 2), storage={}, scheduled=False)
        keys = lambda: [paper["id"] for paper in ctx.storage["2026-01-02"]["papers"]]
        server.refresh(ctx, {})
        raw = feed(entry("2601.00002", "Evening"))
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00002", "2601.00001"])
        raw = feed()
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00002", "2601.00001"])
        self.assertEqual(ctx.storage["2026-01-02"]["matched"], 2)
        ctx.settings["exclude"] = ["evening"]
        server.refresh(ctx, {})
        self.assertEqual(keys(), ["2601.00001"])
        # Other categories start over.
        ctx.settings["categories"] = ["cs.LG"]
        server.refresh(ctx, {})
        self.assertEqual(keys(), [])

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
        self.assertEqual(result["keys"], ["2601.01001", "2601.01004", "2601.01002"])
        author, title, abstract = result["data"]["papers"]
        self.assertEqual(author["followed"], ["Tomás Levy"])
        self.assertEqual(title["matches"], ["AI", "quantum"])
        self.assertEqual(abstract["matches"], ["quantum"])
        initials = self.collect(raw, {"authors": ["E. Stone"]})
        self.assertEqual(initials["keys"], ["2601.01001"])

    def test_limit_only_marks_visible_papers_seen(self):
        raw = feed(*(entry(f"2601.{index:05}", "Light") for index in range(31)))
        first = self.collect(raw, {})
        self.assertEqual(first["data"]["matched"], 31)
        self.assertEqual(len(first["keys"]), 25)
        second = self.collect(raw, {}, first["keys"])
        self.assertEqual(len(second["keys"]), 6)

    def test_empty_feed_and_failure_are_distinct(self):
        self.assertEqual(self.collect(feed(), {})["data"]["papers"], [])
        for bad in (b"offline", b"<html/>", feed(entry("invalid", "Error"))):
            with self.assertRaises(ValueError):
                self.collect(bad, {})

    def test_likes_and_saves(self):
        paper = {"id": "2601.12345", "title": "Matter", "abstract": "Waves.", "authors": ["Zoe Yu"],
                 "authorCount": 1, "categories": ["quant-ph"], "followed": ["Zoe Yu"], "matches": []}
        ctx = SimpleNamespace(now=datetime(2026, 1, 2, 9, tzinfo=timezone.utc), storage={"2026-01-02": {"papers": []}})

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
        storage = {f"2026-01-{day:02d}": {"papers": []} for day in range(1, 31)}
        ctx = SimpleNamespace(settings={}, fetch_metadata=lambda *_args, **_opts: feed(), storage=storage,
                              now=datetime(2026, 1, 31), scheduled=False, dismiss=lambda _target: None)
        server.mark(ctx, {"paper": paper, "saved": True})
        server.refresh(ctx, {})
        self.assertNotIn("2026-01-01", storage)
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


if __name__ == "__main__":
    unittest.main()
