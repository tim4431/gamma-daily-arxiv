// API v2 supplies React, icons and services. This is a plain browser
// module. A clone is ready to open without bundling or installing packages.
const words = (value) => value.split(/[,，\n]/).map((v) => v.trim()).filter(Boolean);
const fields = ["categories", "topics", "authors", "exclude"];
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const SHELF = "library/";
const LAYOUT = "daily-arxiv.layout";

// The icons Gamma hands to a view have none of these. They share its 24-unit
// grid and stroke.
const paths = {
  Heart: ["M12 20.5 4.2 12.8a5 5 0 0 1 0-7.1 5 5 0 0 1 7.1 0l.7.7.7-.7a5 5 0 0 1 7.1 7.1Z"],
  Bookmark: ["M18 21l-6-4.5L6 21V5a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2z"],
  Download: ["M12 3v12", "m7 10 5 5 5-5", "M21 17v2a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-2"],
  Cards: ["M5 3h14a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z", "M21 21v-4a2 2 0 0 0-2-2H5a2 2 0 0 0-2 2v4"],
  Lines: ["M4 6h16", "M4 12h16", "M4 18h16"],
  Hash: ["M4 9h16", "M4 15h16", "M10 3 8 21", "M16 3l-2 18"],
};

// Texts, icons and React travel together to every component.
function toolkit({ React, icons, locale }) {
  const h = React.createElement;
  const text = (en, zh) => locale.startsWith("zh") ? zh : en;
  const glyph = (name, { size = 16, filled = false } = {}) => h("svg", { width: size, height: size, viewBox: "0 0 24 24",
    fill: filled ? "currentColor" : "none", stroke: "currentColor", strokeWidth: 1.6 * 24 / size,
    strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true }, ...paths[name].map((d) => h("path", { d, key: d })));
  const date = (value, options = { month: "long", day: "numeric", year: "numeric" }) =>
    new Date(DAY.test(value) ? value + "T12:00:00" : value).toLocaleDateString(locale, options);
  return { React, h, icons, locale, text, glyph, date };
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

// ---------------------------------------------------------------- Your data

async function collectData(gamma) {
  const state = await gamma.getState();
  const entries = await gamma.storage.list();
  const values = await Promise.all(entries.map(async ({ key, updated }) => ({ key, updated, value: await gamma.storage.get(key) })));
  const found = values.filter(({ value }) => value !== undefined);
  const shelves = found.filter(({ key }) => key.startsWith(SHELF)).map(({ value }) => value);
  if (shelves.some((shelf) => shelf.dataVersion !== 1)) throw new Error("A newer Daily arXiv wrote this data. Update the extension to export it.");
  const papers = shelves.flatMap((shelf) => Object.values(shelf.papers));
  return {
    format: "daily-arxiv-export",
    formatVersion: 1,
    exported: new Date().toISOString(),
    preferences: { ...state.settings, zone: state.zone, schedules: state.schedules },
    // Empty times mean that the paper is not liked or not saved.
    papers: papers.map((paper) => ({ ...paper, url: "https://arxiv.org/abs/" + paper.id })),
    lists: found.filter(({ key }) => DAY.test(key)).reverse().map(({ key, updated, value }) => ({ date: key, updated, ...value })),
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
    await navigator.clipboard.write([new ClipboardItem({ "text/plain": content.then((value) => new Blob([value], { type: "text/plain" })) })]);
  } catch {
    const field = Object.assign(document.createElement("textarea"), { value: await content, readOnly: true });
    document.body.append(field);
    field.select();
    const copied = document.execCommand("copy");
    field.remove();
    if (!copied) throw new Error();
  }
}

function ExportData({ ui, collect }) {
  const { React, h, text, glyph } = ui;
  const [note, setNote] = React.useState("");
  const run = async (deliver, done) => {
    setNote("");
    const data = collect();
    try {
      await deliver(data.then((value) => JSON.stringify(value, null, 2)));
      setNote(done(await data));
    } catch (err) {
      setNote(err.message || text("Copying isn’t allowed here.", "此处无法复制。"));
    }
  };
  const summary = ({ papers, lists }) => text(papers.length + " liked or saved, " + lists.length + " daily lists.",
    papers.length + " 篇喜欢或收藏的论文，" + lists.length + " 份每日列表。");
  return h("section", null,
    h("h3", null, text("Your data", "你的数据")),
    h("p", { className: "daHint" }, text("Your preferences, liked and saved papers and the daily lists in one JSON file.",
      "一个 JSON 文件，包含偏好设置、喜欢和收藏的论文，以及每日列表。")),
    h("div", { className: "daDataActions" },
      h("button", { type: "button", className: "uiBtn", onClick: () => run(async (content) =>
        download("daily-arxiv-" + new Date().toISOString().slice(0, 10) + ".json", await content),
      (data) => text("Exported ", "已导出 ") + summary(data)) },
      glyph("Download"), text("Export my data", "导出我的数据")),
      h("button", { type: "button", className: "uiBtn ghost", onClick: () => run(copy,
        (data) => text("Copied ", "已复制 ") + summary(data)) }, text("Copy instead", "改为复制")),
      h("span", { role: "status" }, note)));
}

// -------------------------------------------------------------- Preferences

// Gamma's bibliography export is a CSL JSON array. Read it on the device.
// Keep only titles, leaving room for the other settings in Gamma's 32 KiB.
function libraryTitles(records) {
  if (!Array.isArray(records)) return [];
  const titles = new Set();
  const encoder = new TextEncoder();
  let remaining = 16 * 1024;
  for (const item of records) {
    if (typeof item?.title !== "string") continue;
    const title = item.title.trim().replace(/\s+/g, " ");
    if (!title || title.length > 400 || titles.has(title)) continue;
    remaining -= encoder.encode(JSON.stringify(title)).length + 2;
    if (remaining < 0) break;
    titles.add(title);
    if (titles.size === 100) break;
  }
  return [...titles];
}

function Preferences({ ui, state, checking, first, save, collect, onReload, onCancel, onDone }) {
  const { React, h, icons, text, glyph } = ui;
  const current = () => ({
    revision: state.revision,
    ...Object.fromEntries(fields.map((key) => [key, state.settings[key].join(", ")])),
    personalized: state.settings.personalized ?? true, libraryTitles: state.settings.libraryTitles || [],
    notify: !!state.daily, daily: state.daily || "08:00", zone: state.zone,
  });
  const [draft, edit] = React.useState(current);
  const file = React.useRef(null);
  const [reading, setReading] = React.useState(false);
  const [fileError, setFileError] = React.useState("");
  const changed = draft.revision !== state.revision;
  const set = (key, value) => edit((prev) => ({ ...prev, [key]: value }));
  const readTitles = async (event) => {
    const bibliography = event.target.files[0];
    if (!bibliography) return;
    event.target.value = "";
    setReading(true);
    setFileError("");
    try {
      const titles = libraryTitles(JSON.parse(await bibliography.text()));
      if (!titles.length) throw new Error();
      set("libraryTitles", titles);
    } catch {
      setFileError(text("Choose a CSL JSON bibliography with paper titles.", "请选择含有论文标题的 CSL JSON 书目文件。"));
    } finally {
      setReading(false);
    }
  };
  const input = (key, label, placeholder, hint) => h("label", { className: "daField" },
    h("span", null, label),
    // A long list stays readable. Its lines wrap.
    h(fields.includes(key) ? "textarea" : "input", { value: draft[key], placeholder, required: key === "categories", disabled: checking,
      rows: fields.includes(key) ? 1 : undefined, spellCheck: false, onChange: (event) => set(key, event.target.value) }),
    hint && h("small", null, hint));
  const toggle = (key, icon, label) => h("label", { className: "daSwitch" }, icon,
    h("span", null, label),
    h("span", { className: "switch" },
      h("input", { type: "checkbox", checked: draft[key], disabled: checking || reading,
        onChange: (event) => set(key, event.target.checked) }),
      h("span", { className: "switchTrack" })));
  const submit = async (event) => {
    event.preventDefault();
    if (changed || checking || reading) return;
    const settings = Object.fromEntries(fields.map((key) => [key, words(draft[key])]));
    settings.personalized = draft.personalized;
    settings.libraryTitles = draft.libraryTitles;
    if (await save({ settings, zone: draft.zone.trim(), daily: draft.notify ? draft.daily : "", revision: draft.revision })) onDone();
  };

  return h("form", { className: "daPreferences", onSubmit: submit },
    h("div", { className: "daScroll" },
      h("div", { className: "daColumn daForm" },
        h("header", null,
          h("h2", null, text("What do you want to follow?", "你想关注什么？")),
          h("p", { className: "daHint" }, text("Choose arXiv categories, then add authors or keywords to guide your feed.",
            "先选择 arXiv 分类，再添加感兴趣的作者或关键词。"))),
        h("section", null,
          input("categories", text("arXiv categories", "arXiv 分类"), "quant-ph, cs.LG",
            text("Separate entries with commas. You can follow up to ten categories.", "用逗号分隔，最多关注十个分类。")),
          input("topics", text("Keywords", "关键词"), "optical tweezers, Rydberg atoms",
            draft.personalized ? text("Titles and repeated mentions in the abstract carry more weight.", "优先推荐标题中出现或摘要中多次提及关键词的论文。")
              : text("Match phrases in the title or abstract.", "在标题或摘要中查找短语。")),
          h("div", { className: "daPair" },
            input("authors", text("Followed authors", "关注的作者"), "Ada Lovelace, A. Einstein",
              text("Papers by these authors appear first.", "优先显示这些作者的论文。")),
            input("exclude", text("Muted phrases", "屏蔽短语"), "review, survey",
              text("Skip papers containing these phrases.", "忽略包含这些短语的论文。"))),
          toggle("personalized", glyph("Heart"), text("Personalized recommendations", "个性化推荐")),
          h("small", null, text("Rank by keywords, follows, likes and saves. Include up to five related papers beyond your filters. Turn off for exact matches only.",
            "根据关键词、关注、喜欢和收藏排序，并在筛选范围外推荐最多五篇相关论文。关闭后仅显示精确匹配。")),
          (draft.personalized || draft.libraryTitles.length > 0) && h("div", { className: "daLibrary" },
            draft.personalized && h("small", null, text("Optional. Export a Gamma folder as Bibliography → CSL JSON. Only titles are kept, up to 100.",
              "可选。将 Gamma 文件夹导出为书目 → CSL JSON。只保留标题，最多 100 条。")),
            h("div", { className: "daDataActions" },
              h("input", { ref: file, type: "file", hidden: true, accept: ".json,application/json,application/vnd.citationstyles.csl+json", onChange: readTitles }),
              draft.personalized && h("button", { type: "button", className: "uiBtn sm", disabled: checking || reading, onClick: () => file.current.click() },
                h(icons.Book, { size: 16 }), draft.libraryTitles.length ? text("Replace library titles", "替换文库标题") : text("Import library titles", "导入文库标题")),
              draft.libraryTitles.length > 0 && h("button", { type: "button", className: "uiBtn sm ghost", disabled: checking || reading,
                onClick: () => { set("libraryTitles", []); setFileError(""); } }, text("Remove titles", "移除标题"))),
            fileError && h("small", { role: "alert" }, fileError),
            draft.libraryTitles.length > 0 && h("details", null,
              h("summary", null, text("Library titles", "文库标题") + " (" + draft.libraryTitles.length + ")"),
              h("ol", null, ...draft.libraryTitles.map((title) => h("li", { key: title }, title)))))),
        h("section", null,
          toggle("notify", h(icons.Clock, { size: 16 }), text("Daily Inbox reminder", "每日收件箱提醒")),
          h("small", null, text("Gamma checks for new matches while the server is running, even with this tab closed.",
            "服务器运行时，Gamma 会每天检查新论文，关闭标签页后也可以。")),
          draft.notify && h("div", { className: "daPair" },
            h("label", { className: "daField" }, h("span", null, text("Time", "时间")),
              h("input", { type: "time", required: true, value: draft.daily, disabled: checking,
                onChange: (event) => set("daily", event.target.value) })),
            input("zone", text("Time zone", "时区"), "America/Los_Angeles"))),
        !first && h(ExportData, { ui, collect }))),
    h("footer", { className: "daSave" },
      h("div", { className: "daColumn" },
        onCancel && h("button", { className: "uiBtn", type: "button", disabled: checking, onClick: onCancel }, text("Cancel", "取消")),
        changed && !checking && h("span", { role: "alert" }, text("Preferences changed elsewhere.", "偏好设置已在别处更改。")),
        changed && !checking ? h("button", { key: "reload", className: "uiBtn", type: "button", disabled: reading,
          onClick: () => { edit(current()); setFileError(""); onReload(); } },
          text("Reload preferences", "重新加载偏好设置"))
        : h("button", { className: "uiBtn primary", disabled: checking || reading, type: "submit" },
          h(icons.Search, null), first ? text("Find papers", "查找论文") : text("Save and refresh", "保存并刷新")))));
}

// ------------------------------------------------------------------- Papers

const readable = (paper) => ({ ...paper, authors: paper.authors.map(plain) });
const initials = (name) => {
  const parts = name.split(/\s+/).filter(Boolean);
  return ((parts[0]?.[0] || "?") + (parts.length > 1 ? parts.at(-1)[0] : "")).toUpperCase();
};
// The server's rule: one surname, and given names that agree or abbreviate each other.
const nameParts = (name) => plain(name).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
const same = (name) => (followed) => {
  const wanted = nameParts(followed), person = nameParts(name);
  return wanted.length > 0 && wanted.length <= person.length && wanted.at(-1) === person.at(-1) && wanted.slice(0, -1).every((part, i) =>
    part === person[i] || part[0] === person[i][0] && Math.min(part.length, person[i].length) === 1);
};
// Eight collaborator colours come with the host. A name keeps its colour.
const tone = (name) => "peer-" + [...name].reduce((sum, c) => (sum * 31 + c.codePointAt(0)) >>> 0, 7) % 8;
const face = (h, name) => h("span", { className: "daFace " + tone(name), "aria-hidden": true }, initials(name));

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

function usePaper({ ui, paper, original, entry, locked, mark, importPdf }) {
  const { React, h, icons, text, glyph } = ui;
  const [open, setOpen] = React.useState(false);
  const [popped, setPopped] = React.useState("");
  const heading = React.useId();
  const url = "https://arxiv.org/abs/" + paper.id;
  const link = { href: url, target: "_blank", rel: "noopener noreferrer" };
  const toggle = (name, icon, label, done) => {
    const on = !!entry?.[name];
    return h("button", { type: "button", className: "daAct da-" + name + (on && popped === name ? " pop" : ""), "aria-pressed": on, "aria-label": label,
      disabled: locked, title: on ? done : label, onClick: () => { setPopped(on ? "" : name); mark(original, name); } },
    glyph(icon, { size: 20, filled: on }), h("span", null, label));
  };
  return {
    open, setOpen, heading, link, followed: paper.followed, matches: paper.matches,
    like: toggle("liked", "Heart", text("Like", "喜欢"), text("Remove like", "取消喜欢")),
    save: toggle("saved", "Bookmark", text("Save", "收藏"), text("Remove from saved", "取消收藏")),
    source: h("a", { ...link, className: "daAct", "aria-label": "arXiv", title: text("Open on arXiv", "在 arXiv 打开") }, h(icons.ExternalLink, { size: 16 }), h("span", null, "arXiv")),
    add: importPdf && h("button", { type: "button", className: "daAct", "aria-label": text("Add to library", "添加到文库"),
      title: text("Add to library", "添加到文库"), onClick: () => importPdf(url) }, h(icons.Plus, { size: 16 }), h("span", null, text("Add to library", "添加到文库"))),
  };
}

// Only explicit follows and keywords are filters. Show the strongest
// shared phrase or author separately, in the reader's current language.
function explanation(text, reason) {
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

function Reasons({ ui, followed, matches, recommendation, pick }) {
  const { h, text } = ui;
  return !!(recommendation || followed.length || matches.length) && h("div", { className: "daTags" },
    recommendation && h("small", { className: "daWhy" }, explanation(text, recommendation)),
    ...followed.map((name) => h("button", { key: "a" + name, type: "button", className: "daTag",
      title: text("Show papers by this author", "只看这位作者"), onClick: () => pick(name) }, face(h, name), name)),
    ...matches.map((name) => h("button", { key: "t" + name, type: "button", className: "daTag",
      title: text("Show papers on this topic", "只看这个主题"), onClick: () => pick(name) }, "#" + name)));
}

function Post(props) {
  const { ui, paper, when, pick } = props;
  const { h, text } = ui;
  const { open, setOpen, heading, link, followed, matches, like, save, source, add } = usePaper(props);
  const [people, setPeople] = ui.React.useState(false);
  // The person this reader follows signs the post, else the first author.
  const lead = paper.authors.find((name) => followed.some(same(name))) || paper.authors[0] || "arXiv";
  const mine = followed.find(same(lead));
  const others = paper.authorCount - 1;
  const hidden = paper.authorCount - paper.authors.length;
  const short = excerpt(paper.abstract, 230, paper.abstractFocus);
  return h("article", { className: "daPost", "aria-labelledby": heading },
    h("header", { className: "daHead" }, face(h, lead),
      h("div", { className: "daWho" },
        h("p", null, h("strong", null, lead), mine && h("button", { type: "button", className: "daText",
          title: text("Show papers by this author", "只看这位作者"), onClick: () => pick(mine) }, text("Following", "已关注"))),
        h("p", { className: "daMeta" }, [others > 0 && text("and " + others + (others === 1 ? " other" : " others"), "等 " + paper.authorCount + " 人"),
          when, paper.categories[0]].filter(Boolean).join(" · "))),
      others > 0 && h("button", { type: "button", className: "daPile", "aria-expanded": people, "aria-label": text("All authors", "全部作者"),
        title: text("All authors", "全部作者"), onClick: () => setPeople(!people) },
      ...paper.authors.filter((name) => name !== lead).slice(0, 3).map((name) => face(h, name)),
      others > 3 && h("span", { className: "daFace more" }, "+" + (others - 3)))),
    people && h("ul", { className: "daPeople" }, ...paper.authors.map((name) => h("li", null, face(h, name), name)),
      hidden > 0 && h("li", { className: "daMeta" }, text("and " + hidden + " more", "另有 " + hidden + " 人"))),
    h("h3", { id: heading }, h("a", link, ...typeset(h, paper.title))),
    h("p", { className: "daAbstract" }, ...typeset(h, open ? paper.abstract : short), open && " ",
      short !== paper.abstract && h("button", { type: "button", className: "daText", "aria-expanded": open, onClick: () => setOpen(!open) },
        open ? text("Show less", "收起") : text("… more", "… 展开"))),
    h(Reasons, { ui, followed: followed.filter((name) => name !== mine), matches, recommendation: paper.recommendation, pick }),
    h("div", { className: "daActions" }, like, save, source, add));
}

function Row(props) {
  const { ui, paper, when, pick } = props;
  const { h, icons, text } = ui;
  const { open, setOpen, heading, link, followed, matches, like, save, source, add } = usePaper(props);
  const wanted = (name) => followed.some(same(name));
  // A closed line starts with the people this reader follows.
  const shown = open ? paper.authors : [...paper.authors].sort((a, b) => wanted(b) - wanted(a)).slice(0, 3);
  const more = paper.authorCount - shown.length;
  return h("article", { className: "daRow" + (open ? " open" : "") + (when ? " dated" : ""), "aria-labelledby": heading },
    h("div", { className: "daLine" },
      h("button", { type: "button", className: "daFold", "aria-expanded": open, "aria-label": text("Abstract", "摘要"),
        onClick: () => setOpen(!open) }, h(icons.ChevronDown, { size: 16 })),
      h("h3", { id: heading }, h("a", link, ...typeset(h, paper.title))),
      h("div", { className: "daFacts" },
        h("p", { className: "daNames" }, ...shown.flatMap((name, i) => [i ? ", " : "", wanted(name) ? h("strong", null, name) : name]),
          more > 0 && text(" +" + more, " 等 " + paper.authorCount + " 人")),
        h("p", { className: "daCategory" }, open ? paper.categories.join(", ") : paper.categories[0]),
        when && h("p", null, when)),
      // An open row names its quiet actions below the abstract.
      h("div", { className: "daActions" }, !open && source, !open && add, like, save)),
    open && h("div", { className: "daMore" },
      h("p", { className: "daAbstract" }, ...typeset(h, paper.abstract)),
      h(Reasons, { ui, followed, matches, recommendation: paper.recommendation, pick }),
      h("div", { className: "daActions" }, source, add)));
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
  const items = [...stories("followed", (name) => face(h, name)), ...stories("matches", () => h("span", { className: "daFace" }, glyph("Hash", { size: 20 })))];
  return items.length > 0 && h("div", { className: "daStories", role: "group", "data-scrolls": true, "aria-label": text("People and topics", "作者和主题") }, ...items);
}

// The feed, the saved papers and the liked ones, as posts or as lines.
function Papers({ ui, view, depth, place, attempt, visible, checking, library, kept, tab, setTab, layout, setLayout, query, setQuery, run, edit, selectDay, older, ...card }) {
  const { React, h, icons, text, glyph, date, locale } = ui;
  const { days, editions, daily, zone } = view;
  const scroller = React.useRef(null);
  const term = query.trim().toLowerCase();
  // Another list starts at its top. The same one returns to its place, which
  // the page forgets while the tab is hidden or the preferences are open.
  const list = [attempt, tab, tab === "feed" && editions[0].day, term].join("\n");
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
  const all = tab === "feed" ? editions.flatMap(({ data }) => data.papers) : collection(tab);
  // A followed name or topic shows the papers it brought in. Older lists may not
  // know it yet, so its whole words count too, as on the server. Other text searches.
  const reason = (paper) => [...paper.followed, ...paper.matches].some((name) => name.toLowerCase() === term);
  const phrase = all.some(reason) && new RegExp("(?<![\\p{L}\\p{N}_])" + term.replace(/[\\^$.*+?()[\]{}|]/g, "\\$&") + "(?![\\p{L}\\p{N}_])", "u");
  const contents = (paper, ...more) => [paper.title, ...paper.authors, ...paper.authors.map(plain), paper.abstract, ...more].join("\n").toLowerCase();
  const hit = (paper) => phrase ? reason(paper) || phrase.test(contents(paper)) : contents(paper, ...paper.categories).includes(term);
  const count = (name) => [...library.values()].filter((paper) => paper[name]).length;
  const item = layout === "list" ? Row : Post;
  const render = (paper, when) => h(item, { ...card, key: paper.id, ui, paper: readable(paper), original: paper, when, entry: library.get(paper.id), locked: checking, pick: setQuery });
  const tabs = [["feed", text("Feed", "动态")], ["saved", text("Saved", "收藏"), count("saved")], ["liked", text("Liked", "喜欢"), count("liked")]];
  const noMatch = () => h(Empty, { ui, key: "none", icon: h(icons.Search, { size: 20 }), title: text("No papers match this filter", "没有符合筛选条件的论文"),
    action: h("button", { type: "button", className: "uiBtn", onClick: () => setQuery("") }, text("Clear filter", "清除筛选")) },
  text("Try a shorter phrase.", "请尝试更短的关键词。"));

  // The first count speaks when a filter changes it.
  const head = (title, picker, ...notes) => h("header", { className: "daDayHead" }, h("div", { className: "daTitle" }, h("h2", null, title), picker),
    ...notes.filter(Boolean).map((note, i) => h("p", { className: "daHint", role: i || picker === false ? undefined : "status" }, note)));
  const picker = (day) => h(React.Fragment, null, h(icons.ChevronDown, { size: 16 }), h("select", { "aria-label": text("Edition", "日期"), value: day,
    disabled: checking, onChange: (event) => selectDay(event.target.value) }, ...days.map((value) => h("option", { value, key: value }, date(value)))));

  const more = () => h("button", { type: "button", className: "uiBtn", onClick: older }, text("Show earlier papers", "查看更早的论文"));

  let body;
  if (tab === "feed") {
    // A filter leaves out the days without a match.
    const shown = term ? editions.filter(({ data }) => data.papers.some(hit)) : editions;
    body = shown.map(({ day, updated, data }, i) => {
      const papers = term ? data.papers.filter(hit) : data.papers;
      const total = data.papers.length;
      return h("section", { key: day, className: "daDay", "aria-label": date(day) },
        head(date(day, { weekday: "long", month: "long", day: "numeric" }), !i && picker(day),
          text((term ? papers.length + " of " : "") + (total === 1 ? "1 paper" : total + " papers") + " from " + data.scanned + " new submissions",
            "来自 " + data.scanned + " 篇新投稿的 " + total + " 篇论文" + (term ? "，符合筛选 " + papers.length + " 篇" : ""))
            + " · " + text("checked ", "更新于 ") + new Date(updated).toLocaleTimeString(locale, { hour: "numeric", minute: "2-digit" }),
          data.capped && text("The feed reached arXiv’s limit. Try fewer categories.", "订阅源已达到 arXiv 上限，请减少分类。"),
          data.matched > total && text("Showing " + total + " of " + data.matched + " matches.",
            "共匹配 " + data.matched + " 篇，显示前 " + total + " 篇。")),
        !total ? h(Empty, { ui, icon: h(icons.Book, { size: 20 }), title: text("No new matches", "没有新匹配") },
          text("Try another topic or check the next arXiv announcement.", "请尝试其他主题，或等待 arXiv 的下次更新。"))
        : h("div", { className: "daItems" }, ...papers.map((paper) => render(paper))));
    });
    if (!shown.length) body.push(head(date(editions[0].day, { weekday: "long", month: "long", day: "numeric" }), picker(editions[0].day)), noMatch());
    const last = editions.at(-1).day;
    const caught = !term && editions[0].day === days[0] && all.length > 0;
    body.push(h("div", { key: "end", className: "daEnd" }, caught && h("span", { className: "daToken" }, h(icons.Check, { size: 20 })),
      caught && h("p", null, text("You’re all caught up.", "已经看完了。")),
      term && h("p", { className: "daHint" }, text("Searched back to ", "已搜索到 ") + date(last)),
      last !== days.at(-1) && more()));
  } else {
    const papers = all.filter(hit);
    const shown = papers.slice(0, depth * 50);
    const when = (paper) => (tab === "saved" ? text("Saved ", "收藏于 ") : text("Liked ", "喜欢于 "))
      + date((kept.get(paper.id) || library.get(paper.id))[tab], { month: "short", day: "numeric" });
    body = [head(tab === "saved" ? text("Saved papers", "收藏的论文") : text("Liked papers", "喜欢的论文"), null,
      term ? text(papers.length + " of " + all.length, all.length + " 篇中的 " + papers.length + " 篇")
        : text("Latest first. They stay here after their daily list expires.", "按时间倒序。每日列表过期后，论文仍会保留在这里。")),
    !all.length ? h(Empty, { ui, icon: glyph(tab === "saved" ? "Bookmark" : "Heart", { size: 20 }),
      title: tab === "saved" ? text("Nothing saved yet", "还没有收藏") : text("No likes yet", "还没有喜欢的论文") },
    tab === "saved" ? text("Save a paper in your feed to read it later.", "在动态中收藏论文，方便以后阅读。")
      : text("Like a paper in your feed to find it here again.", "在动态中喜欢的论文会出现在这里。"))
    : !papers.length ? noMatch() : h("div", { className: "daItems" }, ...shown.map((paper) => render(paper, when(paper)))),
    shown.length < papers.length && h("div", { className: "daEnd" }, more())];
  }

  const choice = (value, icon, label) => h("button", { type: "button", "aria-pressed": layout === value, "aria-label": label, title: label,
    onClick: () => setLayout(value) }, icon);
  const tool = (icon, label, onClick) => h("button", { type: "button", className: "uiBtn sm iconSq ghost", disabled: checking, onClick, "aria-label": label, title: label }, h(icon, null));
  return h("div", { className: "daScroll", ref: scroller, onScroll: (event) => { if (visible) place.current.top = event.currentTarget.scrollTop; } },
    h("header", { className: "daBar" },
      h("div", { className: "daColumn" },
        h("nav", { className: "daTabs", "aria-label": text("Papers", "论文") },
          ...tabs.map(([key, label, number]) => h("button", { key, type: "button", "aria-current": tab === key ? "page" : undefined,
            onClick: () => setTab(key) }, label, number > 0 && " ", number > 0 && h("span", { className: "daCount" }, number)))),
        h("div", { className: "daTools" },
          h("span", { className: "daSwitcher", role: "group", "aria-label": text("Layout", "布局") },
            choice("feed", glyph("Cards"), text("Feed view", "动态视图")), choice("list", glyph("Lines"), text("List view", "列表视图"))),
          tool(icons.Refresh, text("Refresh", "刷新"), run), tool(icons.Sliders, text("Preferences", "偏好设置"), edit)))),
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
export { collectData, excerpt, explanation, libraryTitles, plain, typeset };

export default function DailyArxiv({ React, gamma, state, navigation, locale, icons, visible }) {
  const ui = React.useMemo(() => toolkit({ React, icons, locale }), [React, icons, locale]);
  const { h, text } = ui;
  const [editing, edit] = React.useState(false);
  const [selected, select] = React.useState(navigation?.target || "");
  const [depth, setDepth] = React.useState(1);
  const [tab, setTab] = React.useState("feed");
  const [layout, setLayout] = React.useState(rememberedLayout);
  const [query, setQuery] = React.useState("");
  const [view, setView] = React.useState(null);
  const [attempt, reload] = React.useReducer((value) => value + 1, 0);
  const [notice, setNotice] = React.useState("");
  const [problem, setProblem] = React.useState("");
  const [refreshing, setRefreshing] = React.useState(false);
  // Changes show at once, until the server has answered.
  const [changes, setChanges] = React.useState([]);
  const [kept, setKept] = React.useState(() => new Map());
  const place = React.useRef({});
  const cache = React.useRef(new Map());
  const tail = React.useRef(Promise.resolve());
  const checking = refreshing || state.running;

  // Choosing the same tab or day again starts at its top and repeats a read that failed.
  const openTab = (name) => { setTab(name); setDepth(1); setKept(new Map()); reload(); };
  const openDay = (day) => { select(day); openTab("feed"); };
  React.useEffect(() => {
    if (navigation?.target) {
      openDay(navigation.target);
      setQuery("");
      edit(false);
    }
  }, [navigation]);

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
      const editions = [];
      let filled = 0;
      for (const entry of days.slice(Math.max(start, 0))) {
        // An empty day never ends the feed. It leads on to the one before.
        if (filled === depth) break;
        const data = await read(entry);
        if (!data) continue;
        editions.push({ day: entry.key, updated: entry.updated, data });
        if (data.papers.length) ++filled;
      }
      const shelves = await Promise.all(entries.filter(({ key }) => key.startsWith(SHELF)).map(read));
      if (!current) return;
      const papers = shelves.flatMap((shelf) => shelf?.dataVersion === 1 ? Object.values(shelf.papers) : []);
      setView({ days: days.map(({ key }) => key), editions, papers });
      setNotice(selected && start < 0 ? text("This list expired. Showing the latest one.", "该列表已过期，已显示最新列表。") : "");
    }
    load().catch((err) => { if (current) setNotice(err.message); });
    return () => { current = false; };
  }, [gamma.storage, selected, depth, state.storageVersion, visible, locale, attempt]);

  // One write at a time. The server discards a check when a like lands during
  // it, so likes wait for a running one, also when another device started it.
  function queue(work) {
    const result = tail.current.then(work);
    tail.current = result.catch(() => {});
    return result;
  }

  const library = new Map((view?.papers || []).map((paper) => [paper.id, paper]));
  for (const { paper, name, time } of changes) {
    library.set(paper.id, { ...paper, liked: "", saved: "", ...library.get(paper.id), [name]: time });
  }

  async function mark(paper, name) {
    const entry = library.get(paper.id);
    const on = !entry?.[name];
    const change = { paper, name, time: on ? new Date().toISOString() : "" };
    setProblem("");
    setChanges((list) => [...list, change]);
    if (!on && tab === name) setKept((map) => map.has(paper.id) ? map : new Map(map).set(paper.id, entry));
    const call = () => gamma.backend.call("mark", { paper, [name]: on });
    try {
      const stored = await queue(async () => {
        while ((await gamma.getState()).running) await new Promise((done) => setTimeout(done, 1000));
        // After a conflict the client has the new state, so one more try is enough.
        return call().catch((err) => { if (err.status !== 409) throw err; return call(); });
      });
      setView((prev) => ({ ...prev, papers: [...prev.papers.filter(({ id }) => id !== paper.id), ...(stored ? [stored] : [])] }));
    } catch (err) {
      setProblem(err.message);
    }
    setChanges((list) => list.filter((other) => other !== change));
  }

  async function refresh(config) {
    setRefreshing(true);
    setProblem("");
    let saved = false;
    try {
      await queue(async () => {
        if (config) {
          const { settings, daily, zone, revision } = config;
          const [hour, minute] = daily.split(":").map(Number);
          const schedules = daily ? { refresh: [minute, hour, "*", "*", "*"].join(" ") } : {};
          await gamma.configure({ settings, zone, schedules }, { revision });
          saved = true;
          // An old filter would hide what the new preferences bring in.
          setQuery("");
        }
        await gamma.backend.call("refresh");
      });
      openDay("");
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
  let body;
  if (view && (editing || (first && !state.running))) {
    // The form stays when the first check fails, now with the saved preferences.
    body = h(Preferences, { key: attempt, ui, state: { ...state, daily }, checking, first, save: refresh, collect: () => queue(() => collectData(gamma)),
      onReload: () => setProblem(""), onDone: () => { edit(false); reload(); }, onCancel: first ? null : () => edit(false) });
  } else if (!first) {
    body = h(Papers, { ui, view: { ...view, daily, zone: state.zone }, depth, place, attempt, visible, checking, library, kept, tab, setTab: openTab, layout, setLayout: chooseLayout,
      query, setQuery, mark, run: () => refresh(), edit: () => edit(true), selectDay: openDay, older: () => setDepth(depth + 1),
      importPdf: gamma.workspace.importPdf });
  }
  return h("section", { className: "dailyArxiv", "data-layout": layout, "aria-busy": checking },
    (problem || notice) && h("div", { className: "daNote", role: "alert" }, problem || notice,
      !view && h("button", { type: "button", className: "uiBtn sm", onClick: () => { setNotice(""); reload(); } }, text("Try again", "重试"))),
    (checking || (!view && !notice)) && h("div", { className: "daWorking", role: "status" }, h(icons.Refresh, { size: 14 }),
      checking ? text("Checking arXiv…", "正在检查 arXiv…") : text("Loading your papers…", "正在加载论文…")), body);
}
