// Gamma supplies React, icons and services. This is a plain browser
// module. A clone is ready to open without bundling or installing packages.
// A list arrives from a paper, a spreadsheet or a chat, in either language.
const words = (value) => value.split(/[,，;；、\t\r\n]/).map((v) => v.replace(/\s+/g, " ").trim()).filter(Boolean);
const fold = (value) => value.toLowerCase().normalize("NFKD").replace(/\p{M}/gu, "").replace(/ß/g, "ss");
function addWords(list, value) {
  const all = new Map(list.map((name) => [fold(name), name]));
  words(value).forEach((name) => { if (!all.has(fold(name))) all.set(fold(name), name); });
  return [...all.values()];
}
const fields = ["categories", "topics", "authors", "exclude"];
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SHELF = "library/";
const PEOPLE = "people";
const TITLES = "titles";
const LAYOUT = "daily-arxiv.layout";

// Days are plain YYYY-MM-DD texts, compared and stored as such.
const localDay = (at = new Date()) => at.getFullYear() + "-" + String(at.getMonth() + 1).padStart(2, "0") + "-" + String(at.getDate()).padStart(2, "0");
function nextWeekday(day, step) {
  const at = new Date(day + "T12:00:00");
  do at.setDate(at.getDate() + step); while ([0, 6].includes(at.getDay()));
  return localDay(at);
}
const weekend = (day) => [0, 6].includes(new Date(day + "T12:00:00").getDay());
// arXiv's feed changes at midnight in New York, for each weekday.
const NEWYORK = "America/New_York";
const dayInNewYork = (at = new Date()) => new Intl.DateTimeFormat("en-CA", { timeZone: NEWYORK }).format(at);
function comesOut(day) {
  const at = new Date(day + "T05:00:00Z");   // an hour late in summer
  return new Date(at - Number(new Intl.DateTimeFormat("en-US", { hour: "numeric", hourCycle: "h23", timeZone: NEWYORK }).format(at)) * 3600000);
}

// The icons Gamma hands to a view have none of these. They share its 24-unit
// grid and stroke.
const paths = {
  Heart: ["M12 20.5 4.2 12.8a5 5 0 0 1 0-7.1 5 5 0 0 1 7.1 0l.7.7.7-.7a5 5 0 0 1 7.1 7.1Z"],
  ThumbsDown: ["M16 4H6a2 2 0 0 0-2 1.6l-1.5 7A2 2 0 0 0 4.5 15H10l-.8 3.5A2.8 2.8 0 0 0 12 22l4-8Z", "M16 3h4a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-4Z"],
  Bookmark: ["M18 21l-6-4.5L6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z"],
  Cards: ["M5 3h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M21 21v-4a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v4"],
  Lines: ["M4 6h16", "M4 12h16", "M4 18h16"],
  Hash: ["M4 9h16", "M4 15h16", "M10 3 8 21", "M16 3l-2 18"],
  Mail: ["M5 5h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2z", "m4 7 8 6 8-6"],
  Sparkle: ["M12 3l1.9 5.1a3 3 0 0 0 1.8 1.8L21 12l-5.3 2.1a3 3 0 0 0-1.8 1.8L12 21l-1.9-5.1a3 3 0 0 0-1.8-1.8L3 12l5.3-2.1a3 3 0 0 0 1.8-1.8Z"],
  Chat: ["M20.5 11.5a8 8 0 0 1-11.7 7.1L3.5 20.5l1.9-5.3a8 8 0 1 1 15.1-3.7Z"],
  Person: ["M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8Z", "M4.5 20.5a7.5 7.5 0 0 1 15 0"],
  Left: ["m15 18-6-6 6-6"],
  Right: ["m9 18 6-6-6-6"],
};

// Texts, icons and React travel together to every component.
function toolkit({ React, icons, locale, widgets, gamma }) {
  const h = React.createElement;
  const text = (en, zh) => locale.startsWith("zh") ? zh : en;
  const glyph = (name, { size = 16, filled = false } = {}) => h("svg", { width: size, height: size, viewBox: "0 0 24 24",
    fill: filled ? "currentColor" : "none", stroke: "currentColor", strokeWidth: 1.6 * 24 / size,
    strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true }, ...paths[name].map((d) => h("path", { d, key: d })));
  const date = (value, options = { month: "long", day: "numeric", year: "numeric" }) =>
    new Date(DAY.test(value) ? value + "T12:00:00" : value).toLocaleDateString(locale, options);
  const clock = (value) => new Date(value).toLocaleTimeString(locale, { hour: "2-digit", minute: "2-digit" });
  return { ...widgets, React, h, icons, locale, text, glyph, date, clock, pick: gamma.ui.pick };
}

// --------------------------------------------------------------------- TeX
// arXiv keeps the TeX of names, titles and abstracts. This draws what is
// common there. A formula with anything else stays as its author wrote it.

const pairs = (value) => Object.fromEntries(value.trim().split(/\s+/).map((v, i, all) => [v, all[i + 1]]).filter((_, i) => i % 2 === 0));
const marks = pairs("' \u0301 ` \u0300 ^ \u0302 \" \u0308 ~ \u0303 = \u0304 . \u0307 v \u030c u \u0306 c \u0327 H \u030b k \u0328 r \u030a");
const letters = pairs("ss ß ae æ AE Æ oe œ OE Œ aa å AA Å o ø O Ø l ł L Ł i ı deg °");
const symbols = pairs(`alpha α beta β gamma γ delta δ epsilon ϵ varepsilon ε zeta ζ eta η theta θ vartheta ϑ iota ι kappa κ lambda λ mu μ nu ν xi ξ
  pi π rho ρ sigma σ tau τ upsilon υ phi ϕ varphi φ chi χ psi ψ omega ω Gamma Γ Delta Δ Theta Θ Lambda Λ Xi Ξ Pi Π Sigma Σ Phi Φ Psi Ψ Omega Ω
  infty ∞ partial ∂ nabla ∇ sum ∑ prod ∏ int ∫ hbar ℏ ell ℓ dagger † ddagger ‡ prime ′ circ ∘ degree ° star ⋆ ast ∗ bullet • cdot · ldots … dots … cdots ⋯
  langle ⟨ rangle ⟩ vert | mid | lvert | rvert | Vert ‖ | ‖ { { } } % % & & # # _ _ $ $ emptyset ∅ exists ∃ forall ∀ neg ¬ angle ∠ perp ⊥ Re ℜ Im ℑ aleph ℵ square □ top ⊤
  lceil ⌈ rceil ⌉ lfloor ⌊ rfloor ⌋ uparrow ↑ downarrow ↓ colon :`);
const operators = pairs(`= = < < > > + + - − le ≤ leq ≤ leqslant ≤ ge ≥ geq ≥ geqslant ≥ ll ≪ gg ≫ ne ≠ neq ≠ equiv ≡ sim ∼ simeq ≃ approx ≈ cong ≅ propto ∝ lesssim ≲ gtrsim ≳
  times × pm ± mp ∓ otimes ⊗ oplus ⊕ to → rightarrow → leftarrow ← leftrightarrow ↔ Rightarrow ⇒ mapsto ↦ in ∈ notin ∉ subset ⊂ subseteq ⊆ cup ∪ cap ∩ setminus ∖ wedge ∧ vee ∨ parallel ∥ asymp ≍`);
const accents = pairs("hat \u0302 widehat \u0302 tilde \u0303 widetilde \u0303 bar \u0304 overline \u0304 vec \u20d7 dot \u0307 ddot \u0308");
const upright = /^(?:mathrm|mathbf|mathcal|mathbb|mathsf|mathit|mathfrak|mathscr|boldsymbol|bm|text|textrm|textit|textbf|textsc|operatorname|texttt|mbox)$/;
// These hold until their group ends: {\rm eff}.
const switches = /^(?:rm|bf|it|cal|sf|tt)$/;
const functions = /^(?:sin|cos|tan|cot|sinh|cosh|tanh|log|ln|exp|max|min|sup|inf|lim|det|tr|Tr|dim|deg|ker|arg|gcd|mod|poly|polylog|Pr)$/;
const spaces = /^(?:[,;:!> ]|quad|qquad|left|right|big|Big|bigg|Bigg|bigl|bigr|displaystyle|limits|nolimits)$/;

