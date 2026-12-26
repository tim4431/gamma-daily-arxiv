// node --test : how texts from arXiv are drawn, and what an export holds.
import assert from "node:assert/strict";
import test from "node:test";
import { addWords, arxivNumber, collectData, cslPapers, excerpt, explanation, follower, holdsFigure, libraryTitles, loadExport, lookUp, nextWeekday, plain, profileIn, profiles, quoted, readExport, same, typeset } from "./ui.js";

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
});

test("the export holds the choices of the reader and nothing arXiv has", async () => {
  const paper = { id: "2612.00001", title: "Kept", abstract: "Long", authors: ["Ada Li"], summary: "Short", liked: "2026-12-24T08:00:00+00:00", saved: "" };
  const values = { "2026-12-24": { papers: [{ id: "2612.00002", title: "New" }], scanned: 3, matched: 1 }, "library/2612": { dataVersion: 1, papers: { [paper.id]: paper } } };
  const gamma = {
    getState: async () => ({ settings: { categories: ["quant-ph"], authors: ["Ada Li"], libraryTitles: ["Mine"], language: "zh" }, zone: "UTC", schedules: { refresh: "0 8 * * *" } }),
    storage: { list: async () => Object.keys(values).map((key) => ({ key, updated: "now" })), get: async (key) => values[key] },
  };
  const { exported, ...data } = await collectData(gamma);
  assert.ok(Date.parse(exported));
  assert.deepEqual(data, {
    format: "daily-arxiv-export", formatVersion: 2,
    preferences: { categories: ["quant-ph"], authors: ["Ada Li"], zone: "UTC", schedules: { refresh: "0 8 * * *" } },
    papers: [{ id: "2612.00001", title: "Kept", liked: "2026-12-24T08:00:00+00:00" }],
  });
  values.people = { dataVersion: 1, people: { "Ada Li": { scholar: "AbCdEfGhIjKl" } } };
  assert.deepEqual((await collectData(gamma)).profiles, { "Ada Li": "AbCdEfGhIjKl" });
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
  assert.deepEqual(calls[0][1], { people: { "Ada Li": "AbCdEfGhIjKl" } });
  // Titles that version 0.6 kept among the settings make room there.
  calls.length = 0;
  gamma.getState = async () => ({ settings: { libraryTitles: ["Mine"] } });
  await loadExport(gamma, found, false, "zh");
  assert.deepEqual(calls, [["titles", { titles: ["Mine", "Kept"] }], configure]);
  const damaged = JSON.stringify({ ...current, preferences: { ...data.preferences, authors: null } });
  for (const bad of ["{", "[]", '{"format":"other"}', damaged]) assert.throws(() => readExport(bad), /Daily arXiv exported/);
  assert.throws(() => readExport(JSON.stringify({ ...data, formatVersion: 3 })), /newer Daily arXiv/);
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
  const { linked, linkedAs } = profiles({ "Ada M. Li": { scholar: "ada" }, "J. Ye": { scholar: "ye" } });
  assert.deepEqual(["Ada Li", "J. Ye", "Bo Li"].map(linkedAs), ["Ada M. Li", "J. Ye", ""], "a link is removed under the name it has");
  assert.deepEqual(["Ada M. Li", "Ada Li", "J. Ye", "Jun Ye", "A. Li", "Bo Li", "constructor"].map(linked), ["ada", "ada", "ye", "", "", "", ""]);
});
