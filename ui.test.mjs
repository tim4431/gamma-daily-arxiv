// node --test : how texts from arXiv are drawn, and what an export holds.
import assert from "node:assert/strict";
import test from "node:test";
import DailyArxiv, { addWords, arxivNumber, collectData, comesOut, corresponding, covers, cslPapers, distinct, excerpt, explanation, follower, holdsFigure, keywords, libraryTitles, loadExport, lookUp, nextWeekday, orcidIn, plain, profileIn, profiles, quoted, readExport, same, schedulesFor, signers, standing, typeset } from "./ui.js";

const h = (type, props, ...children) => ({ type, props: { children: children.length > 1 ? children : children[0] } });
// Marks superscripts, subscripts and letters in a formula, e.g. ^{2} and /x/.
const show = (node) => {
  if (Array.isArray(node)) return node.map(show).join("");
  if (typeof node === "string") return node;
  const inner = show(node.props.children);
  return { sup: "^{" + inner + "}", sub: "_{" + inner + "}", i: "/" + inner + "/" }[node.type] ?? inner;
};
const drawn = (value) => show(typeset(h, value));

test("accents and dashes in running text", () => {
  assert.equal(plain(String.raw`Tom\'as M{\"u}ller, Fran\c{c}ois, Bj{\o}rn, {\L}ukasz, Mar\'{\i}a`), "Tomás Müller, François, Bjørn, Łukasz, María");
  assert.equal(plain("Bose--Einstein ``condensates'' --- again"), "Bose–Einstein “condensates” — again");
  assert.equal(plain(String.raw`\textit{In situ} imaging of 5\% \& more`), "In situ imaging of 5% & more");
});

test("common formulas become text", () => {
  assert.equal(drawn(String.raw`Loss below $10^{-3}$ at $T \leq 5\,\mu$K`), "Loss below 10^{−3} at /T/ ≤ 5 μK");
  assert.equal(drawn(String.raw`$^{87}$Rb in $\mathcal{O}(\sqrt{n})$ steps`), "^{87}Rb in O(√/n/) steps");
  assert.equal(drawn(String.raw`$|\psi\rangle = \frac{1}{2}|0\rangle$`), "|ψ⟩ = 1/2|0⟩");
  assert.equal(drawn(String.raw`$\hat{H}_{\rm eff}$ for $a, b \in [0,1]$`), "Ĥ_{eff} for /a/, /b/ ∈ [0,1]");
});

test("a formula on one line keeps its value", () => {
  assert.equal(drawn(String.raw`$1\frac{2}{3}$-approximation`), "1 2/3-approximation");
  assert.equal(drawn(String.raw`$b+\frac{2+2\sqrt{2}}{3}\sqrt{b}$`), "/b/ + ((2+2√2)/3)√/b/");
  assert.equal(drawn(String.raw`$\frac{a}{b}^2$ and $\frac{\rm S+N}{\rm N}$`), "(/a///b/)^{2} and (S+N)/N");
  assert.equal(drawn(String.raw`$\deg p \le d$ at 5{\deg}C`), "deg /p/ ≤ /d/ at 5°C");
  // One accent can't cover several letters, and a root can't show its index.
  for (const raw of [String.raw`$\overline{x+y}$`, String.raw`$\sqrt[3]{a+b}$`, String.raw`$\textcolor{red}{x}$`]) assert.equal(drawn(raw), raw);
});

test("anything else stays as its author wrote it", () => {
  assert.equal(drawn(String.raw`Uses $\CP$ and $\begin{matrix}a\end{matrix}$ here`), String.raw`Uses $\CP$ and $\begin{matrix}a\end{matrix}$ here`);
  assert.equal(drawn("An unclosed $x^{2 stays"), "An unclosed $x^{2 stays");
  assert.equal(drawn("It costs $5 and $10 now"), "It costs $5 and $10 now");
  assert.equal(drawn(String.raw`It costs \$5 and \$10 now`), "It costs $5 and $10 now");
});

test("an excerpt never ends inside a formula", () => {
  const value = "word ".repeat(40) + "energy $E = m c^2 + a + b + c + d + e + f + g + h$ " + "word ".repeat(40);
  const short = excerpt(value);
  assert.ok(short.length < value.length && short.endsWith("energy"));
  assert.equal(excerpt("A short abstract."), "A short abstract.");
  assert.ok(excerpt(String.raw`Under \$500 of compute. ` + "word ".repeat(80)).length > 200);
});

test("a late keyword stays visible in the collapsed abstract", () => {
  const context = "We use optical tweezers to position individual atoms.";
  const abstract = "Background. ".repeat(40) + context + " Results.".repeat(40);
  const preview = excerpt(abstract, 230, abstract.indexOf("optical"));
  assert.ok(preview.startsWith("… " + context));
  assert.ok(preview.length < 240);
  const math = "Background ".repeat(35) + "$" + "x + ".repeat(40) + "y$ " + context;
  const late = excerpt(math, 230, math.indexOf("optical"));
  assert.equal(late, "… " + context);
  assert.equal(excerpt(abstract, 230, 9000), excerpt(abstract));
});

test("library import keeps every unique title from CSL JSON", () => {
  assert.deepEqual(libraryTitles([{ title: "  Light,   waves  ", note: "Private", DOI: "example" },
    { title: "Light, waves" }, { title: "Entanglement" }, null, {}, { title: 5 }, { title: "  " },
    { title: "x".repeat(900) }]), ["Light, waves", "Entanglement", "x".repeat(900)]);
  assert.deepEqual(libraryTitles({ title: "An object" }), []);
  assert.equal(libraryTitles(Array.from({ length: 3000 }, (_, i) => ({ title: "光".repeat(300) + i }))).length, 3000);
});

test("recommendation explanations identify the signal and shared words or author in both languages", () => {
  const en = (english) => english, zh = (_, chinese) => chinese;
  assert.equal(explanation(en, { source: "liked", terms: ["optical tweezers"] }), "Similar to a paper you liked · optical tweezers");
  assert.equal(explanation(en, { source: "saved", author: String.raw`Ren\'e Ross` }), "René Ross also wrote a paper you saved");
  assert.equal(explanation(zh, { source: "library", terms: ["light", "waves"] }), "与文库中的标题相似 · light · waves");
  assert.equal(explanation(zh, { source: "followed", terms: ["imaging"] }), "与你关注的作者的论文相似 · imaging");
  const topic = { source: "topic", topic: "quantum error correction", terms: ["syndrome decoding"] };
  assert.equal(explanation(en, topic), "Related to “quantum error correction” · syndrome decoding");
  assert.equal(explanation(zh, topic), "与「quantum error correction」相关 · syndrome decoding");
  assert.equal(explanation(en, { source: "ai" }), "Your AI model rates it close to what you follow and read");
  assert.equal(explanation(zh, { source: "ai" }), "你的 AI 模型认为它与你的关注和阅读密切相关");
  assert.equal(explanation(en, { source: "ai", topic: "ions" }), "Your AI model relates it to “ions”");
  assert.equal(explanation(zh, { source: "ai", topic: "ions" }), "你的 AI 模型认为它与「ions」相关");
});

test("matching follows refresh on the server, including after loading an older export with two schedules", async () => {
  assert.deepEqual(schedulesFor("08:05"), { refresh: "5 8 * * *" });
  assert.deepEqual(schedulesFor("23:59"), { refresh: "59 23 * * *" });
  assert.deepEqual(schedulesFor(""), {});
  const configured = [];
  const gamma = { getState: async () => ({ settings: {} }), storage: { get: async () => undefined }, configure: async (value) => configured.push(value), backend: { call: async () => [] } };
  const preferences = { categories: ["quant-ph"], authors: [], topics: [], matchDaily: true, includeUpdates: true, zone: "UTC" };
  for (const schedules of [{ refresh: "59 23 * * *", match: "0 0 * * *" }, { match: "0 0 * * *" }]) {
    await loadExport(gamma, readExport(JSON.stringify({ format: "daily-arxiv-export", formatVersion: 2, papers: [], preferences: { ...preferences, schedules } })), false, "en");
  }
  assert.deepEqual(configured.map(({ schedules }) => schedules), [{ refresh: "59 23 * * *" }, {}]);
  assert.equal(configured[0].settings.matchDaily, true);
  assert.equal(configured[0].settings.includeUpdates, true);
});

test("the export holds the choices of the reader and nothing arXiv has", async () => {
  const paper = { id: "2612.00001", title: "Kept", abstract: "Long", authors: ["Ada Li"], summary: "Short", liked: "2026-12-24T08:00:00+00:00", saved: "" };
  const values = { "2026-12-24": { papers: [{ id: "2612.00002", title: "New" }], scanned: 3, matched: 1 }, "library/2612": { dataVersion: 1, papers: { [paper.id]: paper } } };
  const gamma = {
    getState: async () => ({ settings: { categories: ["quant-ph"], authors: ["Ada Li"], includeUpdates: true, libraryTitles: ["Mine"], language: "zh" }, zone: "UTC", schedules: { refresh: "0 8 * * *" } }),
    storage: { list: async () => Object.keys(values).map((key) => ({ key, updated: "now" })), get: async (key) => values[key] },
  };
  const { exported, ...data } = await collectData(gamma);
  assert.ok(Date.parse(exported));
  assert.deepEqual(data, {
    format: "daily-arxiv-export", formatVersion: 2,
    preferences: { categories: ["quant-ph"], authors: ["Ada Li"], includeUpdates: true, zone: "UTC", schedules: { refresh: "0 8 * * *" } },
    papers: [{ id: "2612.00001", title: "Kept", liked: "2026-12-24T08:00:00+00:00" }],
  });
  const ada = { scholar: "AbCdEfGhIjKl", orcid: "0000-0002-1825-0097", name: "Ada M. Li", about: "Lab", names: ["Adaline Li"] };
  values.people = { dataVersion: 1, people: { "Ada Li": { ...ada, state: "sure", latest: { id: "2612.00001", title: "Kept" } }, "Bo Yu": { scholar: "AbCdEfGhIjKl" },
    "Cy Wu": { state: "check", options: [ada] }, "Di Xu": { state: "none" }, "Ed Ma": { state: "reader" },
    "Fay Hu": { ...ada, state: "sure", by: "ai", options: [ada] }, "Gus Ng": { state: "papers", site: "https://guess.example.edu/gus" } } };
  // Only who somebody is, not what is still open. What the AI model chose or found would come back as the reader's choice.
  assert.deepEqual(JSON.parse(JSON.stringify((await collectData(gamma)).people)), { "Ada Li": ada, "Bo Yu": { scholar: "AbCdEfGhIjKl" } });
  values.people.dataVersion = 2;
  await assert.rejects(collectData(gamma), /newer Daily arXiv/);
  values.people.dataVersion = 1;
  values["library/2612"].dataVersion = 2;
  await assert.rejects(collectData(gamma), /newer Daily arXiv/);
});

