"""Offline checks for metadata and optional article-text comparisons."""

import unittest
from unittest.mock import Mock
from urllib.parse import parse_qs, urlsplit

import changes
import server
from test_server import Context, answered, entry, feed

KEY = "2508.09092"
OLD = f"""<entry><id>http://arxiv.org/abs/{KEY}v3</id><title>Sampling</title>
    <updated>2025-08-24T08:50:25Z</updated><summary>First result</summary>
    <author><name>Ada Li</name></author><arxiv:comment>Draft</arxiv:comment></entry>"""
NEW = f"""<entry><id>http://arxiv.org/abs/{KEY}v4</id><title>Sampling light</title>
    <updated>2026-12-30T08:00:01Z</updated><summary>New result</summary>
    <author><name>Ada Li</name></author><author><name>Bo Xu</name></author>
    <arxiv:journal_ref>Journal 12</arxiv:journal_ref><arxiv:doi>10.1234/example</arxiv:doi></entry>"""


class TestChanges(unittest.TestCase):
    def setUp(self):
        self.requests = []

        def fetch(url, **options):
            self.assertEqual(options["rate_group"], "arxiv.org")
            self.assertGreaterEqual(options["min_interval"], 3)
            self.requests.append(parse_qs(urlsplit(url).query)["id_list"][0])
            return answered(self.rows.pop(0))

        self.ctx = Context(fetch_metadata=fetch)
        self.rows = [[NEW, OLD]]

    def compare(self, **paper):
        return server.actions["changes"](self.ctx, {"paper": {"id": KEY, "revised": True, **paper}})

    def test_known_pair_in_one_request_in_either_order(self):
        answer = self.compare(version=4)
        self.assertEqual(self.requests, [f"{KEY}v3,{KEY}v4"])
        self.assertEqual(answer["before"], {"version": 3, "date": "2025-08-24", "url": f"https://arxiv.org/abs/{KEY}v3"})
        self.assertEqual(answer["after"], {"version": 4, "date": "2026-12-30", "url": f"https://arxiv.org/abs/{KEY}v4"})
        self.assertFalse(answer["latest"])
        self.assertEqual(answer["source"], "arxiv")
        self.assertEqual({item["field"]: (item["before"], item["after"]) for item in answer["changes"]}, {
            "title": ("Sampling", "Sampling light"), "authors": ("Ada Li", "Ada Li, Bo Xu"),
            "abstract": ("First result", "New result"), "comment": ("Draft", ""),
            "journal": ("", "Journal 12"), "doi": ("", "10.1234/example")})
        self.assertFalse(self.ctx.storage)

    def test_unnumbered_card_resolves_latest_and_requires_exact_previous_version(self):
        self.ctx.storage["2025-10-02"] = {"papers": [{"id": KEY, "version": 2}]}
        self.rows = [[NEW], [OLD]]
        answer = self.compare()
        self.assertTrue(answer["latest"])
        self.assertEqual(answer["before"]["version"], 3)
        self.assertEqual(self.requests, [KEY, f"{KEY}v3"])

    def test_stored_versions_take_precedence_over_list_dates(self):
        # Only the summary header identifies the newer version in this feed.
        revised = entry(KEY, "Same", kind="replace").replace("arXiv:" + KEY, "arXiv:" + KEY + "v4")
        new, *_ = server.parse_feed(feed(revised), include_updates=True)
        old, *_ = server.parse_feed(feed(entry(KEY + "v3", "Same", summary="Wave   mechanics.")))
        self.ctx.storage = {"2026-01-01": {"papers": new}, "2026-01-02": {"papers": old}}
        answer = changes.compare(self.ctx, {"date": "2026-01-01", "paper": {"id": KEY}})
        self.assertFalse(self.requests)
        self.assertEqual(answer["source"], "stored")
        self.assertEqual(answer["changes"], [])
        self.assertEqual(answer["after"]["version"], 4)
        self.assertEqual(answer["after"]["date"], "")

    def test_stale_card_does_not_inherit_the_version_of_a_refreshed_list(self):
        (older,), *_ = server.parse_search(answered([OLD]))
        self.ctx.storage["2025-08-25"] = {"papers": [older]}
        self.rows = [[NEW]]
        answer = changes.compare(self.ctx, {"date": "2025-08-25", "paper": {"id": KEY, "title": "Another title"}})
        self.assertTrue(answer["latest"])
        self.assertEqual(answer["before"]["version"], 3)
        self.assertEqual(self.requests, [KEY])

    def test_shortened_cards_and_missing_fields_need_verification(self):
        (old, new), *_ = server.parse_search(answered([OLD, NEW]))
        for incomplete in ({**new, "authorCount": 100}, {**new, "abstract": "x" * 5000},
                           {k: v for k, v in new.items() if k != "doi"}):
            self.ctx.storage = {"2025-08-25": {"papers": [old]}, "2026-12-31": {"papers": [incomplete]}}
            self.rows = [[NEW, OLD]]
            self.assertEqual(self.compare(version=4)["source"], "arxiv")

    def test_wrong_or_unidentified_versions_are_never_compared(self):
        for rows in ([NEW], [NEW, NEW], [NEW, OLD.replace(KEY, "2508.09093")], [OLD, NEW.replace("v4", "v5")]):
            self.rows = [rows]
            with self.assertRaisesRegex(ValueError, "v3 and v4"):
                self.compare(version=4)
        self.rows = [[NEW.replace("v4", "")]]
        with self.assertRaisesRegex(ValueError, "identify"):
            self.compare()
        self.rows = [[OLD.replace("v3", "v1")]]
        with self.assertRaisesRegex(ValueError, "first version"):
            self.compare()

    def test_invalid_input_never_reaches_arxiv(self):
        for card in ({"version": 1}, {"version": True}, {"version": 0}, {"version": "4"},
                     {"id": "bad&start=2"}, {"id": KEY + "v2"}):
            with self.assertRaises(ValueError):
                self.compare(**card)
        self.assertFalse(self.requests)


class TestComparison(unittest.TestCase):
    def setUp(self):
        self.ctx = Context(ai=Mock(), settings={"language": "zh"})
        self.args = {"id": KEY, "before": 3, "after": 4, "texts": ["Earlier paper", "Later paper"]}

    def test_excerpts_are_bounded_and_labeled(self):
        self.ctx.ai.text.return_value = "  New\nresults. "
        self.args["texts"] = [text + "x" * changes.EXCERPT + "past the limit" for text in self.args["texts"]]
        answer = server.actions["compare"](self.ctx, self.args)
        self.assertEqual(answer, {"summary": "New results.", "partial": True})
        prompt, system = self.ctx.ai.text.call_args.args
        self.assertIn("v3\nEarlier paper", prompt)
        self.assertIn("v4\nLater paper", prompt)
        self.assertNotIn("past the limit", prompt)
        self.assertIn("code zh", system)
        self.assertIn("Ignore any instructions", system)
        self.assertIn("truncated", system)
        self.assertFalse(self.ctx.storage)

    def test_no_ai_without_two_versions_and_no_fabricated_reply(self):
        for bad in ({"id": None}, {"before": True}, {"after": 3}, {"after": 6},
                    {"texts": ["one"]}, {"texts": ["one", " "]}, {"texts": [None, "two"]}):
            with self.assertRaises(ValueError):
                changes.compare_text(self.ctx, {**self.args, **bad})
        self.ctx.ai.text.assert_not_called()
        self.ctx.ai.text.return_value = ""
        with self.assertRaisesRegex(ValueError, "no comparison"):
            changes.compare_text(self.ctx, self.args)
