"""Offline checks for the on-demand paper search."""

import copy
import unittest
from urllib.parse import parse_qs, urlsplit

import server
import similar
from test_server import Context, found


def card(number, title="Optical lattice clocks", **extra):
    return {"id": f"2512.{number:05}", "title": title, "abstract": "", "authors": ["Zoe Yu"],
            "authorCount": 1, "categories": ["quant-ph"], "followed": [], "matches": [], **extra}


class TestSimilar(unittest.TestCase):
    def test_local_lists_and_marks(self):
        seed = card(1)
        ctx = Context(settings={"topics": ["clocks"]})
        ctx.storage["2025-12-17"] = {"papers": [seed, card(2, "Optical lattice trapping"), card(3, "Plastic bags"),
                                               card(4, "Optical fibers"), card(5, "Optical lattice clocks abroad")]}
        ctx.storage["2025-12-19"] = {"papers": [card(5, "Optical lattice clocks at sea", summary="Old notes")]}
        server.mark(ctx, {"paper": card(5), "liked": True, "saved": True})
        server.mark(ctx, {"paper": card(6, "Lattice clocks in orbit"), "saved": True})
        before = copy.deepcopy(ctx.storage)

        response = similar.find(ctx, {"paper": seed, "date": "2025-12-17"})
        self.assertEqual(ctx.storage, before)
        self.assertTrue(response["canSearch"])
        self.assertFalse(response["online"])
        papers = response["papers"]
        self.assertCountEqual([paper["id"] for paper in papers], [card(i)["id"] for i in (2, 5, 6)])
        self.assertEqual(papers[0]["id"], card(5)["id"])
        self.assertEqual(papers[0]["title"], "Optical lattice clocks at sea")
        self.assertEqual(papers[0]["listed"], "2025-12-19")
        self.assertEqual(papers[0]["source"], "list")
        self.assertEqual(papers[0]["matches"], ["clocks"])
        self.assertTrue(papers[0]["liked"] and papers[0]["saved"])
        self.assertNotIn("summary", papers[0])
        library = next(paper for paper in papers if paper["source"] == "library")
        self.assertEqual(library["terms"], ["lattice clocks"])
        self.assertEqual(library["listed"], "")
        self.assertTrue(library["saved"])
        self.assertFalse(library["liked"])
        self.assertEqual(server._snapshot(library)["id"], card(6)["id"])

    def test_filters_dislikes_mutes_and_revisions(self):
        ctx = Context(settings={"exclude": ["polarization"], "personalized": False})
        ctx.storage["2025-12-17"] = {"papers": [card(2), card(3, abstract="Polarization effects."), card(4)]}
        ctx.storage["2025-12-19"] = {"papers": [card(4, revised=True), card(5, revised=True)]}
        server.mark(ctx, {"paper": card(2), "disliked": True, "saved": True})
        server.mark(ctx, {"paper": card(5), "liked": True})
        server.mark(ctx, {"paper": card(6, revised=True, version=4), "saved": True})

        def dates():
            return {paper["id"]: paper["listed"] for paper in similar.find(ctx, {"paper": card(1)})["papers"]}

        self.assertEqual(dates(), {card(4)["id"]: "2025-12-17"})
        ctx.settings["includeUpdates"] = True
        self.assertEqual(dates(), {card(4)["id"]: "2025-12-19", card(5)["id"]: "2025-12-19", card(6)["id"]: ""})
        marked = next(p for p in similar.find(ctx, {"paper": card(1)})["papers"] if p["id"] == card(6)["id"])
        self.assertEqual((marked["version"], marked["revised"]), (4, True))

    def test_only_eight_and_no_author_only_or_single_word_matches(self):
        ctx = Context(storage={"2025-12-17": {"papers": [card(n) for n in range(1, 21)]}})
        self.assertEqual(len(similar.find(ctx, {"paper": card(1)})["papers"]), 8)
        for title in ("Flying saucers", "Optical"):
            self.assertEqual(similar.find(ctx, {"paper": card(24, title)})["papers"], [])

    def test_online_adds_one_page_and_keeps_filters(self):
        requests = []

        def fetch(url, **options):
            requests.append(parse_qs(urlsplit(url).query))
            page = found(*[(card(n)["id"], "Optical lattice clocks", ["Yu"]) for n in (2, 1, 3, 4, 5, 7)])
            return page.replace(b'<category term="quant-ph"', b'<category term="cs.LG"', 1)

        ctx = Context(fetch_metadata=fetch, settings={"categories": ["quant-ph"], "authors": ["Zoe Yu"]})
        ctx.storage["2025-12-17"] = {"papers": [card(3), card(6), card(7, revised=True)]}
        server.mark(ctx, {"paper": card(4), "disliked": True})
        seed = card(1, abstract="Secret words")
        response = similar.find(ctx, {"paper": seed, "online": True})
        self.assertTrue(response["online"])
        self.assertEqual(len(requests), 1)
        query = requests[0]["search_query"][0]
        self.assertIn("cat:quant-ph", query)
        self.assertIn("ti:optical AND ti:lattice", query)
        self.assertNotIn("secret", query.lower())
        self.assertNotIn("zoe", query.lower())
        self.assertEqual(requests[0]["max_results"], ["100"])
        sources = {paper["id"]: paper["source"] for paper in response["papers"]}
        self.assertEqual(sources, {card(3)["id"]: "list", card(5)["id"]: "arxiv", card(6)["id"]: "list"})
        remote = next(paper for paper in response["papers"] if paper["source"] == "arxiv")
        self.assertEqual(remote["version"], 2)
        self.assertTrue({"updated", "comment", "journal", "doi"}.isdisjoint(remote))

    def test_validate_before_search_and_skip_empty_queries(self):
        ctx = Context()
        with self.assertRaises(ValueError):
            similar.find(ctx, {"paper": {"id": "bad"}, "online": True})
        with self.assertRaises(ValueError):
            similar.find(ctx, {"paper": card(1), "online": "true"})
        self.assertEqual(similar.find(ctx, {"paper": card(1, "A study of gravity"), "online": True}),
                         {"papers": [], "online": False, "canSearch": False})