test("a file loads in parts, the first format too, and replaces the preferences last", async () => {
  const calls = [];
  const gamma = { getState: async () => ({ settings: {} }), storage: { get: async () => ({ dataVersion: 1, titles: ["Kept"] }) }, configure: async (value) => calls.push(["configure", value]),
    backend: { call: async (name, { papers, settings }) => { calls.push([name, papers.length, papers[0], settings]); return papers.slice(99).map(({ id }) => id); } } };
  const papers = Array.from({ length: 150 }, (_, i) => ({ id: "2601." + String(i).padStart(5, "0"), title: "T", abstract: "Not sent", liked: "", saved: "2026-01-02T08:00:00Z" }));
  const data = { format: "daily-arxiv-export", formatVersion: 1, papers, lists: [{ date: "2026-01-02", papers: [] }],
    preferences: { categories: ["quant-ph"], authors: ["Ada Li"], topics: [], language: "en", zone: "UTC", schedules: { refresh: "0 8 * * *", other: "1 1 * * *" } } };
  const found = readExport(JSON.stringify(data));
  assert.deepEqual(await loadExport(gamma, found, true, "zh"), ["2601.00099"]);
  const sent = ({ id, liked, saved }) => ({ id, liked, saved });
  const settings = { categories: ["quant-ph"], authors: ["Ada Li"], topics: [], language: "zh" };
  const configure = ["configure", { settings, zone: "UTC", schedules: { refresh: "0 8 * * *" } }];
  assert.deepEqual(calls, [["restore", 100, sent(papers[0]), settings], ["restore", 50, sent(papers[100]), settings], configure]);
  calls.length = 0;
  assert.deepEqual(await loadExport(gamma, found, false, "zh"), []);
  assert.deepEqual(calls, [configure]);
  const { lists, ...current } = { ...data, formatVersion: 2 };
  assert.equal(readExport(JSON.stringify(current)).papers.length, 150);
  calls.length = 0;
  gamma.backend.call = async (name, args) => { calls.push([name, args]); return []; };
  const people = { "Ada Li": "https://scholar.google.com/citations?user=AbCdEfGhIjKl", "Bo Yu": null, "Mei Yu": "none" };
  await loadExport(gamma, readExport(JSON.stringify({ ...data, papers: papers.slice(0, 1), profiles: people })), true, "zh");
  assert.deepEqual(calls.map(([name]) => name), ["link", "restore", "configure"], "what can be refused comes before the papers");
  const person = (more) => ({ scholar: "", orcid: "", name: "", about: "", names: [], ...more });
  assert.deepEqual(calls[0][1], { people: { "Ada Li": "AbCdEfGhIjKl" } }, "nobody looked for other names yet");
  // The profile joins what is known here. It takes the place of another one, and changes nothing that is the same.
  const kept = { orcid: "0000-0002-1825-0097", names: ["Adaline Li"], state: "sure" };
  gamma.storage.get = async (key) => key === "people" ? { dataVersion: 1, people: { "Ada Li": kept, "Bo Yu": { ...kept, scholar: "BBBBBBBBBBBJ" }, "Cy Wu": { ...kept, scholar: "CCCCCCCCCCCJ" } } } : { dataVersion: 1, titles: ["Kept"] };
  calls.length = 0;
  await loadExport(gamma, readExport(JSON.stringify({ ...data, profiles: { "Ada Li": "AbCdEfGhIjKl", "Bo Yu": "AbCdEfGhIjKl", "Cy Wu": "CCCCCCCCCCCJ" } })), false, "zh");
  assert.deepEqual(calls[0], ["link", { people: { "Ada Li": { ...kept, scholar: "AbCdEfGhIjKl" }, "Bo Yu": "AbCdEfGhIjKl" } }]);
  const file = readExport(JSON.stringify({ ...current, people: { "Ada Li": { orcid: "0000-0002-1825-0097", names: ["Adaline Li", 5], about: "Lab" }, "Bo Yu": { orcid: "1" }, "Cy Wu": null, " ": { names: ["Cy"] }, "Di Ma": { site: "https://ma.edu/", photo: "javascript:alert(1)" }, "Ed Fu": { scholar: "AbCdEfGhIjKl", photo: "" } } }));
  assert.deepEqual(file.people, { "Ada Li": person({ orcid: "0000-0002-1825-0097", names: ["Adaline Li"], about: "Lab" }), "Di Ma": person({ site: "https://ma.edu/" }), "Ed Fu": person({ scholar: "AbCdEfGhIjKl", photo: "" }) });
  // The name and photo from a Google Scholar profile come along, for somebody known with it too.
  calls.length = 0;
  await loadExport(gamma, readExport(JSON.stringify({ ...current, people: { "Bo Yu": { scholar: "BBBBBBBBBBBJ", name: "Bo Yu", about: "Lab", photo: "https://bo.edu/b.jpg" }, "Di Ma": { site: "https://ma.edu/" }, "Ed Fu": { scholar: "AbCdEfGhIjKl", photo: "" } } })), false, "zh");
  assert.deepEqual(calls[0], ["link", { people: { "Bo Yu": { ...kept, scholar: "BBBBBBBBBBBJ", name: "Bo Yu", about: "Lab", photo: "https://bo.edu/b.jpg" }, "Di Ma": person({ site: "https://ma.edu/" }), "Ed Fu": person({ scholar: "AbCdEfGhIjKl", photo: "" }) } }]);
  // Titles that version 0.6 kept among the settings make room there.
  calls.length = 0;
  gamma.getState = async () => ({ settings: { libraryTitles: ["Mine"] } });
  await loadExport(gamma, found, false, "zh");
  assert.deepEqual(calls, [["titles", { titles: ["Mine", "Kept"] }], configure]);
  const damaged = JSON.stringify({ ...current, preferences: { ...data.preferences, authors: null } });
  for (const bad of ["{", "[]", '{"format":"other"}', damaged]) assert.throws(() => readExport(bad), /Daily arXiv exported/);
  assert.throws(() => readExport(JSON.stringify({ ...data, formatVersion: 3 })), /newer Daily arXiv/);
});

test("a disliked paper round-trips with its independent save and no copied abstract", async () => {
  const disliked = "2026-12-22T01:23:45Z", saved = "2026-12-21T01:23:45Z", id = "2612.12345";
  const entry = { id, title: "Light", abstract: "Omitted", liked: "", disliked, saved };
  const calls = [];
  const gamma = kept({ "library/2612": { dataVersion: 1, papers: { [id]: entry } } }, {
    getState: async () => reader(), configure: async () => {}, backend: { call: async (action, { papers }) => { calls.push([action, papers]); return []; } },
  });
  const data = readExport(JSON.stringify(await collectData(gamma)));
  assert.deepEqual(data.papers, [{ id, title: "Light", disliked, saved }]);
  await loadExport(gamma, data, true, "en");
  assert.deepEqual(calls, [["restore", [{ id, liked: undefined, disliked, saved }]]]);
  entry.dislikeReason = "already_read";
  const updated = readExport(JSON.stringify(await collectData(gamma)));
  assert.equal(updated.papers[0].dislikeReason, "already_read");
  await loadExport(gamma, updated, true, "zh");
  assert.deepEqual(calls.at(-1), ["restore", [{ id, liked: undefined, disliked, saved, dislikeReason: "already_read" }]]);
});

test("the chat gets a paper with the id its assistant reads it by", () => {
  assert.equal(quoted({ id: "2612.00001", title: "Light", authors: ["Ada Li", "Bo Chen"], authorCount: 40, abstract: "It $x$." }),
    "**Light**\n\nAda Li, Bo Chen (40 authors) · [arXiv:2612.00001](https://arxiv.org/abs/2612.00001)\n\nIt $x$.");
});

test("the day before and after skip the weekend", () => {
  assert.equal(nextWeekday("2026-01-05", -1), "2026-01-02");
  assert.equal(nextWeekday("2026-01-02", 1), "2026-01-05");
  assert.equal(nextWeekday("2026-01-04", -1), "2026-01-02");
  assert.equal(nextWeekday("2026-03-01", -1), "2026-02-27");
});

test("names match as on the server", () => {
  for (const [followed, name, expected] of [["Jian-Wei Pan", "Jianwei Pan", true], ["Eric Y. Ma", "Eric Ma", true], ["J. W. Pan", "Jian-Wei Pan", true],
    ["Eric Ma", "Eric Y. Ma", true], ["Eric Ma", "Emma Ma", false], ["E. Y. Ma", "Ma", false], ["Pan", "Jian-Wei Pan", true], [String.raw`Tom\'as Levy`, "T. Levy", true],
    ["Tomaž Prosen", String.raw`Toma\v{z} Prosen`, true], ["Piotr Sołtan", String.raw`P. So{\l}tan`, true], ["Mustafa Gündoğan", String.raw`Mustafa G\"{u}ndo\u gan`, true],
    ["Ada Li (Some Lab)", "Ada Li", true], ["(Some Lab)", "Ada Lab", false]]) {
    assert.equal(same(name)(followed), expected, followed + " / " + name);
    assert.equal(follower(["Ada Pan", followed])(name), expected ? followed : undefined);
  }
});

test("reading a page stops after its first whole figure", () => {
  const table = '<figure class="ltx_table" id="T1"><img class="ltx_graphics" src="t.png"/></figure>';
  const open = '<figure class="ltx_figure" id="F1"><figure class="ltx_figure ltx_figure_panel"><img class="ltx_graphics" src="a.png"/></figure>';
  assert.equal(holdsFigure(table), false);
  assert.equal(holdsFigure(table + open), false);
  assert.equal(holdsFigure('<figure class="ltx_figure"><svg></svg></figure>'), false);
  assert.equal(holdsFigure(table + open + "<figcaption>Light</figcaption></figure>"), true);
});

test("a list of names splits at any comma, line or tab and keeps each once", () => {
  assert.deepEqual(addWords(["Jun Ye"], " Ada  Li,jun ye，Mei Yu;Leo Diaz\n\tAna Chen、, "), ["Jun Ye", "Ada Li", "Mei Yu", "Leo Diaz", "Ana Chen"]);
  assert.deepEqual(addWords(["Jun Ye"], " , "), ["Jun Ye"]);
  assert.deepEqual(addWords(["Vladan Vuletić"], "vladan vuletic, Vladan Vuletic\u0301"), ["Vladan Vuletić"], "with or without the accent");
});

test("an arXiv number is read from ids, links, DOIs and file names, without its version", () => {
  for (const value of ["2601.12345", "arXiv:2601.12345v2", "https://arxiv.org/pdf/2601.12345v3.pdf", "http://www.arxiv.org/html/2601.12345", "10.48550/arXiv.2601.12345"]) assert.equal(arxivNumber(value), "2601.12345", value);
  assert.equal(arxivNumber("", undefined, "https://arxiv.org/abs/math.GT/0309136v1"), "math/0309136");
  assert.equal(arxivNumber("quant-ph/0101012"), "quant-ph/0101012");
  assert.equal(arxivNumber("arXiv:1412.1234"), "1412.1234");
  for (const value of ["10.1103/PhysRevLett.121.123603", "https://example.org/2601.12345", "2601.123456", "2613.12345", "2023.0415", "", null, 2601.12345]) assert.equal(arxivNumber(value), "", String(value));
});

test("a bibliography file gives papers with the names, DOI and number of its records", () => {
  const papers = cslPapers([
    { title: "Cold <i>atoms</i>", author: [{ given: "Ada", family: "Li" }, { given: "Jan", "non-dropping-particle": "van", family: "Berg" }, { literal: "The Team" }, null], issued: { "date-parts": [[2024, 1]] }, DOI: "https://doi.org/10.1/x" },
    { title: " " }, null, { title: "Preprint", number: "arXiv:2601.00002" }, { title: "2601.00003v2.pdf" }, { title: "Cold_atoms.PDF" }, { title: "2023.0415.pdf" },
  ]);
  assert.deepEqual(papers[0], { key: "file:0", title: "Cold atoms", letters: "coldatoms", authors: ["Ada Li", "Jan van Berg", "The Team"], year: "2024", doi: "10.1/x", arxiv: "", place: "" });
  assert.deepEqual(papers.slice(1).map(({ title, arxiv }) => [title, arxiv]), [["Preprint", "2601.00002"], ["2601.00003v2", "2601.00003"], ["Cold_atoms", ""], ["2023.0415", ""]]);
  assert.equal(papers[3].letters, papers[0].letters);
  assert.equal(cslPapers([{ title: "Cold atoms (II)" }])[0].letters, "coldatomsii", "brackets count in a title");
  assert.deepEqual(cslPapers({ title: "Not a list" }), []);
});

test("papers with a number are looked up together, the others and wrong numbers in small searches", async () => {
  const paper = (key, arxiv) => ({ key, title: key + " title", authors: [], doi: "", arxiv });
  const papers = [...Array.from({ length: 60 }, (_, i) => paper("n" + i, "2601." + String(i).padStart(5, "0"))), ...Array.from({ length: 11 }, (_, i) => paper("t" + i, ""))];
  const asked = [], told = new Map();
  await lookUp(papers, async (batch) => {
    asked.push([batch.length, batch.filter(({ arxiv }) => arxiv).length]);
    return Object.fromEntries(batch.filter(({ key }) => key !== "n3").map(({ key }) => [key, { paper: key }]));
  }, (found) => { found.forEach(([{ key }, pair]) => { assert.ok(!told.has(key)); told.set(key, pair); }); return true; });
  assert.deepEqual(asked, [[50, 50], [10, 10], [10, 0], [2, 0]]);
  assert.equal(told.size, 71);
  assert.equal(told.get("n3"), null);
  asked.length = 0;
  await lookUp(papers, async (batch) => { asked.push(batch.length); return {}; }, () => false);
  assert.deepEqual(asked, [50], "a closed screen asks no more");
  await lookUp([{ ...paper("2601.00001.pdf", "2601.00001"), title: "2601.00001v2" }], async ([{ title }]) => { assert.equal(title, ""); return {}; }, () => false);
});

