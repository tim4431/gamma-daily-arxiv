// node --test : how texts from arXiv are drawn, and what an export holds.
import assert from "node:assert/strict";
import test from "node:test";
import { collectData, excerpt, explanation, libraryTitles, plain, typeset } from "./ui.js";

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

test("library import keeps only unique titles from CSL JSON within the settings budget", () => {
  assert.deepEqual(libraryTitles([{ title: "  Light,   waves  ", note: "Private", DOI: "example" },
    { title: "Light, waves" }, { title: "Entanglement" }, null, {}, { title: 5 }, { title: "  " },
    { title: "x".repeat(401) }]), ["Light, waves", "Entanglement"]);
  assert.deepEqual(libraryTitles({ title: "An object" }), []);
  const large = Array.from({ length: 200 }, (_, i) => ({ title: "Article " + i }));
  assert.equal(libraryTitles(large).length, 100);
  const long = libraryTitles(large.map(({ title }) => ({ title: title + "光".repeat(300) })));
  assert.ok(long.length > 0 && long.length < 100);
  assert.ok(Buffer.byteLength(JSON.stringify(long)) <= 16 * 1024);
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

test("the export holds the preferences, papers and lists", async () => {
  const paper = { id: "2612.00001", title: "Kept", liked: "2026-12-24T08:00:00+00:00", saved: "" };
  const list = { papers: [{ id: "2612.00002", title: "New" }], scanned: 3, matched: 1 };
  const values = { "2026-12-24": list, "library/2612": { dataVersion: 1, papers: { [paper.id]: paper } } };
  const gamma = {
    getState: async () => ({ settings: { categories: ["quant-ph"] }, zone: "UTC", schedules: { refresh: "0 8 * * *" } }),
    storage: { list: async () => Object.keys(values).map((key) => ({ key, updated: "now" })), get: async (key) => values[key] },
  };
  const { exported, ...data } = await collectData(gamma);
  assert.ok(Date.parse(exported));
  assert.deepEqual(data, {
    format: "daily-arxiv-export", formatVersion: 1,
    preferences: { categories: ["quant-ph"], zone: "UTC", schedules: { refresh: "0 8 * * *" } },
    papers: [{ ...paper, url: "https://arxiv.org/abs/2612.00001" }],
    lists: [{ date: "2026-12-24", updated: "now", ...list }],
  });
  values["library/2612"].dataVersion = 2;
  await assert.rejects(collectData(gamma), /newer Daily arXiv/);
});
