const $ = (id) => document.getElementById(id);
const icons = {
  plus: "M12 5v14M5 12h14",
  x: "M6 6l12 12M18 6 6 18",
  menu: "M3 6h18M3 12h18M3 18h18",
  book: "M4 5h4q4 0 4 3 0-3 4-3h4v14h-4q-4 0-4 2 0-2-4-2H4zM12 8v13",
  spark: "M11 3Q10 12 2 13Q10 14 11 22Q12 14 20 13Q12 12 11 3ZM19 2v6M16 5h6",
  help: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M9 9a3 3 0 1 1 5 2c-2 1-2 1-2 3M12 17v.1",
  search: "M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0M16 16l6 6",
  arrow: "M4 12h16m-7-7 7 7-7 7",
  copy: "M8 8h13v13H8zM4 16H3V3h13v1",
  file: "M5 2h9l5 5v15H5zM13 2v6h6M9 12h6M9 16h4",
  shield: "M12 2 3 6v5q0 7 9 11 9-4 9-11V6zM8 12l3 3 5-6",
  grid: "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  clock: "M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0M12 6v6l4 2",
  chevron: "M9 5l7 7-7 7",
};
function icon(key, size = 18) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("width", size);
  svg.setAttribute("height", size);
  svg.setAttribute("aria-hidden", "true");
  svg.innerHTML =
    '<path fill="none" stroke="currentColor" stroke-width="1.75" stroke-linejoin="round" stroke-linecap="round" d="' +
    icons[key] +
    '"/>';
  return svg;
}
document
  .querySelectorAll("[data-icon]")
  .forEach((node) => node.prepend(icon(node.dataset.icon)));
for (let i = 0; i < 48; i++) {
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute(
    "d",
    `M0 ${202 + i} C215 ${170 - i * 3} 345 ${-70 + i * 5} 509 ${80 + i * 1.8} S677 ${190 - i * 6} 800 20`,
  );
  path.setAttribute("fill", "none");
  path.setAttribute("stroke", i % 4 ? "#96ceff" : "#5c94ff");
  path.setAttribute("stroke-opacity", 0.13 + i * 0.004);
  path.setAttribute("stroke-width", ".9");
  $("wave").append(path);
}
function el(tag, text, cls) {
  const n = document.createElement(tag);
  if (text) n.textContent = text;
  if (cls) n.className = cls;
  return n;
}
function btn(text, fn, cls) {
  const node = el("button", text, cls);
  node.onclick = fn;
  return node;
}
let docs = [],
  scope = null,
  provider = "hybrid",
  recent = [],
  serial = 0,
  current = "";
import { predict, indexLibrary } from "./search.mjs";
const corpus = await fetch(new URL("./corpus.json", import.meta.url)).then((r) => r.json());
const find = indexLibrary(corpus);
const hideMenu = () => document.body.classList.remove("open");
$("burger").onclick = () => document.body.classList.add("open");
$("shade").onclick = $("close").onclick = hideMenu;
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") hideMenu();
});
function error(t = "") {
  $("error").textContent = t;
  $("error").hidden = !t;
}
async function answerQuestion(q, id) {
  const mode = provider,
    filter = scope;
  let v = null,
    note = "";
  if (mode !== "keywords") {
    $("progress").textContent =
      "Preparing semantic search in this browser. The first search loads about 34 MB…";
    try {
      v = Object.hasOwn(corpus.quick, q)
        ? corpus.quick[q]
        : await predict("embed", q);
    } catch {
      note = "Semantic search could not load. Showing keyword results.";
    }
  }
  const sources = find(q, filter, v);
  if (!sources.length)
    return {
      mode: "insufficient",
      answer: "I couldn’t find enough evidence in the selected documents.",
      sources,
      note,
    };
  const quote = sources[0].quote;
  if (mode === "local" && v && id === serial) {
    $("progress").textContent =
      "Looking for a short answer in the source. The first use loads FLAN-T5…";
    try {
      const answer = await predict("span", {
        input: q,
        quote,
        files: corpus.flan,
      });
      if (answer) return { mode: "local", answer, sources };
    } catch {
      note = "Short answers could not load. Showing the source passage.";
    }
  }
  return { mode: "extract", answer: quote, sources, note };
}
function modal(title, ...contents) {
  $("title").textContent = title;
  $("content").replaceChildren(...contents);
  if (!$("dialog").open) $("dialog").showModal();
}
$("dismiss").onclick = () => $("dialog").close();
$("help").onclick = () =>
  modal(
    "Using Folio",
    el(
      "p",
      "Choose a suggested question or ask about one of the three fictional handbooks. Open a source to check the highlighted page. Choose a document in the library to narrow the search.",
    ),
    el(
      "p",
      "Hybrid search combines MiniLM and keywords. Suggested questions use precomputed search vectors. Your first custom question downloads about 34 MB to run the model in your browser.",
    ),
    el(
      "p",
      "Questions stay in this tab. The optional AI answers mode downloads FLAN-T5 from Hugging Face. Check the source for details and exceptions.",
    ),
  );