test("a profile is read from its link, and its photo never goes to a mere namesake", () => {
  assert.equal(profileIn("https://scholar.google.com/citations?hl=en&user=AbCd-fGh_jKl&view_op=list_works"), "AbCd-fGh_jKl");
  assert.equal(profileIn(" AbCd-fGh_jKl "), "AbCd-fGh_jKl");
  for (const value of ["", "https://scholar.google.com/citations?user=short", "https://scholar.google.com/citations?user=AbCdEfGhIjKlM", "Ada Lovelace"]) assert.equal(profileIn(value), "", value);
  const { linked, photo } = profiles({ "Ada M. Li": { scholar: "ada", names: ["Adaline Li"] }, "J. Ye": { site: "https://ye.edu/", photo: "https://ye.edu/ye.jpg" }, "Cy Wu": { state: "check", options: [{ scholar: "wu" }] }, "Di Ma": { scholar: "ma", photo: "" } });
  const found = ["Ada M. Li", "Ada Li", "Adaline Li", "J. Ye", "Jun Ye", "A. Li", "Bo Li", "Cy Wu", "Di Ma", "constructor"], ada = "https://scholar.google.com/citations?user=ada";
  assert.deepEqual(found.map(linked), [ada, ada, ada, "https://ye.edu/", "", "", "", "", "https://scholar.google.com/citations?user=ma", ""]);
  // Google has a grey figure for those without a photo. An empty one keeps the initials.
  const face = "https://scholar.googleusercontent.com/citations?view_op=medium_photo&user=ada";
  assert.deepEqual(found.map(photo), [face, face, face, "https://ye.edu/ye.jpg", "", "", "", "", "", ""]);
  for (const value of ["0000-0002-1825-009X", " https://orcid.org/0000-0002-1825-009x ", "orcid.org/0000-0002-1825-009X/"]) assert.equal(orcidIn(value), "0000-0002-1825-009X", value);
  for (const value of ["", "0000-0002-1825", "https://example.org/0000-0002-1825-0097", "Ada Li"]) assert.equal(orcidIn(value), "", value);
});

test("a name is new, to check, known, missing or left alone", () => {
  assert.deepEqual([undefined, { state: "check", options: [{}] }, { state: "sure", orcid: "1" }, { scholar: "2" }, { scholar: "2", state: "reader" }, { state: "papers" }, { state: "none" }, { state: "reader" }].map(standing),
    ["new", "check", "known", "new", "known", "missing", "missing", "alone"]);
});

test("an author in two spellings is one, as on the server", () => {
  assert.deepEqual(distinct(["Jian-Wei Pan", "Jianwei Pan", "Sergio Boixo (Google)", "Sergio Boixo", "Vladan Vuletić", "Vladan Vuletic", "A. Li", "Ada Li", "李雷", "?"]),
    ["Jian-Wei Pan", "Sergio Boixo (Google)", "Vladan Vuletić", "A. Li", "Ada Li", "李雷", "?"]);
  const find = follower(["Eva Weiss", "Karl Strauß"]);
  assert.deepEqual([String.raw`Eva Wei{\ss}`, "Eva Weiß", "K. Strauss", "Eva Weis"].map(find), ["Eva Weiss", "Eva Weiss", "Karl Strauß", undefined]);
});

test("a followed person counts under every name they sign with", () => {
  const find = follower(["Chris Monroe", "Ada Li"], { "Chris Monroe": { names: ["Christopher Monroe"] } });
  assert.deepEqual(["Christopher R. Monroe", "Chris Monroe", "Ada Li", "Cy Monroe"].map(find), ["Chris Monroe", "Chris Monroe", "Ada Li", undefined]);
});

test("keywords match as on the server", () => {
  const found = (topics, title, abstract = "", variants = true) => keywords(topics, variants)({ title, abstract });
  for (const [topic, text, expected] of [["optical tweezers", "An Optical-tweezer array", true], ["optical tweezers", "Optical–tweezers", true], ["AI", "Pairing", false], ["AI", "AI for all", true], ["AI", "AIs", false],
    ["LLMs", "An LLM", true], ["C++", "in C++.", true], ["C++", "in C", false], ["physics", "a physic model", false], ["U(1)", "with u(1) symmetry", true], ["Schrödinger cat", "Schrodinger cats", true], ["gas", "gases", false],
    ["qubit", "qubits", true], ["cavity_qed", "cavity_qed", true], ["Rydberg atom", "rydberg  atoms", false]]) {
    assert.deepEqual(found([topic], text), expected ? [topic] : [], topic + " / " + text);
    assert.deepEqual(found([topic], "Light", text), expected ? [topic] : [], topic + " / " + text);
  }
  assert.deepEqual(found(["optical tweezers"], "Optical-tweezer array", "", false), []);
  assert.deepEqual(found(["optical tweezers"], "Optical", "tweezers"), [], "not across the title and the abstract");
});

test("a list is out of date once more is followed, not less", () => {
  const settings = { categories: ["quant-ph", "cs.LG"], authors: ["Ada Li"], topics: ["light"], exclude: ["survey"] };
  const list = { categories: ["cs.LG", "quant-ph"], made: { authors: ["Ada Li", "Bo Xu"], topics: ["light", "waves"], exclude: [] } };
  assert.equal(covers(list, settings, {}), true);
  assert.equal(covers({ categories: list.categories }, settings, {}), false, "from before version 0.7");
  for (const change of [{ authors: ["Ada Li", "Cy Wu"] }, { topics: ["ions"] }, { categories: ["quant-ph"] }]) assert.equal(covers(list, { ...settings, ...change }, {}), false, JSON.stringify(change));
  assert.equal(covers({ ...list, made: { ...list.made, exclude: ["ions"] } }, settings, {}), false, "what was muted is missing");
  assert.equal(covers(list, settings, { "Ada Li": { names: ["Adaline Li"] } }), false);
  assert.equal(covers({ ...list, made: { ...list.made, authors: ["Ada Li", "Adaline Li"] } }, settings, { "Ada Li": { names: ["Adaline Li"] } }), true);
});

test("the head of the group signs a paper", () => {
  const authors = ["Ada Li", "Bo Xu", "Cy Wu", "Di Ma"], sign = (followed, mail) => { const { lead, second } = signers({ authors }, follower(followed), mail); return [lead, second]; };
  assert.deepEqual(sign([]), ["Di Ma", "Ada Li"]);
  assert.deepEqual(sign([], ["Cy Wu"]), ["Cy Wu", "Ada Li"]);
  assert.deepEqual(sign([], ["Ada Li"]), ["Di Ma", "Ada Li"], "the first author often answers the letters");
  assert.deepEqual(sign(["B. Xu"], ["Cy Wu"]), ["Bo Xu", "Cy Wu"]);
  assert.deepEqual(sign(["B. Xu", "Di Ma"]), ["Di Ma", "Ada Li"]);
  assert.deepEqual(signers({ authors: ["Ada Li"] }, follower([])), { lead: "Ada Li", second: undefined });
  assert.deepEqual(signers({ authors: [] }, follower(["Ada Li"])), { lead: undefined, second: undefined });
});

test("the corresponding author is named, or one of few with an address", () => {
  const authors = ["Ada Li", "Bo Xu", "Cy Wu"], creator = (name, more) => ({ name, said: false, mail: false, ...more });
  const all = (more) => authors.map((name, i) => creator(name, more[i]));
  assert.deepEqual(corresponding(authors, all([{ mail: true }, {}, { said: true }]), []), { names: ["Cy Wu"], said: true });
  assert.deepEqual(corresponding(authors, all([{}, {}, { mail: true }]), []), { names: ["Cy Wu"], said: false });
  assert.deepEqual(corresponding(authors, all([{ mail: true }, { mail: true }, { mail: true }]), []).names, []);
  assert.deepEqual(corresponding(authors, all([]), ["Equal contribution of Ada Li", "Corresponding author: Bo Xu"]), { names: ["Bo Xu"], said: true });
});

test("arXiv's list comes out at midnight in New York, in winter and in summer", () => {
  assert.equal(comesOut("2026-01-05").toISOString(), "2026-01-05T05:00:00.000Z");
  assert.equal(comesOut("2026-07-06").toISOString(), "2026-07-06T04:00:00.000Z");
});

// Enough of React to open a screen: state, effects, and the buttons on it.
function screen(props) {
  const anything = () => new Proxy(function () {}, { set: () => true, apply: anything, construct: anything,
    get: (_, key) => key === Symbol.toPrimitive ? () => 0 : key === Symbol.iterator ? function* () {} : key === "isConnected" ? true : anything() });
  globalThis.ResizeObserver = globalThis.IntersectionObserver = class { observe() {} unobserve() {} disconnect() {} };
  globalThis.document = globalThis.requestAnimationFrame = anything();
  const kept = new Map();
  let at, turn, effects, stale, ids = 0;
  const hook = (first) => { const hooks = at, i = turn++; if (!(i in hooks)) hooks[i] = first(); return [hooks, i]; };
  const same = (a, b) => !!a && !!b && a.every((one, i) => Object.is(one, b[i]));
  const useMemo = (make, deps) => { const [hooks, i] = hook(() => ({})); if (!same(hooks[i].deps, deps)) hooks[i] = { deps, value: make() }; return hooks[i].value; };
  // An effect undoes what it did before it runs again, as a cleared timer.
  const useEffect = (run, deps) => {
    const [hooks, i] = hook(() => ({}));
    if (same(hooks[i].deps, deps)) return;
    const { undo } = hooks[i];
    hooks[i] = { deps };
    effects.push(() => { if (typeof undo === "function") undo(); hooks[i].undo = run(); });
  };
  const useReducer = (reduce, first) => { const [hooks, i] = hook(() => first); return [hooks[i], (act) => { const next = reduce(hooks[i], act); stale ||= !Object.is(next, hooks[i]); hooks[i] = next; }]; };
  const React = { Fragment: "fragment", createElement: (type, props, ...children) => ({ type, props: { ...props, children } }), useMemo, useEffect, useLayoutEffect: useEffect, useReducer,
    useState: (first) => useReducer((old, next) => typeof next === "function" ? next(old) : next, typeof first === "function" ? first() : first),
    useRef: (value) => { const [hooks, i] = hook(() => ({ current: value })); return hooks[i]; }, useId: () => useMemo(() => "id" + ++ids, []) };
  // The API 2.7 controls pass values to their callbacks, not DOM events.
  const ui = {
    Button: "button", Spinner: "span", Notice: "p",
    Menu({ label, items, disabled }) {
      const [open, show] = React.useState(false);
      return [React.createElement("button", { "aria-label": label, "aria-haspopup": "menu", "aria-expanded": open,
        disabled, onClick: () => show(!open) }),
      open && React.createElement("div", { role: "menu" }, ...items.map((item) => item.heading || React.createElement("button", {
        role: "menuitem", disabled: item.disabled, onClick: () => { show(false); item.onClick(); },
      }, item.label)))];
    },
    Section: ({ title, children }) => React.createElement("section", {}, title, children),
    Input: ({ label, onChange, ...props }) => React.createElement("input", { ...props, "aria-label": label, onChange: e => onChange(e.target.value) }),
    Toggle: ({ label, hint, checked, disabled, onChange }) => React.createElement("label", {}, label, hint,
      React.createElement("input", { type: "checkbox", "aria-label": label, checked, disabled, onChange: e => onChange(e.target.checked) })),
  };
  props.gamma.ui = { progress: () => ({ update() {}, close() {} }), message() {}, ...props.gamma.ui };
  const draw = (node, path) => {
    if (node == null || typeof node === "boolean") return [];
    if (Array.isArray(node)) return node.flatMap((child, i) => draw(child, path + "/" + (child?.props?.key ?? i)));
    if (typeof node !== "object") return [String(node)];
    if (typeof node.type !== "function") {
      assert.ok(node.type, "an element without a type at " + path);
      if (node.props.ref) node.props.ref.current = anything();
      return [{ ...node, children: draw(node.props.children, path) }];
    }
    path += "<" + node.type.name;
    if (!kept.has(path)) kept.set(path, []);
    [at, turn] = [kept.get(path), 0];
    return draw(node.type(node.props), path);
  };
  let page;
  const open = async () => {
    for (let i = 0; i < 30; i++) {
      [effects, stale] = [[], false];
      page = draw(React.createElement(DailyArxiv, { React, ui, icons: new Proxy({}, { get: () => "svg" }), visible: true, ...props }), "");
      effects.forEach((run) => run());
      await new Promise((resolve) => setImmediate(resolve));
      if (!stale) return;
    }
    assert.fail("The screen never comes to rest.");
  };
  const all = (nodes) => nodes.flatMap((node) => typeof node === "object" ? [node, ...all(node.children)] : []);
  const words = (node) => typeof node === "string" ? node : [node.props["aria-label"] || "", ...node.children.map(words)].join("");
  return { open, text: () => page.map(words).join(" "), press: async (label) => {
    const button = all(page).find((node) => node.type === "button" && words(node).includes(label));
    assert.ok(button, "no button " + label);
    button.props.onClick({ currentTarget: anything(), target: anything() });
    await open();
  }, type: async (label, value) => {
    const field = all(page).find((node) => node.type === "input" && node.props["aria-label"]?.includes(label));
    assert.ok(field, "no field " + label);
    field.props.onChange({ target: { value } });
    await open();
  }, nodes: () => all(page),
  // A switch of the preferences, undefined while it isn't there.
  checked: (label) => all(page).find((node) => node.props.type === "checkbox" && node.props["aria-label"] === label)?.props.checked,
  toggle: async (label, checked = true) => {
    const box = all(page).find((node) => node.props.type === "checkbox" && node.props["aria-label"] === label);
    assert.ok(box, "no switch " + label);
    await box.props.onChange({ target: { checked } });
    await open();
  }, submit: async () => {
    await all(page).find((node) => node.type === "form").props.onSubmit({ preventDefault() {} });
    for (let i = 0; i < 20; i++) await new Promise((resolve) => setImmediate(resolve));
    await open();
  } };
}