// Accents, dashes and quotes in running text.
const plain = (value) => value
  .replace(/\{?\\(?:(['`^"~=.])\s*|([vucHkr])(?=[\s{])\s*)\{?\\?([A-Za-z])\}?\}?/g, (_, sign, word, letter) => (letter + marks[sign || word]).normalize("NFC"))
  .replace(/\{?\\(ss|ae|AE|oe|OE|aa|AA|o|O|l|L|i|deg)(?![A-Za-z])\s?(?:\{\})?\}?/g, (_, name) => letters[name])
  .replace(/\{\\(?:em|it|bf|rm|sl|sc|tt)\s+([^{}]*)\}/g, "$1").replace(/\{\\([A-Za-z]+)\}/g, (all, name) => symbols[name] ?? all)
  .replace(/\\(?:emph|textit|textbf|texttt|textsc|textrm|text|url|mbox)\{([^{}]*)\}/g, "$1").replace(/\\([%&#_$])/g, "$1")
  .replace(/---/g, "—").replace(/--/g, "–").replace(/``/g, "“").replace(/''/g, "”");

function formula(h, source) {
  let at = 0;
  const flat = (nodes) => nodes.every((node) => typeof node === "string" || node.type === "i") ? nodes.map((node) => node.props?.children ?? node).join("") : null;
  const fail = () => { throw new Error(source); };
  const group = (nodes) => nodes.length > 1 || /[\s+−-]/.test(flat(nodes) || "") ? ["(", ...nodes, ")"] : nodes;
  function argument(small) {
    while (source[at] === " ") ++at;
    if (at >= source.length) fail();
    if (source[at] !== "{") return atom(small, []);
    ++at;
    const nodes = list(small);
    if (source[at++] !== "}") fail();
    return nodes;
  }
  function command(small, before) {
    const name = /^(?:[A-Za-z]+|.)/.exec(source.slice(at))?.[0] ?? fail();
    at += name.length;
    if (operators[name]) return operator(operators[name], small, before);
    if (symbols[name]) return [symbols[name]];
    if (functions.test(name)) return [(/[\w)]$/.test(flat(before.slice(-1)) || "") ? " " : "") + name + (/^\s*[\w\\]/.test(source.slice(at)) && !/^[_^]/.test(source.slice(at)) ? " " : "")];
    const words = /^(?:text(?:rm|it|bf|sc|tt)?|mbox)$/.test(name) && /^\s*\{([^{}]*)\}/.exec(source.slice(at));
    if (words) {
      at += words[0].length;
      return [plain(words[1])];
    }
    // \operatorname* and the empty side of \left. have a sign of their own.
    if (name === "operatorname" && source[at] === "*" || /^(?:left|right)$/.test(name) && source[at] === ".") ++at;
    if (upright.test(name) || switches.test(name)) {
      const nodes = switches.test(name) ? list(small) : argument(small);
      return [flat(nodes) ?? h("span", null, ...nodes)];
    }
    if (spaces.test(name)) return name === "!" || /^[A-Za-z]/.test(name) && !name.endsWith("quad") ? [] : [" "];
    if (accents[name]) {
      // An accent covers one letter. A bar over more would sit on the last one.
      const base = flat(argument(small));
      return [/^.\p{M}*$/u.test(base) ? (base + accents[name]).normalize("NFC") : fail()];
    }
    if (/^[dt]?frac$/.test(name)) {
      const nodes = [...group(argument(true)), "/", ...group(argument(true))];
      // What follows must not join the denominator, nor a number before it the numerator.
      const [, next, sign] = /^\s*(?:\\([A-Za-z]+|.)|(.?))/.exec(source.slice(at));
      const ends = next ? next === "right" || operators[next] : !/[\w([{^/]/.test(sign);
      return [/\d$/.test(flat(before.slice(-1)) || "") && " ", ...(ends ? nodes : ["(", ...nodes, ")"])].filter(Boolean);
    }
    if (name === "sqrt") return source[at] === "[" ? fail() : ["√", ...group(argument(small))];
    if (name === "ket") return ["|", ...argument(small), "⟩"];
    if (name === "bra") return ["⟨", ...argument(small), "|"];
    return fail();
  }
  // Room around a sign between two things, not around the minus of a negative number.
  const operator = (sign, small, before) =>
    [small || at === source.length || !before.length || /[\s([{,|]$/.test(flat(before.slice(-1)) || "") ? sign : " " + sign + " "];
  function atom(small, before) {
    const c = source[at++];
    if (c === "\\") return command(small, before);
    if (c === "^" || c === "_") return [h(c === "^" ? "sup" : "sub", null, ...argument(true))];
    if (c === "~") return [" "];
    if (c === "&" || c === "}") fail();
    if (c === "'") return ["′"];
    if (c === ",") return [source[at] === " " ? ", " : ","];
    if (operators[c]) return operator(operators[c], small, before);
    return [/[A-Za-z]/.test(c) ? h("i", null, c) : c];
  }
  function list(small) {
    const nodes = [];
    while (at < source.length && source[at] !== "}") {
      if (source[at] === " ") ++at;
      else if (source[at] === "{") nodes.push(...argument(small));
      else nodes.push(...atom(small, nodes));
    }
    return nodes;
  }
  try {
    const nodes = list(false);
    return at === source.length ? nodes : ["$" + source + "$"];
  } catch {
    return ["$" + source + "$"];
  }
}

// Two dollar signs around "5 and " are money, not mathematics.
const typeset = (h, value) => value.replace(/\\[([]([^$]+?)\\[)\]]/g, (_, inner) => "$" + inner.trim() + "$")
  .split(/((?<!\\)\$\$?(?:(?=[^\s$])(?:[^$\\]|\\.)*[^\s$]|(?=[^$]*[\\^_=<>])(?:[^$\\]|\\.)+)\$\$?)/)
  .flatMap((part, i) => i % 2 ? formula(h, part.replace(/^\$+|\$+$/g, "")) : plain(part)).filter(Boolean);

// ------------------------------------------------------------ Pages on arXiv
// arXiv shows most papers as a web page too, which any site may read. Figures
// and the notes on authors come from there, straight to this browser.

const PAGE = "https://arxiv.org/html/";
const squash = (value) => value.replace(/\s+/g, " ").trim();

// Text with its formulas in TeX, as in an abstract.
function reading(node) {
  const copy = node.cloneNode(true);
  copy.querySelectorAll("math").forEach((math) => math.replaceWith("$" + (math.getAttribute("alttext") || math.textContent) + "$"));
  return squash(copy.textContent);
}

function pageFigures(doc, id) {
  const own = new RegExp("^" + (PAGE + id).replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "(v\\d+)?/");
  return [...doc.querySelectorAll("figure.ltx_figure")].filter((figure) => !figure.parentElement.closest("figure.ltx_figure")).flatMap((figure) => {
    // Vector files come as an object. The widest panel stands for them all,
    // since the first one can be a mere legend.
    const files = [...figure.querySelectorAll("img.ltx_graphics[src], object.ltx_graphics[data]")].map((node) => ({
      url: new URL(node.getAttribute("src") || node.getAttribute("data"), PAGE + id).href,
      area: (Number(node.getAttribute("width")) || 1) * (Number(node.getAttribute("height")) || 1),
    })).filter(({ url }) => own.test(url));
    if (!files.length) return [];
    const caption = figure.querySelector(":scope > figcaption")?.cloneNode(true);
    const label = squash(caption?.querySelector(".ltx_tag")?.textContent || "").replace(/[:.]$/, "");
    caption?.querySelectorAll(".ltx_tag").forEach((tag) => tag.remove());
    return [{ url: files.reduce((a, b) => b.area > a.area ? b : a).url, label, caption: caption ? reading(caption) : "" }];
  });
}

// Who the paper names as its corresponding author. Without the words, an email
// address counts too, if only a few of the authors have one: that is how the
// journals' templates mark them. An asterisk can mean anything.
const contact = /correspond(?:ing author|ence)|contact author/i;
function pageContacts(doc, authors) {
  const creators = [...doc.querySelectorAll(".ltx_creator.ltx_role_author")].map((creator) => {
    const name = creator.querySelector(".ltx_personname")?.cloneNode(true);
    name?.querySelectorAll('sup, svg, .ltx_note, .ltx_contact, a[href*="orcid.org"]').forEach((node) => node.remove());
    const notes = [...creator.querySelectorAll(".ltx_contact, .ltx_note")];
    return { name: squash(name?.textContent || ""), said: notes.some((note) => contact.test(note.textContent) || /correspondence/.test(note.className)),
      mail: notes.some((note) => /\S@\S+\.\S/.test(note.textContent)) };
  });
  return corresponding(authors, creators, [...doc.querySelectorAll(".ltx_role_footnotetext")].map((note) => squash(note.textContent)));
}
function corresponding(authors, creators, footnotes) {
  const notes = footnotes.filter((note) => contact.test(note));
  const among = (some) => (author) => some.some(({ name }) => same(name)(author) || same(author)(name));
  const named = authors.filter((author) => among(creators.filter(({ said }) => said))(author) || notes.some((note) => note.includes(plain(author))));
  if (named.length && (named.length < authors.length || authors.length === 1)) return { names: named, said: true };
  const mailed = authors.filter(among(creators.filter(({ mail }) => mail)));
  return { names: mailed.length <= authors.length / 2 ? mailed : [], said: false };
}

// The introduction and the end say more about a result than its abstract.
// Send both ends of long papers, with a larger budget when comparing versions.
function pageText(doc, limit) {
  const text = [...doc.querySelectorAll(".ltx_p")].filter((node) => !node.closest("figure, .ltx_abstract, .ltx_authors, .ltx_note, .ltx_appendix, .ltx_bibliography"))
    .map(reading).join("\n");
  return clipText(text, limit);
}

function clipText(text, limit) {
  const start = Math.floor(limit * 5 / 8);
  return text.length > limit ? text.slice(0, start) + "\n…\n" + text.slice(start - limit + 3) : text;
}

// Whether what has arrived holds a whole figure with a file. The rest of a
// page is often most of it.
function holdsFigure(source) {
  let depth = 0, start = 0;
  for (const tag of source.matchAll(/<figure\b[^>]*>|<\/figure>/g)) {
    if (tag[0] === "</figure>") {
      depth = Math.max(0, depth - 1);
      if (!depth && /^<figure\b[^>]*\bltx_figure\b/.test(source.slice(start, start + 400)) && source.slice(start, tag.index).includes("ltx_graphics")) return true;
    } else if (!depth++) start = tag.index;
  }
  return false;
}

// A revision needs a fresh page and figure. Fall back to the announcement
// date for feeds that don't supply version numbers.
const pageId = (paper) => paper.version ? paper.id + "v" + paper.version : paper.id;
const pageKey = (paper, day) => paper.revised && !paper.version ? paper.id + " " + (day || paper.announced || "") : pageId(paper);
const pages = new Map();
let slots = 2, pausePagesUntil = 0;
const waiting = [];
async function turn(work) {
  if (slots) --slots;
  else await new Promise((go) => waiting.push(go));
  try { return await work(); } finally { if (waiting.length) waiting.shift()(); else ++slots; }
}

// Null means that arXiv has no such page. ``whole`` reads it to the end.
function readPage(paper, whole, day) {
  const id = pageId(paper);
  const version = pageKey(paper, day), key = version + (whole ? " whole" : "");
  const known = pages.get(version + " whole") || pages.get(key);
  if (known) return known;
  const result = turn(async () => {
    if (Date.now() < pausePagesUntil) throw new Error("Waiting for arXiv");
    const response = await fetch(PAGE + id, { credentials: "omit", referrerPolicy: "no-referrer" });
    if (response.status === 404) return null;
    if ([403, 429, 503].includes(response.status)) {
      const retry = response.headers.get("Retry-After");
      const until = /^\d+$/.test(retry) ? Date.now() + Number(retry) * 1000 : Date.parse(retry);
      pausePagesUntil = Math.max(pausePagesUntil, Date.now() + 15000, until || 0);
    }
    if (!response.ok) throw new Error("arXiv answered " + response.status);
    if (paper.version && response.redirected && response.url !== PAGE + id) return null;
    let source = "";
    const reader = response.body.getReader(), decoder = new TextDecoder();
    for (let part = await reader.read(); !part.done; part = await reader.read()) {
      source += decoder.decode(part.value, { stream: true });
      if (!whole && holdsFigure(source)) { reader.cancel().catch(() => {}); break; }
    }
    const doc = new DOMParser().parseFromString(source, "text/html");
    return { figures: pageFigures(doc, id), contacts: pageContacts(doc, paper.authors), text: whole ? pageText(doc, paper.version ? 40000 : 16000) : "" };
  });
  pages.set(key, result);
  result.catch(() => pages.delete(key));   // the next look tries again
  if (pages.size > 200) pages.delete(pages.keys().next().value);
  return result;
}

// ---------------------------------------------------------------- Your data

// The file holds only what the reader chose. arXiv has all the rest: the
// lists, and what a card shows of a paper. The title helps people read it.
async function collectData(gamma) {
  const { settings, zone, schedules } = await gamma.getState();
  // Titles come from the library of one Gamma, the language from its reader.
  const { libraryTitles, language, ...preferences } = settings;
  const keys = (await gamma.storage.list()).map(({ key }) => key).filter((key) => key.startsWith(SHELF));
  const shelves = (await Promise.all(keys.map((key) => gamma.storage.get(key)))).filter(Boolean);
  const linked = await gamma.storage.get(PEOPLE);
  // What the AI model chose or found isn't confirmed. A file would make it the reader's choice, so the matching finds it again.
  const people = Object.entries(linked?.people || {}).filter(([, person]) => known(person) && person.by !== "ai" && person.state !== "papers")
    .map(([name, { scholar, orcid, name: full, about, names, photo, site }]) => [name, { scholar, orcid, name: full, about, names, photo, site }]);
  if ([...shelves, ...(linked ? [linked] : [])].some((shelf) => shelf.dataVersion !== 1)) throw new Error("A newer Daily arXiv wrote this data. Update the extension to export it.");
  return {
    format: "daily-arxiv-export",
    formatVersion: 2,
    exported: new Date().toISOString(),
    preferences: { ...preferences, zone, schedules: refreshOnly(schedules) },
    ...(people.length > 0 && { people: Object.fromEntries(people) }),
    papers: shelves.flatMap((shelf) => Object.values(shelf.papers))
      .map(({ id, title, liked, disliked, dislikeReason, saved }) => ({ id, title, ...(liked && { liked }),
        ...(disliked && { disliked, ...(dislikeReason && { dislikeReason }) }), ...(saved && { saved }) })),
  };
}

function download(name, content) {
  const href = URL.createObjectURL(new Blob([content], { type: "application/json" }));
  const link = Object.assign(document.createElement("a"), { href, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(href), 2000);
}

// The clipboard takes a promise, so the copy still belongs to the click.
// Over plain HTTP a browser has no clipboard, only the older command.
async function copy(content) {
  try {
    if (typeof content === "string") await navigator.clipboard.writeText(content);
    else await navigator.clipboard.write([new ClipboardItem({ "text/plain": content.then((value) => new Blob([value], { type: "text/plain" })) })]);
    return true;
  } catch {
    const value = typeof content === "string" ? content : await content;
    const field = Object.assign(document.createElement("textarea"), { value, readOnly: true });
    document.body.append(field);
    try { field.select(); return document.execCommand("copy"); }
    finally { field.remove(); }
  }
}

// What a file holds, checked before anything is changed. The first format
// had the lists and whole papers too, which nothing here reads.
function readExport(content) {
  let data;
  try { data = JSON.parse(content); } catch { /* Not JSON at all. */ }
  const lists = [data?.papers, ...["categories", "authors", "topics"].map((key) => data?.preferences?.[key])];
  if (data?.format !== "daily-arxiv-export" || !lists.every(Array.isArray)) {
    throw new Error("Choose a file that Daily arXiv exported.");
  }
  if (![1, 2].includes(data.formatVersion)) throw new Error("A newer Daily arXiv wrote this file. Update the extension to load it.");
  // Until version 0.7, a file had only Google Scholar profiles. Someone may have
  // put a whole address there by hand. Leave out what names nobody.
  const people = Object.entries(data.people || data.profiles || {}).map(([name, value]) => {
    const text = (part) => typeof part === "string" ? part : "";
    const { scholar, orcid, name: full, about, names, photo, site } = typeof value === "string" ? { scholar: value } : value || {};
    return [name, { scholar: profileIn(text(scholar)), orcid: orcidIn(text(orcid)), name: text(full), about: text(about), names: Array.isArray(names) ? names.filter((other) => text(other).trim()) : [],
      ...((photo === "" || WEB.test(photo) || PHOTO.test(photo)) && { photo }), ...(WEB.test(site) && { site }) }];
  });
  return { ...data, people: Object.fromEntries(people.filter(([name, person]) => known(person) && name.trim())) };
}

// Library titles were a setting until version 0.6. They join the others before new settings leave them out.
async function moveTitles(gamma, { libraryTitles }) {
  if (!libraryTitles?.length) return;
  const kept = await gamma.storage.get(TITLES);
  await gamma.backend.call("titles", { titles: [...libraryTitles, ...(kept?.titles || [])] });
}

// Papers join the ones here. Preferences take the place of the old ones.
// Gives back the ids of papers that arXiv doesn't know.
async function loadExport(gamma, data, everything, language) {
  const unknown = [];
  const { zone, schedules, ...preferences } = data.preferences;
  const settings = { ...preferences, language };
  await moveTitles(gamma, (await gamma.getState()).settings);
  // A file from before version 0.7 knows only a Google Scholar profile. That
  // joins what is known here, unless it is somebody else's. A newer one can
  // add the name and photo from that profile.
  const here = (await gamma.storage.get(PEOPLE))?.people || {};
  const people = Object.entries(data.people).flatMap(([name, person]) => {
    const kept = here[name];
    if (person.orcid || person.names.length || person.site) return [[name, person]];
    const more = { ...(person.name && { name: person.name, about: person.about }), ...(person.photo !== undefined && { photo: person.photo }) }, bare = !Object.keys(more).length;
    if (!known(kept) || kept.scholar && kept.scholar !== person.scholar) return [[name, bare ? person.scholar : person]];
    return bare && kept.scholar ? [] : [[name, { ...kept, ...more, scholar: person.scholar }]];
  });
  if (people.length) await gamma.backend.call("link", { people: Object.fromEntries(people) });
  // The server asks arXiv for the papers of one call at once. The cards
  // show the people and keywords the file follows.
  for (let i = 0; everything && i < data.papers.length; i += 100) {
    const papers = data.papers.slice(i, i + 100).map((paper) => ({ id: paper?.id, liked: paper?.liked, saved: paper?.saved,
      ...(paper?.disliked && { disliked: paper.disliked, ...(paper.dislikeReason && { dislikeReason: paper.dislikeReason }) }) }));
    unknown.push(...await gamma.backend.call("restore", { papers, settings }));
  }
  await gamma.configure({ settings, zone, schedules: refreshOnly(schedules) });
  return unknown;
}

function YourData({ ui, first, checking, collect, restore }) {
  const { React, h, icons, text } = ui;
  const [note, setNote] = React.useState("");
  const [retry, setRetry] = React.useState(null);
  const [loading, setBusy] = React.useState(false);
  const busy = loading || checking;
  const file = React.useRef(null);
  const summary = ({ papers, people = {}, preferences: { authors, topics } }) => {
    const matched = Object.keys(people).length;
    const number = (list, one) => list.length + " " + one + (list.length === 1 ? "" : "s");
    return text([number(papers, "liked, disliked or saved paper"), number(authors, "followed author"), number(topics, "keyword"), ...(matched ? ["who " + matched + " of the authors " + (matched === 1 ? "is" : "are")] : [])].join(", ") + ".",
      papers.length + " 篇标记为喜欢、不喜欢或收藏的论文，" + authors.length + " 位关注的作者，" + topics.length + " 个关键词" + (matched ? "，" + matched + " 位作者的身份信息" : "") + "。");
  };
  const run = async (work) => {
    setBusy(true);
    setNote("");
    setRetry(null);
    try { await work(); }
    catch (err) { setNote(err.message || text("Couldn’t access your data.", "无法访问你的数据。")); }
    finally { setBusy(false); }
  };
  const choose = (event) => {
    const chosen = event.target.files[0];
    event.target.value = "";
    if (!chosen) return;
    return run(async () => {
      const data = readExport(await chosen.text());
      const message = [
        summary(data) + (data.exported ? text(" Exported ", "导出于 ") + ui.date(data.exported) + text(".", "。") : ""),
        text("Both choices replace your preferences. Load everything also adds the papers and fetches their abstracts from arXiv.", "两种方式都会替换偏好设置。选择“全部载入”还会添加论文，并从 arXiv 获取摘要。"),
        Object.values(data.people).some(({ scholar, photo }) => scholar || photo) && text("Both choices add author profiles. Your browser loads their photos from Google Scholar and their websites.", "两种方式都会添加作者的主页信息，浏览器随后会从 Google 学术及其个人网站加载照片。"),
      ].filter(Boolean).join("\n\n");
      const id = await ui.pick({
        title: text("Load this file", "载入此文件"), message,
        label: text("What to load", "载入内容"), confirmLabel: text("Load", "载入"),
        items: [
          { value: "preferences", label: text("Only preferences", "仅偏好设置") },
          { value: "all", label: text("Load everything", "全部载入") },
        ],
      });
      if (id === "all" || id === "preferences") await restore(data, id === "all");
    });
  };
  const serialize = (data) => JSON.stringify(data, null, 2);
  const save = async () => {
    const data = await collect();
    const name = "daily-arxiv-" + new Date().toISOString().slice(0, 10) + ".json";
    download(name, serialize(data));
    setNote(text("Exported ", "已导出 ") + summary(data));
  };
  const copyData = async () => {
    // Pass the promise in the click itself. On plain HTTP a long read can
    // outlive the gesture, so offer the prepared text on a fresh click.
    const data = retry || collect();
    const copied = await copy(retry ? serialize(retry) : data.then(serialize));
    if (!copied) setRetry(await data);
    setNote(copied ? text("Copied ", "已复制 ") + summary(await data) : text("Couldn’t copy. Try again with the prepared data.", "复制失败。数据已就绪，请重试。"));
  };
  return h(ui.Section, { title: first ? text("Used it before?", "之前用过？") : text("Your data", "你的数据") },
    h("p", { className: "daHint" }, first ? text("Load the file you exported from another Gamma.", "载入从其他 Gamma 导出的文件。")
      : text("Your preferences and the papers you liked, disliked or saved, in one small JSON file. Load it here or on another Gamma.",
        "一个小型 JSON 文件，包含偏好设置以及标记为喜欢、不喜欢或收藏的论文。可在这里或其他 Gamma 中载入。")),
    h("div", { className: "daDataActions" },
      h("input", { ref: file, type: "file", hidden: true, accept: ".json,application/json", "aria-label": text("Exported file", "导出的文件"), onChange: choose }),
      !first && h(ui.Button, { disabled: loading, onClick: () => run(save) },
      h(icons.Download, { size: 16 }), text("Export my data", "导出我的数据")),
      h(ui.Button, { disabled: busy, onClick: () => file.current.click() }, h(icons.Upload, { size: 16 }), text("Load a file…", "载入文件…")),
      !first && h(ui.Button, { variant: "ghost", disabled: loading, onClick: () => run(copyData) },
        retry ? text("Copy again", "重新复制") : text("Copy instead", "改为复制")),
      h("span", { role: "status" }, note)));
}

// -------------------------------------------------------------- Preferences

// Gamma's bibliography export is a CSL JSON array. Read it on the device and keep only its titles.
const libraryTitles = (records) => [...new Set((Array.isArray(records) ? records : [])
  .map((item) => typeof item?.title === "string" ? squash(item.title) : "").filter(Boolean))];

// ------------------------------------------------------------------ People
// Who the followed names are. The papers signed with a name lead to an ORCID
// record and a Google Scholar profile. What isn't certain is for the reader to
// say, who can also paste the link to a profile, a website or a photo.

const SCHOLAR = "https://scholar.google.com/citations";
const RECORD = "https://orcid.org/";
const profileUrl = (profile) => SCHOLAR + "?user=" + profile;
const profileIn = (value) => /^[\w-]{12}$/.exec(value.trim())?.[0] || /[?&]user=([\w-]{12})(?![\w-])/.exec(value)?.[1] || "";
const orcidIn = (value) => /(?:^|orcid\.org\/)((?:\d{4}-){3}\d{3}[\dX])\/?$/i.exec(value.trim())?.[1].toUpperCase() || "";
// A website and a photo as the server takes them, for a file that someone may have changed by hand.
const WEB = /^https?:\/\/[^\s"'<>\\]{4,2000}$/;
const PHOTO = /^data:image\/(?:jpeg|png|webp);base64,[A-Za-z0-9+/=]{4,90000}$/;
const known = (person) => !!person && person.state !== "check" && !!(person.scholar || person.orcid || person.names?.length || person.site);
const homeOf = (person) => person?.scholar ? profileUrl(person.scholar) : person?.site || "";
// Google shows a grey figure for those who have no photo there. An empty one says so.
const photoOf = (person) => person?.photo ?? (person?.scholar ? "https://scholar.googleusercontent.com/citations?view_op=medium_photo&user=" + person.scholar : "");
// "new" was never looked up, as a profile linked before version 0.7. "alone" is
// what the reader left without a person.
const standing = (person) => !person?.state ? "new" : known(person) ? "known" : person.state === "check" ? "check" : person.state === "reader" ? "alone" : "missing";

// Whom to look for on Google Scholar. Someone without papers leaves no trail.
const unlisted = (person) => ["known", "check", "missing"].includes(standing(person)) && !person.scholar && person.state !== "none";
const faceless = (person) => (known(person) || person?.state === "papers") && !photoOf(person);

// What the job after the daily check does, which isn't a check of arXiv.
const inBackground = ({ text }) => text("Gamma is matching the authors you follow in the background.", "Gamma 正在后台匹配你关注的作者。");
// Why the search for Google Scholar profiles waits: Google's break, or arXiv, which didn't answer.
const pause = ({ text }, why) => why === "arxiv" ? text("arXiv didn’t answer.", "arXiv 没有响应。") : text("Google Scholar allows only a few pages at a time.", "Google 学术每次只允许读取少量页面。");

// What a search is at, in one line.
function progress({ text }, { stage, names, done, total }) {
  const called = names.map((name) => squash(bareName(plain(name)))), of = text(": " + done + " of " + total + " done.", "，已完成 " + done + " / " + total + "。");
  return stage === "scholar" ? text("Looking for Google Scholar profiles, a few pages at a time", "正在查找 Google 学术主页，每次读取少量页面") + of
    : stage === "photo" ? text("Looking for photos of " + called.join(", "), "正在查找照片：" + called.join("、")) + of
    : text("Looking up " + called.join(", "), "正在查找 " + called.join("、")) + of;
}

// The person behind one name, and what the reader can do about it.
function Who({ ui, name, person, act, looking }) {
  const { React, h, icons, text } = ui;
  const [asking, setAsking] = React.useState(false);
  const [typed, setTyped] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const box = React.useRef(null);
  const kind = standing(person), waiting = busy || looking;
  // The AI model's choice counts until the reader keeps it or chooses another. Its ORCID record or profile stays, while a search may add to the rest.
  const chosen = kind === "known" && person.by === "ai", choices = chosen && Array.isArray(person.options) ? person.options : [];
  const picked = choices.find((one) => one.orcid ? one.orcid === person.orcid : one.scholar ? one.scholar === person.scholar : one.name === person.name && one.about === person.about);
  const others = choices.filter((one) => one !== picked);
  const run = async (work) => {
    const pressed = document.activeElement;
    act.hold?.(name);
    setBusy(true);
    setProblem("");
    // A sentence it gives back stays on show, as an error would.
    try { const said = await work(); setAsking(false); setTyped(""); if (typeof said === "string") setProblem(said); } catch (err) { setProblem(err.message); }
    setBusy(false);
    // What was pressed is disabled meanwhile, or gone after it, and so is the focus.
    requestAnimationFrame(() => {
      if (box.current && document.activeElement === document.body) (pressed.isConnected ? pressed : box.current.querySelector("input, button, a"))?.focus();
    });
  };
  const away = (href, label) => h("a", { key: label, href, target: "_blank", rel: "noopener noreferrer", className: "daText" }, label, " ", h(icons.ExternalLink, { size: 14 }));
  const press = (label, work, more = {}) => h("button", { type: "button", className: "daText", disabled: waiting, "aria-label": label + ": " + name, onClick: work, ...more }, label);
  const search = away(SCHOLAR + "?view_op=search_authors&mauthors=" + encodeURIComponent(squash(bareName(plain(name)))), text("Search Google Scholar", "在 Google 学术中搜索"));
  // Another spelling shows the reader why papers signed like that turn up.
  const about = (one, option) => h(React.Fragment, null, h("strong", null, one.name || name), one.about && h("small", null, one.about),
    one.signed ? h("small", null, text(one.papers + (one.papers === 1 ? " paper is signed " : " papers are signed ") + plain(one.signed), one.papers + " 篇论文署名为 " + plain(one.signed)))
    : one.names?.length > 0 && h("small", null, text("Also signs as ", "也署名为 ") + one.names.map(plain).join(", ")),
    one.claims && h("small", null, text(one.claims[1] === 1 ? (one.claims[0] ? "Has the only paper with this name" : "Doesn’t have the only paper with this name") : "Has " + one.claims[0] + " of the " + one.claims[1] + " latest papers with this name", "该署名最近 " + one.claims[1] + " 篇论文中，其记录包含 " + one.claims[0] + " 篇")),
    option && !one.claims && !one.signed && h("small", null, text("Has the same name. No papers tell.", "姓名相同，但没有论文可供佐证")));
  const links = (one) => [one.scholar && away(profileUrl(one.scholar), text("Google Scholar", "Google 学术")), one.orcid && away(RECORD + one.orcid, "ORCID"), one.site && away(one.site, text("Website", "个人网站"))];
  const options = (list) => h("ul", { className: "daOptions" }, ...list.map((one, i) => h("li", { key: i }, h("div", null, about(one, true), h("p", null, ...links(one))),
    h(ui.Button, { size: "sm", disabled: waiting, "aria-label": text("It’s them: ", "就是此人：") + (one.name || name) + (one.about ? ", " + one.about : ""), onClick: () => run(() => act.link(name, one)) }, text("It’s them", "就是此人")))));
  const enter = () => {
    const value = typed.trim(), profile = orcidIn(value) || profileIn(value);
    // J.W. Pan is a name, and orcid.org isn't.
    if (!profile && !WEB.test(value) && /[/@]|\.[a-z]{2}/.test(value)) setProblem(text("Paste a whole link, starting with https, or type a name.", "请粘贴以 https 开头的完整链接，或输入姓名。"));
    else run(() => profile ? act.look([name], { profile }) : WEB.test(value) ? pictured(value)
      : act.link(name, { ...(known(person) ? person : {}), names: [...person?.names || [], squash(value)] }));
  };
  const says = {
    new: looking ? text("Looking…", "正在查找…") : text("Not looked up yet", "尚未查找"),
    check: text("Is it one of these?", "是其中一位吗？"),
    known: person?.state === "papers" ? text("Website your AI model found", "你的 AI 模型找到的网站") : chosen ? text("Chosen by your AI model", "由你的 AI 模型选择")
      : person?.state !== "sure" ? text("Your choice", "你的选择")
      : person.by === "scholar" ? text("Same papers on Google Scholar", "Google 学术上的论文相同") : text("Same papers on ORCID", "ORCID 上的论文相同"),
    alone: text("Left without a profile", "未关联主页"),
    missing: person?.state === "none" ? text("No paper on arXiv is signed like this. Check the spelling.", "arXiv 上没有这样署名的论文，请检查拼写。") : text("No profile found for the author of these papers", "未找到这些论文作者的主页"),
  }[kind];
  // What the AI model found isn't confirmed.
  const sure = kind === "known" && person.state !== "papers" && !chosen;
  const label = h("span", { className: "daKind " + (sure ? "sure" : kind === "check" || person?.state === "none" ? "check" : "") }, sure && h(icons.Check, { size: 14 }), says);
  const told = (one) => faceless(one) && one.sought?.photo;
  const without = [kind === "known" && !person.scholar && person.sought?.scholar && text("No Google Scholar profile found.", "未找到 Google 学术主页。"), told(person) && text("No photo.", "没有照片。")].filter(Boolean).join(text(" ", ""));
  // A search that finds nothing new says so, unless "No photo." has just appeared. The reader's ``link`` is kept anyway.
  // Whom the time didn't suffice for wasn't searched, and without the model only a picture named like the person counts.
  const pictured = async (link) => {
    const { people: found = {}, missed = [], withoutModel } = await act.photo(name, link);
    if (missed.includes(name)) throw new Error(text("The search ran out of time. Try again.", "查找超时，请重试。"));
    const bare = withoutModel ? text("Without your AI model, only a picture counts that is named like the person.", "未使用 AI 模型时，只能识别以作者姓名命名的图片。") : "";
    if (link === undefined && photoOf(found[name] || person) === photoOf(person) && (!told(found[name]) || told(person))) throw new Error([text("No photo found.", "未找到照片。"), bare].filter(Boolean).join(text(" ", "")));
    return bare;
  };
  const photo = (words) => press(words, () => run(() => pictured()));
  return h("div", { ref: box, className: "daMatch", onKeyDown: (event) => { if (asking && event.key === "Escape") { event.stopPropagation(); setAsking(false); } } },
    // What the papers say of the AI model's choice helps to judge it.
    kind === "known" ? about(picked ? { ...person, claims: picked.claims, signed: picked.signed, papers: picked.papers } : person) : kind === "check" ? h(React.Fragment, null, label, options(person.options)) : null,
    without && h("small", null, without),
    person?.partial && h("small", null, text("Wikidata didn’t answer, so a profile may be missing.", "Wikidata 没有响应，可能缺少主页信息。")),
    asking ? h("div", { className: "daField" }, h("div", { className: "daJoin" },
      h("input", { autoFocus: true, value: typed, readOnly: busy, placeholder: "https://…", spellCheck: false, autoComplete: "off", "aria-label": text("Link to a profile, website or photo, or another spelling, for ", "主页、网站或照片的链接，或其他署名：") + name,
        onChange: (event) => setTyped(event.target.value), onKeyDown: (event) => { if (event.key === "Enter" && !event.nativeEvent.isComposing) { event.preventDefault(); if (typed.trim() && !busy) enter(); } } }),
      h(ui.Button, { disabled: busy || !typed.trim(), onClick: enter }, busy ? text("Looking…", "正在查找…") : text("Use", "使用")),
      h(ui.Button, { variant: "ghost", disabled: busy, onClick: () => setAsking(false) }, text("Cancel", "取消"))),
      h("small", null, text("Paste the link to an ORCID or Google Scholar profile, to their website or to a photo, or type another name they sign with.", "粘贴 ORCID 或 Google 学术主页、个人网站或照片的链接，或输入此人的其他署名。")),
      (kind === "known" || person?.state === "papers" || person?.photo) && h("p", null, photo(text("Look for a photo on the web", "在网上查找照片")), photoOf(person) && press(text("Remove photo", "移除照片"), () => run(() => act.photo(name, "")))))
    : h("p", null, kind !== "check" && label, ...(kind === "known" || kind === "new" ? links(person || {}) : []),
      kind === "check" && press(text("None of these", "都不是"), () => run(() => act.link(name, {}))),
      chosen && press(text("Keep", "保留"), () => run(() => act.link(name, person))),
      ["new", "missing", "alone"].includes(kind) && !looking && press(busy ? text("Looking…", "正在查找…") : kind === "new" ? text("Look up", "查找") : text("Look again", "重新查找"), () => run(() => act.find(name, kind !== "new"))),
      kind === "known" && unlisted(person) && (person.sought?.scholar ? search : press(text("Find Google Scholar", "查找 Google 学术主页"), () => run(() => act.scholar(name)))),
      faceless(person) && !person.sought?.photo && photo(text("Find photo", "查找照片")),
      !looking && press(kind === "known" ? text("Change", "更改") : text("Enter it", "手动输入"), () => { act.hold?.(name); setAsking(true); }),
      kind === "known" && press(text("Remove", "移除"), () => run(() => act.link(name, {}))),
      (kind === "missing" || kind === "alone") && search),
    chosen && others.length > 0 && !asking && h(React.Fragment, null, h("small", null, text("Or is it one of these?", "还是其中一位？")), options(others)),
    kind === "known" && busy && !asking && h("small", { role: "status" }, text("Looking…", "正在查找…")),
    problem && h("small", { role: "alert" }, problem));
}

// All followed names on one page, looked up a few at a time.
function People({ ui, names, people, matching, background, later, problem, act, close }) {
  const { React, h, icons, text } = ui;
  const [show, setShow] = React.useState("all");
  const [depth, setDepth] = React.useState(1);
  const [busy, setBusy] = React.useState(false);
  const head = React.useRef(null), foot = React.useRef(null);
  // A row keeps its place when the reader settles it, or is about to.
  const [settled, settle] = React.useState(() => new Set());
  React.useEffect(() => { head.current.focus(); }, []);
  // The search gives way to Stop, and back. The focus goes along.
  React.useEffect(() => { if (document.activeElement === document.body) foot.current.querySelector("button:last-of-type").focus(); }, [!!matching]);
  const kind = (name) => standing(people[name]), those = (test) => names.filter((name) => test(people[name]));
  const groups = { check: those((one) => standing(one) === "check"), missing: those((one) => standing(one) === "missing"), new: those((one) => standing(one) === "new"), scholar: those(unlisted), photo: those(faceless) };
  const labels = { check: text("To check ", "待确认 "), missing: text("Not found ", "未找到 "), new: text("Not looked up ", "未查找 "), scholar: text("No Google Scholar ", "无 Google 学术 "), photo: text("No photo ", "无照片 ") };
  const wanted = show === "all" ? names : names.filter((name) => groups[show].includes(name) || settled.has(name));
  const hold = (name) => settle((now) => new Set(now).add(name));
  const choice = (value, label) => h("label", { key: value }, h("input", { type: "radio", name: "daWhoShow", checked: show === value, onChange: () => { setShow(value); setDepth(1); settle(new Set()); } }), h("span", null, label));
  const single = groups.check.filter((name) => people[name].options.length === 1);
  const all = async () => {
    setBusy(true);
    try { for (const name of single) { hold(name); await act.link(name, people[name].options[0]); } } catch { /* The row that failed is still there to see. */ }
    setBusy(false);
    head.current?.focus({ preventScroll: true });
  };
  // The next search, or the one for the names on show. That one looks again for those it didn't find.
  // Whom the background job looks up and searches on Google Scholar now is its own. Photos aren't part of it.
  const theirs = new Set(background?.names || []), free = (list) => list.filter((name) => !theirs.has(name));
  const open = (group) => groups[group].filter((name) => show === group || !people[name].sought?.[group]);
  const fresh = free(groups.new), scholar = later && show !== "scholar" ? [] : free(open("scholar")), photo = open("photo");
  const anew = (group, list) => list.every((name) => people[name].sought?.[group]);
  const step = fresh.length && (show === "all" || show === "new") ? { names: fresh, start: act.match, en: "Match " + (fresh.length === 1 ? "1 name" : fresh.length + " names"), zh: "匹配 " + fresh.length + " 个姓名" }
    : scholar.length && show !== "photo" ? { names: scholar, start: act.scholars, en: (anew("scholar", scholar) ? "Look again for " : "Find ") + scholar.length + " on Google Scholar", zh: "在 Google 学术中" + (anew("scholar", scholar) ? "重新" : "") + "查找 " + scholar.length + " 人" }
    : photo.length ? { names: photo, start: act.photos, en: (anew("photo", photo) ? "Look again for " : "Find ") + (photo.length === 1 ? "1 photo" : photo.length + " photos"), zh: (anew("photo", photo) ? "重新" : "") + "查找 " + photo.length + " 张照片" } : null;
  const count = (test) => those(test).length;
  return h("div", { className: "daPreferences daLibraryPage" },
    h("div", { className: "daScroll" }, h("div", { className: "daColumn daForm" },
      h("header", null, h("h2", { ref: head, tabIndex: -1 }, text("Who do you follow?", "你关注的是谁？")),
        h("p", { className: "daHint" }, text("Papers signed with a name lead to its ORCID record, Google Scholar profile and photo. Your AI model can find more photos on websites. arXiv, ORCID, Wikidata and this model get the names. Your browser loads the photos from their sites.",
          "通过署名的论文找到作者的 ORCID 记录、Google 学术主页和照片。你的 AI 模型可以在网站上查找更多照片。arXiv、ORCID、Wikidata 和该模型会收到这些姓名。照片由浏览器从所在网站加载。"))),
      h("section", { className: "daCheck" },
        h("div", { className: "daPickHead" },
          h("small", { role: "status" }, matching ? progress(ui, matching)
            : text(count(known) + " of " + names.length + " matched to a person, " + count((one) => one?.scholar) + " on Google Scholar, " + count(photoOf) + " with a photo.", names.length + " 个姓名中，" + count(known) + " 个已确认身份，" + count((one) => one?.scholar) + " 个有 Google 学术主页，" + count(photoOf) + " 个有照片。"),
            background && !matching && " " + inBackground(ui),
            later?.names.length > 0 && matching?.stage !== "scholar" && " " + pause(ui, later.why) + text(" The search for " + later.names.length + " more goes on at " + ui.clock(later.at) + ", while this tab is open.", "保持此标签页打开，将于 " + ui.clock(later.at) + " 继续查找其余 " + later.names.length + " 人。")),
          (Object.values(groups).some((group) => group.length) || show !== "all") && h("fieldset", { className: "daChoice" }, h("legend", { className: "daQuiet" }, text("Show", "显示")), choice("all", text("All ", "全部 ") + names.length),
            ...Object.keys(groups).filter((group) => show === group || groups[group].length && (group !== "new" || groups.new.length < names.length)).map((group) => choice(group, labels[group] + groups[group].length)))),
        show === "check" && single.length > 1 && h("p", null, h("button", { type: "button", className: "daText", disabled: busy, onClick: all }, text("Confirm all " + single.length + " with a single suggestion after you looked at them", "核对后全部确认（" + single.length + " 个仅有一条建议）"))),
        h("ul", { className: "daPairs" }, ...wanted.slice(0, depth * 100).map((name) => h("li", { key: name, className: "daTwo daWhoRow" },
          h("div", { className: "daTick" }, face(ui, name), h("span", null, h("strong", null, name),
            people[name]?.latest && h("small", null, text("Latest: ", "最新论文："), h("a", { href: "https://arxiv.org/abs/" + people[name].latest.id, target: "_blank", rel: "noopener noreferrer" }, ...typeset(h, people[name].latest.title))))),
          h("span", { className: "daArrow", "aria-hidden": true }, h(icons.ArrowRight, { size: 16 })),
          h(Who, { ui, name, person: people[name], act: { ...act, hold }, looking: !!matching?.names.includes(name) && { who: kind(name) === "new", photo: true }[matching.stage] || busy && kind(name) === "check"
            || !!background?.names.includes(name) && kind(name) === "new" })))),
        wanted.length > depth * 100 && h(ui.Button, { onClick: () => setDepth(depth + 1) }, text("Show more", "显示更多"))))),
    h("footer", { ref: foot, className: "daSave" }, h("div", { className: "daColumn" },
      problem && h("span", { role: "alert" }, problem),
      h(ui.Button, { variant: step || matching ? "default" : "primary", onClick: close }, text("Done", "完成")),
      matching ? h(ui.Button, { key: "stop", onClick: act.stop }, text("Stop", "停止"))
        : step && h(ui.Button, { key: "start", variant: "primary", onClick: () => step.start(step.names) }, h(icons.Search, null), text(step.en, step.zh)))));
}


// One list of the preferences, a chip for each entry. ``field`` holds the
// entries, what is typed so far, and whether all of it is edited as text.
const entries = ({ list, typed }) => addWords(list, typed);

function Terms({ ui, label, hint, placeholder, people, act, required, disabled, field, change }) {
  const { React, h, icons, text } = ui;
  const id = React.useId();
  const box = React.useRef(null);
  const [note, setNote] = React.useState("");
  const [open, setOpen] = React.useState("");
  const all = entries(field);
  const focus = () => box.current?.querySelector("input, textarea")?.focus();
  // It can come after the switch to plain text, where all of it is typed.
  const commit = () => change((now) => now.asText ? {} : { list: entries(now), typed: "" });
  React.useEffect(() => {
    if (!note) return undefined;
    const timer = setTimeout(() => setNote(""), 2500);
    return () => clearTimeout(timer);
  }, [note]);
  // A comma ends an entry. An input method shows its own text until it is done.
  const type = (value, composing) => {
    const end = composing ? 0 : value.search(/[^,，;；、\t\r\n]*$/);
    change((now) => end ? { list: addWords(now.list, value.slice(0, end)), typed: value.slice(end).trimStart() } : { typed: value });
  };
  const paste = (event) => {
    const pasted = event.clipboardData.getData("text");
    if (words(pasted).length < 2) return;   // the field takes a single one itself
    event.preventDefault();
    const { value, selectionStart, selectionEnd } = event.currentTarget;
    const list = words(value.slice(0, selectionStart) + pasted + value.slice(selectionEnd)).join(",");
    const added = addWords(field.list, list).length - field.list.length;
    change((now) => ({ list: addWords(now.list, list), typed: "" }));
    setNote(text(added + " added", "已添加 " + added + " 项"));
  };
  const press = (event) => {
    if (event.nativeEvent.isComposing || event.keyCode === 229) return;
    if (event.key === "Enter") {
      event.preventDefault();   // it would save the whole form
      commit();
    } else if (event.key === "Backspace" && !event.currentTarget.value && field.list.length && !event.repeat) {
      event.preventDefault();
      change((now) => ({ list: now.list.slice(0, -1), typed: now.list.at(-1) || "" }));
    }
  };
  // The new chip can wrap the line. While a pointer is down, that would move
  // what it is about to click.
  const leave = () => {
    if (document.querySelector(":active")) window.addEventListener("pointerup", () => setTimeout(commit), { once: true });
    else commit();
  };
  const remove = (event, name) => {
    const at = field.list.indexOf(name), keyboard = !event.detail;
    change((now) => ({ list: now.list.filter((other) => other !== name) }));
    requestAnimationFrame(() => {
      const buttons = box.current?.querySelectorAll(".daTerm .uiClose") || [];
      if (buttons.length) buttons[Math.min(at, buttons.length - 1)].focus();
      else if (keyboard) focus();   // a finger would only bring up the keyboard
    });
  };
  const share = async () => {
    const copied = await copy(all.join(", ")).catch(() => false);
    setNote(copied ? text("Copied", "已复制") : text("Copying isn’t allowed here.", "此处无法复制。"));
  };
  const asText = () => {
    change((now) => now.asText ? { list: entries(now), typed: "", asText: false } : { list: [], typed: entries(now).join(people ? "\n" : ", "), asText: true });
    requestAnimationFrame(focus);
  };
  const shut = () => {
    setOpen("");
    box.current.querySelectorAll(".daName")[field.list.indexOf(open)]?.focus();
  };
  const action = (name, run) => h("button", { type: "button", className: "daText", disabled, onClick: run, "aria-label": name + ": " + label }, name);
  const common = { id, value: field.typed, disabled, spellCheck: false, autoComplete: "off", "aria-describedby": id + "hint" };
  return h("div", { className: "daField daTerms", ref: box },
    h("div", { className: "daTermsHead" },
      h("label", { htmlFor: id }, label, all.length > 0 && h("span", { className: "daCount" }, all.length)),
      h("small", { role: "status" }, note),
      all.length > 0 && action(text("Copy", "复制"), share),
      (people || all.length > 0 || field.asText) && action(field.asText ? text("Done", "完成") : text("Edit as text", "编辑文本"), asText)),
    field.asText ? h("textarea", { ...common, placeholder, required, rows: 2, onChange: (event) => change(() => ({ typed: event.target.value })) })
      : h("ul", { className: "daTermBox", onClick: (event) => { if (event.target === event.currentTarget) focus(); } },
        ...field.list.map((name) => h("li", { key: name, className: "daTerm" }, people ? h("button", { type: "button", className: "daName", disabled, "aria-expanded": open === name,
          title: text("Who this is", "作者身份"), onClick: () => setOpen(open === name ? "" : name) }, face(ui, name), name,
          ["check", "missing"].includes(standing(people[name])) && h("span", { className: "daAsk", role: "img", "aria-label": text("not matched to a person", "未确认身份") }, "?")) : h("span", null, name),
          h("button", { type: "button", className: "uiClose uiCloseSm", disabled, "aria-label": text("Remove ", "移除 ") + name, onClick: (event) => remove(event, name) },
            h(icons.X, { size: 14 })))),
        h("li", { key: "", className: "daTermInput" }, h("input", { ...common, placeholder: field.list.length ? "" : placeholder, required: required && !field.list.length,
          enterKeyHint: "done", onKeyDown: press, onPaste: paste, onBlur: leave, onChange: (event) => type(event.target.value, event.nativeEvent.isComposing),
          onCompositionEnd: (event) => type(event.currentTarget.value) }))),
    people && !field.asText && field.list.includes(open) && h("div", { key: open, className: "daPerson", role: "group", "aria-label": open, onKeyDown: (event) => { if (event.key === "Escape") { event.stopPropagation(); shut(); } } },
      h("header", null, face(ui, open), h("strong", null, open), h("button", { type: "button", className: "uiClose uiCloseSm", autoFocus: true, "aria-label": text("Close", "关闭"), onClick: shut }, h(icons.X, { size: 14 }))),
      h(Who, { ui, name: open, person: people[open], act }),
      !photoOf(people[open]) && h("small", null, text("Looking someone up sends the name to arXiv, ORCID and Wikidata, and asks Google Scholar for single profiles, without a name. Finding a photo asks ORCID, Wikidata and Google Scholar by their numbers, opens their websites and those your AI model suggests, and asks your AI model.",
        "查找身份时会把姓名发给 arXiv、ORCID 和 Wikidata，并向 Google 学术询问单个主页，不附姓名。查找照片时会按编号询问 ORCID、Wikidata 和 Google 学术，打开其个人网站及 AI 模型建议的网站，并询问你的 AI 模型。"))),
    h("small", { id: id + "hint" }, hint));
}

// The server queues matching after a scheduled refresh. Ignore the separate timer in old exports.
const refreshOnly = (schedules) => schedules?.refresh ? { refresh: schedules.refresh } : {};
function schedulesFor(daily) {
  if (!daily) return {};
  const [hour, minute] = daily.split(":").map(Number);
  return { refresh: [minute, hour, "*", "*", "*"].join(" ") };
}

// The model is an account choice. Never save the name (or permission) in a draft or export.
function Models({ ui, state, allowAi, checking }) {
  const { h, text } = ui;
  const allowed = state.permissions?.ai;
  const row = (task, label, features) => {
    const status = allowed && state.ai?.[task], model = status?.model;
    return h("div", { className: "daModel" },
      h("strong", null, label),
      model && h("span", null, [model.label, model.provider].filter(Boolean).join(" · ")),
      h("small", null, features),
      status && !status.ready && h("small", { className: "daAsk" }, status.message || text("Unavailable", "暂不可用")));
  };
  const requests = allowed && state.ai?.today?.requests;
  return h(ui.Section, { title: text("AI models", "AI 模型") },
    row("decision", text("Decisions", "决策"), text("Ranking, figure selection, author matching and photo selection", "推荐评分、选择论文配图、确认作者身份和挑选头像")),
    row("chat", text("Chat", "聊天"), text("Summaries and website suggestions for author photos", "论文摘要和查找作者头像时的网站建议")),
    !allowed && h("div", { className: "daDataActions" },
      h(ui.Button, { size: "sm", disabled: checking, onClick: allowAi }, text("Allow AI", "允许使用 AI")),
      h("small", null, text("Allow access to see the models. AI features are optional.", "授权后可查看模型。所有 AI 功能均为可选。"))),
    h("small", null, text("Set each model in Settings → AI → Models. To use one for all tasks, choose it in Settings → Extensions → Daily arXiv → Options → Permissions → Model.",
      "在设置 → AI → 模型中分别选择。若要统一使用一个模型，请到设置 → 扩展 → Daily arXiv → 选项 → 权限 → 模型。")),
    Number.isInteger(requests) && h("small", null, text("Requests today (UTC) · ", "今日请求次数（UTC）· ") + requests));
}

// Only names are merged, even when the file is a full Daily arXiv export.
function authorNames(content, json) {
  if (!json) return words(content);
  const value = JSON.parse(content);
  const names = value?.format === "daily-arxiv-export" ? value.preferences?.authors : value;
  if (!Array.isArray(names) || !names.every((name) => typeof name === "string")) return [];
  return words(names.join("\n"));
}

function Preferences({ ui, state, titles, checking, first, save, allowAi, collect, restore, addPapers, people, within, openPeople, onReload, onCancel, onDone }) {
  const { React, h, icons, text } = ui;
  // Compared by content: allowing the AI makes a new revision too.
  const stored = JSON.stringify([state.settings, state.daily, state.zone]);
  const learned = React.useMemo(() => titles.join("\n"), [titles]);
  const current = () => ({
    stored, learned,
    ...Object.fromEntries(fields.map((key) => [key, { list: state.settings[key], typed: "", asText: false }])),
    ranking: state.settings.personalized === false ? "matches" : state.settings.aiRanking ? "ai" : "local",
    pageSize: state.settings.pageSize ?? 25, titles: null, prefetchFigures: state.settings.prefetchFigures ?? true,
    figures: state.settings.figures || "first", summaries: !!state.settings.summaries, saveOnAdd: !!state.settings.saveOnAdd,
    includeUpdates: !!state.settings.includeUpdates, aiMatching: !!state.settings.aiMatching, matchDaily: !!state.settings.matchDaily,
    notify: !!state.daily, daily: state.daily || "08:00", zone: state.zone,
  });
  const [draft, edit] = React.useState(current);
  const file = React.useRef(null);
  const [reading, setReading] = React.useState(false);
  const [fileError, setFileError] = React.useState("");
  const changed = draft.stored !== stored || !!draft.titles && draft.learned !== learned;
  const imported = draft.titles || titles;   // null until this form changes them
  const authorFile = React.useRef(null);
  const [authorNote, setAuthorNote] = React.useState("");
  const authors = distinct(entries(draft.authors));
  const personalized = draft.ranking !== "matches";
  const readAuthors = async (event) => {
    const file = event.target.files[0];
    if (!file) return;
    event.target.value = "";
    setReading(true);
    try {
      const names = authorNames(await file.text(), /\.json$/i.test(file.name));
      if (!names.length) throw new Error();
      const list = distinct([...authors, ...names]);
      set("authors", { list, typed: "", asText: false });
      const added = list.length - authors.length;
      setAuthorNote(text(added + " added. Review before saving.", "已添加 " + added + " 位，请核对后保存。"));
    } catch {
      setAuthorNote(text("Choose a text list or a JSON array of names.", "请选择纯文本名单或由姓名组成的 JSON 数组。"));
    } finally { setReading(false); }
  };
  const unmatched = authors.filter((name) => !known(people[name])).length;
  // When arXiv's next list comes out, on the clock of the reminder.
  const turnsAt = () => {
    try { return comesOut(nextWeekday(dayInNewYork(), 1)).toLocaleTimeString(ui.locale, { hour: "2-digit", minute: "2-digit", timeZone: draft.zone.trim() }); } catch { return ""; }
  };
  const set = (key, value) => edit((prev) => ({ ...prev, [key]: value }));
  const readTitles = async (event) => {
    const bibliography = event.target.files[0];
    if (!bibliography) return;
    event.target.value = "";
    setReading(true);
    setFileError("");
    try {
      const found = libraryTitles(JSON.parse(await bibliography.text()));
      if (!found.length) throw new Error();
      set("titles", found);
    } catch {
      setFileError(text("Choose a CSL JSON bibliography with paper titles.", "请选择含有论文标题的 CSL JSON 书目文件。"));
    } finally {
      setReading(false);
    }
  };
  // Who somebody is depends on the field they work in, saved or not.
  const categories = entries(draft.categories);
  const terms = (key, label, placeholder, hint) => h(Terms, { ui, label, placeholder, hint, act: within(categories), people: key === "authors" && people, required: key === "categories", disabled: checking || reading,
    field: draft[key], change: (next) => edit((prev) => ({ ...prev, [key]: { ...prev[key], ...next(prev[key]) } })) });
  const toggle = (key, label, hint) => h(ui.Toggle, {
    label, hint, checked: draft[key], disabled: checking || reading,
    onChange: (checked) => checked && ["summaries", "aiMatching"].includes(key) ? withAi(key, true) : set(key, checked),
  });
  // Gamma asks once whether this extension may use the AI.
  const withAi = async (key, value) => { if (await allowAi()) set(key, value); };
  const option = (key, value, label, hint) => h("label", { key: value },
    h("input", { type: "radio", name: key, value, checked: draft[key] === value, disabled: checking || reading,
      onChange: () => value === "ai" ? withAi(key, value) : set(key, value) }),
    h("span", null, label, hint && h("small", null, hint)));
  const submit = async (event) => {
    event.preventDefault();
    if (changed || checking || reading) return;
    const settings = Object.fromEntries(fields.map((key) => [key, entries(draft[key])]));
    settings.authors = authors;
    settings.personalized = personalized;
    settings.aiRanking = draft.ranking === "ai";
    for (const key of ["includeUpdates", "pageSize", "figures", "prefetchFigures", "summaries", "saveOnAdd", "aiMatching", "matchDaily"]) settings[key] = draft[key];
    settings.language = ui.locale;   // of the summaries
    if (await save({ settings, zone: draft.zone.trim(), daily: draft.notify ? draft.daily : "", revision: state.revision, titles: draft.titles })) onDone();
  };

  return h("form", { className: "daPreferences", onSubmit: submit },
    h("div", { className: "daScroll" },
      h("div", { className: "daColumn daForm" },
        h("header", null,
          h("h2", null, first ? text("What do you want to follow?", "你想关注什么？") : text("Feed preferences", "动态偏好设置")),
          h("p", { className: "daHint" }, text("Choose arXiv categories, then add authors or keywords to guide your feed. Press Enter after each one, or paste a list with commas.",
            "先选择 arXiv 分类，再添加感兴趣的作者或关键词。每输入一项按回车键，也可以粘贴用逗号分隔的列表。"))),
        h(ui.Section, null,
          terms("categories", text("arXiv categories", "arXiv 分类"), "quant-ph, cs.LG", text("arXiv’s own codes, such as quant-ph or cs.LG.", "使用 arXiv 的分类代码，例如 quant-ph 或 cs.LG。")),
          terms("topics", text("Keywords", "关键词"), "optical tweezers, Rydberg atoms",
            personalized ? text("Titles and repeated mentions in the abstract carry more weight.", "优先推荐标题中出现或摘要中多次提及关键词的论文。")
              : text("Match phrases in the title or abstract.", "在标题或摘要中查找短语。")),
          terms("authors", text("Followed authors", "关注的作者"), "Ada Lovelace, A. Einstein",
            text("Paste one full name per line, given name first. Initials like A. Li can match several people. Click a name to check its identity.",
              "可粘贴名单，每行一个全名，名在前、姓在后。A. Li 这样的缩写可能匹配多人。点击姓名可核对身份。")),
          h("div", { className: "daDataActions daAuthors" },
            h("input", { ref: authorFile, type: "file", hidden: true, accept: ".txt,.json,text/plain,application/json", onChange: readAuthors }),
            h(ui.Button, { size: "sm", disabled: checking || reading, onClick: () => authorFile.current.click() },
              h(icons.Upload, { size: 16 }), text("Import names…", "导入名单…")),
            h("small", { role: "status" }, authorNote || text("Add names from TXT or JSON. Duplicates are skipped.", "从 TXT 或 JSON 追加姓名，自动去重。"))),
          authors.length > 0 && h("div", { className: "daMatched" }, h("small", { role: "status" }, unmatched ? text((authors.length - unmatched) + " of " + authors.length + " matched to a person.", authors.length + " 位作者中有 " + (authors.length - unmatched) + " 位已确认身份。")
            : text("All matched to a person.", "均已确认身份。")),
            h("button", { type: "button", className: "daText", disabled: checking, onClick: () => openPeople(authors, categories) }, unmatched ? text("Match people…", "匹配作者…") : text("See who they are…", "查看身份…"))),
          authors.length > 0 && toggle("aiMatching", text("Your AI model settles uncertain matches", "由你的 AI 模型确认不确定的匹配"),
            text("Decisions compares candidates from ORCID, Wikidata and Google Scholar with the titles and coauthors on arXiv. You can review its choice.",
            "决策模型根据 arXiv 论文标题和合作者，比对 ORCID、Wikidata 和 Google 学术上的候选人。你可以核对结果。")),
          terms("exclude", text("Muted phrases", "屏蔽短语"), "review, survey",
            text("Skip papers containing these phrases.", "忽略包含这些短语的论文。")),
          toggle("includeUpdates", text("Include updated papers", "推荐旧论文的新版本"),
            text("Consider revisions in arXiv’s latest list, even for papers you’ve seen before.",
              "将 arXiv 最新公告中的修订版纳入推荐，包括之前推荐过的论文。")),
          h("fieldset", { className: "daRanking" },
            h("legend", null, text("How to recommend papers", "推荐方式")),
            option("ranking", "matches", text("Matches only", "仅匹配关注"),
              text("Keep followed authors and literal keyword matches. With no follows, show the newest papers. No AI.",
                "仅保留关注的作者和直接命中关键词的论文。未设置关注时按最新排序。无需 AI。")),
            option("ranking", "local", text("Personalized", "个性化推荐"),
              text("Use likes, saves and library titles to find related work. Give less weight to papers like those you dislike. No AI.",
                "根据喜欢、收藏和文库标题推荐相关论文。如果你标记了“不喜欢”，类似论文的排名会降低。无需 AI。")),
            option("ranking", "ai", text("Personalized with AI", "个性化推荐 + AI"),
              text("Start with personalized results. Decisions then rates the papers and can match keywords even when the wording differs.",
                "先展示个性化结果，再由决策模型为论文评分，识别措辞不同但符合关键词的论文。"))),
          draft.ranking === "ai" && h("small", null, text("About 100 candidates per request, including papers outside the feed. The model gets titles, opening text and first authors, follows, muted phrases and a sample of liked, saved and imported titles.",
            "每次请求约评估 100 篇候选论文，包含动态之外的论文。模型会收到标题、摘要开头、前几位作者、关注项、屏蔽短语及部分喜欢、收藏和导入的标题。")),
          h("fieldset", { className: "daChoice" }, h("legend", null, text("Papers per batch", "每批论文数")),
            ...[10, 25, 50, 100].map((size) => option("pageSize", size, size))),
          h("small", null, text("Sets the initial feed size for each day and how many to show each time you ask for more.", "决定每日动态首次显示的篇数，以及每次加载更多的篇数。")),
          (personalized || imported.length > 0) && h("div", { className: "daLibrary" },
            personalized && h("small", null, text("Start with papers you already have. Add them to your Saved list, or import only the titles of a folder you exported as Bibliography → CSL JSON.",
              "从已有的论文开始：把它们加入收藏，或将文件夹导出为书目 → CSL JSON，只导入标题。")),
            h("div", { className: "daDataActions" },
              h("input", { ref: file, type: "file", hidden: true, accept: ".json,application/json,application/vnd.citationstyles.csl+json", onChange: readTitles }),
              personalized && h(ui.Button, { size: "sm", disabled: checking || reading, onClick: addPapers },
                h(icons.Book, { size: 16 }), text("Add from library…", "从文库添加…")),
              personalized && h(ui.Button, { size: "sm", variant: "ghost", disabled: checking || reading, onClick: () => file.current.click() },
                imported.length ? text("Replace library titles…", "替换文库标题…") : text("Import titles only…", "仅导入标题…")),
              imported.length > 0 && h(ui.Button, { size: "sm", variant: "ghost", disabled: checking || reading,
                onClick: () => { set("titles", []); setFileError(""); } }, text("Remove titles", "移除标题"))),
            fileError && h("small", { role: "alert" }, fileError),
            imported.length > 0 && h("details", null,
              h("summary", null, text("Library titles", "文库标题") + " (" + imported.length + ")"),
              h("ol", null, ...imported.map((title) => h("li", { key: title }, title)))))),
        h(ui.Section, { title: text("Cards", "卡片") },
          h("fieldset", { className: "daChoice" }, h("legend", null, text("Figure", "图片")),
            option("figures", "off", text("None", "无")), option("figures", "first", text("First one", "第一张")), option("figures", "ai", text("AI’s choice", "AI 选择"))),
          draft.figures === "ai" && h("small", null, text("Decisions reads captions for up to five papers per request. The first figure appears while you wait.", "决策模型根据图注选图，每次最多处理五篇。等待期间先显示第一张图。")),
          draft.figures === "ai" && toggle("prefetchFigures", text("Prepare figures ahead", "提前选图"),
            text("While the feed is open, prepare up to ten upcoming cards. This can use data and AI requests for papers you skip. Turn off to wait until a card is near the screen.",
            "打开动态时提前为后续最多 10 篇论文选图。即使跳过也可能产生流量和 AI 请求。关闭后仅在卡片接近屏幕时选图。")),
          toggle("summaries", text("AI summaries", "AI 摘要"),
            text("Chat writes two or three sentences per paper in the feed, five papers per request.",
            "聊天模型为动态中的每篇论文写两三句话，每次请求处理五篇。")),
          toggle("saveOnAdd", text("Save papers I add to the library", "收藏我添加到文库的论文"),
            text("Add to library then also puts the paper on your Saved list.", "点击“添加到文库”时，论文也会加入收藏。"))),
        h(Models, { ui, state, allowAi, checking }),
        !first && h(ui.Section, { title: text("In the AI chat", "在 AI 聊天中") },
          h("small", null, text("Ask AI below a paper takes it to the chat for your question. To find, like, dislike or save papers or follow people there, type @ and choose Daily arXiv.",
            "点击论文下方的“问 AI”，可在聊天中就该论文提问。要在聊天中查找论文、标记喜欢或不喜欢、收藏论文或关注作者，请输入 @ 并选择 Daily arXiv。"))),
        h(ui.Section, null,
          toggle("notify", text("Daily Inbox reminder", "每日收件箱提醒"),
            text("Gamma gets each day’s list while the server is running, even with this tab closed, and tells you when it has papers from what you follow.",
            "服务器运行时，即使关闭标签页，Gamma 也会获取每天的列表，并在有你关注的论文时提醒你。")),
          draft.notify && h("div", { className: "daPair" },
            h(ui.Input, { type: "time", label: text("Time", "时间"), required: true, value: draft.daily, disabled: checking,
              onChange: (value) => set("daily", value) }),
            h(ui.Input, { label: text("Time zone", "时区"), value: draft.zone, placeholder: "America/Los_Angeles", disabled: checking, spellCheck: false,
              onChange: (value) => set("zone", value) })),
          draft.notify && turnsAt() && h("small", null, text("arXiv’s list changes at " + turnsAt() + " in this time zone, from Monday to Friday in New York. A check before that gets the list of the day before.", "arXiv 的列表在此时区的 " + turnsAt() + " 更新（纽约时间周一至周五）。在此之前检查，得到的是前一天的列表。")),
          draft.notify && toggle("matchDaily", text("Match new authors after each daily check", "每日检查后匹配新作者"),
            text("After a successful daily check, Gamma looks up the authors you follow whom nobody looked up yet, then the Google Scholar profiles of those without one, for up to about eight minutes. arXiv, ORCID and Wikidata get their names. Google Scholar is only asked for single profiles and gets no name. Your AI model gets the names if it settles uncertain matches.",
            "每日检查成功后，Gamma 会查找尚未查找过的关注作者，再查找没有 Google 学术主页者的主页，最多约八分钟。arXiv、ORCID 和 Wikidata 会收到这些姓名。Google 学术只会被询问单个主页，不会收到姓名。若由 AI 模型确认不确定的匹配，模型也会收到这些姓名。"))),
        h(YourData, { ui, first, checking, collect, restore }))),
    h("footer", { className: "daSave" },
      h("div", { className: "daColumn" },
        onCancel && h(ui.Button, { disabled: checking, onClick: onCancel }, text("Cancel", "取消")),
        changed && !checking && h("span", { role: "alert" }, text("Preferences changed elsewhere.", "偏好设置已在别处更改。")),
        changed && !checking ? h(ui.Button, { key: "reload", disabled: reading,
          onClick: () => { edit(current()); setFileError(""); setAuthorNote(""); onReload(); } },
          text("Reload preferences", "重新加载偏好设置"))
        : h(ui.Button, { variant: "primary", disabled: checking || reading, type: "submit" },
          h(icons.Search, null), first ? text("Find papers", "查找论文") : text("Save and refresh", "保存并刷新")))));
}

// ------------------------------------------------------------ Your library
// Papers of the library become saved papers. First the reader chooses them,
// then the screen shows which arXiv paper each one is, before anything is kept.

// Year and month, then four digits until 2014 and five since. So 2023.0415.pdf is a date.
const RECENT = "(?:0[7-9]|1[0-4])(?:0[1-9]|1[0-2])\\.\\d{4}|(?:1[5-9]|[2-9]\\d)(?:0[1-9]|1[0-2])\\.\\d{5}";
const NUMBER = new RegExp("(?:^|arxiv[.:]\\s*|arxiv\\.org/(?:abs|pdf|html)/)(" + RECENT + "|[a-z-]+(?:\\.[a-z]{2})?/\\d{7})(?!\\d)", "i");
// The first arXiv number in these values. Old ones can name a subclass, as in math.GT/0309136.
function arxivNumber(...values) {
  for (const value of values) {
    const found = NUMBER.exec(typeof value === "string" ? value.trim() : "");
    if (found) return found[1].toLowerCase().replace(/\.[a-z]{2}\//, "/");
  }
  return "";
}

// A PDF without a record is often named after its number, as in 2601.12345v2.pdf.
const FILE = new RegExp("^(?:arxiv[\\s_:.-]*)?(" + RECENT + ")(?:v\\d+)?(?:\\.pdf)?$", "i");
// Titles are compared by their letters alone.
const titleKey = (title) => parts(title).join("");

// One shape for a paper from the workspace and one from a CSL JSON file.
const entry = ({ id, title, authors, year, doi, arxivId, url, folders }) => {
  const bare = (doi || "").replace(/^\s*(?:https?:\/\/(?:dx\.)?doi\.org\/|doi:\s*)/i, "").trim();
  // Without a record, the title is the name of the file.
  const words = squash(title.replace(/<\/?[a-z][^<>]*>/gi, "").replace(/\.pdf\s*$/i, ""));
  return { key: id, title: words, letters: titleKey(words), authors, year, doi: bare, arxiv: arxivNumber(arxivId, bare, url, FILE.exec(title.trim())?.[1]), place: folders.join(" · ") };
};
const cslPapers = (records) => (Array.isArray(records) ? records : []).flatMap((item, i) => typeof item?.title !== "string" || !item.title.trim() ? [] : [entry({
  id: "file:" + i, title: item.title, folders: [],
  authors: (Array.isArray(item.author) ? item.author : []).map((name) => squash([name?.given, name?.["non-dropping-particle"], name?.family].filter(Boolean).join(" ") || name?.literal || "")).filter(Boolean),
  year: String(item.issued?.["date-parts"]?.[0]?.[0] ?? ""), doi: typeof item.DOI === "string" ? item.DOI : "", arxivId: item.number, url: item.URL,
})]);

// Asks for the papers with a number at once and searches for the rest, also
// when a number turns out to be wrong. ``ask`` answers {key: pair}.
async function lookUp(papers, ask, tell) {
  const rest = papers.filter((paper) => !paper.arxiv), known = papers.filter((paper) => paper.arxiv);
  // The server compares a large collaboration by its first 199 authors and the last one, so the rest stays here.
  const send = async (batch) => {
    const found = await ask(batch.map(({ key, title, authors, doi, arxiv }) => ({ key, title: FILE.test(title) ? "" : title, authors: [...authors.slice(0, 199), ...authors.slice(199).slice(-1)], doi, arxiv })));
    return batch.map((paper) => [paper, found[paper.key] || null]);
  };
  while (known.length) {
    const pairs = await send(known.splice(0, 50));
    rest.push(...pairs.filter(([, pair]) => !pair).map(([paper]) => ({ ...paper, arxiv: "" })));
    if (!tell(pairs.filter(([, pair]) => pair))) return;
  }
  while (rest.length) if (!tell(await send(rest.splice(0, 10)))) return;
}

// Enough of the authors to compare two papers by.
const signed = (text, authors, count = authors.length) => count > 3 ? plain(authors[0]) + " … " + plain(authors.at(-1)) + text(" (" + count + " authors)", "（" + count + " 位作者）") : authors.map(plain).join(", ");

function Library({ ui, gamma, library, tried, call, close, done }) {
  const { React, h, icons, text, glyph } = ui;
  const [papers, setPapers] = React.useState(null);
  const [chosen, choose] = React.useState(() => new Set());
  const [pairs, setPairs] = React.useState(null);   // null while choosing
  const [picked, pick] = React.useState(() => new Map());
  const [query, setQuery] = React.useState("");
  const [show, setShow] = React.useState("all");
  const [depth, setDepth] = React.useState(1);
  const [asking, setAsking] = React.useState("");
  const [fixing, setFixing] = React.useState(false);   // one correction at a time
  const [busy, setBusy] = React.useState("");
  const [problem, setProblem] = React.useState("");
  const rows = React.useRef(null), corrected = React.useRef("");
  const file = React.useRef(null), head = React.useRef(null), turn = React.useRef(0);
  const checking = !!pairs;
  React.useEffect(() => { head.current.focus(); head.current.closest(".daScroll").scrollTop = 0; }, [checking]);
  React.useEffect(() => () => { ++turn.current; }, []);
  // The field of a correction closes. Its row keeps the focus.
  React.useEffect(() => {
    const row = !asking && [...(rows.current?.children || [])].find((other) => other.dataset.key === corrected.current);
    if (row) (row.querySelector(".daMatch button") || row.querySelector(".daMatch a"))?.focus();
    corrected.current = asking;
  }, [asking]);
  React.useEffect(() => {
    const mine = ++turn.current;
    setBusy("list");
    gamma.workspace.papers().then((found) => { if (turn.current === mine) setPapers(found.map(entry)); }, (err) => { if (turn.current === mine) setProblem(err.message); })
      .finally(() => { if (turn.current === mine) setBusy(""); });
  }, []);
  const savedAs = (number) => !!library.get(number)?.saved;
  // The library doesn't know the number of every paper that was saved from it.
  const savedTitles = React.useMemo(() => new Set([...library.values()].filter(({ saved }) => saved).map(({ title }) => titleKey(title)).filter(Boolean)), [library]);
  const isSaved = (paper) => savedAs(paper.arxiv) || savedTitles.has(paper.letters);
  // What "Select all" means: not saved, and first of all what wasn't looked up yet.
  const rest = (some) => {
    const open = some.filter((paper) => !isSaved(paper)), fresh = open.filter((paper) => !tried.has(paper.letters));
    return fresh.length ? fresh : open;
  };
  const read = async (event) => {
    const source = event.target.files[0];
    event.target.value = "";
    if (!source) return;
    setProblem("");
    let found = [];
    try { found = cslPapers(JSON.parse(await source.text())); } catch { /* Not JSON at all. */ }
    if (!found.length) { setProblem(text("Choose a CSL JSON bibliography with paper titles.", "请选择含有论文标题的 CSL JSON 书目文件。")); return; }
    ++turn.current;
    setBusy("");
    setPapers(found);
    setQuery("");
    choose(new Set(rest(found).map((paper) => paper.key)));
  };

  const all = papers || [];
  const asked = all.filter((paper) => chosen.has(paper.key));
  // Looks up the chosen papers that have no answer yet.
  const search = async (known = new Map()) => {
    const mine = ++turn.current;
    setPairs(known);
    setProblem("");
    setBusy("pairs");
    try {
      await lookUp(asked.filter((paper) => !known.has(paper.key)), (batch) => call("pair", { papers: batch }), (found) => {
        if (turn.current !== mine) return false;
        found.forEach(([paper]) => tried.add(paper.letters));
        setPairs((before) => new Map([...before, ...found.map(([paper, pair]) => [paper.key, pair])]));
        return true;
      });
    } catch (err) { if (turn.current === mine) setProblem(err.message); }
    if (turn.current === mine) setBusy("");
  };
  const back = () => { ++turn.current; setBusy(""); setProblem(""); setPairs(null); setShow("all"); setAsking(""); setFixing(false); pick(new Map()); };
  const correct = async (paper, value) => {
    const number = arxivNumber(value);
    if (!number) throw new Error(text("Enter a number such as 2601.12345, or a link to arXiv.", "请输入编号（如 2601.12345）或 arXiv 链接。"));
    const mine = turn.current;
    let pair;
    setFixing(true);
    try { pair = (await call("pair", { papers: [{ key: paper.key, title: "", authors: [], doi: "", arxiv: number }] }))[paper.key]; }
    finally { if (turn.current === mine) setFixing(false); }
    if (turn.current !== mine) return;   // the reader went back
    if (!pair) throw new Error(text("arXiv has no paper ", "arXiv 上没有论文 ") + number + text(".", "。"));
    setPairs((before) => new Map(before).set(paper.key, { ...pair, by: "reader", sure: true, group: group(before.get(paper.key)) }));
    pick((before) => new Map(before).set(paper.key, true));
    setAsking("");
  };
  // A row keeps its group when the reader corrects it, so it doesn't jump away.
  const group = (pair) => pair === undefined ? "" : pair?.group ?? (!pair ? "missing" : savedAs(pair.paper.id) || pair.sure ? "" : "check");
  const wanted = (paper) => { const pair = pairs.get(paper.key); return !!pair && !savedAs(pair.paper.id) && (picked.get(paper.key) ?? pair.sure); };
  const saving = checking ? new Map(asked.filter(wanted).map((paper) => [pairs.get(paper.key).paper.id, pairs.get(paper.key).paper])) : new Map();
  const save = async () => {
    const found = [...saving.values()];
    setBusy("save");
    setProblem("");
    try {
      for (let i = 0; i < found.length; i += 50) await call("save", { papers: found.slice(i, i + 50) });
      done(found.length);
    } catch (err) { setProblem(err.message); setBusy(""); }
  };

  const number = (count) => text(count + (count === 1 ? " paper" : " papers"), " " + count + " 篇论文");
  const facts = (...parts) => h("small", null, parts.filter(Boolean).join(" · "));
  const more = (length) => length > depth * 100 && h(ui.Button, { onClick: () => setDepth(depth + 1) }, text("Show more", "显示更多"));
  let body, foot;
  if (!checking) {
    const term = query.trim().toLowerCase();
    const shown = term ? all.filter((paper) => [paper.title, ...paper.authors, paper.place, paper.arxiv, paper.doi, paper.year].join("\n").toLowerCase().includes(term)) : all;
    const open = rest(shown);
    const ticked = open.filter((paper) => chosen.has(paper.key)).length;
    const tick = (keys, on) => choose((before) => { const next = new Set(before); keys.forEach((key) => on ? next.add(key) : next.delete(key)); return next; });
    body = papers === null ? busy ? h("p", { role: "status" }, text("Reading your library…", "正在读取文库…"))
      : h(Empty, { ui, icon: h(icons.Book, { size: 20 }), title: text("Choose a bibliography file", "选择书目文件"), action: h(ui.Button, { variant: "primary", onClick: () => file.current.click() }, h(icons.Upload, { size: 16 }), text("Choose a file…", "选择文件…")) },
        text("In Gamma, export a folder with Export → Bibliography → CSL JSON. Then choose that file here.", "在 Gamma 中将文件夹导出为书目 → CSL JSON，然后在此选择该文件。"))
    : !all.length ? h(Empty, { ui, icon: h(icons.Book, { size: 20 }), title: text("No papers in this library", "文库中没有论文") })
    : h("section", { className: "daPick" },
      h("div", { className: "daPickHead" },
        h("label", { className: "daSearch" }, h(icons.Search, { size: 16 }), h("input", { type: "search", value: query, onChange: (event) => { setQuery(event.target.value); setDepth(1); },
          placeholder: text("Filter by title, author or folder", "按标题、作者或文件夹筛选"), "aria-label": text("Filter your library", "筛选文库") })),
        open.length > 0 && h("label", { className: "daTick" }, h("input", { type: "checkbox", checked: ticked === open.length, ref: (box) => { if (box) box.indeterminate = ticked > 0 && ticked < open.length; },
          onChange: () => tick(open.map((paper) => paper.key), ticked < open.length) }), h("span", null, text("Select all " + open.length, "全选 " + open.length + " 篇")))),
      shown.length ? h("ul", { className: "daPairs" }, ...shown.slice(0, depth * 100).map((paper) => {
        const saved = savedAs(paper.arxiv);
        return h("li", { key: paper.key }, h("label", { className: "daTick" },
          h("input", { type: "checkbox", disabled: saved, checked: saved || chosen.has(paper.key), onChange: (event) => tick([paper.key], event.target.checked) }),
          h("span", null, h("strong", null, ...typeset(h, paper.title)), facts(signed(text, paper.authors), paper.year, paper.place)),
          h("small", { className: "daKind" }, isSaved(paper) ? text("Already saved", "已收藏") : tried.has(paper.letters) ? text("Looked up", "已查找") : paper.arxiv && "arXiv:" + paper.arxiv)));
      })) : h("p", { className: "daHint" }, text("Nothing in your library matches.", "文库中没有匹配的论文。")), more(shown.length));
    foot = [h(ui.Button, { key: "cancel", onClick: close }, text("Cancel", "取消")),
      h(ui.Button, { key: "find", variant: "primary", disabled: !asked.length, onClick: () => { setDepth(1); search(); } },
        h(icons.Search, null), asked.length ? text("Find " + number(asked.length) + " on arXiv", "在 arXiv 查找" + number(asked.length)) : text("Find on arXiv", "在 arXiv 查找"))];
  } else {
    const groups = { check: [], missing: [], "": [] };
    asked.forEach((paper) => groups[group(pairs.get(paper.key))].push(paper));
    const left = { check: groups.check.filter((paper) => !picked.has(paper.key)).length, missing: groups.missing.filter((paper) => !pairs.get(paper.key)).length };
    const current = show !== "all" && groups[show].length ? show : "all";
    const shown = current === "all" ? asked : groups[current];
    const reason = ({ by, sure, paper }) => savedAs(paper.id) ? ["", text("Already saved", "已收藏")]
      : by === "reader" ? ["sure", text("Your choice", "你的选择")]
      : by === "number" ? sure ? ["sure", text("Same arXiv number", "arXiv 编号相同")] : ["check", text("Same number, other title", "编号相同，标题不同")]
      : by === "doi" ? ["sure", text("Same DOI", "DOI 相同")] : sure ? ["sure", text("Same title and author", "标题和作者相同")]
      : ["check", by === "title" ? text("Same title. Is it the same?", "标题相同，是同一篇吗？") : text("Similar. Is it the same?", "相似，是同一篇吗？")];
    const choice = (value, label) => h("label", { key: value }, h("input", { type: "radio", name: "daShow", checked: current === value, onChange: () => { setShow(value); setDepth(1); } }), h("span", null, label));
    const answered = asked.filter((paper) => pairs.has(paper.key)).length;
    body = h("section", { className: "daCheck" },
      h("div", { className: "daPickHead" },
        h("small", { role: "status" }, busy === "pairs" ? text("Looking on arXiv: " + answered + " of " + asked.length + "…", "正在 arXiv 查找：" + answered + " / " + asked.length + "…")
          : text(asked.filter((paper) => pairs.get(paper.key)).length + " of " + asked.length + " found on arXiv.", asked.length + " 篇中有 " + asked.filter((paper) => pairs.get(paper.key)).length + " 篇在 arXiv 上找到。")),
        (groups.check.length > 0 || groups.missing.length > 0) && h("fieldset", { className: "daChoice" }, h("legend", { className: "daQuiet" }, text("Show", "显示")), choice("all", text("All ", "全部 ") + asked.length),
          groups.check.length > 0 && choice("check", text("To check ", "待确认 ") + left.check), groups.missing.length > 0 && choice("missing", text("Not found ", "未找到 ") + left.missing))),
      current === "check" && left.check > 1 && h("p", null, h("button", { type: "button", className: "daText", disabled: busy === "save", onClick: () => pick((before) => new Map([...before, ...groups.check.filter((paper) => !before.has(paper.key)).map((paper) => [paper.key, true])])) },
        text("Tick all " + left.check + " after you looked at them", "核对后全部勾选（" + left.check + " 篇）"))),
      h("div", { className: "daPairHead", "aria-hidden": true }, h("span", null, text("In your library", "你的文库")), h("span", null, text("On arXiv", "arXiv"))),
      h("ul", { ref: rows, className: "daPairs" }, ...shown.slice(0, depth * 100).map((paper) => {
        const pair = pairs.get(paper.key), saved = !!pair && savedAs(pair.paper.id);
        const [kind, words] = pair ? reason(pair) : [];
        const change = (label) => h("button", { type: "button", className: "daText", disabled: busy === "save" || fixing, "aria-label": label + ": " + paper.title, onClick: () => setAsking(paper.key) }, label);
        return h("li", { key: paper.key, "data-key": paper.key, className: "daTwo" + (pair && !wanted(paper) && !saved ? " off" : "") },
          h("label", { className: "daTick" }, h("input", { type: "checkbox", disabled: !pair || saved || busy === "save", checked: saved || wanted(paper), "aria-label": text("Save ", "收藏 ") + paper.title,
            onChange: (event) => { const on = event.target.checked; pick((before) => new Map(before).set(paper.key, on)); } }),
          h("span", null, h("strong", null, ...typeset(h, paper.title)), facts(signed(text, paper.authors), paper.year))),
          h("span", { className: "daArrow", "aria-hidden": true }, h(icons.ArrowRight, { size: 16 })),
          h("div", { className: "daMatch" }, asking === paper.key ? h(Correct, { ui, paper, correct, cancel: () => setAsking("") })
            : pair ? h(React.Fragment, null, h("a", { href: "https://arxiv.org/abs/" + pair.paper.id, target: "_blank", rel: "noopener noreferrer" }, ...typeset(h, pair.paper.title)),
              facts(signed(text, pair.paper.authors, pair.paper.authorCount), "arXiv:" + pair.paper.id),
              h("p", null, h("span", { className: "daKind " + kind }, kind === "sure" && h(icons.Check, { size: 14 }), words), !saved && change(text("Change", "更改"))))
            : pair === null ? h("p", null, h("span", { className: "daKind" }, text("Not found on arXiv", "未在 arXiv 找到")), change(text("Enter it", "手动输入")))
            : h("small", null, busy === "pairs" ? text("Looking…", "正在查找…") : text("Not looked up", "尚未查找"))));
      })), more(shown.length));
    foot = [busy !== "pairs" && answered < asked.length && h(ui.Button, { key: "again", disabled: !!busy || fixing, onClick: () => search(pairs) }, h(icons.Refresh, null), text("Look up the rest", "继续查找")),
      h(ui.Button, { key: "back", disabled: busy === "save", onClick: back }, text("Back", "返回")),
      h(ui.Button, { key: "save", variant: "primary", disabled: !saving.size || !!busy || fixing, onClick: save },
        glyph("Bookmark"), busy === "save" ? text("Saving…", "正在收藏…") : saving.size ? text("Save " + number(saving.size), "收藏" + number(saving.size)) : text("Save", "收藏"))];
  }
  return h("div", { className: "daPreferences daLibraryPage" },
    h("div", { className: "daScroll" }, h("div", { className: "daColumn daForm" },
      h("header", null, h("h2", { ref: head, tabIndex: -1 }, checking ? text("Is each pair the same paper?", "每一对是同一篇论文吗？") : text("Add papers from your library", "从文库添加论文")),
        h("p", { className: "daHint" }, checking ? text("Ticked papers join your Saved list. Open a title to compare, or enter the right arXiv number.", "勾选的论文会加入收藏。可打开标题核对，或输入正确的 arXiv 编号。")
          : text("Choose papers to find on arXiv. arXiv gets their numbers, or their titles, authors and DOIs. Your library stays as it is.", "选择要在 arXiv 查找的论文。arXiv 会收到其编号，或标题、作者和 DOI。你的文库不会改变。")),
        !checking && papers !== null && h("p", null, h("button", { type: "button", className: "daText", onClick: () => file.current.click() }, text("Choose a bibliography file instead…", "改为选择书目文件…")))),
      body)),
    h("input", { ref: file, type: "file", hidden: true, accept: ".json,application/json,application/vnd.citationstyles.csl+json", "aria-label": text("Bibliography file", "书目文件"), onChange: read }),
    h("footer", { className: "daSave" }, h("div", { className: "daColumn" },
      problem && h("span", { role: "alert" }, problem), ...foot)));
}

// The reader names the arXiv paper of one row.
function Correct({ ui, paper, correct, cancel }) {
  const { React, h, text } = ui;
  const [value, setValue] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [problem, setProblem] = React.useState("");
  const field = React.useRef(null);
  const send = async () => {
    if (busy) return;
    setBusy(true);
    setProblem("");
    try { await correct(paper, value); } catch (err) { setProblem(err.message); setBusy(false); field.current?.focus(); }
  };
  return h("div", { className: "daField", onKeyDown: (event) => { if (event.key === "Escape") { event.stopPropagation(); if (!busy) cancel(); } } },
    h("div", { className: "daJoin" },
      h("input", { ref: field, autoFocus: true, value, readOnly: busy, placeholder: "2601.12345", spellCheck: false, "aria-label": text("arXiv number or link for ", "arXiv 编号或链接：") + paper.title, onChange: (event) => setValue(event.target.value),
        onKeyDown: (event) => { if (event.key === "Enter" && !event.nativeEvent.isComposing && value.trim()) send(); } }),
      h(ui.Button, { disabled: busy || !value.trim(), onClick: send }, busy ? text("Looking…", "正在查找…") : text("Use", "使用")),
      h(ui.Button, { variant: "ghost", disabled: busy, onClick: cancel }, text("Cancel", "取消"))),
    problem && h("small", { role: "alert" }, problem));
}

// ------------------------------------------------------------------- Papers

const readable = (paper) => ({ ...paper, authors: paper.authors.map(plain) });
// A pasted list can name the affiliation too, as in Ada Li (Some Lab).
const bareName = (name) => name.replace(/\([^()]*\)/g, " ");
const initials = (name) => {
  const all = bareName(name).split(/\s+/).filter(Boolean);
  return ((all[0]?.[0] || "?") + (all.length > 1 ? all.at(-1)[0] : "")).toUpperCase();
};
const parts = (value) => fold(plain(value)).match(/[\p{L}\p{N}]+/gu) || [];
// The server's rule: one surname, and given names that agree or abbreviate each
// other. Jian-Wei is Jianwei, and a middle initial can be missing.
const nameParts = (name) => parts(bareName(name));
// Each author once, as the server keeps them: Jian-Wei Pan and Jianwei Pan are one.
const distinct = (names) => {
  const kept = new Map();
  for (const name of names) {
    const all = nameParts(name), surname = all.pop() ?? name, key = all.join("") + " " + surname;
    if (!kept.has(key)) kept.set(key, name);
  }
  return [...kept.values()];
};
const same = (name) => (followed) => {
  const wanted = nameParts(followed), person = nameParts(name);
  if (!wanted.length || !person.length || wanted.pop() !== person.pop()) return false;
  if (wanted.join("") === person.join("")) return true;
  const given = wanted.length > person.length ? wanted.filter((part, i) => !i || part.length > 1) : wanted;
  return given.length <= person.length && given.every((part, i) =>
    part === person[i] || part[0] === person[i][0] && Math.min(part.length, person[i].length) === 1);
};
// Finds the followed name that covers an author, if any. ``others`` has more names
// that some of them sign with. A long list asks for many names on every render.
function follower(followed, others = {}) {
  const surnames = new Map(), found = new Map();
  for (const name of followed) for (const signature of [name, ...others[name]?.names || []]) {
    const surname = nameParts(signature).at(-1);
    surnames.set(surname, [...(surnames.get(surname) || []), [name, signature]]);
  }
  return (name) => {
    if (!found.has(name)) found.set(name, surnames.get(nameParts(name).at(-1))?.find(([, signature]) => same(name)(signature))?.[0]);
    return found.get(name);
  };
}

// The server's rule for keywords. So a new one counts for the lists that are here already.
const LETTER = "[\\p{L}\\p{N}_]", GAP = "[ ‐–—-]";
const PHRASE = new RegExp("^" + LETTER + "+(?:" + GAP + LETTER + "+)*$", "u");
const noun = (word) => /^[a-z]{3,}$/.test(word) && !/^..s$/.test(word) && !/(?:ss|is|us|ics|ies|ous|as)$/.test(word);
function phrase(term, variants) {
  let value = fold(term).replace(/[\\^$.*+?()[\]{}|/]/g, "\\$&"), required = fold(term);
  if (variants && PHRASE.test(required)) {
    const all = required.split(new RegExp(GAP)), last = all.at(-1);
    if (/^[A-Z]{3,8}s?$/.test(term)) all.splice(-1, 1, term.replace(/s$/, "").toLowerCase() + "s?");
    else if (noun(last)) all.splice(-1, 1, last.replace(/s$/, "") + "s?");
    value = all.join(GAP);
    required = all.map((word) => word.replace(/s\?$/, "")).reduce((a, b) => b.length > a.length ? b : a);
  }
  return { term, required, regex: new RegExp("(?<!" + LETTER + ")" + value + "(?!" + LETTER + ")", "u") };
}
const texts = new WeakMap();
function keywords(topics, variants) {
  const phrases = topics.map((term) => phrase(term, variants)), found = new WeakMap();
  return (paper) => {
    if (!phrases.length) return [];
    if (!texts.has(paper)) texts.set(paper, [fold(paper.title), fold(paper.abstract)]);
    if (!found.has(paper)) found.set(paper, phrases.filter(({ required, regex }) => texts.get(paper).some((text) => text.includes(required) && regex.test(text))).map(({ term }) => term));
    return found.get(paper);
  };
}

// Whether a list was made for all that is followed now. Following less changes nothing in it.
function covers({ made, categories = [] }, settings, people) {
  if (!made) return false;
  const within = (some, all) => { const set = new Set(all); return some.every((one) => set.has(one)); };
  return settings.categories.length === categories.length && within(settings.categories, categories) && within(settings.topics, made.topics) && within(made.exclude, settings.exclude)
    && within(settings.authors.flatMap((name) => [name, ...people?.[name]?.names || []]), made.authors);
}

// Eight collaborator colours come with the host. A name keeps its colour.
const tone = (name) => "peer-" + [...name].reduce((sum, c) => (sum * 31 + c.codePointAt(0)) >>> 0, 7) % 8;
// The photo covers the initials. Without one they stay.
const face = ({ h, photo }, name) => {
  const src = photo(name);
  return h("span", { className: "daFace " + tone(name), "aria-hidden": true }, initials(name), src && h("img", { key: src, alt: "", loading: "lazy", decoding: "async", referrerPolicy: "no-referrer",
    src, onError: (event) => { event.currentTarget.hidden = true; } }));
};
// A photo of somebody else would be worse than none. So a name with only an
// initial, as in W. Zhang, stands for nobody but itself.
function profiles(people) {
  const full = (name) => nameParts(name).length > 1 && nameParts(name)[0].length > 1;
  const find = follower(Object.keys(people).filter(full), people);
  const who = (name) => people[Object.hasOwn(people, name) ? name : full(name) && find(name)];
  return { photo: (name) => photoOf(who(name)), linked: (name) => homeOf(who(name)) };
}

// A late keyword deserves a visible preview too. Prefer a sentence boundary
// near it and keep dollar-delimited formulas intact at both ends.
function excerpt(value, limit = 230, focus = 0) {
  if (value.length <= limit + 60) return value;
  const signs = value.replace(/\\\$/g, "  ");
  const inFormula = (at) => signs.slice(0, at).split("$").length % 2 === 0;
  let start = 0;
  if (focus > limit / 2 && focus < value.length) {
    const sentence = value.lastIndexOf(". ", focus);
    start = sentence >= focus - limit / 2 ? sentence + 2 : value.lastIndexOf(" ", focus - Math.floor(limit / 3)) + 1;
    if (inFormula(start)) {
      const close = signs.indexOf("$", start);
      start = close >= 0 && close < focus ? close + 1 : signs.lastIndexOf("$", start - 1);
    }
  }
  let end = start + limit;
  if (end >= value.length - 60) end = value.length;
  else {
    const space = value.lastIndexOf(" ", end);
    if (space > start) end = space;
    if (inFormula(end)) end = signs.lastIndexOf("$", end - 1);
  }
  return (start ? "… " : "") + value.slice(start, end).trim();
}

// A page read ahead of the reader and a card reaching the screen can both
// offer the same paper. Send it once, in a batch belonging to a single day.
function figureChoices(backend, problem) {
  const chosen = new Map(), asked = new Set(), waiting = new Map();
  let timer, busy = false, failed = false, generation = 0;
  function cancel() {
    ++generation;
    clearTimeout(timer);
    timer = null;
    failed = false;
    asked.clear();
    waiting.clear();
  }
  function add(day, paper, figures) {
    if (failed) return false;
    const key = pageKey(paper, day);
    if (!figures || figures.length < 2 || chosen.has(key) || asked.has(key)) return;
    asked.add(key);
    // The server keeps up to 1,000 characters of each caption.
    const short = (value) => value.length > 1000 ? value.slice(0, 999) + "…" : value;
    waiting.set(key, { key, day, paper, figures: figures.map(({ url, label, caption }) => ({ url, label: short(label), caption: short(caption) })) });
    if (busy) return;
    // A steady stream of pages mustn't keep putting off the first batch.
    if (waiting.size >= 5) send();
    else timer ??= setTimeout(send, 600);
  }
  async function send() {
    clearTimeout(timer);
    timer = null;
    busy = true;
    while (waiting.size) {
      const current = generation, day = waiting.values().next().value.day;
      const batch = [...waiting.values()].filter((item) => item.day === day).slice(0, 5);
      for (const { key } of batch) waiting.delete(key);
      try {
        const answer = await backend.call("figure", { date: day, papers: batch.map(({ paper, figures }) => ({ paper, figures })) });
        // A paper can drop out of the day's picks before the answer arrives
        // and reappear later. Keep the choice even if the day couldn't.
        for (const { key, paper: { id } } of batch) if (answer?.[id]) {
          chosen.set(key, answer[id]);
          waiting.delete(key);
        }
      } catch (err) {
        // A failure from a previous list mustn't clear the new one's work.
        if (generation !== current) continue;
        cancel();
        failed = true;
        problem(err);
      }
    }
    busy = false;
  }
  return { add, cancel, chosen };
}

// Start with ten ranked cards, then stay ten ahead. Read one page at a
// time, leaving the other slot for visible cards or a summary. A filter,
// another list, or hiding the view stops the walk after the current page.
function useAhead(React, list, editions, choose) {
  const [cursor, move] = React.useState({ list, next: 0 });
  const next = cursor.list === list ? cursor.next : 0;
  const ahead = choose ? editions.flatMap(({ day, data }) => data.papers.map((paper) => ({ day, paper })))
    .slice(next, next + 10).filter(({ paper }) => !paper.figure) : [];
  // Likes, progress reports and new summaries don't change the reading order.
  const order = ahead.map(({ day, paper }) => day + "/" + paper.id).join(" ");
  React.useEffect(() => {
    if (!choose) return undefined;
    let current = true;
    async function prepare() {
      for (const { day, paper } of ahead) {
        const found = await readPage(paper, true, day);
        if (!current || choose(day, paper, found?.figures) === false) return;
      }
    }
    prepare().catch(() => { /* Stop on the first failure. Cards still load on demand. */ });
    return () => { current = false; };
  }, [choose, order]);
  return choose && ((index) => move((last) => last.list === list && last.next > index ? last : { list, next: index + 1 }));
}

// Load the card on approach even if the reader skipped ahead.
function usePage({ ui, original, figures, wanted, choose, day, visible, advance, index }) {
  const { React } = ui;
  const card = React.useRef(null);
  const [near, setNear] = React.useState(false);
  const [page, setPage] = React.useState(null);
  React.useEffect(() => {
    if (!visible) return undefined;
    const watch = new IntersectionObserver((entries) => {
      if (!entries.some((entry) => entry.isIntersecting)) return;
      watch.disconnect();
      setNear(true);
      advance?.(index);
    }, { rootMargin: "300px" });
    watch.observe(card.current);
    return () => watch.disconnect();
  }, [visible, choose, index]);
  const chosen = original.figure;
  const read = visible && near && (wanted || figures === "first" || figures === "ai" && !chosen);
  const selecting = figures === "ai" && !chosen && choose;
  React.useEffect(() => {
    if (!read) return undefined;
    let current = true;
    readPage(original, !!selecting, day).then((found) => {
      if (!current) return;
      setPage(found);
      if (selecting) selecting(day, original, found?.figures);
    }, () => { /* The card does without. */ });
    return () => { current = false; };
  }, [read, selecting, day, original.id, original.version]);
  return { card, contacts: page?.contacts || { names: [] }, picture: figures === "off" ? null : (figures === "ai" && chosen) || page?.figures[0] };
}

// What the AI chat gets of a paper. Gamma's assistant can read all of it by this id.
const quoted = ({ id, title, authors, authorCount, abstract }) => ["**" + title + "**",
  authors.join(", ") + (authorCount > authors.length ? " (" + authorCount + " authors)" : "")
  + " · [arXiv:" + id + "](https://arxiv.org/abs/" + id + ")", abstract].join("\n\n");

function Similar({ ui, result, library, mark, search, pending }) {
  const { h, text, date, glyph } = ui;
  const { papers, online, canSearch } = result;
  const row = (paper) => {
    const saved = !!library.get(paper.id)?.saved;
    const name = saved ? text("Remove from saved", "取消收藏") : text("Save", "收藏");
    const source = paper.listed ? date(paper.listed) : paper.source === "library" ? text("Liked or saved", "喜欢或收藏") : "arXiv";
    return h("li", { key: paper.id },
      h("div", null,
        h("a", { href: "https://arxiv.org/abs/" + pageId(paper), target: "_blank", rel: "noopener noreferrer" }, ...typeset(h, paper.title)),
        h("p", { className: "daMeta" }, [paper.authors[0] && plain(paper.authors[0]), source, ...paper.terms].filter(Boolean).join(" · "))),
      h("button", { type: "button", className: "daAct", "aria-label": name + " · " + paper.title, title: name, "aria-pressed": saved,
        onClick: () => mark(paper, "saved") }, glyph("Bookmark", { size: 18, filled: saved })));
  };
  return h("div", { className: "daRelated" },
    papers.length ? h("ul", null, ...papers.map(row)) : h("p", { className: "daHint" },
      online ? text("No close matches found.", "没有找到相似论文。") : text("No close matches in your lists yet.", "目前的列表中还没有相似论文。")),
    !online && canSearch && h("div", { className: "daExtend" },
      h(ui.Button, { size: "sm", disabled: pending, onClick: search }, text("Search arXiv too", "同时搜索 arXiv")),
      h("small", null, text("Sends title keywords and your categories to arXiv.", "会将标题关键词和所选分类发送给 arXiv。"))),
    online && h("small", null, text("Includes results from arXiv.", "已搜索 arXiv 并合并结果。")));
}

function Versions({ ui, result, original, call, allowAi }) {
  const { React, h, date, text, glyph } = ui;
  const { before, after, changes, latest, source } = result;
  const [busy, setBusy] = React.useState(false);
  const [summary, setSummary] = React.useState("");
  const [error, setError] = React.useState("");
  const active = React.useRef(true);
  React.useEffect(() => { active.current = true; return () => { active.current = false; }; }, []);
  const compare = async () => {
    setError("");
    setBusy(true);
    try {
      if (!await allowAi() || !active.current) return;
      const pages = await Promise.all([before, after].map(({ version }) => readPage({ ...original, version }, true)));
      if (!active.current) return;
      if (pages.some((page) => !page?.text.trim())) {
        setError(text("arXiv needs to provide readable HTML for both versions. You can still open the versions above.",
          "需要两个版本都有可读的 arXiv 网页正文。仍可通过上方链接查看原文。"));
        return;
      }
      const answer = await call("compare", { id: result.id, before: before.version, after: after.version,
        texts: pages.map((page) => page.text), language: ui.locale });
      setSummary(answer.summary);
    } catch (err) { setError(err.message); } finally { setBusy(false); }
  };
  const link = ({ url, version, date: when }) => h("a", { href: url, target: "_blank", rel: "noopener noreferrer" },
    "v" + version, when && h("span", null, date(when, { year: "numeric", month: "short", day: "numeric" })));
  const labels = { title: text("Title", "标题"), authors: text("Authors", "作者"), abstract: text("Abstract", "摘要"),
    comment: text("Comments", "备注"), journal: text("Journal reference", "期刊信息"), doi: "DOI" };
  const side = (version, value) => h("p", null, h("small", null, "v" + version), h("span", null, ...typeset(h, value || "—")));
  return h("div", { className: "daVersions" },
    h("div", { className: "daVersionLinks" }, link(before), "→", link(after)),
    latest && h("p", { className: "daHint" }, text("The announcement had no version number. Showing the latest two versions on arXiv.",
      "这条公告未注明版本号，显示的是 arXiv 上最新的两个版本。")),
    changes.length ? changes.map((change) => h("details", { key: change.field, open: change.before.length + change.after.length < 600 },
      h("summary", null, labels[change.field]), side(before.version, change.before), side(after.version, change.after))) :
      h("p", null, text("No differences in the available metadata. The paper text may still have changed.", "可用的元数据没有变化，论文正文仍可能有修改。")),
    source === "stored" && h("small", null, text("Compared fields available in your lists.", "仅对比列表中已保存的字段。")),
    h("div", { className: "daExtend" },
      summary ? h("p", { className: "daSummary" }, h("small", null, text("AI comparison", "AI 对比")), ...typeset(h, summary)) :
        h(ui.Button, { size: "sm", disabled: busy, onClick: compare }, glyph("Sparkle", { size: 14 }),
          busy ? text("Comparing…", "正在对比…") : text("Compare excerpts with AI", "用 AI 对比正文节选")),
      h("small", null, text("AI reads excerpts from both HTML versions. Sections, figures and equations may be missing.",
        "AI 会读取两版 HTML 正文节选，可能遗漏部分章节、图片和公式。"))),
    error && h("p", { role: "alert" }, error));
}

function usePaper(props) {
  const { ui, paper, original, entry, folded, figures, mark, importPdf, saveOnAdd, summarize, quote } = props;
  const { React, h, icons, text, glyph } = ui;
  const [open, setOpen] = React.useState(false);
  const [popped, setPopped] = React.useState("");
  const [people, setPeople] = React.useState(false);
  const [writing, setWriting] = React.useState(false);
  const [panel, setPanel] = React.useState(null);
  const details = React.useRef(null), menu = React.useRef(null);
  React.useEffect(() => {
    if (panel) details.current?.focus();
  }, [panel?.kind]);
  const closePanel = () => {
    setPanel(null);
    menu.current?.querySelector("button")?.focus();
  };
  const heading = React.useId();
  const url = "https://arxiv.org/abs/" + pageId(paper);
  const link = { href: url, target: "_blank", rel: "noopener noreferrer" };
  const toggle = (name, icon, label, done) => {
    const on = !!entry?.[name];
    return h("button", { type: "button", className: "daAct da-" + name + (on && popped === name ? " pop" : ""), "aria-pressed": on, "aria-label": label,
      title: on ? done : label, onClick: () => { setPopped(on ? "" : name); mark(original, name); } },
    glyph(icon, { size: 20, filled: on }), h("span", null, label));
  };
  const disliked = !!entry?.disliked;
  const reasons = {
    not_interested: text("Dislike this paper", "不喜欢这篇论文"),
    not_relevant: text("Not my area", "不是我的研究方向"),
    too_old: text("Too old", "论文太旧"),
    already_read: text("Already read", "已经读过"),
  };
  const reason = disliked && (entry.dislikeReason || "not_interested");
  const menuLabel = disliked ? text("More actions · Disliked", "更多操作 · 已标记不喜欢") : text("More actions", "更多操作");
  const titles = { similar: text("More like this", "更多相似论文"), changes: text("What changed?", "更新了什么？") };
  // Only the latest open request gets to fill this panel. Keep local matches
  // visible while arXiv is answering, even if the search fails.
  const show = async (kind, online = false) => {
    const request = { kind, pending: true, result: online && panel.result };
    setPanel(request);
    const finish = (data) => setPanel((current) => current === request ? { ...request, pending: false, ...data } : current);
    try {
      const result = await props.call(kind, { paper: original, date: props.day, ...(online && { online }) });
      finish({ result });
    } catch (err) { finish({ error: err.message }); }
  };
  const menuItems = [
    { label: titles.similar, onClick: () => show("similar") },
    ...(paper.revised || paper.version > 1 ? [{ label: titles.changes, onClick: () => show("changes") }] : []),
    { heading: disliked ? text("Change feedback", "修改反馈") : text("Feedback", "反馈") },
    ...(disliked ? [{ label: text("Remove dislike", "取消不喜欢"), onClick: () => mark(original, "disliked") }] : []),
    ...Object.entries(reasons).filter(([key]) => key !== reason).map(([key, label]) =>
      ({ label, onClick: () => mark(original, "disliked", key) })),
  ];
  const write = async () => {
    setWriting(true);
    try { await summarize(original); } finally { setWriting(false); }
  };
  const add = async () => {
    try {
      await importPdf(url);
      if (saveOnAdd && !entry?.saved) mark(original, "saved");
    } catch (err) { props.report(err); }
  };
  return {
    ...usePage({ ...props, figures: folded && !open ? "off" : figures, wanted: people }),
    open, setOpen, people, setPeople, heading, link,
    feedback: disliked && h("span", { className: "daFeedback" }, glyph("ThumbsDown", { size: 13 }),
      reason === "not_interested" ? text("Not interested", "不感兴趣") : reasons[reason]),
    details: panel && h("section", { className: "daDetails", ref: details, tabIndex: -1, "aria-label": titles[panel.kind],
      onKeyDown: (event) => { if (event.key === "Escape") { event.stopPropagation(); closePanel(); } } },
      h("header", null, h("strong", null, titles[panel.kind]),
        h("button", { type: "button", className: "daText", onClick: closePanel }, text("Close", "关闭"))),
      panel.pending && h("p", { role: "status", className: "daHint" }, text("Checking…", "正在查找…")),
      panel.error && h("p", { role: "alert" }, panel.error, " ", !panel.result &&
        h("button", { type: "button", className: "daText", onClick: () => show(panel.kind) }, text("Try again", "重试"))),
      panel.result && (panel.kind === "similar"
        ? h(Similar, { ui, mark, library: props.library, ...panel, search: () => show("similar", true) })
        : h(Versions, { ui, original, result: panel.result, call: props.call, allowAi: props.allowAi }))),
    like: toggle("liked", "Heart", text("Like", "喜欢"), text("Remove like", "取消喜欢")),
    menu: h("span", { className: "daPaperMenu", ref: menu, title: menuLabel, "data-disliked": disliked || undefined },
      h(ui.Menu, { label: menuLabel, disabled: !props.visible, items: menuItems })),
    save: toggle("saved", "Bookmark", text("Save", "收藏"), text("Remove from saved", "取消收藏")),
    ask: h("button", { type: "button", className: "daAct da-ask", "aria-label": text("Ask AI", "问 AI"), title: text("Ask about this paper in the chat", "在聊天中询问这篇论文"),
      onClick: async () => { try { await quote(quoted(paper)); } catch (err) { props.report(err); } } }, glyph("Chat", { size: folded ? 16 : 20 }), h("span", null, text("Ask AI", "问 AI"))),
    source: h("a", { ...link, className: "daAct", "aria-label": "arXiv", title: text("Open on arXiv", "在 arXiv 打开") }, h(icons.ExternalLink, { size: 16 }), h("span", null, "arXiv")),
    add: importPdf && h("button", { type: "button", className: "daAct da-add", "aria-label": text("Add to library", "添加到文库"),
      title: saveOnAdd ? text("Add to library and save", "添加到文库并收藏") : text("Add to library", "添加到文库"), onClick: add },
    h(icons.Plus, { size: 16 }), h("span", null, text("Add to library", "添加到文库"))),
    write: summarize && !paper.summary && h("button", { type: "button", className: "daText daWrite", disabled: writing, onClick: write },
      glyph("Sparkle", { size: 14 }), writing ? text("Summarizing…", "正在总结…") : text("Summarize", "总结")),
  };
}

function Follow({ ui, name, following, follow }) {
  const { h, text } = ui;
  const on = following(name);
  return h("button", { type: "button", className: "daText daFollow", "aria-pressed": !!on,
    "aria-label": on ? text("Unfollow " + name, "取消关注 " + name) : text("Follow " + name, "关注 " + name),
    onClick: () => follow(on || name, !!on) }, on ? text("Following", "已关注") : text("Follow", "关注"));
}

const Summary = ({ ui, paper }) => paper.summary ? ui.h("p", { className: "daSummary" },
  ui.h("small", null, ui.glyph("Sparkle", { size: 14 }), ui.text("AI summary", "AI 摘要")), ...typeset(ui.h, paper.summary)) : null;

function Figure({ ui, picture }) {
  const { React, h, text } = ui;
  const [state, setState] = React.useState("");
  const [open, setOpen] = React.useState(false);
  React.useEffect(() => { setState(""); setOpen(false); }, [picture?.url]);
  if (!picture || state === "missing") return null;
  const short = excerpt(picture.caption, 110);
  return h("figure", { className: "daFigure" },
    h("a", { href: picture.url, target: "_blank", rel: "noopener noreferrer", title: text("Open the figure", "打开图片") },
      h("img", { src: picture.url, alt: [picture.label, plain(short)].filter(Boolean).join(": ") || text("Figure", "图"), className: state, decoding: "async", loading: "lazy", referrerPolicy: "no-referrer",
        onLoad: () => setState("ready"), onError: () => setState("missing") })),
    (picture.label || picture.caption) && h("figcaption", null, picture.label && h("strong", null, picture.label + " "), ...typeset(h, open ? picture.caption : short), " ",
      short !== picture.caption && h("button", { type: "button", className: "daText", "aria-expanded": open, onClick: () => setOpen(!open) },
        open ? text("Show less", "收起") : text("… more", "… 展开"))));
}

// Only explicit follows and keywords are filters. Show the strongest
// shared phrase or author separately, in the reader's current language.
function explanation(text, reason) {
  if (reason.source === "ai") {
    return reason.topic ? text("Your AI model relates it to “" + reason.topic + "”", "你的 AI 模型认为它与「" + reason.topic + "」相关")
      : text("Your AI model rates it close to what you follow and read", "你的 AI 模型认为它与你的关注和阅读密切相关");
  }
  if (reason.source === "topic") {
    return text("Related to “" + reason.topic + "”", "与「" + reason.topic + "」相关") + " · " + reason.terms.join(" · ");
  }
  if (reason.author) {
    const name = plain(reason.author);
    if (reason.source === "liked") return text(name + " also wrote a paper you liked", name + " 也参与撰写了你喜欢的论文");
    if (reason.source === "saved") return text(name + " also wrote a paper you saved", name + " 也参与撰写了你收藏的论文");
    return text(name + " also appears on a paper by an author you follow", name + " 也参与撰写了你关注的作者的论文");
  }
  const label = {
    liked: text("Similar to a paper you liked", "与你喜欢的论文相似"),
    saved: text("Similar to a paper you saved", "与你收藏的论文相似"),
    followed: text("Similar to work by an author you follow", "与你关注的作者的论文相似"),
    library: text("Similar to a library title", "与文库中的标题相似"),
  }[reason.source];
  return [label, ...reason.terms].join(" · ");
}

// Why a paper is here, right below who wrote it.
function Selected({ ui, paper, feed, pick, feedback }) {
  const { h, text, glyph } = ui;
  const { followed, matches, recommendation, sorted = [] } = paper;
  const updated = paper.revised && h("strong", null, text("Updated", "已更新"), paper.version && " · v" + paper.version);
  if (!followed.length && !matches.length) {
    const reason = recommendation ? explanation(text, recommendation) : feed && !updated && text("New in " + paper.categories[0], paper.categories[0] + " 新论文");
    return updated || reason || feedback ? h("p", { className: "daWhy" }, updated, reason, feedback) : null;
  }
  return h("div", { className: "daWhy" }, updated, h("span", null, text("Selected for:", "入选理由：")),
    ...followed.map((name) => h("button", { key: "a" + name, type: "button", className: "daTag",
      title: text("Show papers by this author", "只看这位作者"), onClick: () => pick(name) }, name)),
    ...matches.map((name) => h("button", { key: "t" + name, type: "button", className: "daTag",
      title: sorted.includes(name) ? text("Sorted here by your AI model. Show papers on this topic", "由你的 AI 模型归入此主题。只看这个主题") : text("Show papers on this topic", "只看这个主题"),
      onClick: () => pick(name) }, sorted.includes(name) && glyph("Sparkle", { size: 12 }), "#" + name)), feedback);
}

// Readers know the head of a group rather than the first author. That is the
// corresponding author, or else the last one. Someone followed comes before both.
// A name just followed or not keeps its place, so a second click undoes the first.
function signers({ authors }, following, mail = [], held = "") {
  const first = authors[0], head = [...mail].reverse().find((name) => name !== first) || authors.at(-1);
  const lead = held || (head && following(head) ? head : authors.find(following) || head);
  return { lead, second: lead !== head ? head : first !== lead ? first : undefined };
}

function Post(props) {
  const { ui, paper, when, pick, following, feed } = props;
  const { h, text, glyph } = ui;
  const { card, open, setOpen, people, setPeople, heading, link, contacts, picture, like, save, ask, source, add, menu, write, feedback, details } = usePaper(props);
  const mail = contacts.names.map(plain), last = paper.authors.at(-1);
  const [held, hold] = ui.React.useState("");
  const { lead = "arXiv", second } = signers(paper, following, mail, held);
  const button = (name) => h(Follow, { ...props, name, follow: (...change) => { hold(lead); props.follow(...change); } });
  const others = paper.authorCount - 1;
  const hidden = paper.authorCount - paper.authors.length;
  const short = excerpt(paper.abstract, 230, paper.abstractFocus);
  const shown = open ? paper.abstract : paper.summary ? "" : short;
  const marked = contacts.said ? text("Corresponding author", "通讯作者") : text("Corresponding author, as only few authors give an email address", "通讯作者（仅少数作者提供了邮箱）");
  const role = (name, of = (label) => h("small", null, label)) => mail.includes(name) ? h("span", { role: "img", "aria-label": marked, title: marked }, glyph("Mail", { size: 14 }))
    : name === last && others > 0 && of(text("last author", "末位作者"));
  const called = (name) => ui.linked(name) ? h("a", { href: ui.linked(name), target: "_blank", rel: "noopener noreferrer", title: text("Their page", "个人主页") }, name) : name;
  return h("article", { className: "daPost", "aria-labelledby": heading, ref: card },
    h("header", { className: "daHead" }, face(ui, lead),
      h("div", { className: "daWho" },
        h("p", null, h("strong", null, called(lead)), role(lead), paper.authors.length > 0 && button(lead)),
        h("p", { className: "daMeta" }, second && text("with ", "与 ") + second, second && role(second, (label) => " (" + label + ")"),
          second && others > 1 && text(" and " + (others - 1) + " more", " 等 " + paper.authorCount + " 人"),
          second && " · ", [when, paper.categories[0]].filter(Boolean).join(" · "))),
      others > 0 && h("button", { type: "button", className: "daPile", "aria-expanded": people, "aria-label": text("All authors", "全部作者"),
        title: text("All authors", "全部作者"), onClick: () => setPeople(!people) },
      ...paper.authors.filter((name) => name !== lead).slice(-3).map((name) => face(ui, name)),
      others > 3 && h("span", { className: "daFace more" }, "+" + (others - 3)))),
    people && h("ul", { className: "daPeople" }, ...paper.authors.map((name) => h("li", { key: name }, face(ui, name), h("span", null, called(name), role(name)), button(name))),
      hidden > 0 && h("li", { className: "daMeta" }, text("and " + hidden + " more", "另有 " + hidden + " 人"))),
    h(Selected, { ui, paper, feed, pick, feedback }),
    h("h3", { id: heading }, h("a", link, ...typeset(h, paper.title))),
    h(Summary, { ui, paper }),
    h("p", { className: "daAbstract" }, ...typeset(h, shown), shown && " ",
      (paper.summary || short !== paper.abstract) && h("button", { type: "button", className: "daText", "aria-expanded": open, onClick: () => setOpen(!open) },
        open ? text("Show less", "收起") : paper.summary ? text("Show abstract", "查看原文摘要") : text("… more", "… 展开")), write),
    h(Figure, { ui, picture }),
    h("div", { className: "daActions" }, like, save, ask, source, add, menu), details);
}

function Row(props) {
  const { ui, paper, when, pick, following } = props;
  const { h, icons, text } = ui;
  const { card, open, setOpen, heading, link, picture, like, save, ask, source, add, menu, write, feedback, details } = usePaper({ ...props, folded: true });
  // A closed line starts with the people this reader follows, and the head of the group.
  const { lead, second } = signers(paper, following);
  const shown = open ? paper.authors : [...new Set([...paper.authors.filter(following), lead, second, ...paper.authors].filter(Boolean))].slice(0, 3);
  const more = paper.authorCount - shown.length;
  return h("article", { className: "daRow" + (open ? " open" : "") + (when ? " dated" : ""), "aria-labelledby": heading, ref: card },
    h("div", { className: "daLine" },
      h("button", { type: "button", className: "daFold", "aria-expanded": open, "aria-label": text("Abstract", "摘要"),
        onClick: () => setOpen(!open) }, h(icons.ChevronDown, { size: 16 })),
      h("div", { className: "daTop" }, h("h3", { id: heading }, h("a", link, ...typeset(h, paper.title))), h(Selected, { ui, paper, pick, feedback })),
      h("div", { className: "daFacts" },
        h("p", { className: "daNames" }, ...shown.flatMap((name, i) => [i ? ", " : "", following(name) ? h("strong", null, name) : name]),
          more > 0 && text(" +" + more, " 等 " + paper.authorCount + " 人")),
        h("p", { className: "daCategory" }, open ? paper.categories.join(", ") : paper.categories[0]),
        when && h("p", null, when)),
      // An open row names its quiet actions below the abstract.
      h("div", { className: "daActions" }, !open && ask, !open && source, !open && add, like, save, menu)),
    open && h("div", { className: "daMore" },
      h(Summary, { ui, paper }),
      h("p", { className: "daAbstract" }, ...typeset(h, paper.abstract), " ", write),
      h(Figure, { ui, picture }),
      h("div", { className: "daActions" }, ask, source, add)), details);
}

function Empty({ ui, icon, title, children, action }) {
  return ui.h("div", { className: "daEmpty" }, ui.h("span", { className: "daToken" }, icon), ui.h("h3", null, title), children && ui.h("p", null, children), action);
}

// The followed people and topics behind the papers on screen.
function Stories({ ui, papers, term, pick }) {
  const { h, text, glyph } = ui;
  const stories = (key, token) => {
    const found = new Map();
    papers.forEach((paper) => paper[key].forEach((name) => found.set(name, (found.get(name) || 0) + 1)));
    return [...found].sort((a, b) => b[1] - a[1]).map(([name, count]) => {
      const on = term === name.toLowerCase();
      const label = name + text(count === 1 ? ", 1 paper" : ", " + count + " papers", "，" + count + " 篇论文");
      return h("button", { key: key + name, type: "button", className: "daStory " + key + " " + tone(name), "aria-pressed": on, "aria-label": label,
        title: on ? text("Show all papers", "显示全部论文") : label, onClick: () => pick(on ? "" : name) },
      token(name), h("span", null, name), h("small", null, count));
    });
  };
  const items = [...stories("followed", (name) => face(ui, name)), ...stories("matches", () => h("span", { className: "daFace" }, glyph("Hash", { size: 20 })))];
  return items.length > 0 && h("div", { className: "daStories", role: "group", "data-scrolls": true, "aria-label": text("People and topics", "作者和主题") }, ...items);
}

// The feed recommends, and Followed has everything by the people and on the
// keywords of this reader. Then come the reader's marked papers. All of
// them show as posts or as lines.
function Papers({ ui, view, depth, place, attempt, visible, checking, library, kept, dropped, settings, about, matching, background, failed, tab, setTab, addPapers, openPeople, layout, setLayout, query, setQuery, run, edit, selectDay, older, summarizeDay, ...card }) {
  const { React, h, icons, text, glyph, date, locale } = ui;
  const { days, daily, zone } = view;
  const people = view.people || {};
  const { authors, topics } = settings;
  const [chosen, setKind] = React.useState("all");
  const kind = authors.length && topics.length ? chosen : "all";   // else there is nothing to choose
  // A list knows who and what was followed when it was made. The cards show it as it is now.
  // The AI model can sort a paper under a keyword that its words lack. That counts while the keyword is followed and the model ranks.
  const ranked = settings.aiRanking && settings.personalized !== false;
  const choices = visible && card.figures === "ai" ? card.choices : null;
  const current = (paper, day = "") => {
    const found = about(paper), sorted = ranked ? topics.filter((topic) => !found.includes(topic) && paper.sorted?.some((term) => fold(term) === fold(topic))) : [];
    return { ...paper, figure: paper.figure || choices?.chosen.get(pageKey(paper, day)), followed: [...new Set(paper.authors.map(card.following).filter(Boolean))], matches: [...found, ...sorted], sorted };
  };
  // The papers after the picks are only in the list because the reader follows them.
  const editions = view.editions.map(({ data, ...edition }) => {
    const papers = data.papers.map((paper) => current(paper, edition.day));
    const followed = papers.filter((paper) => paper.followed.length || paper.matches.length).length;
    return { ...edition, data: { ...data, followed, papers: papers.slice(0, data.picks) } };
  });
  const scroller = React.useRef(null);
  const term = query.trim().toLowerCase();
  React.useEffect(() => { scroller.current.querySelector(".daTabs [aria-current]").scrollIntoView({ block: "nearest", inline: "nearest" }); }, [tab]);
  // Another list starts at its top. The same one returns to its place, which
  // the page forgets while the tab is hidden or the preferences are open.
  const list = [attempt, tab, tab === "feed" && editions[0].day, term].join("\n");
  const prefetch = tab === "feed" && layout === "feed" && !term && !card.provisional && settings.prefetchFigures !== false;
  // A freshly ranked list may replace provisional picks for the same date.
  const picks = choices && prefetch ? editions.map(({ data }) => data.papers.map(({ id }) => id).join()).join(" ") : "";
  const choose = React.useMemo(() => choices ? (...args) => choices.add(...args) : null, [choices, list, layout, prefetch, picks]);
  React.useEffect(() => choices?.cancel, [choose]);
  const advance = useAhead(React, list, editions, prefetch ? choose : null);
  React.useLayoutEffect(() => {
    if (place.current.list !== list) place.current = { list, top: 0 };
    if (!visible) return;
    // The styles return a moment after the tab, so follow the size.
    const restore = () => { scroller.current.scrollTop = place.current.top; };
    const watch = new ResizeObserver(restore);
    restore();
    watch.observe(scroller.current);
    return () => watch.disconnect();
  }, [list, visible]);
  const collection = (name) => {
    // A paper taken off this list stays in its place until the reader leaves.
    const at = (paper) => Date.parse(kept.get(paper.id)?.[name] || library.get(paper.id)?.[name]);
    const marked = [...library.values()].filter((paper) => paper[name]);
    return [...marked, ...[...kept.values()].filter((paper) => paper[name] && !library.get(paper.id)?.[name])]
      .sort((a, b) => at(b) - at(a) || (a.id < b.id ? 1 : -1));
  };
  // From all daily lists. Someone unfollowed here keeps the place too.
  const listed = new Map();
  const byFollowed = () => {
    const stays = follower(dropped, people);
    const wanted = ({ paper: { followed, matches }, left }) => kind !== "topics" && (followed.length || left.length) || kind !== "people" && matches.length;
    for (const { day, data } of view.lists || []) {
      const found = data.papers.map((paper) => ({ day, paper: current(paper, day), left: paper.authors.map(stays).filter(Boolean) })).filter((row) => !listed.has(row.paper.id) && wanted(row));
      // The people first, then what only has a keyword.
      for (const row of found.sort((a, b) => !!b.paper.followed.length - !!a.paper.followed.length)) listed.set(row.paper.id, row);
    }
    return [...listed.values()].map(({ paper }) => paper);
  };
  const all = tab === "feed" ? editions.flatMap(({ data }) => data.papers) : tab === "followed" ? byFollowed() : collection(tab).map((paper) => current(paper));
  // A followed name or topic shows the papers it brought in. Other text searches.
  const reason = (paper) => [...paper.followed, ...paper.matches, ...(listed.get(paper.id)?.left || [])].some((name) => name.toLowerCase() === term);
  const known = all.some(reason);
  const contents = (paper) => [paper.title, ...paper.authors, ...paper.authors.map(plain), paper.abstract, ...paper.categories].join("\n").toLowerCase();
  const hit = (paper) => known ? reason(paper) : contents(paper).includes(term);
  const count = (name) => [...library.values()].filter((paper) => paper[name]).length;
  const item = layout === "list" ? Row : Post;
  let index = 0;
  const render = (paper, when, day = "") => h(item, { ...card, key: pageKey(paper, day), ui, paper: readable(paper), original: paper, when, feed: tab === "feed" && authors.length + topics.length > 0, entry: library.get(paper.id), pick: setQuery,
    library, choose, visible, day, advance, index: advance ? index++ : 0, summarize: card.summarize && ((paper) => card.summarize(day, paper)) });
  const dislikes = count("disliked");
  const tabs = [["feed", text("Feed", "动态")], ["followed", text("Followed", "关注")],
    ["saved", text("Saved", "收藏"), count("saved"), "Bookmark"], ["liked", text("Liked", "喜欢"), count("liked"), "Heart"]];
  if (dislikes || tab === "disliked") tabs.push(["disliked", text("Disliked", "不喜欢"), dislikes, "ThumbsDown"]);
  const noMatch = () => h(Empty, { ui, key: "none", icon: h(icons.Search, { size: 20 }), title: text("No papers match this filter", "没有符合筛选条件的论文"),
    action: h(ui.Button, { onClick: () => setQuery("") }, text("Clear filter", "清除筛选")) },
  text("Try a shorter phrase.", "请尝试更短的关键词。"));

  // The first count speaks when a filter changes it.
  const head = (title, picker, ...notes) => h("header", { className: "daDayHead" }, h("div", { className: "daTitles" }, h("div", { className: "daTitle" }, h("h2", null, title), picker && picker[0]), picker && picker[1]),
    ...notes.filter(Boolean).map((note, i) => h("p", { className: "daHint", role: i || picker === false ? undefined : "status" }, note)));
  // Any day can be asked for. arXiv has no list on weekends.
  const newest = days[0] > localDay() ? days[0] : localDay();
  const picker = (day) => {
    const step = (icon, to, label) => h(ui.Button, { size: "sm", className: "iconSq", variant: "ghost", disabled: to > newest, "aria-label": label, title: label, onClick: () => selectDay(to) }, glyph(icon));
    return [h(React.Fragment, null, h(icons.ChevronDown, { size: 16 }), h("input", { type: "date", "aria-label": text("Day", "日期"), value: day, min: "1991-08-14", max: newest,
      onClick: (event) => { try { event.currentTarget.showPicker(); } catch { /* The field still takes a typed date. */ } },
      onChange: (event) => { if (event.target.value && event.target.validity.valid) selectDay(event.target.value); } })),
    h("div", { className: "daSteps" }, step("Left", nextWeekday(day, -1), text("Day before", "前一天")), step("Right", nextWeekday(day, 1), text("Day after", "后一天")))];
  };
  const again = (label, day, primary) => {
    const button = { disabled: checking, onClick: () => run(day, true) };
    return primary ? h(ui.Button, { ...button, variant: "primary" }, h(icons.Refresh, null), label)
      : h("button", { ...button, type: "button", className: "daText" }, label);
  };
  const otherYear = (day) => day.slice(0, 4) !== localDay().slice(0, 4) && { year: "numeric" };
  const longDate = (day) => date(day, { weekday: "long", month: "long", day: "numeric", ...otherYear(day) });
  const missing = (day) => {
    const today = day === localDay();
    return h(Empty, { ui, icon: h(icons.Calendar, { size: 20 }), title: weekend(day) ? text("No list on weekends", "周末没有列表") : text("Not looked up yet", "尚未查询"),
      action: weekend(day) ? h(ui.Button, { onClick: () => selectDay(nextWeekday(day, -1)) }, text("Go to Friday", "转到周五"))
        : h(ui.Button, { variant: "primary", disabled: checking, onClick: () => run(today ? "" : day) }, h(icons.Search, null), text("Find papers", "查找论文")) },
    weekend(day) ? text("arXiv lists new papers from Monday to Friday.", "arXiv 仅在周一至周五发布新论文。")
    : today ? text("Get arXiv’s newest list. Today’s may not be out yet.", "获取 arXiv 最新的列表。今天的列表可能尚未发布。")
    : text("Get the papers arXiv listed on this day and rank them for you.", "获取 arXiv 当天发布的论文，并按你的兴趣排序。"));
  };

  const scanCount = ({ scanned, made }) => text(
    scanned + (made?.includeUpdates ? " " : " new ") + (scanned === 1 ? "paper" : "papers"),
    scanned + (made?.includeUpdates ? " 篇论文" : " 篇新论文"));
  // A list without papers says which of the reasons it was.
  const nothing = (day, { scanned, made }, count) => !scanned
    ? h(Empty, { ui, icon: h(icons.Calendar, { size: 20 }), title: text("No papers for this day", "当天没有论文"), action: again(text("Check again", "重新检查"), day, true) },
      text("Your categories got no papers, or arXiv had a holiday.", "你的分类没有论文，或当天是 arXiv 的假日。"))
    : h(Empty, { ui, icon: h(icons.Search, { size: 20 }), title: text("No matches among " + count, count + "均不匹配"),
      action: made && settings.personalized === false ? h(ui.Button, { disabled: checking, onClick: edit }, h(icons.Sliders, null), text("Preferences", "偏好设置")) : again(text("Check again", "重新检查"), day, true) },
    made && settings.personalized === false ? text("No remaining papers matched your authors or keywords. Choose Personalized to see related papers.", "筛选后没有论文命中关注的作者或关键词。选择个性化推荐可查看相关论文。")
      : made ? text("You may have muted or disliked these papers, or seen them on an earlier list.", "这些论文可能已被屏蔽、被标记为不喜欢，或已在之前的列表中出现。")
      : text("Check this day again to get recommendations beyond what you follow.", "重新检查当天，可获得关注之外的推荐。"));

  const more = () => h(ui.Button, { onClick: older }, text("Show earlier papers", "查看更早的论文"));

  let body;
  if (tab === "feed") {
    // A filter leaves out the days without a match.
    const shown = term ? editions.filter(({ data }) => data.papers.some(hit)) : editions;
    body = shown.map(({ day, updated, data }, i) => {
      const papers = term ? data.papers.filter(hit) : data.papers;
      const total = data.papers.length, { scanned, followed } = data, count = scanCount(data);
      if (!data.categories && !updated) return h("section", { key: day, className: "daDay", "aria-label": date(day) }, head(longDate(day), picker(day)), missing(day));
      const unwritten = summarizeDay && total > 0 && !checking && data.papers.some((paper) => !paper.summary);
      const checked = new Date(data.checked || updated), sameDay = localDay(checked) === localDay();
      const left = data.left ?? scanned - total;
      return h("section", { key: day, className: "daDay", "aria-label": date(day) },
        head(longDate(day), !i && picker(day),
          h(React.Fragment, null, total > 0 && text((term ? papers.length + " of " : "") + total + " of " + count, count + "中的 " + total + " 篇" + (term ? "，符合筛选 " + papers.length + " 篇" : "")) + " · ",
            total > 0 && followed > 0 && h(React.Fragment, null, h("button", { type: "button", className: "daText", onClick: () => setTab("followed") }, text(followed + " from what you follow", "来自关注 " + followed + " 篇")), " · "),
            text("checked ", "更新于 ") + checked.toLocaleString(locale, { ...(!sameDay && { month: "short", day: "numeric" }), hour: "numeric", minute: "2-digit" }), " · ", again(text("Check again", "重新检查"), day)),
          data.capped && text("arXiv cut off this list, so a few papers may be missing.", "arXiv 截断了此列表，可能缺少少量论文。"),
          // Why the AI model didn't rate this day. The list is ranked without it.
          ranked && data.rankProblem,
          unwritten && h(React.Fragment, null, data.problem ? data.problem + " " : text("Some papers have no AI summary yet. ", "部分论文还没有 AI 摘要。"),
            h("button", { type: "button", className: "daText", onClick: () => summarizeDay(day) }, text("Write summaries", "生成摘要")))),
        !total ? nothing(day, data, count)
        : h("div", { className: "daItems" }, ...papers.map((paper) => render(paper, "", day))),
        !term && total > 0 && left > 0 && h("div", { className: "daMoreToday" }, h(ui.Button, { disabled: checking, onClick: () => run(day, true, { more: true }) },
          text("Show " + Math.min(left, settings.pageSize ?? 25) + " more from this day", "再显示当天的 " + Math.min(left, settings.pageSize ?? 25) + " 篇"))));
    });
    if (!shown.length) body.push(head(longDate(editions[0].day), picker(editions[0].day)), noMatch());
    const last = editions.at(-1).day, before = nextWeekday(last, -1);
    // Nothing newer can be out yet: there is one list for each weekday.
    const today = dayInNewYork(), next = comesOut(nextWeekday(today, 1));
    const caught = !term && editions[0].day === days[0] && all.length > 0 && days[0] >= (weekend(today) ? nextWeekday(today, -1) : today);
    body.push(h("div", { key: "end", className: "daEnd" }, caught && h("span", { className: "daToken" }, h(icons.Check, { size: 20 })),
      caught && h("p", null, text("You’re all caught up.", "已经看完了。")),
      caught && h("p", { className: "daHint" }, text("arXiv’s next list comes out ", "arXiv 的下一份列表将于 ") + next.toLocaleString(locale, { weekday: "long", hour: "numeric", minute: "2-digit" }) + text(".", " 发布。")),
      term && h("p", { className: "daHint" }, text("Searched back to ", "已搜索到 ") + date(last)),
      days.some((day) => day < last) ? more()
        : editions.at(-1).updated && !term && h(ui.Button, { disabled: checking, onClick: () => { older(); run(before, true); } },
          text("Find papers from " + date(before, { month: "long", day: "numeric" }), "查找 " + date(before, { month: "long", day: "numeric" }) + "的论文"))));
  } else if (tab === "followed" && !view.lists) {
    body = failed ? [] : [h("p", { key: "wait", className: "daHint", role: "status" }, text("Loading your papers…", "正在加载论文…"))];
  } else {
    const papers = all.filter(hit);
    const shown = papers.slice(0, depth * 50);
    const short = { month: "short", day: "numeric" };
    const marked = { saved: text("Saved ", "收藏于 "), liked: text("Liked ", "喜欢于 "), disliked: text("Disliked ", "标记于 ") }[tab];
    const when = (paper) => tab === "followed" ? date(listed.get(paper.id).day, { ...short, ...otherYear(listed.get(paper.id).day) })
      : marked + date((kept.get(paper.id) || library.get(paper.id))[tab], short);
    const add = tab === "saved" && h(ui.Button, { size: "sm", onClick: addPapers }, h(icons.Plus, { size: 16 }), text("Add from library…", "从文库添加…"));
    const title = { followed: text("Followed papers", "关注的论文"), saved: text("Saved papers", "收藏的论文"), liked: text("Liked papers", "喜欢的论文"), disliked: text("Disliked papers", "不喜欢的论文") }[tab];
    const follows = authors.length + topics.length > 0;
    const choice = (value, label) => h("label", { key: value }, h("input", { type: "radio", name: "daKind", checked: kind === value, onChange: () => setKind(value) }), h("span", null, label));
    const kinds = tab === "followed" && authors.length > 0 && topics.length > 0 && h("fieldset", { className: "daChoice" }, h("legend", { className: "daQuiet" }, text("Show", "显示")), choice("all", text("All", "全部")), choice("people", text("People", "作者")), choice("topics", text("Keywords", "关键词")));
    const old = tab === "followed" ? (view.lists || []).filter(({ data }) => !covers(data, settings, people)).length : 0;
    const state = (name) => standing(people[name]), counted = (test) => authors.filter(test).length;
    const fresh = counted((name) => state(name) === "new"), unsure = counted((name) => state(name) === "check"), absent = counted((name) => people[name]?.state === "none");
    const to = (label) => h("button", { type: "button", className: "daText", onClick: () => openPeople(authors) }, label);
    const who = tab !== "followed" ? null : matching ? h(React.Fragment, null, progress(ui, matching), " ", to(text("Show", "查看")))
      : background ? h(React.Fragment, null, inBackground(ui), " ", to(text("Show", "查看")))
      : fresh ? h(React.Fragment, null, text((fresh === 1 ? "1 name isn’t matched to a person yet, who" : fresh + " names aren’t matched to people yet, who") + " may sign in other ways too. ", fresh + " 个姓名尚未确认身份，可能还有其他署名。"), to(text("Match people…", "匹配作者…")))
      : unsure ? h(React.Fragment, null, text((unsure === 1 ? "1 name needs" : unsure + " names need") + " a look: it could be one of several people, or is spelled in another way. ", unsure + " 个姓名需要确认：可能对应多人，或有其他拼写。"), to(text("Check…", "确认…")))
      : absent ? h(React.Fragment, null, text("No paper on arXiv is signed with " + (absent === 1 ? "1 name" : absent + " names") + " you follow. ", "arXiv 上没有以你关注的 " + absent + " 个姓名署名的论文。"), to(text("Check the spelling…", "检查拼写…"))) : null;
    body = [head(title, kinds ? [null, kinds] : all.length > 0 && add ? [null, add] : null,
      term ? text(papers.length + " of " + all.length, all.length + " 篇中的 " + papers.length + " 篇")
        : tab === "followed" ? text("Every paper by the people and on the keywords you follow, latest first.", "你关注的作者和关键词的全部论文，按时间倒序。")
        : tab === "disliked" ? text("Future checks skip these papers and their revisions. Choose … → Remove dislike to undo.", "下次检查会跳过这些论文及其修订版。点右侧的「…」，选择「取消不喜欢」即可撤销。")
        : text("Latest first. They stay until you take them off.", "按时间倒序。除非你移除，否则会一直保留。"),
      old > 0 && follows && h(React.Fragment, null, text((old === 1 ? "1 daily list is" : old + " daily lists are") + " from before you followed all of this. ", old + " 份每日列表生成于你添加这些关注之前。"),
        h("button", { type: "button", className: "daText", disabled: checking, onClick: () => run("", true, { again: true }) }, old === 1 ? text("Check it again", "重新检查") : text("Check them again", "全部重新检查"))),
      who),
    !all.length && tab === "followed" ? h(Empty, { ui, icon: glyph("Person", { size: 20 }), title: follows ? text("Nothing from them yet", "暂时没有相关论文") : text("You don’t follow anything yet", "还没有任何关注"),
      action: h(ui.Button, { disabled: checking, onClick: edit }, h(icons.Sliders, null), text("Choose authors and keywords", "选择作者和关键词")) },
    follows ? text("Their papers appear here once a daily list has them.", "每日列表中出现相关论文后，会显示在这里。") : text("Press Follow next to a name, or add names and keywords in the preferences.", "点击姓名旁的“关注”，或在偏好设置中添加作者和关键词。"))
    : !all.length && tab === "disliked" ? h(Empty, { ui, icon: glyph("ThumbsDown", { size: 20 }), title: text("No disliked papers", "暂无不喜欢的论文") })
    : !all.length ? h(Empty, { ui, icon: glyph(tab === "saved" ? "Bookmark" : "Heart", { size: 20 }),
      title: tab === "saved" ? text("Nothing saved yet", "还没有收藏") : text("No likes yet", "还没有喜欢的论文"), action: add },
    tab === "saved" ? text("Save a paper in your feed to read it later, or start with papers from your library.", "在动态中收藏论文，方便以后阅读，也可以从文库中的论文开始。")
      : text("Like a paper in your feed to find it here again.", "在动态中喜欢的论文会出现在这里。"))
    : !papers.length ? noMatch() : h("div", { className: "daItems" }, ...shown.map((paper) => render(paper, when(paper), listed.get(paper.id)?.day))),
    shown.length < papers.length && h("div", { className: "daEnd" }, more())];
  }

  const choice = (value, icon, label) => h("button", { type: "button", "aria-pressed": layout === value, "aria-label": label, title: label,
    onClick: () => setLayout(value) }, icon);
  const tool = (icon, label, onClick) => h(ui.Button, { size: "sm", className: "iconSq", variant: "ghost", disabled: checking, onClick, "aria-label": label, title: label }, h(icon, null));
  return h("div", { className: "daScroll", ref: scroller, onScroll: (event) => { if (visible) place.current.top = event.currentTarget.scrollTop; } },
    h("header", { className: "daBar" },
      h("div", { className: "daColumn" },
        h("nav", { className: "daTabs", "aria-label": text("Papers", "论文") },
          ...tabs.map(([key, label, number, icon]) => h("button", { key, type: "button", "aria-current": tab === key ? "page" : undefined,
            title: icon && label, onClick: () => setTab(key) },
            icon && glyph(icon, { size: 18 }), h("span", null, label), number > 0 && h("span", { className: "daCount" }, " ", number)))),
        h("div", { className: "daTools" },
          h("span", { className: "daSwitcher", role: "group", "aria-label": text("Layout", "布局") },
            choice("feed", glyph("Cards"), text("Feed view", "动态视图")), choice("list", glyph("Lines"), text("List view", "列表视图"))),
          tool(icons.Refresh, text("Refresh", "刷新"), () => run("")), tool(icons.Sliders, text("Preferences", "偏好设置"), edit)))),
    h("div", { className: "daColumn daPage" },
      h(Stories, { ui, papers: all, term, pick: setQuery }),
      h("div", { className: "daFind" },
        h("label", { className: "daSearch" }, h(icons.Search, { size: 16 }),
          h("input", { type: "search", placeholder: text("Filter papers", "筛选论文"),
            "aria-label": text("Filter papers", "筛选论文"), value: query, onChange: (event) => setQuery(event.target.value) }))),
      h("div", { className: "daFeed" }, ...body),
      h("footer", { className: "daFoot" },
        h("span", null, daily ? text("Daily at ", "每天 ") + daily + " · " + zone : text("Daily reminder off", "每日提醒已关闭")),
        h("a", { href: "https://arxiv.org/", target: "_blank", rel: "noopener noreferrer" }, text("Powered by arXiv", "数据来自 arXiv")))));
}

// --------------------------------------------------------------------- View

function rememberedLayout() {
  try { return localStorage.getItem(LAYOUT) === "list" ? "list" : "feed"; } catch { return "feed"; }
}

// For ui.test.mjs.
export { addWords, arxivNumber, collectData, comesOut, corresponding, covers, cslPapers, distinct, excerpt, explanation, follower, holdsFigure, keywords, libraryTitles, loadExport, lookUp, nextWeekday, orcidIn, plain, profileIn, profiles, quoted, readExport, same, schedulesFor, signers, standing, typeset, unlisted };

export default function DailyArxiv({ React, gamma, ui: widgets, state: given, navigation, locale, icons, visible: shown }) {
  // Gamma reports the active view. A browser tab can also be hidden independently.
  const [hidden, setHidden] = React.useState(document.hidden === true);
  React.useEffect(() => {
    const changed = () => setHidden(document.hidden === true);
    document.addEventListener("visibilitychange", changed);
    return () => document.removeEventListener("visibilitychange", changed);
  }, []);
  const visible = shown && !hidden;
  // Older versions kept one author in two spellings. The server counts them once.
  const state = React.useMemo(() => ({ ...given, settings: { ...given.settings, authors: distinct(given.settings.authors) } }), [given]);
  const [view, setView] = React.useState(null);
  const people = view?.people;
  const ui = React.useMemo(() => ({ ...toolkit({ React, icons, locale, widgets, gamma }), ...profiles(people || {}) }), [React, icons, locale, widgets, gamma, people]);
  const { h, text } = ui;
  const { authors, topics, personalized } = state.settings;
  const following = React.useMemo(() => follower(authors, people), [authors, people]);
  const about = React.useMemo(() => keywords(topics, personalized ?? true), [topics, personalized]);
  const titles = React.useMemo(() => [...new Set([...state.settings.libraryTitles || [], ...view?.titles || []])], [state.settings.libraryTitles, view?.titles]);
  // A paper shows the photos of followed people alone, so to unfollow is enough to stop them.
  const cards = React.useMemo(() => ({ ...ui, ...profiles(Object.fromEntries(Object.entries(people || {}).filter(([name]) => following(name)))) }), [ui, people, following]);
  const [editing, edit] = React.useState(false);
  const [over, setOver] = React.useState(null);   // the screen that covers this one: the library, or people by their names and categories
  const [matching, setMatching] = React.useState(null);
  const [unmatched, setUnmatched] = React.useState("");   // why the matching stopped
  const [later, setLater] = React.useState(null);   // whom to look for once Google Scholar gives pages again or arXiv answers, when, and why
  const [selected, select] = React.useState(navigation?.target || "");
  const [depth, setDepth] = React.useState(1);
  const [tab, setTab] = React.useState("feed");
  const [layout, setLayout] = React.useState(rememberedLayout);
  const [query, setQuery] = React.useState("");
  const [attempt, reload] = React.useReducer((value) => value + 1, 0);
  const [notice, setNotice] = React.useState("");
  const [problem, setProblem] = React.useState("");
  const [refreshing, setRefreshing] = React.useState(false);
  // Changes show at once, until the server has answered.
  const [changes, setChanges] = React.useState([]);
  const [kept, setKept] = React.useState(() => new Map());
  const [dropped, setDropped] = React.useState([]);   // unfollowed since this tab was opened
  const root = React.useRef(null);
  const resume = React.useRef(null);   // gives what gets the focus after such a screen
  const pressed = React.useRef(null);   // what started a check. It is disabled meanwhile, which drops the focus
  const tried = React.useRef(new Set());
  const place = React.useRef({});
  const cache = React.useRef(new Map());
  const tail = React.useRef(Promise.resolve());
  const { job } = state;
  const due = (state.waiting || []).filter((call) => call.waitsFor !== "time");
  const running = (name) => job?.action === name || due.some((call) => call.action === name);
  const checking = refreshing || running("refresh") || running("summaries");
  const background = job?.action === "match" ? { names: authors } : null;
  const report = (err) => gamma.ui.message({ text: err.message, level: "error" });

  // Choosing the same tab or day again starts at its top and repeats a read that failed.
  const openTab = (name) => { setTab(name); setDepth(1); setKept(new Map()); setDropped([]); reload(); };
  const openDay = (day) => { select(day); openTab("feed"); };
  React.useEffect(() => {
    if (navigation?.target) {
      openDay(navigation.target);
      setQuery("");
      edit(false);
      resume.current = null;
      setOver(null);
    }
  }, [navigation]);
  React.useEffect(() => {
    if (over) return;
    resume.current?.()?.focus();
    resume.current = null;
  }, [over]);

  React.useEffect(() => {
    if (!visible) return;
    let current = true;
    async function read({ key, updated }) {
      const known = cache.current.get(key);
      if (known?.updated === updated) return known.value;
      const value = await gamma.storage.get(key);
      cache.current.set(key, { updated, value });
      return value;
    }
    async function load() {
      const entries = await gamma.storage.list();
      const days = entries.filter(({ key }) => DAY.test(key)).reverse();
      const start = days.findIndex(({ key }) => key === selected);
      // A day nobody asked arXiv for yet has a page of its own.
      const absent = DAY.test(selected) && start < 0;
      const editions = absent ? [{ day: selected, updated: "", data: { papers: [], scanned: 0, matched: 0 } }] : [];
      let filled = absent ? depth : 0;
      const empty = new Set();
      for (const entry of days.slice(Math.max(start, 0))) {
        // An empty day never ends the feed. It leads on to the one before.
        if (filled === depth) break;
        const data = await read(entry);
        // Older versions kept a list for a day on which arXiv had none.
        if (data && !data.papers.length && !data.scanned && entry.key !== selected) empty.add(entry.key);
        if (!data || empty.has(entry.key)) continue;
        editions.push({ day: entry.key, updated: entry.updated, data });
        if (data.papers.length) ++filled;
      }
      const shelves = await Promise.all(entries.filter(({ key }) => key.startsWith(SHELF)).map(read));
      const [linked, titles] = await Promise.all([PEOPLE, TITLES].map((name) => entries.find(({ key }) => key === name)).map((entry) => entry && read(entry)));
      const lists = tab === "followed" ? (await Promise.all(days.map(async (entry) => ({ day: entry.key, data: await read(entry) })))).filter(({ data }) => data) : null;
      if (!current) return;
      const papers = shelves.flatMap((shelf) => shelf?.dataVersion === 1 ? Object.values(shelf.papers) : []);
      setView({ attempt, days: days.map(({ key }) => key).filter((day) => !empty.has(day)), editions, papers, lists, people: linked?.dataVersion === 1 ? linked.people : undefined,
        titles: titles?.dataVersion === 1 ? titles.titles : undefined });
      setNotice("");
    }
    load().catch((err) => { if (current) setNotice(err.message); });
    return () => { current = false; };
  }, [gamma.storage, selected, depth, state.storageVersion, visible, locale, attempt, tab]);

  // One write at a time, in the order of the clicks.
  function queue(work) {
    const result = tail.current.then(work);
    tail.current = result.catch(() => {});
    return result;
  }

  // A new build or a change of settings invalidates this operation. Only a
  // concurrent storage write can safely be retried with the same arguments.
  async function request(name, args, going = () => true) {
    try { return await gamma.backend.call(name, args); } catch (err) {
      if (err.data?.kind !== "storage" || !going()) throw err;
      return gamma.backend.call(name, args);
    }
  }
  const call = (name, args) => queue(() => request(name, args));

  const library = new Map((view?.papers || []).map((paper) => [paper.id, paper]));
  for (const { paper, marks } of changes) {
    library.set(paper.id, { ...paper, liked: "", disliked: "", saved: "", ...library.get(paper.id), ...marks });
  }

  async function mark(paper, name, dislikeReason) {
    const entry = library.get(paper.id);
    const on = !!dislikeReason || !entry?.[name];
    const change = { paper, marks: { [name]: on ? entry?.[name] || new Date().toISOString() : "" } };
    if (on && name === "liked") change.marks.disliked = "";
    if (on && name === "disliked") change.marks.liked = "";
    if (name === "disliked" || change.marks.disliked === "") change.marks.dislikeReason = dislikeReason;
    setProblem("");
    setChanges((list) => [...list, change]);
    if (entry && change.marks[tab] === "") setKept((map) => map.has(paper.id) ? map : new Map(map).set(paper.id, entry));
    try {
      const stored = await call("mark", { paper, [name]: on, ...(dislikeReason && { dislikeReason }) });
      setView((prev) => ({ ...prev, papers: [...prev.papers.filter(({ id }) => id !== paper.id), ...(stored ? [stored] : [])] }));
    } catch (err) {
      setProblem(err.message);
    }
    setChanges((list) => list.filter((other) => other !== change));
  }

  // Three searches: who somebody is, their Google Scholar profile, their photo.
  // Each goes on, a few names at a time, while the reader does something else.
  const matcher = React.useRef(0);   // Stop, or closing the tab, ends the search
  const searchProgress = React.useRef(null);
  const stopMatching = () => {
    ++matcher.current;
    searchProgress.current?.close();
    searchProgress.current = null;
    setMatching(null);
  };
  React.useEffect(() => stopMatching, []);
  const keepPeople = (found) => setView((prev) => {
    const people = { ...prev.people, ...found };
    for (const name of Object.keys(found)) if (!found[name]) delete people[name];
    return { ...prev, people };
  });
  const ask = (name, args, going) => request(name, { ...args, language: locale }, going);
  // ``more``: a ``profile`` the reader names, whether they ask ``again``, and ``categories`` that aren't saved yet.
  async function look(names, more, going) {
    const found = await ask("identify", { names, ...more }, going);
    keepPeople(found);
    return found;
  }
  // Goes on until nobody is ``left``, or until it is to wait ``wait`` seconds, for Google's break or for arXiv (``why``).
  async function scholars(names, { again, ...more }, going = () => true, tell = () => {}) {
    let left = names, wait = 0, why = "";
    for (let first = true; left.length && !wait && going(); first = false) {
      tell(left, names.length - left.length);
      const found = await ask("scholars", { names: left, ...more, ...(first && again && { again }) }, going);
      keepPeople(found.people);
      ({ left, wait, why = "" } = found);
    }
    return { left, wait, why };
  }
  // Runs a search. The next one, or Stop, ends it. Gives back why it failed, "" if it got through, or null once it was ended.
  // ``said`` stays on show: why the search before left names out, or what ``work`` gives back. ``own`` leaves the failure to the caller.
  async function search(stage, total, work, said = "", own = false) {
    stopMatching();
    const mine = matcher.current, going = () => matcher.current === mine;
    const title = stage === "who" ? text("Match authors", "匹配作者") : stage === "photo" ? text("Find photos", "查找照片") : text("Find Google Scholar profiles", "查找 Google 学术主页");
    const handle = gamma.ui.progress(title);
    searchProgress.current = handle;
    let reason = "";
    setUnmatched(said);
    try {
      said = await work(going, (names, done) => {
        if (!going()) return;
        handle.update(title + " · " + done + "/" + total);
        setMatching({ stage, names, done, total });
      }) || said;
    } catch (err) { reason = err.message; }
    finally {
      if (going()) {
        handle.close();
        searchProgress.current = null;
      }
    }
    if (!going()) return null;
    setUnmatched([said, !own && reason].filter(Boolean).join(" "));
    setMatching(null);
    return reason;
  }
  // The followed names as they are now, also in a timer set before.
  const followedNow = React.useRef(state.settings.authors);
  followedNow.current = state.settings.authors;
  // Who waits for Google's break or for arXiv, unless the reader stopped following them meanwhile, here or elsewhere. Names not saved yet stay.
  const waiting = (plan) => plan ? plan.names.filter((name) => followedNow.current.includes(name) || !plan.followed.includes(name)) : [];
  // Gives back why it failed, and the plan for after the wait. ``own``: the walk for one person, which those waiting already join after it.
  async function searchScholar(names, more = {}, said = "", own = false) {
    if (!own) setLater(null);
    let rest = null;
    const reason = await search("scholar", names.length, async (going, tell) => {
      const { left, wait, why } = await scholars(names, more, going, tell);
      if (!wait || !left.length || !going()) return;
      rest = { names: left, more: { ...more, again: false }, at: Date.now() + wait * 1000, why, followed: state.settings.authors };
      setLater((before) => own && before ? { ...before, names: [...new Set([...before.names, ...left])], at: rest.at, why, followed: [...new Set([...before.followed, ...rest.followed])] } : rest);
    }, said, own);
    return { reason, rest };
  }
  React.useEffect(() => {
    if (!later || matching) return undefined;
    const timer = setTimeout(() => {
      const names = waiting(later);
      if (names.length) searchScholar(names, later.more);
      else setLater(null);
    }, Math.max(0, later.at - Date.now()));
    return () => clearTimeout(timer);
  }, [later, !!matching]);
  const spoilt = React.useRef(new Set());   // names that stopped the search. They go last
  async function match(all, more) {
    const names = [...all.filter((name) => !spoilt.current.has(name)), ...all.filter((name) => spoilt.current.has(name))], now = {}, failed = [];
    let reason = "";
    const why = () => reason && (failed.length ? text("Couldn’t look up " + failed.join(", ") + ". ", "无法查找 " + failed.join("、") + "。") : "") + reason;
    const done = "" === await search("who", names.length, async (going, tell) => {
      const one = async (batch, done) => { tell(batch, done); Object.assign(now, await look(batch, more, going)); };
      for (let done = 0; done < names.length && going(); done += 5) {
        const batch = names.slice(done, done + 5);
        try { await one(batch, done); } catch (err) {
          // One name can spoil it for the others. When two in a row fail, nobody answers.
          let found = 0, lost = 0;
          for (const name of batch.length > 1 ? batch : []) {
            if (!going() || !found && lost > 1) break;
            try { await one([name], done); ++found; } catch { ++lost; failed.push(name); spoilt.current.add(name); }
          }
          reason = err.message;
          // A last name alone may fail by itself. Nobody answering stops what follows too.
          if (batch.length === 1) failed.push(...batch);
          else if (!found) throw new Error(why());
        }
      }
      return why();
    });
    const rest = names.filter((name) => now[name] && unlisted(now[name]));
    // Those promised for after Google's break come along, and the names that failed stay on show.
    if (done && rest.length) await searchScholar([...new Set([...rest, ...waiting(later)])], more, why());
  }
  async function photos(names) {
    await search("photo", names.length, async (going, tell) => {
      // Stop shows at once, so a second press doesn't start another search while Gamma asks for the AI.
      tell(names.slice(0, 3), 0);
      await allowAi();
      // Whom the server had no time for comes again at the end, once.
      const left = [...names], late = new Set();
      let bare = false;
      for (let done = 0; left.length && going(); ) {
        const batch = left.splice(0, 3);
        tell(batch, done);
        const { missed = [], withoutModel } = await photo(batch, {}, going);
        const again = missed.filter((name) => !late.has(name));
        again.forEach((name) => late.add(name));
        left.push(...again);
        done += batch.length - again.length;
        bare ||= withoutModel;
      }
      return bare && text("Without your AI model, only a picture counts that is named like the person.", "未使用 AI 模型时，只能识别以作者姓名命名的图片。");
    });
  }
  async function photo(names, more, going) {
    const answer = await ask("photos", { names, ...more }, going);
    keepPeople(answer.people);
    if (answer.problem) throw new Error(answer.problem);
    return answer;
  }
  const act = { stop: () => { stopMatching(); setLater(null); }, link: async (name, person) => keepPeople(await call("link", { people: { [name]: person } })), photos,
    // ``link`` is a picture or website the reader names. An empty one removes the photo. Gives the whole answer, with ``missed`` and ``withoutModel``.
    photo: async (name, link) => { if (link === undefined) await allowAi(); return photo([name], link === undefined ? {} : { link }); } };
  const within = (categories) => {
    const more = categories?.length ? { categories } : {};
    // Pages for one person, as the search on show, with its Stop. The row says what stopped it.
    const scholar = async (name) => {
      const { reason, rest } = await searchScholar([name], { ...more, again: true }, "", true);
      if (reason) throw new Error(reason);
      if (rest) throw new Error(pause(ui, rest.why) + text(" The search goes on at " + ui.clock(rest.at) + ", while this tab is open.", "保持此标签页打开，将于 " + ui.clock(rest.at) + " 继续查找。"));
    };
    return { ...act, scholar, look: (names, profile) => look(names, { ...more, ...profile }), match: (names) => match(names, more),
      scholars: (names) => searchScholar(names, { ...more, again: names.every((name) => people?.[name]?.sought?.scholar) }),
      // A search started meanwhile, or Stop, goes before the pages for this one.
      find: async (name, again) => { const mine = matcher.current; if (unlisted((await look([name], { ...more, ...(again && { again }) }))[name]) && matcher.current === mine) await scholar(name); } };
  };

  async function follow(name, remove) {
    // A settings change cancels queued as well as running checks.
    const restart = running("refresh");
    setProblem("");
    if (remove && tab === "followed") setDropped((names) => [...names, name]);
    try {
      await call("follow", { authors: [name], remove });
      if (restart) await refresh(null, "", true);
    } catch (err) { setProblem(err.message); }
  }

  const ai = !!state.permissions?.ai;
  // Whether Gamma lets this extension use the AI, asked if need be.
  async function allowAi() {
    try {
      return ai || await gamma.permissions.request("ai");
    } catch (err) {
      setProblem(err.message);
      return false;
    }
  }
  async function summarize(day, paper) {
    setProblem("");
    try {
      const page = await readPage(paper, true, day).catch(() => null);
      await gamma.backend.call("summary", { date: day, paper, text: clipText(page?.text || "", 16000), language: locale });
    } catch (err) {
      setProblem(err.message);
    }
  }
  async function summarizeDay(day) {
    setProblem("");
    if (!await allowAi()) return;
    try { await gamma.backend.call("summaries", { date: day, language: locale }); } catch (err) { setProblem(err.message); }
  }
  const choices = React.useMemo(() => figureChoices(gamma.backend, (err) =>
    setProblem(text("The AI couldn’t choose figures. ", "AI 无法选择图片。") + err.message)), [gamma.backend, locale]);

  async function restore(data, everything) {
    setProblem("");
    try {
      const { summaries, figures, aiRanking, aiMatching } = data.preferences;
      if (summaries || figures === "ai" || aiRanking || aiMatching) await allowAi();
      const unknown = await queue(() => loadExport(gamma, data, everything, locale));
      edit(false);
      reload();
      // The file has no lists. The newest one follows the preferences it brought.
      await refresh(null);
      if (unknown.length) setProblem((other) => [other, text("arXiv has no paper ", "arXiv 上没有论文 ") + unknown.join(", ") + text(".", "。")].filter(Boolean).join(" "));
      return true;
    } catch (err) {
      setProblem(err.message);
      return false;
    }
  }

  // ``day`` asks for an earlier one. ``stay`` keeps the feed where it is.
  async function refresh(config, day = "", stay = false, more = {}) {
    pressed.current = document.activeElement;
    setRefreshing(true);
    setProblem("");
    let saved = false;
    try {
      await queue(async () => {
        if (config) {
          const { settings, daily, zone, revision, titles } = config;
          await moveTitles(gamma, state.settings);
          await gamma.configure({ settings, zone, schedules: schedulesFor(daily) }, { revision });
          // Only now, as the settings can be refused.
          if (titles) await gamma.backend.call("titles", { titles });
          saved = true;
          // An old filter would hide what the new preferences bring in.
          setQuery("");
        }
        await gamma.backend.call("refresh", { ...(day && { date: day }), ...more });
      });
      if (!stay) openDay(day);
      return true;
    } catch (err) {
      setProblem(err.message);
      return saved;
    } finally {
      setRefreshing(false);
    }
  }

  function chooseLayout(value) {
    setLayout(value);
    // A phone can keep the feed while a desktop shows the list.
    try { localStorage.setItem(LAYOUT, value); } catch { /* The choice lasts for this visit. */ }
  }

  const [minute, hour] = (state.schedules.refresh || "").split(" ");
  const daily = hour ? hour.padStart(2, "0") + ":" + minute.padStart(2, "0") : "";
  const first = !view?.editions.length;
  const phase = job?.progress?.message, provisional = phase === "Ranking papers";
  const status = job?.state === "stopping" ? text("Stopping…", "正在停止…")
    : background ? text("Matching followed authors in the background…", "正在后台匹配关注的作者…")
    : provisional ? text("Your AI model is ranking the papers…", "你的 AI 模型正在为论文排序…")
    : phase === "Writing summaries" || job?.action === "summaries" ? text("Writing summaries…", "正在生成摘要…")
    : job || refreshing ? text("Checking arXiv…", "正在检查 arXiv…")
    : due.length ? text("Waiting for Gamma…", "正在排队…") : text("Loading your papers…", "正在加载论文…");
  const active = job || due[0];
  const stopJob = async () => {
    try { await gamma.backend.stop(active.id); } catch (err) { report(err); }
  };
  const openedTab = () => root.current.querySelector(".daTabs [aria-current]");
  const cover = (screen) => {
    const button = document.activeElement;
    resume.current = () => button.isConnected ? button : openedTab();
    setOver(screen);
  };
  const addPapers = () => cover("library"), openPeople = (names, categories) => cover({ names, categories });
  React.useEffect(() => {
    const button = pressed.current;
    if (checking || !button) return;
    pressed.current = null;
    if (document.activeElement === document.body) (button.isConnected ? button : openedTab())?.focus({ preventScroll: true });
  }, [checking]);
  let body;
  if (view && (editing || (first && !state.running))) {
    // The form stays when the first check fails, now with the saved preferences.
    body = h(Preferences, { key: attempt, ui, state: { ...state, daily }, titles, checking, first, save: refresh, allowAi, collect: () => queue(() => collectData(gamma)), restore,
      addPapers, people: people || {}, within, openPeople,
      onReload: () => setProblem(""), onDone: () => { edit(false); reload(); }, onCancel: first ? null : () => edit(false) });
  } else if (!first) {
    body = h(Papers, { ui: cards, view: { ...view, daily, zone: state.zone }, depth, place, attempt, visible: visible && !over, checking, library, kept, dropped, settings: state.settings, about, matching, background, failed: !!notice, tab, setTab: openTab, addPapers, openPeople, layout, setLayout: chooseLayout,
      query, setQuery, mark, call, allowAi, run: (day, stay, more) => refresh(null, day, stay, more), edit: () => edit(true), selectDay: openDay, older: () => setDepth(depth + 1),
      quote: gamma.chat.quote, report, importPdf: gamma.workspace.importPdf, saveOnAdd: state.settings.saveOnAdd, figures: state.settings.figures || "first", following, follow,
      // The previous day's cards stay on screen until the requested list arrives.
      choices: view.attempt === attempt && ai && state.ai?.decision?.ready ? choices : null, provisional,
      summarize: ai && summarize, summarizeDay: state.settings.summaries && summarizeDay });
  }
  return h("section", { ref: root, className: "dailyArxiv", "data-layout": layout, "aria-busy": checking },
    (problem || notice || state.last?.followUp) && h(ui.Notice, { className: "daNote", tone: "error" }, problem || notice || state.last.followUp,
      (!view || notice && tab === "followed" && !view.lists) && h(ui.Button, { size: "sm", onClick: () => { setNotice(""); reload(); } }, text("Try again", "重试"))),
    (checking || active || (!view && !notice)) && h("div", { className: "daWorking" },
      h(ui.Spinner, { label: "" }),
      h("span", { role: "status" }, status, job?.progress?.total > 0 && ` ${job.progress.done || 0}/${job.progress.total}`,
        due.length > 0 && !!job && text(" · " + due.length + " queued", " · " + due.length + " 项排队中")),
      active && active.state !== "stopping" && h("button", { type: "button", className: "daText", onClick: stopJob },
        text("Stop", "停止"))),
    over?.names && view && h(People, { ui, names: over.names, people: people || {}, matching, background, later: later && { ...later, names: waiting(later) }, problem: unmatched, act: within(over.categories), close: () => setOver(null) }),
    over === "library" && view && h(Library, { ui, gamma, library, tried: tried.current, call, close: () => setOver(null), done: (count) => {
      gamma.ui.message({ text: text(count === 1 ? "Saved 1 paper" : "Saved " + count + " papers", "已收藏 " + count + " 篇论文"), level: "success" });
      setOver(null);
      // Unsaved preferences below stay as they are.
      if (!editing && !first) {
        resume.current = openedTab;
        openTab("saved");
      }
    } }),
    // What was there stays, with its place and its drafts.
    h("div", { className: "daUnder", hidden: !!over }, body));
}