function updateMode() {
  $("mode").replaceChildren(
    el("i"),
    {
      keywords: "Keyword search",
      hybrid: "Hybrid search",
      local: "AI answers",
    }[provider],
    icon("chevron", 14),
  );
  $("foot").replaceChildren(
    icon("shield"),
    "Fictional handbooks · Questions stay in your browser",
  );
}
$("mode").onclick = () => {
  function option(key, title, description, enabled = true) {
    const b = btn(
      "",
      () => {
        provider = key;
        const draft = $("question").value;
        $("dialog").close();
        reset();
        updateMode();
        $("question").value = draft;
        $("question").focus();
      },
      "option",
    );
    b.disabled = !enabled;
    b.setAttribute("aria-pressed", String(provider === key));
    b.append(el("b", title), el("span", description));
    return b;
  }
  modal(
    "Choose an answer mode",
    option(
      "hybrid",
      "Hybrid search",
      "Match by meaning and keywords. The first custom question loads MiniLM and its runtime (34 MB).",
    ),
    option(
      "keywords",
      "Keyword search",
      "Find matching words in the handbooks without downloading an AI model.",
    ),
    option(
      "local",
      "AI answers",
      "Use hybrid search and FLAN-T5 to suggest a short answer from the source. Downloads an additional 95 MB from Hugging Face on first use.",
    ),
  );
};
async function read(id, index = 0, quote = "") {
  try {
    const d = corpus.docs[id];
    function show(n) {
      const page = el("p", null, "page"),
        s = d.pages[n],
        i = quote ? s.indexOf(quote) : -1;
      if (i < 0) page.textContent = s || "No readable text on this page.";
      else
        page.append(
          s.slice(0, i),
          el("mark", quote),
          s.slice(i + quote.length),
        );
      const row = el("div", null, "row");
      const prev = btn("Previous", () => show(n - 1)),
        next = btn("Next", () => show(n + 1));
      prev.disabled = n === 0;
      next.disabled = n === d.pages.length - 1;
      row.append(
        prev,
        el("small", "Page " + (n + 1) + " of " + d.pages.length),
        next,
      );
      const action = el("div", null, "row");
      action.append(
        btn(
          "Search this file",
          () => {
            select(id);
            $("dialog").close();
            $("question").focus();
          },
          "primary",
        ),
      );
      modal(d.name, row, page, action);
      page.querySelector("mark")?.scrollIntoView({ block: "center" });
    }
    show(index);
  } catch (e) {
    error(e.message);
  }
}
function reset() {
  serial++;
  $("progress").hidden = true;
  $("answer").hidden = true;
  $("send").disabled = false;
  $("question").value = "";
  error();
}
function select(key) {
  scope = key;
  reset();
  library();
  hideMenu();
  $("sub").textContent = key
    ? "Searching " + docs.find((x) => x.id === key).name
    : "Search three sample handbooks and verify each answer on the page.";
  document.querySelector(".prompts").style.visibility = key
    ? "hidden"
    : "visible";
}
function library() {
  $("files").replaceChildren();
  for (const d of [{ name: "All documents", id: null }, ...docs]) {
    const row = el("div", null, "doc" + (scope === d.id ? " active" : ""));
    const title = el("span", d.name.replace(/\.(pdf|md|txt)$/i, ""));
    if (d.id)
      title.append(
        el(
          "small",
          (d.sample ? "Sample" : "Upload") +
            " · " +
            d.pages +
            (d.pages === 1 ? " page" : " pages"),
        ),
      );
    const b = btn("", () => {
      select(d.id);
      $("question").focus();
    });
    b.append(icon(d.id ? "file" : "grid"), title);
    b.title = d.name;
    row.append(b);
    if (d.id) {
      const r = btn("", () => {
        hideMenu();
        read(d.id);
      });
      r.append(icon("chevron", 15));
      r.title = "Read " + d.name;
      r.setAttribute("aria-label", r.title);
      row.append(r);
    }
    $("files").append(row);
  }
}
function refresh() {
  docs = Object.entries(corpus.docs).map(([id, d]) => ({
    id,
    name: d.name,
    pages: d.pages.length,
    sample: true,
  }));
  $("demo-tag").hidden = false;
  $("workspace").textContent = "Portfolio demo";
  $("dinner").hidden = false;
  updateMode();
  library();
}
function historyList() {
  $("past").hidden = recent.length === 0;
  $("recent").replaceChildren();
  for (const item of recent) {
    const b = btn("", () => {
      select(item.key);
      $("question").value = item.q;
      $("question").focus();
    });
    b.append(icon("clock", 15), el("span", item.q));
    b.title = item.q;
    $("recent").append(b);
  }
}
async function ask(q, sample = false) {
  if (!q.trim()) return;
  const id = ++serial;
  error();
  $("send").disabled = true;
  $("progress").hidden = false;
  $("answer").hidden = true;
  try {
    const res = await answerQuestion(q.trim(), id);
    if (id !== serial) return;
    if (res.note) error(res.note);
    if (!sample) {
      recent = [{ q, key: scope }, ...recent.filter((x) => x.q !== q)].slice(
        0,
        6,
      );
      historyList();
      if ($("question").value.trim() === q) $("question").value = "";
    }
    $("kind").textContent = sample ? "Example question" : "Your question";
    $("asked").textContent = q;
    $("type").textContent = {
      extract: "Source excerpt",
      generated: "AI summary",
      local: "AI answer · FLAN-T5",
      insufficient: "No strong match",
    }[res.mode];
    $("result").textContent = res.answer;
    const context = $("context");
    context.hidden = !["local", "generated"].includes(res.mode);
    context.textContent = "";
    if (!context.hidden) {
      const quote = res.sources[0].quote;
      const pos = quote.indexOf(res.answer);
      if (pos < 0) context.textContent = quote;
      else
        context.append(
          quote.slice(0, pos),
          el("mark", res.answer),
          quote.slice(pos + res.answer.length),
        );
    }
    $("copy").hidden = !res.sources.length;
    $("evidence").hidden = !res.sources.length;
    $("sources").replaceChildren();
    current =
      res.answer +
      "\n" +
      res.sources.map((s) => s.name + " · p. " + s.page).join("\n");
    res.sources.forEach((s, i) => {
      const b = btn("", () => read(s.id, s.page - 1, s.quote), "src");
      const name = el("span", s.name);
      name.append(
        el("small", i ? "Related passage" : "View highlighted passage"),
      );
      const ref = el("strong", "Page " + s.page);

      b.append(icon("file", 23), name, ref);
      $("sources").append(b);
    });
    $("answer").hidden = false;
  } catch (e) {
    if (id === serial) error(e.message);
  } finally {
    if (id === serial) {
      $("send").disabled = false;
      $("progress").hidden = true;
    }
  }
}
$("copy").onclick = async () => {
  try {
    await navigator.clipboard.writeText(current);
    $("copy").textContent = "Copied";
    setTimeout(
      () => $("copy").replaceChildren(icon("copy"), "Copy answer"),
      1300,
    );
  } catch {
    modal("Copy answer", el("p", current));
  }
};
$("search").onsubmit = (e) => {
  e.preventDefault();
  ask($("question").value.trim());
};
document
  .querySelectorAll("[data-prompt]")
  .forEach((b) => (b.onclick = () => ask(b.dataset.prompt)));
refresh();
ask(document.querySelector("[data-prompt]").dataset.prompt, true);