test("every screen opens in both languages", async () => {
  const paper = (id, more) => ({ id, title: "Paper " + id, abstract: "On cold atoms.", authors: ["Bo Xu", "Ada Li"], authorCount: 2, categories: ["quant-ph"], followed: [], matches: [], ...more });
  const list = { papers: [paper("2601.00001", { recommendation: { source: "liked", terms: ["atoms"] } }), paper("2601.00002", { authors: ["Bo Xu", "Cy Wu"] })],
    picks: 1, left: 1, room: 25, scanned: 3, matched: 1, categories: ["quant-ph"], checked: "2026-01-02T08:00:00+08:00", made: { authors: ["Ada Li"], topics: [], exclude: [] } };
  const stored = { "2026-01-02": list, "library/2601": { dataVersion: 1, papers: { "2601.00001": { ...list.papers[0], saved: "2026-01-02T09:00:00Z", liked: "2026-01-02T09:00:00Z" } } },
    people: { dataVersion: 1, people: { "Ada Li": { state: "sure", scholar: "AAAAAAAAAAAJ", names: ["A. Li"] }, "Bo Xu": { state: "check", options: [{ name: "Bo Xu", orcid: "0000-0002-1825-0097", names: [] }] }, "Cy Wu": { state: "none" } } } };
  for (const locale of ["en-US", "zh-CN"]) {
    const [followed, saved, liked, match, done, preferences, exporting] = locale === "en-US" ? ["Followed", "Saved", "Liked", "Match people…", "Done", "Preferences", "Export"] : ["关注", "收藏", "喜欢", "匹配作者…", "完成", "偏好设置", "导出"];
    const page = screen({ locale, state: { settings: { categories: ["quant-ph"], authors: ["Ada Li", "Bo Xu", "Cy Wu", "Di Ma"], topics: ["cold atoms"], exclude: [], personalized: true, libraryTitles: [] }, schedules: { refresh: "0 8 * * *" }, zone: "Asia/Shanghai", permissions: {}, storageVersion: 1 },
      gamma: { chat: {}, workspace: {}, backend: {}, storage: { list: async () => Object.keys(stored).map((key) => ({ key, updated: "2026-01-02T09:00:00Z" })), get: async (key) => stored[key] } } });
    await page.open();
    assert.match(page.text(), /Paper 2601.00001/);
    for (const tab of [followed, saved, liked]) { await page.press(tab); assert.match(page.text(), /Paper 2601.0000\d/); }
    await page.press(followed);
    await page.press(match);
    assert.match(page.text(), /0000-0002-1825-0097|Bo Xu/);
    await page.press(done);
    await page.press(preferences);
    assert.match(page.text(), /Di Ma/);
    assert.match(page.text(), new RegExp(exporting));
  }
});

test("export downloads JSON and a failed clipboard write can be retried from a fresh gesture", async (t) => {
  const state = { settings: { categories: ["quant-ph"], authors: ["Ada Li"], topics: [], exclude: [] }, schedules: {}, zone: "UTC", permissions: {}, storageVersion: 1 };
  const copies = [], link = { click() {}, remove() {} };
  const page = screen({ locale: "en-US", state, gamma: {
    chat: {}, workspace: {}, getState: async () => state,
    storage: { list: async () => [{ key: "2026-01-02", updated: "now" }], get: async (key) => key === "2026-01-02" ? { papers: [], categories: ["quant-ph"], scanned: 1, matched: 0 } : undefined },
  } });
  await page.open();
  await page.press("Preferences");
  const original = document, clipboard = Object.getOwnPropertyDescriptor(globalThis, "navigator");
  t.after(() => {
    globalThis.document = original;
    if (clipboard) Object.defineProperty(globalThis, "navigator", clipboard);
    else delete globalThis.navigator;
  });
  globalThis.document = { body: { append() {} }, createElement: (name) => name === "a" ? link : { select() {}, remove() {} }, execCommand: () => false };
  Object.defineProperty(globalThis, "navigator", { configurable: true, value: { clipboard: { writeText: async value => copies.push(value) } } });
  t.mock.method(URL, "createObjectURL", (blob) => { link.blob = blob; return "blob:test"; });
  t.mock.method(globalThis, "setTimeout", (callback) => callback());
  await page.press("Export my data");
  assert.match(page.text(), /Exported 0 liked/);
  assert.match(link.download, /^daily-arxiv-\d{4}-\d\d-\d\d\.json$/);
  assert.equal(link.blob.type, "application/json");
  assert.deepEqual(readExport(await link.blob.text()).preferences.authors, ["Ada Li"]);
  await page.press("Copy instead");
  assert.match(page.text(), /Couldn’t copy/);
  await page.press("Copy again");
  assert.deepEqual(readExport(copies[0]).preferences.authors, ["Ada Li"]);
  assert.match(page.text(), /Copied 0 liked/);
  const copyAuthors = page.nodes().find((node) => node.props["aria-label"] === "Copy: Followed authors");
  await copyAuthors.props.onClick();
  assert.equal(copies[1], "Ada Li");
});

test("loading a file asks for an explicit choice in Gamma before any write", async () => {
  const state = { settings: { categories: ["quant-ph"], authors: [], topics: [], exclude: [] }, schedules: {}, zone: "UTC", permissions: {}, storageVersion: 1 };
  const content = JSON.stringify({ format: "daily-arxiv-export", formatVersion: 2, preferences: { ...state.settings, authors: ["Ada Li"] }, papers: [{ id: "2601.00001", liked: true }] });
  for (const answer of [null, "preferences", "all"]) {
    const calls = [], questions = [];
    const page = screen({ locale: "en-US", state, gamma: {
      chat: {}, workspace: {}, getState: async () => state, storage: { list: async () => [], get: async () => undefined },
      ui: { pick: async (question) => { questions.push(question); return answer; } },
      backend: { call: async (action) => { calls.push(action); return []; } }, configure: async () => calls.push("configure"),
    } });
    await page.open();
    const file = page.nodes().find((node) => node.props["aria-label"] === "Exported file");
    await file.props.onChange({ target: { files: [{ text: async () => content }] } });
    await page.open();
    assert.match(questions[0].message, /replace your preferences/);
    assert.equal(questions[0].confirmLabel, "Load");
    assert.deepEqual(questions[0].items.map(({ value }) => value), ["preferences", "all"]);
    assert.doesNotMatch(page.text(), /Only preferences/);
    assert.deepEqual(calls, answer === null ? [] : [...(answer === "all" ? ["restore"] : []), "configure", "refresh"]);
  }
});

test("matching goes on without a name that fails, and stops when nobody answers", async () => {
  const names = Array.from({ length: 12 }, (_, i) => "Ada Li" + String.fromCharCode(97 + i)), asked = [];
  let down = false;
  const list = { papers: [], picks: 0, left: 0, scanned: 3, categories: ["quant-ph"], checked: "2026-01-02T08:00:00+08:00" };
  const page = screen({ locale: "en-US", state: { settings: { categories: ["quant-ph"], authors: names, topics: [], exclude: [] }, schedules: {}, zone: "UTC", permissions: {}, storageVersion: 1 },
    gamma: { chat: {}, workspace: {}, storage: { list: async () => [{ key: "2026-01-02", updated: "2026-01-02T09:00:00Z" }], get: async () => list },
      backend: { call: async (name, args) => {
        asked.push(args.names.length);
        if (down || args.names.includes("Ada Lib")) throw new Error("Too large.");
        return name === "scholars" ? { people: {}, left: [], wait: 0 } : Object.fromEntries(args.names.map((one) => [one, { state: "sure", orcid: "1" }]));
      } } } });
  const press = async (label) => { await page.press(label); for (let i = 0; i < 40; i++) await new Promise((resolve) => setImmediate(resolve)); await page.open(); };
  await page.open();
  await page.press("Followed");
  await page.press("Match people…");
  await press("Match 12 names");
  assert.deepEqual(asked, [5, 1, 1, 1, 1, 1, 5, 2, 11], "Google Scholar follows for the others");
  assert.match(page.text(), /11 of 12 matched to a person.*Couldn’t look up Ada Lib\. Too large\./s);
  down = true;
  asked.length = 0;
  await press("Match 1 name");
  assert.deepEqual(asked, [1]);
  assert.match(page.text(), /11 of 12/);
});

test("after the matching, Google Scholar follows with its breaks, and then the photos", async () => {
  const calls = [], people = {}, later = [];
  let allowed = 0, refusal = "";
  const list = { papers: [], picks: 0, left: 0, scanned: 3, categories: ["quant-ph"], checked: "2026-01-02T08:00:00+08:00" };
  const answers = {
    identify: ({ names }) => Object.fromEntries(names.map((name) => [name, { "Ada Li": { state: "sure", orcid: "1", scholar: "AAAAAAAAAAAJ" }, "Cy Wu": { state: "none" } }[name] || { state: "sure", orcid: "2" }])),
    // Bo is found at once, Di after a break, Ed never.
    scholars: ({ names }) => names.length === 3 ? { people: { "Bo Xu": { state: "sure", orcid: "2", scholar: "BBBBBBBBBBBJ", photo: "" } }, left: ["Di Ma", "Ed Fu"], wait: 0 }
      : !later.length ? { people: {}, left: names, wait: 1200 } : { people: { "Di Ma": { state: "sure", by: "scholar", scholar: "CCCCCCCCCCCJ" }, "Ed Fu": { state: "sure", orcid: "2", sought: { scholar: "2026-01-02" } } }, left: [], wait: 0 },
    photos: ({ names, link }) => ({ people: Object.fromEntries(names.map((name) => [name, { ...people[name], photo: link ?? (name === "Bo Xu" ? "https://bo.edu/bo.jpg" : ""), sought: { ...people[name].sought, photo: "2026-01-02" } }])), problem: refusal }),
  };
  const page = screen({ locale: "en-US", state: { settings: { categories: ["quant-ph"], authors: ["Ada Li", "Bo Xu", "Cy Wu", "Di Ma", "Ed Fu"], topics: [], exclude: [] }, schedules: {}, zone: "UTC", permissions: {}, storageVersion: 1 },
    gamma: { chat: {}, workspace: {}, permissions: { request: async () => { ++allowed; return true; } }, storage: { list: async () => [{ key: "2026-01-02", updated: "2026-01-02T09:00:00Z" }], get: async () => list },
      backend: { call: async (name, args) => {
        calls.push([name, args.names.join(), ...(args.again ? ["again"] : []), ...(args.link !== undefined ? [args.link] : [])]);
        const answer = answers[name](JSON.parse(JSON.stringify(args)));
        Object.assign(people, answer.people || answer);
        return answer;
      } } } });
  const settle = async () => { for (let i = 0; i < 60; i++) await new Promise((resolve) => setImmediate(resolve)); await page.open(); };
  const press = async (label) => { await page.press(label); await settle(); };
  const { setTimeout: wait, clearTimeout: stop } = globalThis;
  globalThis.setTimeout = (run, time, ...more) => time > 1000000 ? later.push(run) : wait(run, time, ...more);
  try {
    await page.open();
    await page.press("Followed");
    await page.press("Match people…");
    await press("Match 5 names");
    assert.deepEqual(calls, [["identify", "Ada Li,Bo Xu,Cy Wu,Di Ma,Ed Fu"], ["scholars", "Bo Xu,Di Ma,Ed Fu"], ["scholars", "Di Ma,Ed Fu"]]);
    assert.match(page.text(), /4 of 5 matched to a person, 2 on Google Scholar, 1 with a photo\..*The search for 2 more goes on at \d\d:\d\d/s);
    calls.length = 0;
    // During the break the next search is on offer, and the break ends by itself.
    await press("Find 3 photos");
    assert.deepEqual([calls, allowed], [[["photos", "Bo Xu,Di Ma,Ed Fu"]], 1]);
    assert.match(page.text(), /2 with a photo/);
    calls.length = 0;
    later.at(-1)();
    await settle();
    assert.deepEqual(calls, [["scholars", "Di Ma,Ed Fu"]]);
    assert.match(page.text(), /4 of 5 matched to a person, 3 on Google Scholar, 3 with a photo\..*Same papers on Google Scholar.*No Google Scholar profile found/s);
    assert.doesNotMatch(page.text(), /goes on at/);
    calls.length = 0;
    refusal = "Today’s limit is reached.";
    await press("Find photo: Ed Fu");
    assert.deepEqual(calls, [["photos", "Ed Fu"]]);
    assert.match(page.text(), /Today’s limit is reached\./);
    // The same photo again is nothing new. A link the reader pastes is used, and an empty one removes the photo.
    refusal = "";
    calls.length = 0;
    await press("Change: Bo Xu");
    await press("Look for a photo on the web: Bo Xu");
    assert.match(page.text(), /No photo found\./);
    await page.type("Link to a profile, website or photo", "https://bo.edu/");
    await press("Use");
    await press("Change: Bo Xu");
    await press("Remove photo: Bo Xu");
    assert.deepEqual(calls, [["photos", "Bo Xu"], ["photos", "Bo Xu", "https://bo.edu/"], ["photos", "Bo Xu", ""]]);
  } finally { Object.assign(globalThis, { setTimeout: wait, clearTimeout: stop }); }
});

