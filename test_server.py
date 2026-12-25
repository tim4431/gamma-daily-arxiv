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


class TestRecommendations(unittest.TestCase):
    def setUp(self):
        self.notices = []
        self.ctx = SimpleNamespace(
            now=datetime(2026, 1, 2, 9, tzinfo=timezone.utc), storage={}, scheduled=False,
            settings={"categories": ["quant-ph"]}, fetch_metadata=self.fetch,
            notify=lambda message, target: self.notices.append((message, target)))

    def fetch(self, url, **_options):
        # The request is identical for every combination of interests.
        self.assertEqual(url, "https://rss.arxiv.org/atom/quant-ph")
        return self.raw

    def refresh(self, *items):
        self.raw = feed(*items)
        server.refresh(self.ctx, {})
        return self.ctx.storage[self.ctx.now.date().isoformat()]["papers"]

    def mark(self, paper, **changes):
        return server.mark(self.ctx, {"paper": paper, **changes})

    def tomorrow(self):
        self.ctx.now = self.ctx.now.replace(day=self.ctx.now.day + 1)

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
        papers = self.refresh(*items)
        self.assertEqual(papers[0]["id"], "2601.00002")
        self.assertEqual({p["id"] for p in papers}, {"2601.00002", "2601.00003", "2601.00004"})
        discovery, = [p for p in papers if p["id"] == "2601.00003"]
        self.assertEqual(discovery["recommendation"]["source"], "followed")
        self.assertEqual(discovery["matches"], [])
        self.assertEqual(discovery["followed"], [])
        self.assertEqual(self.notices, [("3 new papers", "2026-01-03")])
        self.ctx.settings["authors"] = []
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00004"])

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

    def test_recent_history_is_bounded_by_mark_time_and_survives_expired_editions(self):
        paper, = self.refresh(entry("2601.00001", "Optical tweezers"))
        self.mark(paper, saved=True)
        del self.ctx.storage["2026-01-02"]
        self.tomorrow()
        for i in range(200):
            self.mark({**paper, "id": f"2512.{i:05}", "title": "Stellar dynamics"}, liked=True)
        candidate = entry("2601.00002", "Optical tweezers for imaging", "Ana Chen", summary="")
        self.ctx.settings["topics"] = ["lattice"]
        self.assertFalse(self.refresh(candidate))
        self.tomorrow()
        self.mark(paper, liked=True)
        self.assertEqual(self.refresh(candidate)[0]["recommendation"]["source"], "liked")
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
        self.assertEqual(self.notices[-1], ("1 new paper", "2026-01-02"))
        self.refresh()
        self.assertEqual(len(self.notices), 2)
        self.ctx.settings["personalized"] = False
        self.assertEqual([p["id"] for p in self.refresh(related, exact)], ["2601.00002"])
        self.ctx.settings["topics"] = []
        cold = self.refresh(related, exact)
        self.assertEqual([p["id"] for p in cold], ["2601.00002", "2601.00001"])
        self.assertFalse(any("recommendation" in p for p in cold))

    def test_discoveries_are_limited_even_when_direct_matches_fill_the_feed(self):
        seed, = self.refresh(entry("2601.00001", "Optical tweezers"))
        self.mark(seed, saved=True)
        self.tomorrow()
        self.ctx.settings["topics"] = ["lattice"]
        items = [entry(f"2601.{i:05}", "Optical tweezers for imaging", "Lee Kim") for i in range(2, 12)]
        items += [entry(f"2601.{i:05}", "Lattice review", "Li Yang") for i in range(12, 42)]
        result = self.refresh(*items)
        self.assertEqual(len(result), 25)
        self.assertEqual(sum(not p["matches"] for p in result), 5)
        self.assertEqual(self.ctx.storage["2026-01-03"]["matched"], 40)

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
        self.assertEqual([p["id"] for p in self.refresh(*items)], ["2601.00005"])

    def test_same_day_self_match_and_unknown_shelves_are_ignored(self):
        item = entry("2601.00001", "Optical tweezers")
        paper, = self.refresh(item)
        self.mark(paper, liked=True)
        self.ctx.storage["library/2601"]["papers"]["bad"] = {"saved": True}
        self.ctx.storage["library/2602"] = {"dataVersion": 2, "entries": []}
        self.assertEqual(self.refresh(item), [paper])
        self.ctx.settings.update(topics=["lattice"], libraryTitles=["OPTICAL TWEEZERS"])
        self.assertEqual(self.refresh(item), [])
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
        matched = {p["id"]: p["matches"] for p in self.refresh(*items)}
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
        paper, = self.refresh(*items)
        self.assertEqual(paper["id"], "2601.00004")
        self.assertEqual(paper["matches"], [])
        self.assertEqual(paper["recommendation"], {"source": "topic", "topic": "quantum error correction",
                                                    "terms": ["syndrome decoding"]})
        self.ctx.settings["topics"] = ["other topic"]
        self.assertFalse(self.refresh(*items))

    def test_mutes_cover_keyword_variants_and_block_learning_from_hidden_papers(self):
        self.ctx.settings.update(topics=["quantum error correction"], exclude=["ion traps"])
        items = [entry("2601.00001", "Ion-trap devices", summary="Quantum error correction (QEC)."),
                 entry("2601.00002", "New QEC architectures")]
        self.assertEqual(self.refresh(*items), [])
        self.ctx.settings["exclude"] = []
        self.assertEqual(len(self.refresh(*items)), 2)

    def test_context_must_be_specific_and_close_to_the_keyword(self):
        self.ctx.settings["topics"] = ["ion traps"]
        items = [
            entry("2601.00001", "Cooling", summary="Laser beams in ion traps. Background on optical clocks."),
            entry("2601.00002", "Confinement", summary="Ion traps need laser beams. We compare optical clocks."),
            entry("2601.00003", "Laser beams in astrophysics"),
            entry("2601.00004", "Optical clocks", summary="Laser beams are used here too.")]
        self.assertEqual({p["id"] for p in self.refresh(*items)}, {"2601.00001", "2601.00002"})

    def test_explicit_acronym_evidence_can_work_in_either_direction(self):
        self.ctx.settings["topics"] = ["quantum error correction"]
        definition = entry("2601.00001", "Devices", summary="Quantum error correction (QEC) improves storage.")
        abbreviated = entry("2601.00002", "High fidelity QEC")
        self.assertFalse(self.refresh(abbreviated))
        papers = self.refresh(definition, abbreviated, entry("2601.00003", "Unknown qec string"))
        self.assertEqual(len(papers), 2)
        self.assertEqual(next(p for p in papers if not p["matches"])["recommendation"]["terms"], ["QEC"])
        # A second, conflicting expansion disqualifies QEC as an inferred link.
        conflict = entry("2601.00004", "Quantum energy conversion (QEC)")
        self.assertEqual([p["id"] for p in self.refresh(definition, abbreviated, conflict)], ["2601.00001"])
        self.ctx.settings["topics"] = ["LLM"]
        papers = self.refresh(entry("2601.00005", "Pilot study", summary="Large language models (LLMs) for text."),
                              entry("2601.00006", "Evaluating a large language model"))
        self.assertEqual(len(papers), 2)
        self.assertEqual(next(p for p in papers if not p["matches"])["recommendation"]["topic"], "LLM")

    def test_keyword_discoveries_share_the_limit_and_leave_direct_matches_intact(self):
        self.ctx.settings["topics"] = ["quantum error correction"]
        items = [entry("2601.00001", "Introduction to quantum error correction (QEC)")]
        items += [entry(f"2601.{i:05}", f"QEC detectors {i}") for i in range(2, 12)]
        papers = self.refresh(*items)
        self.assertEqual(papers[0]["matches"], ["quantum error correction"])
        self.assertEqual(len(papers), 6)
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
        for bad in ({"personalized": 1}, {"libraryTitles": "titles"}, {"libraryTitles": [None]},
                    {"libraryTitles": ["a" * 401]}, {"libraryTitles": [str(n) for n in range(101)]}):
            with self.assertRaises(ValueError):
                server.validate(bad)


if __name__ == "__main__":
    unittest.main()