const day = (papers, more) => ({ papers, picks: papers.length, left: 0, scanned: 3, categories: ["quant-ph"], checked: "2026-01-02T08:00:00+08:00", ...more });
const reader = (more) => ({ settings: { categories: ["quant-ph"], authors: ["Ada Li"], topics: [], exclude: [], personalized: true, ...more }, schedules: {}, zone: "UTC", permissions: {}, storageVersion: 1 });
const kept = (stored, more) => ({ chat: {}, workspace: {}, storage: { list: async () => Object.keys(stored).map((key) => ({ key, updated: "2026-01-02T09:00:00Z" })), get: async (key) => stored[key] }, ...more });

const option = (page, name, value) => page.nodes().find((node) => node.type === "input" && node.props.name === name && node.props.value === value).props;
async function pick(page, name, value) {
  await option(page, name, value).onChange();
  await page.open();
}

test("choosing a ranking mode, granting and refusing AI, and scheduling one daily check", async () => {
  const configured = [], calls = [];
  let allow = true, asked = 0;
  const page = screen({ locale: "en-US", state: { ...reader(), schedules: { refresh: "59 23 * * *" }, revision: 3 },
    gamma: kept({ "2026-01-02": day([]) }, { permissions: { request: async () => { ++asked; return allow; } }, configure: async (...args) => configured.push(args),
      backend: { call: async (name) => { calls.push(name); return {}; } } }) });
  await page.open();
  await page.press("Preferences");
  const [matching, daily] = ["Your AI model settles uncertain matches", "Match new authors after each daily check"];
  assert.deepEqual([matching, daily].map(page.checked), [false, false]);
  assert.equal(option(page, "ranking", "local").checked, true);
  await pick(page, "ranking", "matches");
  assert.doesNotMatch(page.text(), /Import titles only/);
  await page.toggle("Daily Inbox reminder", false);
  assert.equal(page.checked(daily), undefined);
  await page.toggle("Daily Inbox reminder");
  await pick(page, "ranking", "ai");
  assert.deepEqual([option(page, "ranking", "ai").checked, asked], [true, 1]);
  allow = false;
  await page.toggle(matching);
  assert.deepEqual([page.checked(matching), asked], [false, 2], "refused, it stays off");
  await pick(page, "figures", "ai");
  assert.equal(option(page, "figures", "first").checked, true);
  await page.toggle(daily);
  assert.deepEqual([page.checked(daily), asked], [true, 3], "the matching itself needs no AI");
  await page.submit();
  const [[{ settings, zone, schedules }, expected]] = configured;
  assert.deepEqual([settings.aiRanking, settings.aiMatching, settings.matchDaily, zone, schedules, expected], [true, false, true, "UTC", { refresh: "59 23 * * *" }, { revision: 3 }]);
  assert.deepEqual(calls, ["refresh"]);
});

test("paper updates start off and can be switched on or off before refreshing", async () => {
  for (const [locale, label, previous] of [["en-US", "Include updated papers", {}], ["zh-CN", "推荐旧论文的新版本", { includeUpdates: true }]]) {
    const calls = [];
    const page = screen({ locale, state: reader(previous), gamma: kept({}, {
      configure: async ({ settings }) => calls.push(settings.includeUpdates), backend: { call: async (name) => calls.push(name) },
    }) });
    await page.open();
    assert.equal(page.checked(label), !!previous.includeUpdates);
    await page.toggle(label, !previous.includeUpdates);
    await page.submit();
    assert.deepEqual(calls, [!previous.includeUpdates, "refresh"]);
  }
});

test("updated papers are labeled in both layouts alongside any selection reason", async () => {
  const paper = (id, more) => ({ id, title: "Paper " + id, abstract: "On light.", authors: ["Bo Xu"], authorCount: 1, categories: ["quant-ph"], ...more });
  const list = day([paper("2508.09092", { revised: true }), paper("2508.09093", { revised: true, authors: ["Ada Li"] }), paper("2601.00001")],
    { made: { authors: ["Ada Li"], topics: [], exclude: [], includeUpdates: true } });
  const page = screen({ locale: "en-US", state: reader({ includeUpdates: true }), gamma: kept({ "2026-01-02": list }) });
  await page.open();
  assert.match(page.text(), /3 of 3 papers/);
  assert.equal(page.text().match(/New in quant-ph/g)?.length, 1);
  for (const layout of ["Feed view", "List view"]) {
    await page.press(layout);
    assert.equal(page.text().match(/Updated/g)?.length, 2);
    assert.match(page.text(), /Updated.*Selected for:.*Ada Li/s);
  }
});

test("model information follows Gamma, while preferences keep feature choices only", async () => {
  const configured = [], state = { ...reader({ aiRanking: true }), permissions: { ai: true },
    ai: { decision: { ready: true, model: { label: "Judge", provider: "Lab" } },
      chat: { ready: false, message: "Reconnect this model." }, today: { requests: 4 } } };
  const page = screen({ locale: "zh-CN", state, gamma: kept({}, {
    configure: async ({ settings }) => configured.push(settings), backend: { call: async () => ({}) } }) });
  await page.open();
  assert.match(page.text(), /Judge · Lab.*推荐评分.*选择论文配图.*聊天.*论文摘要.*Reconnect this model.*UTC.*4/s);
  assert.equal(option(page, "ranking", "ai").checked, true);
  await pick(page, "ranking", "matches");
  await pick(page, "figures", "ai");
  assert.equal(page.checked("提前选图"), true);
  await page.toggle("提前选图", false);
  await pick(page, "pageSize", 50);
  await page.submit();
  const [settings] = configured;
  assert.deepEqual([settings.personalized, settings.aiRanking, settings.figures, settings.prefetchFigures, settings.pageSize], [false, false, "ai", false, 50]);
  assert.doesNotMatch(JSON.stringify(settings), /Judge|Reconnect|requests/);
  const denied = screen({ locale: "en-US", state: { ...state, permissions: {} }, gamma: kept({}) });
  await denied.open();
  assert.match(denied.text(), /Allow AI/);
  assert.doesNotMatch(denied.text(), /Judge|Reconnect|Requests today/);
});

test("importing names merges text, arrays and authors alone from exports without replacing the draft", async () => {
  let saved;
  const page = screen({ locale: "en-US", state: reader({ topics: ["atoms"] }),
    gamma: kept({}, { configure: async ({ settings }) => { saved = settings; }, backend: { call: async () => ({}) } }) });
  await page.open();
  const add = async (name, content) => {
    const input = page.nodes().find((n) => n.props.accept?.includes(".txt"));
    await input.props.onChange({ target: { files: [{ name, text: async () => content }] } });
    await page.open();
  };
  await add("names.txt", "Ada Li\nBo Xu，Cy Wu\nJian-Wei Pan");
  assert.match(page.text(), /3 added/);
  await add("people.json", JSON.stringify(["Jianwei Pan", "Di Ma"]));
  assert.match(page.text(), /1 added/);
  await add("export.json", JSON.stringify({ format: "daily-arxiv-export", preferences: { authors: ["Ed Ma"], topics: [] } }));
  await add("bad.json", '[{}]');
  assert.match(page.text(), /Choose a text list/);
  await page.press("Edit as text: Followed authors");
  assert.match(page.nodes().find((n) => n.type === "textarea").props.value, /Ada Li\nBo Xu/);
  await page.submit();
  assert.deepEqual(saved.authors, ["Ada Li", "Bo Xu", "Cy Wu", "Jian-Wei Pan", "Di Ma", "Ed Ma"]);
  assert.deepEqual(saved.topics, ["atoms"]);
});

test("what the AI model rated and sorted shows on the cards while the keyword is followed and the model ranks, and so does why it couldn't", async () => {
  const paper = (id, more) => ({ id, title: "Paper " + id, abstract: "On light.", authors: ["Bo Xu"], authorCount: 1, categories: ["quant-ph"], followed: [], matches: [], ...more });
  const list = day([paper("2601.00001", { matches: ["cold atoms"], sorted: ["Cold atoms"] }), paper("2601.00002", { recommendation: { source: "ai" } }),
    paper("2601.00003", { matches: ["ions"], sorted: ["ions"], recommendation: { source: "ai", topic: "ions" } })], { rankProblem: "Update Gamma to rank papers with your AI model." });
  for (const [aiRanking, personalized] of [[true, true], [false, true], [true, false]]) {
    const page = screen({ locale: "en-US", state: reader({ topics: ["cold atoms"], aiRanking, personalized }), gamma: kept({ "2026-01-02": list }, { backend: {} }) });
    await page.open();
    const ranks = aiRanking && personalized;
    assert.equal(/Update Gamma to rank papers/.test(page.text()), ranks);
    const tags = page.nodes().filter((node) => node.props.className === "daTag");
    // Without the model's ranking, its keywords go: the tag, the count below the date and the Followed tab.
    assert.deepEqual(tags.map((node) => [node.children.filter((child) => typeof child === "string").join(""), node.props.title.startsWith("Sorted here by your AI model")]), ranks ? [["#cold atoms", true]] : []);
    assert.equal(/1 from what you follow/.test(page.text()), ranks);
    if (ranks) assert.match(page.text(), /Your AI model rates it close to what you follow and read.*Your AI model relates it to “ions”/s);
    await page.press("Followed");
    assert.equal(/Paper 2601.00001/.test(page.text()), ranks);
    assert.doesNotMatch(page.text(), /Paper 2601.0000[23]/);
  }
});

test("a person the AI model chose counts as matched, and the reader can keep them or choose another", async () => {
  const person = (name, about, orcid) => ({ name, about, orcid, names: [] });
  const ada = person("Ada Li", "Cold Lab", "0000-0002-1825-0097"), namesake = person("Ada Li", "Hot Lab", "0000-0001-5109-3700"), cy = person("Cy Wu", "Ion Lab", "0000-0003-1415-9269");
  const stored = { "2026-01-02": day([]), people: { dataVersion: 1, people: {
    "Ada Li": { ...ada, state: "sure", by: "ai", options: [{ ...ada, claims: [3, 5] }, { ...namesake, claims: [0, 5] }] },
    "Bo Xu": { state: "check", options: [person("Bo Xu", "Warm Lab", "0000-0002-9079-593X")] }, "Cy Wu": { ...cy, state: "sure", by: "ai", options: [cy] } } } };
  const calls = [];
  const page = screen({ locale: "en-US", state: reader({ authors: ["Ada Li", "Bo Xu", "Cy Wu"] }), gamma: kept(stored, { backend: { call: async (name, args) => {
    calls.push([name, JSON.parse(JSON.stringify(args))]);
    return Object.fromEntries(Object.entries(args.people).map(([one, { name: full, about, orcid }]) => [one, { name: full, about, orcid, state: "reader" }]));
  } } }) });
  await page.open();
  await page.press("Followed");
  assert.match(page.text(), /1 name needs a look/);
  await page.press("Check…");
  assert.match(page.text(), /2 of 3 matched to a person/);
  assert.match(page.text(), /To check 1/);
  assert.match(page.text(), /Ada Li.*Has 3 of the 5 latest papers with this name.*Chosen by your AI model.*Or is it one of these\?.*Hot Lab/s);
  assert.doesNotMatch(page.text(), /Cy Wu.*Or is it one of these/s, "nobody else to choose");
  await page.press("It’s them: Ada Li, Hot Lab");
  await page.press("Keep: Cy Wu");
  assert.deepEqual(calls.map(([name, { people }]) => [name, Object.keys(people)[0], Object.values(people)[0].orcid]), [["link", "Ada Li", namesake.orcid], ["link", "Cy Wu", cy.orcid]]);
  assert.doesNotMatch(page.text(), /Chosen by your AI model/);
});

const settle = async (page) => { for (let i = 0; i < 60; i++) await new Promise((resolve) => setImmediate(resolve)); await page.open(); };

test("the rightmost menu handles Dislike and undo in both layouts, replacing Like but preserving Save", async () => {
  const paper = { id: "2601.00001", title: "Light", abstract: "Wave optics.", authors: ["Bo Xu"], authorCount: 1, categories: ["quant-ph"] };
  const at = "2026-01-02T10:00:00Z", liked = { ...paper, liked: at, saved: at }, disliked = { ...liked, liked: "", disliked: at };
  const entries = { [paper.id]: liked }, calls = [];
  let finish;
  const gamma = kept({ "2026-01-02": day([paper]), "library/2601": { dataVersion: 1, papers: entries } }, {
    workspace: { importPdf: async () => {} },
    backend: { call: async (action, { paper, ...marks }) => {
      calls.push([action, paper.id, marks]);
      return new Promise((resolve) => { finish = (next) => { entries[paper.id] = next; resolve(next); }; });
    } },
  });
  const page = screen({ locale: "en-US", state: reader(), gamma });
  const button = (label) => page.nodes().find((node) => node.props["aria-label"] === label).props;
  const pressed = () => ["Like", "Save"].map((label) => button(label)["aria-pressed"]);
  const items = () => page.nodes().filter((node) => node.props.role === "menuitem").map((node) => node.children.join(""));
  const choose = async (undo = false) => {
    const label = undo ? "More actions · Disliked" : "More actions";
    const action = undo ? "Remove dislike" : "Dislike this paper";
    const trigger = page.nodes().find((node) => node.props["aria-haspopup"] === "menu");
    const last = page.nodes().find((node) => node.props.className === "daActions").children.at(-1);
    assert.ok(last === trigger || last.children.includes(trigger), "menu comes last in the action bar");
    assert.equal(trigger.props["aria-label"], label);
    assert.ok(!trigger.props.disabled);
    assert.ok(!page.nodes().some((node) => node.props["aria-label"]?.startsWith("Dislike") && "aria-pressed" in node.props), "no direct dislike toggle");
    assert.deepEqual(items(), []);
    const before = calls.length;
    await page.press(label);
    assert.equal(calls.length, before, "opening the menu leaves feedback unchanged");
    assert.deepEqual(items(), ["More like this", action, "Not my area", "Too old", "Already read"]);
    await page.press(action);
    assert.deepEqual(items(), []);
  };
  const tab = () => page.nodes().find((node) => node.type === "button" && node.props.title === "Disliked");
  await page.open();
  assert.equal(tab(), undefined);
  assert.deepEqual(pressed(), [true, true]);
  await choose();
  assert.deepEqual(pressed(), [false, true]);
  assert.equal(button("More actions · Disliked")["aria-expanded"], false);
  assert.ok(tab());
  finish(disliked);
  await settle(page);
  await page.press("Disliked");
  await page.press("List view");
  assert.match(page.text(), /Disliked papers.*Light/s);
  button("Like").onClick();
  await page.open();
  assert.deepEqual(pressed(), [true, true]);
  finish(liked);
  await settle(page);
  assert.equal(tab().props["aria-current"], "page");
  await choose();
  finish(disliked);
  await settle(page);
  await page.press("Abstract");
  await choose(true);
  finish({ ...paper, liked: "", saved: at });
  await settle(page);
  assert.deepEqual(pressed(), [false, true], "last removal stays visible for undo");
  assert.equal(button("More actions")["aria-expanded"], false);
  await page.press("Feed");
  assert.equal(tab(), undefined);
  const dislike = { disliked: true, dislikeReason: "not_interested" };
  assert.deepEqual(calls, [dislike, { liked: true }, dislike, { disliked: false }].map((marks) => ["mark", paper.id, marks]));
});

const sample = { id: "2508.09092", title: "Photon sampling", abstract: "Wave optics.", authors: ["Bo Xu"], authorCount: 1,
  categories: ["quant-ph"], followed: [], matches: [] };

test("the feedback menu changes the reason without removing the dislike", async () => {
  const calls = [];
  const page = screen({ locale: "zh-CN", state: reader(), gamma: kept({ "2026-01-02": day([sample]) }, {
    backend: { call: async (action, { paper, disliked, dislikeReason }) => {
      calls.push([action, disliked, dislikeReason]);
      return disliked ? { ...paper, disliked: "2026-01-02T10:00:00Z", dislikeReason } : null;
    } },
  }) });
  await page.open();
  for (const label of ["不是我的研究方向", "论文太旧", "已经读过", "取消不喜欢"]) {
    await page.press("更多操作");
    assert.doesNotMatch(page.text(), /更新了什么/);
    await page.press(label);
    await settle(page);
    const badge = page.nodes().find((node) => node.props.className === "daFeedback");
    assert.equal(badge?.children.at(-1), label === "取消不喜欢" ? undefined : label);
  }
  assert.deepEqual(calls, [["mark", true, "not_relevant"], ["mark", true, "too_old"], ["mark", true, "already_read"], ["mark", false, undefined]]);
});

test("related papers start local, can be saved, and survive an arXiv search failure", async () => {
  const similar = { ...sample, id: "2511.00123", title: "Photon sampling with chips", terms: ["photon sampling"], source: "list", listed: "2025-11-12" };
  const calls = [];
  let fail = true;
  const page = screen({ locale: "en-US", state: reader(), gamma: kept({ "2026-01-02": day([sample]) }, {
    backend: { call: async (action, args) => {
      calls.push([action, args.paper.id, args.online, args.saved]);
      if (action === "mark") return { ...args.paper, saved: "2026-01-02T10:00:00Z" };
      if (args.online && fail) throw new Error("No connection");
      return { online: !!args.online, canSearch: true, papers: [similar] };
    } },
  }) });
  await page.open();
  await page.press("List view");
  await page.press("More actions");
  assert.deepEqual(calls, []);
  await page.press("More like this");
  await settle(page);
  assert.match(page.text(), /Photon sampling with chips.*photon sampling/);
  assert.ok(page.nodes().find((node) => node.props.href === "https://arxiv.org/abs/" + similar.id));
  await page.press("Save · " + similar.title);
  await settle(page);
  assert.match(page.text(), /Remove from saved · Photon/);
  await page.press("Search arXiv too");
  await settle(page);
  assert.match(page.text(), /No connection.*Photon sampling with chips/);
  fail = false;
  await page.press("Search arXiv too");
  await settle(page);
  assert.doesNotMatch(page.text(), /No connection|Search arXiv too/);
  assert.match(page.text(), /Includes results from arXiv/);
  await page.press("Close");
  assert.doesNotMatch(page.text(), /with chips/);
  assert.deepEqual(calls, [["similar", sample.id, undefined, undefined], ["mark", similar.id, undefined, true],
    ["similar", sample.id, true, undefined], ["similar", sample.id, true, undefined]]);
});

test("a late related search cannot replace a newer comparison, even on a card without a version", async () => {
  let release;
  const page = screen({ locale: "en-US", state: reader({ includeUpdates: true }), gamma: kept({ "2026-01-02": day([{ ...sample, revised: true }]) }, {
    backend: { call: async (action) => action === "similar" ? new Promise((resolve) => { release = resolve; }) :
      { before: { version: 3 }, after: { version: 4 }, latest: true, changes: [] } },
  }) });
  await page.open();
  await page.press("More actions");
  await page.press("More like this");
  await page.press("More actions");
  await page.press("What changed?");
  release({ papers: [], online: false, canSearch: true });
  await settle(page);
  assert.match(page.text(), /latest two versions.*No differences in the available metadata/);
  assert.doesNotMatch(page.text(), /Search arXiv too/);
});

test("AI compares versioned excerpts only when asked, permitted and both are available", async (t) => {
  const { fetch, DOMParser } = globalThis;
  t.after(() => Object.assign(globalThis, { fetch, DOMParser }));
  const urls = [], calls = [];
  globalThis.fetch = async (url) => {
    urls.push(url);
    return url.endsWith("v2") ? new Response(null, { status: 404 }) : new Response(url + "x".repeat(45000) + " end");
  };
  globalThis.DOMParser = class {
    parseFromString(textContent) {
      return { querySelectorAll: (name) => name === ".ltx_p" ? [{ closest: () => null, cloneNode: () => ({ textContent, querySelectorAll: () => [] }) }] : [] };
    }
  };
  let allowed = false;
  for (const version of [3, 4]) {
    const link = (n) => ({ version: n, url: "https://arxiv.org/abs/" + sample.id + "v" + n });
    const page = screen({ locale: "en-US", state: reader({ includeUpdates: true, figures: "off" }), gamma: kept({
      "2026-01-02": day([{ ...sample, revised: true, version }]),
    }, { permissions: { request: async () => allowed }, backend: { call: async (action, args) => {
      calls.push([action, args]);
      return action === "compare" ? { summary: "A larger sample.", partial: true } :
        { id: sample.id, before: link(version - 1), after: link(version), changes: [{ field: "title", before: "Old title", after: "New title" }] };
    } } }) });
    await page.open();
    assert.ok(page.nodes().some((node) => node.props.href === link(version).url));
    await page.press("More actions");
    await page.press("What changed?");
    await settle(page);
    assert.match(page.text(), /Old title.*New title/);
    assert.equal(calls.at(-1)[1].paper.version, version);
    assert.ok(page.nodes().some((node) => node.props.href === link(version - 1).url));
    if (!allowed) {
      await page.press("Compare excerpts with AI");
      await settle(page);
      assert.deepEqual(urls, []);
      allowed = true;
    }
    await page.press("Compare excerpts with AI");
    await settle(page);
    if (version === 3) assert.match(page.text(), /readable HTML for both/);
    else assert.match(page.text(), /AI comparison.*A larger sample.*may be missing/);
  }
  assert.deepEqual(calls.map(([action]) => action), ["changes", "changes", "compare"]);
  const { id, before, after, texts, language } = calls[2][1];
  assert.deepEqual([id, before, after, language], [sample.id, 3, 4, "en-US"]);
  assert.deepEqual(urls, [2, 3, 4].map((version) => "https://arxiv.org/html/" + sample.id + "v" + version));
  assert.ok(texts.every((value, i) => value.startsWith(urls[i + 1]) && value.endsWith(" end") && value.length <= 40000));
});

test("a rejected dislike restores the previous like and removes the temporary tab", async () => {
  const paper = { id: "2601.00001", title: "光", abstract: "波", authors: ["Bo Xu"], authorCount: 1, categories: ["quant-ph"] };
  let fail;
  const gamma = kept({ "2026-01-02": day([paper]), "library/2601": { dataVersion: 1, papers: { [paper.id]: { ...paper, liked: "2026-01-02T09:00:00Z" } } } },
    { backend: { call: async () => new Promise((resolve, reject) => { fail = reject; }) } });
  const page = screen({ locale: "zh-CN", state: reader(), gamma });
  await page.open();
  await page.press("更多操作");
  await page.press("不喜欢这篇论文");
  await page.press("更多操作 · 已标记不喜欢");
  assert.match(page.text(), /取消不喜欢/);
  await page.press("更多操作 · 已标记不喜欢");
  fail(new Error("保存失败"));
  await settle(page);
  assert.match(page.text(), /保存失败/);
  assert.equal(page.nodes().find((node) => node.props["aria-label"] === "喜欢").props["aria-pressed"], true);
  assert.equal(page.nodes().find((node) => node.props["aria-haspopup"] === "menu").props["aria-label"], "更多操作");
  assert.ok(!page.nodes().some((node) => node.props.title === "不喜欢"));
});

test("while the authors are matched in the background, the page says so rather than that it checks arXiv, and leaves their names to it", async () => {
  const paper = { id: "2601.00001", title: "Paper", abstract: "On light.", authors: ["Cy Wu"], authorCount: 1, categories: ["quant-ph"], followed: [], matches: [] };
  for (const [action, said] of [["match", /Matching followed authors in the background…/], ["refresh", /Checking arXiv…/]]) {
    const calls = [];
    const page = screen({ locale: "en-US", state: { ...reader({ authors: ["Ada Li", "Bo Xu"] }), running: true, job: { action } },
      gamma: kept({ "2026-01-02": day([paper]), matching: { started: new Date().toISOString(), names: ["Bo Xu"] } }, { backend: { call: async (name, args) => { calls.push([name, ...args.names || args.authors || []]); return {}; } } }) });
    await page.open();
    assert.match(page.text(), said);
    // New preferences stop the job. A check starts again, the matching by itself.
    await page.press("Follow Cy Wu");
    await settle(page);
    assert.deepEqual(calls.map(([name]) => name), said.source.startsWith("Checking") ? ["follow", "refresh"] : ["follow"]);
    if (said.source.startsWith("Checking")) continue;
    await page.press("Followed");
    assert.match(page.text(), /Gamma is matching the authors you follow in the background\./);
    await page.press("Show");
    assert.match(page.text(), /Who do you follow\?.*Gamma is matching.*Bo Xu.*Looking…/s);
    assert.doesNotMatch(page.text(), /Match [12] name/);
  }
});

test("Gamma job progress takes precedence over stale storage markers and list timestamps", async () => {
  for (const [message, said] of [["Ranking papers", /Your AI model is ranking the papers…/], ["Writing summaries", /Writing summaries…/]]) {
    const page = screen({ locale: "en-US", state: { ...reader(), running: true, job: { action: "refresh", progress: { message, done: 20, total: 40 } }, waiting: [{ action: "summaries", waitsFor: "line" }] },
      gamma: kept({ "2026-01-02": day([], { ranking: true }) }) });
    await page.open();
    assert.match(page.text(), said);
    assert.match(page.text(), /20\/40 · 1 queued/);
  }
});

test("rejected Gamma library or chat calls surface errors without marking papers", async () => {
  const paper = { id: "2601.00001", title: "Paper", abstract: "On light.", authors: ["Cy Wu"], authorCount: 1, categories: ["quant-ph"], followed: [], matches: [] };
  const calls = [], messages = [];
  let failed = true;
  const gamma = kept({ "2026-01-02": day([paper]) }, {
    workspace: { importPdf: async () => { if (failed) throw new Error("Import failed"); } },
    backend: { call: async (name) => { calls.push(name); } },
    chat: { quote: async () => { throw new Error("Quote failed"); } }, ui: { message: (message) => messages.push(message) },
  });
  const page = screen({ locale: "en-US", state: reader({ saveOnAdd: true }), gamma });
  await page.open();
  await page.press("Add to library");
  await page.press("Ask AI");
  assert.deepEqual(messages, [{ text: "Import failed", level: "error" }, { text: "Quote failed", level: "error" }]);
  assert.deepEqual(calls, []);
  failed = false;
  await page.press("Add to library");
  await settle(page);
  assert.deepEqual(calls, ["mark"]);
});

test("photos found one by one say when the time ran out or the model wasn't used, and so does a search for several", async () => {
  const calls = [], answers = [];
  const person = { state: "sure", orcid: "0000-0002-1825-0097", sought: { scholar: "2026-01-02" } };
  const page = screen({ locale: "en-US", state: { ...reader({ authors: ["Bo Xu", "Cy Wu"] }), permissions: { ai: true } },
    gamma: kept({ "2026-01-02": day([]), people: { dataVersion: 1, people: { "Bo Xu": person, "Cy Wu": person } } }, { backend: { call: async (name, args) => {
      calls.push([name, args.names.join()]);
      return { people: {}, problem: "", missed: [], withoutModel: false, ...answers.shift() };
    } } }) });
  await page.open();
  await page.press("Preferences");
  await page.press("See who they are…");
  answers.push({ missed: ["Bo Xu"] });
  await page.press("Find photo: Bo Xu");
  await settle(page);
  assert.match(page.text(), /The search ran out of time\. Try again\./);
  assert.doesNotMatch(page.text(), /No photo found/);
  answers.push({ withoutModel: true });
  await page.press("Find photo: Bo Xu");
  await settle(page);
  assert.match(page.text(), /No photo found\. Without your AI model, only a picture counts that is named like the person\./);
  // Whom the server had no time for comes once more, at the end.
  calls.length = 0;
  answers.push({ missed: ["Cy Wu"] }, { missed: ["Cy Wu"], withoutModel: true });
  await page.press("Find 2 photos");
  await settle(page);
  assert.deepEqual(calls, [["photos", "Bo Xu,Cy Wu"], ["photos", "Cy Wu"]]);
  // The row of Bo Xu says it still, and now the search for both.
  assert.equal(page.text().match(/Without your AI model, only a picture counts that is named like the person\./g).length, 2);
});

test("a Google Scholar search for one person can be stopped, and after Google's break the search goes on only for those still followed", async () => {
  const calls = [], timers = new Map(), names = ["Bo Xu", "Di Ma", "Ed Fu"];
  let ids = 0, gate = null, open;
  const person = { state: "sure", orcid: "0000-0002-1825-0097" };
  const props = { locale: "en-US", state: reader({ authors: names }),
    gamma: kept({ "2026-01-02": day([]), people: { dataVersion: 1, people: Object.fromEntries(names.map((name) => [name, person])) } }, { backend: { call: async (name, args) => {
      calls.push([name, args.names.join()]);
      if (gate) await gate;
      return { people: {}, left: args.names, wait: 1800 };
    } } }) };
  const page = screen(props);
  const { setTimeout: wait, clearTimeout: stop } = globalThis;
  globalThis.setTimeout = (run, time, ...more) => { if (time < 1000000) return wait(run, time, ...more); const id = "t" + ++ids; timers.set(id, run); return id; };
  globalThis.clearTimeout = (id) => typeof id === "string" ? timers.delete(id) : stop(id);
  const ring = async () => { const runs = [...timers.values()]; timers.clear(); runs.forEach((run) => run()); await settle(page); };
  const buttons = () => page.nodes().filter((node) => node.type === "button").map((node) => node.children.filter((child) => typeof child === "string").join(""));
  try {
    await page.open();
    await page.press("Preferences");
    await page.press("See who they are…");
    await page.press("Find 3 on Google Scholar");
    await settle(page);
    assert.match(page.text(), /The search for 3 more goes on at \d\d:\d\d/);
    // Ed Fu is unfollowed elsewhere meanwhile.
    props.state = { ...props.state, settings: { ...props.state.settings, authors: ["Bo Xu", "Di Ma"] }, revision: 2 };
    await settle(page);
    assert.match(page.text(), /The search for 2 more goes on at/);
    calls.length = 0;
    await ring();
    assert.deepEqual(calls, [["scholars", "Bo Xu,Di Ma"]]);
    // One person's search is the one on show. Who waits for the break waits along.
    calls.length = 0;
    await page.press("Find Google Scholar: Bo Xu");
    await settle(page);
    assert.deepEqual(calls, [["scholars", "Bo Xu"]]);
    assert.match(page.text(), /The search for 2 more goes on at.*Google Scholar allows only a few pages at a time\. The search goes on at \d\d:\d\d[^,]*, while this tab is open\./s);
    gate = new Promise((resolve) => { open = resolve; });
    await page.press("Find Google Scholar: Di Ma");
    await settle(page);
    assert.ok(buttons().includes("Stop") && !buttons().some((label) => /on Google Scholar/.test(label)), buttons().join(" | "));
    assert.match(page.text(), /Looking for Google Scholar profiles/);
    await page.press("Stop");
    open();
    await settle(page);
    assert.doesNotMatch(page.text(), /The search for \d+ more goes on at|Looking for Google Scholar profiles/);
    calls.length = 0;
    await ring();
    assert.deepEqual(calls, [], "Stop ends the wait for the break too");
  } finally { Object.assign(globalThis, { setTimeout: wait, clearTimeout: stop }); }
});

test("when arXiv doesn't answer, the Google Scholar search says so in both languages and goes on by itself", async () => {
  const names = ["Bo Xu", "Di Ma"], person = { state: "sure", orcid: "0000-0002-1825-0097" }, timers = new Map();
  let ids = 0;
  const { setTimeout: wait, clearTimeout: stop } = globalThis;
  globalThis.setTimeout = (run, time, ...more) => { if (time < 30000) return wait(run, time, ...more); const id = "t" + ++ids; timers.set(id, run); return id; };
  globalThis.clearTimeout = (id) => typeof id === "string" ? timers.delete(id) : stop(id);
  try {
    for (const [locale, [preferences, people, all, one], said] of [
      ["en-US", ["Preferences", "See who they are…", "Find 2 on Google Scholar", "Find Google Scholar: Di Ma"], [
        /arXiv didn’t answer\. The search for 2 more goes on at \d\d:\d\d[^,]*, while this tab is open\./,
        /Google Scholar allows only a few pages at a time\. The search for 1 more goes on at \d\d:\d\d[^,]*, while this tab is open\./,
        /arXiv didn’t answer\. The search goes on at \d\d:\d\d[^,]*, while this tab is open\./]],
      ["zh-CN", ["偏好设置", "查看身份…", "在 Google 学术中查找 2 人", "查找 Google 学术主页: Di Ma"], [
        /arXiv 没有响应。保持此标签页打开，将于 \d\d:\d\d 继续查找其余 2 人。/,
        /Google 学术每次只允许读取少量页面。保持此标签页打开，将于 \d\d:\d\d 继续查找其余 1 人。/,
        /arXiv 没有响应。保持此标签页打开，将于 \d\d:\d\d 继续查找。/]]]) {
      const calls = [], answers = [{ people: {}, left: names, wait: 60, why: "arxiv" },
        { people: { "Bo Xu": { ...person, scholar: "BBBBBBBBBBBJ" } }, left: ["Di Ma"], wait: 1800, why: "google" },
        { people: {}, left: ["Di Ma"], wait: 60, why: "arxiv" }, { people: { "Di Ma": { ...person, scholar: "DDDDDDDDDDDJ" } }, left: [], wait: 0 }];
      const page = screen({ locale, state: reader({ authors: names }),
        gamma: kept({ "2026-01-02": day([]), people: { dataVersion: 1, people: Object.fromEntries(names.map((name) => [name, person])) } }, { backend: { call: async (name, args) => {
          calls.push([name, args.names.join(), ...(args.again ? ["again"] : [])]);
          return answers.shift();
        } } }) });
      const ring = async () => { const runs = [...timers.values()]; timers.clear(); runs.forEach((run) => run()); await settle(page); };
      await page.open();
      await page.press(preferences);
      await page.press(people);
      await page.press(all);
      await settle(page);
      assert.match(page.text(), said[0]);
      assert.doesNotMatch(page.text(), /Google Scholar allows|Google 学术每次/);
      // It goes on by itself, and then Google's break is the reason to wait.
      await ring();
      assert.match(page.text(), said[1]);
      assert.doesNotMatch(page.text(), /arXiv didn’t answer|arXiv 没有响应/);
      // The row of one person says it too, and the search goes on for them.
      await page.press(one);
      await settle(page);
      assert.match(page.text(), said[2]);
      await ring();
      assert.deepEqual(calls, [["scholars", "Bo Xu,Di Ma"], ["scholars", "Bo Xu,Di Ma"], ["scholars", "Di Ma", "again"], ["scholars", "Di Ma"]], locale);
      assert.doesNotMatch(page.text(), /The search for \d+ more goes on at|继续查找其余/);
    }
  } finally { Object.assign(globalThis, { setTimeout: wait, clearTimeout: stop }); }
});

// Hold the viewport still until a test explicitly brings a card near.
function figureFeed(t, start, count, settings = {}) {
  const papers = Array.from({ length: count }, (_, i) => ({ id: "2612." + (start + i), title: "Paper " + i, abstract: "Atoms.", authors: ["Ada Li"], authorCount: 1, categories: ["quant-ph"] }));
  const calls = [], pages = [], timers = new Set(), near = [];
  const list = day(papers);
  const props = { locale: "en-US", state: { ...reader({ figures: "ai", ...settings }), permissions: { ai: true }, ai: { decision: { ready: true } } },
    gamma: kept({ "2026-01-02": list }, { backend: { call: async (action, { date, papers }) => {
      calls.push([action, date, papers.map(({ paper }) => paper.id)]);
      return Object.fromEntries(papers.map(({ paper, figures }) => [paper.id, figures[1]]));
    } } }) };
  const page = screen(props);
  const { fetch, DOMParser, IntersectionObserver, setTimeout, clearTimeout } = globalThis;
  t.after(() => Object.assign(globalThis, { fetch, DOMParser, IntersectionObserver, setTimeout, clearTimeout }));
  globalThis.IntersectionObserver = class {
    constructor(show) { near.push(() => show([{ isIntersecting: true }])); }
    observe() {}
    disconnect() {}
  };
  globalThis.fetch = async (url) => { pages.push(url.split("/").at(-1)); return new Response(url); };
  globalThis.DOMParser = class {
    parseFromString(url) {
      const file = (i) => ({ parentElement: { closest: () => null }, querySelector: () => null,
        querySelectorAll: () => [{ getAttribute: (key) => key === "src" ? url + "/" + i + ".png" : null }] });
      return { querySelectorAll: (name) => name === "figure.ltx_figure" ? [file(1), file(2)] : [] };
    }
  };
  globalThis.setTimeout = (run, ms, ...rest) => {
    if (ms !== 600) return setTimeout(run, ms, ...rest);
    timers.add(run);
    return run;
  };
  globalThis.clearTimeout = (id) => { if (!timers.delete(id)) clearTimeout(id); };
  return { page, props, list, ids: papers.map(({ id }) => id), calls, pages, timers, near };
}

test("the visible feed prepares ten AI choices before scrolling, then advances only over ranked cards", async (t) => {
  const { page, props, list, ids, pages, calls, timers, near } = figureFeed(t, 81000, 14);
  list.picks = 12;
  const backend = props.gamma.backend, call = backend.call;
  let release;
  const hold = new Promise((resolve) => { release = resolve; });
  backend.call = async (...args) => { const answer = await call(...args); await hold; return answer; };
  await page.open();
  assert.deepEqual(pages, ids.slice(0, 10));
  assert.deepEqual(calls, [["figure", "2026-01-02", ids.slice(0, 5)]], "a full batch goes at once and the second waits");
  release();
  await settle(page);
  assert.deepEqual(calls[1], ["figure", "2026-01-02", ids.slice(5, 10)]);
  near[2]();
  await page.open();
  assert.deepEqual(pages, ids.slice(0, 12), "reuse the page of the card that just appeared");
  assert.equal(timers.size, 1);
  props.visible = false;
  await page.open();
  assert.equal(timers.size, 0, "a hidden feed cancels the pending batch");
  props.visible = true;
  await page.open();
  await [...timers][0]();
  assert.deepEqual(calls.flatMap(([, , batch]) => batch), ids.slice(0, 12), "each paper sent once");
});

test("figure lookahead respects the model, permission, opt-out and folded rows", async (t) => {
  const { page, props, list, ids, pages, calls, timers, near } = figureFeed(t, 82000, 4, { figures: "first" });
  await page.open();
  props.state = { ...reader({ figures: "ai" }) };
  await page.open();
  props.state = { ...props.state, permissions: { ai: true }, ai: { decision: { ready: false } } };
  await page.open();
  props.state = { ...reader({ figures: "ai", prefetchFigures: false }), permissions: { ai: true }, ai: { decision: { ready: true } } };
  await page.open();
  assert.deepEqual(pages, []);
  near[1]();
  await page.open();
  assert.deepEqual(pages, [ids[1]]);
  await [...timers][0]();
  assert.deepEqual(calls, [["figure", "2026-01-02", [ids[1]]]]);
  await page.press("List view");
  props.state = { ...reader({ figures: "ai" }), permissions: { ai: true }, ai: { decision: { ready: true } } };
  await page.open();
  assert.deepEqual(pages, [ids[1]]);
  list.papers[0].figure = { label: "1", caption: "", url: "https://arxiv.org/html/" + ids[0] + "/1.png" };
  await page.press("Feed view");
  assert.deepEqual(pages, ids.slice(1), "stored figure needs no page");
});

test("leaving the feed stops prefetch and drops a late response", async (t) => {
  const { page, pages, calls, timers } = figureFeed(t, 83000, 5);
  let release;
  const hold = new Promise((resolve) => { release = resolve; }), fetch = globalThis.fetch;
  globalThis.fetch = async (url) => { const response = await fetch(url); await hold; return response; };
  await page.open();
  await page.press("Saved");
  release();
  await settle(page);
  assert.deepEqual([pages.length, calls.length, timers.size], [1, 0, 0]);
});

test("a slow date change does not restart the previous day's unsent choices", async (t) => {
  const { page, props, list, calls, timers } = figureFeed(t, 89000, 2);
  await page.open();
  assert.equal(timers.size, 1);
  let release;
  props.gamma.storage.list = () => new Promise((resolve) => { release = resolve; });
  props.gamma.storage.get = async () => day([{ ...list.papers[0], id: "2612.89003" }]);
  await page.press("Day before");
  assert.equal(timers.size, 0);
  release([{ key: "2026-01-01", updated: "earlier" }]);
  await settle(page);
  await [...timers][0]();
  assert.deepEqual(calls, [["figure", "2026-01-01", ["2612.89003"]]]);
});

test("each revision gets a fresh page and figure, shared with Followed", async (t) => {
  const { page, props, list, ids, calls, pages, timers } = figureFeed(t, 89500, 1, { includeUpdates: true });
  const dates = ["2026-01-02", "2026-01-05", "2026-01-06"];
  const lists = {};
  props.gamma.storage = kept(lists).storage;
  for (const date of dates) {
    lists[date] = date === dates[0] ? list : day([{ ...list.papers[0], revised: true }]);
    props.state = { ...props.state, storageVersion: props.state.storageVersion + 1 };
    await page.open();
    assert.equal(timers.size, 1);
    await [...timers][0]();
    await page.open();
  }
  assert.deepEqual(pages, [...ids, ...ids, ...ids]);
  assert.deepEqual(calls, dates.map((date) => ["figure", date, ids]));
  await page.press("Followed");
  assert.equal(page.text().match(/Paper 0/g)?.length, 1);
  assert.match(page.text(), /Updated/);
  assert.ok(page.nodes().some((node) => node.type === "img" && node.props.src.endsWith("/2.png")));
});

test("a refusal stops the read-ahead and honors arXiv’s Retry-After", async (t) => {
  const { page, near } = figureFeed(t, 84000, 10);
  let requests = 0, now = 100000;
  t.mock.method(Date, "now", () => now);
  globalThis.fetch = async () => { ++requests; return new Response("", { status: 429, headers: { "Retry-After": "120" } }); };
  await page.open();
  now += 60000;
  near[3]();
  await page.open();
  assert.equal(requests, 1);
});

test("lookahead waits for AI ranking and replaces pending figure picks for the same date", async (t) => {
  const { page, props, list, ids, pages, calls, timers } = figureFeed(t, 85000, 4);
  list.picks = 2;
  props.state = { ...props.state, job: { action: "refresh", progress: { message: "Ranking papers" } } };
  await page.open();
  assert.deepEqual(pages, []);
  props.state = { ...props.state, job: { action: "refresh", progress: { message: "Writing summaries" } } };
  await page.open();
  assert.equal(timers.size, 1);
  list.papers.reverse();
  await page.open();
  assert.equal(timers.size, 1);
  await [...timers][0]();
  assert.deepEqual(calls, [["figure", "2026-01-02", [ids[3], ids[2]]]]);
});

test("a paper outside the list when its answer arrived keeps the chosen figure on return", async (t) => {
  const { page, props, list, calls, timers } = figureFeed(t, 86000, 1);
  const backend = props.gamma.backend, call = backend.call;
  let release;
  const hold = new Promise((resolve) => { release = resolve; });
  backend.call = async (...args) => { const answer = await call(...args); await hold; return answer; };
  await page.open();
  const sent = [...timers][0]();
  list.picks = 0;
  await page.open();
  release();
  await sent;
  list.picks = 1;
  await page.open();
  assert.equal(calls.length, 1);
  assert.equal(timers.size, 0);
  assert.ok(page.nodes().some((node) => node.type === "img" && node.props.src.endsWith("/2.png")));
});

test("a stopped figure request can be sent again after returning to the feed", async (t) => {
  const { page, props, calls, timers } = figureFeed(t, 87000, 1);
  const backend = props.gamma.backend, call = backend.call;
  let stop;
  backend.call = () => new Promise((resolve, reject) => { stop = () => reject(new Error("Stopped")); });
  await page.open();
  const sent = [...timers][0]();
  await page.press("Saved");
  await page.press("Feed");
  backend.call = call;
  stop();
  await sent;
  assert.equal(calls.length, 1);
  assert.doesNotMatch(page.text(), /Stopped/);
});

test("the browser's visibility also pauses unsent choices", async (t) => {
  const { page, timers, calls } = figureFeed(t, 88000, 2);
  const original = globalThis.document;
  t.after(() => { globalThis.document = original; });
  let visibility;
  globalThis.document = { hidden: false, addEventListener(name, listener) { if (name === "visibilitychange") visibility = listener; } };
  await page.open();
  assert.equal(timers.size, 1);
  document.hidden = true;
  visibility();
  await page.open();
  assert.equal(timers.size, 0);
  document.hidden = false;
  visibility();
  await page.open();
  await [...timers][0]();
  assert.equal(calls.length, 1);
});

test("the stop control targets the running Gamma job or the first due call", async () => {
  const stopped = [];
  const props = { locale: "en-US", state: { ...reader(), running: true, job: { action: "match", id: "job" },
    waiting: [{ id: "later", action: "match", waitsFor: "time" }, { id: "next", action: "refresh", waitsFor: "line" }] },
    gamma: kept({ "2026-01-02": day([]) }, { backend: { stop: async (id) => stopped.push(id) } }) };
  const page = screen(props);
  await page.open();
  await page.press("Stop");
  props.state = { ...props.state, job: null };
  await page.open();
  assert.match(page.text(), /Waiting for Gamma/);
  await page.press("Stop");
  assert.deepEqual(stopped, ["job", "next"]);
});

test("stopping an interactive author search closes native progress between batches", async () => {
  const updates = [], calls = [];
  const names = Array.from({ length: 7 }, (_, i) => "Ada Li" + i);
  let finish;
  const gamma = kept({ "2026-01-02": day([]) }, {
    ui: { progress: (title) => { updates.push(title); return { update: (msg) => updates.push(msg), close: () => updates.push("closed") }; } },
    backend: { call: (action, { names }) => { calls.push([action, names]); return new Promise((resolve) => { finish = resolve; }); } },
  });
  const page = screen({ locale: "en-US", state: reader({ authors: names }), gamma });
  await page.open();
  await page.press("Followed");
  await page.press("Match people…");
  await page.press("Match 7 names");
  assert.deepEqual(updates, ["Match authors", "Match authors · 0/7"]);
  await page.press("Stop");
  finish({});
  await settle(page);
  assert.deepEqual(calls, [["identify", names.slice(0, 5)]]);
  assert.deepEqual(updates.slice(2), ["closed"]);
  assert.match(page.text(), /Match 7 names/);
});

test("only a storage conflict retries a mark, never a changed build or settings", async () => {
  const paper = { id: "2601.00001", title: "Paper", abstract: "On light.", authors: ["Cy Wu"], authorCount: 1, categories: ["quant-ph"], followed: [], matches: [] };
  for (const kind of ["settings", "build", "storage"]) {
    let count = 0;
    const gamma = kept({ "2026-01-02": day([paper]) }, { backend: { call: async () => {
      ++count;
      throw Object.assign(new Error("Conflict"), { status: 409, data: { kind } });
    } } });
    const page = screen({ locale: "en-US", state: reader({ pageSize: 10 }), gamma });
    await page.open();
    const save = page.nodes().find((node) => node.props["aria-label"] === "Save");
    await save.props.onClick();
    await settle(page);
    assert.equal(count, kind === "storage" ? 2 : 1);
  }
});
