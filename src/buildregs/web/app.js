const $ = (id) => document.getElementById(id);
const VOLUMES = { Volume_1: "Volume 1", Volume_2: "Volume 2" };
let run = 0;

// "Approved_Document_B_Volume_1_Dwellings" -> "Document B, Volume 1"
function docName(id) {
  const m = id.match(/Document_([A-Z])_(Volume_\d)/);
  return m ? `Document ${m[1]}, ${VOLUMES[m[2]] || m[2]}` : id.replace(/_/g, " ");
}

// Gemini sometimes writes units as LaTeX, e.g. $0.33\text{m}^2$
function plainMaths(text) {
  return text.replace(/\$([^$\n]+)\$/g, (_, t) => t
    .replace(/\\(?:text|mathrm|mathbf)\{([^}]*)\}/g, "$1")
    .replace(/\\cdot/g, "·").replace(/\\times/g, "×").replace(/\\leq?(?![a-z])/g, "≤").replace(/\\geq?(?![a-z])/g, "≥")
    .replace(/\^\{?\\circ\}?/g, "°").replace(/\^\{?2\}?/g, "²").replace(/\^\{?3\}?/g, "³")
    .replace(/\\[,;! ]/g, " ").replace(/\\([()%])/g, "$1").replace(/[{}]/g, ""));
}

// Adds text to a node, turning **bold** and [1] into elements. Never uses innerHTML.
function addInline(node, text, count) {
  for (const part of text.split(/(\*\*.+?\*\*|\[\d+(?:\s*,\s*\d+)*\])/g)) {
    if (/^\*\*.+\*\*$/.test(part)) {
      const b = document.createElement("strong");
      addInline(b, part.slice(2, -2), count);
      node.append(b);
    } else if (/^\[[\d,\s]+\]$/.test(part)) {
      for (const n of part.match(/\d+/g).map(Number)) {
        if (n < 1 || n > count) continue;
        const btn = document.createElement("button");
        btn.type = "button"; btn.className = "cite"; btn.textContent = n; btn.dataset.n = n;
        btn.setAttribute("aria-label", `Show page ${n}`);
        btn.onclick = () => showPage(n);
        node.append(btn);
      }
    } else {
      node.append(part.replace(/(^|[\s(])\*(?=\S)|(\S)\*(?=[\s).,]|$)/g, "$1$2"));
    }
  }
}

function drawAnswer(text, count) {
  const box = $("answer");
  box.replaceChildren();
  let list = null;
  for (const raw of plainMaths(text).split("\n")) {
    const line = raw.trim();
    if (!line) { list = null; continue; }
    const bullet = line.match(/^(?:[*-]|\d+\.)\s+(.*)/);
    if (bullet) {
      if (!list) { list = document.createElement("ul"); box.append(list); }
      const li = document.createElement("li");
      addInline(li, bullet[1], count); list.append(li);
    } else {
      list = null;
      const p = document.createElement("p");
      addInline(p, line.replace(/^#+\s*/, ""), count); box.append(p);
    }
  }
}

function pageCard(source, n) {
  const card = document.createElement("article");
  card.className = "page"; card.id = `page-${n}`; card.tabIndex = -1;
  const h = document.createElement("h4");
  h.textContent = `${n}. ${docName(source.doc)}`;
  const p = document.createElement("p");
  p.textContent = `PDF page ${source.page}`;
  const d = document.createElement("details");
  const s = document.createElement("summary");
  s.textContent = "Read the extract";
  const t = document.createElement("div");
  t.className = "words"; t.textContent = source.text;
  d.append(s, t); card.append(h, p, d);
  return card;
}

function showPage(n) {
  document.querySelectorAll(".on").forEach((e) => e.classList.remove("on"));
  document.querySelectorAll(`.cite[data-n="${n}"]`).forEach((e) => e.classList.add("on"));
  const card = $(`page-${n}`);
  if (!card) return;
  card.classList.add("on");
  card.querySelector("details").open = true;
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  card.focus({ preventScroll: true });
  card.scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" });
}

function say(text, bad) {
  const p = document.createElement("p");
  p.textContent = text;
  if (bad) p.className = "bad";
  $("answer").replaceChildren(p);
}

async function askQuestion(question) {
  const mine = ++run;
  $("q").value = question;
  $("asked").textContent = question;
  $("result").hidden = false; $("pages").hidden = true;
  $("go").disabled = true; $("go").textContent = "Searching";
  say("Searching the documents.");
  $("result").scrollIntoView({ block: "start" });
  const slow = setTimeout(() => mine === run && say("Still working. The first question after a quiet spell takes longer."), 7000);
  const stop = new AbortController();
  const limit = setTimeout(() => stop.abort(), 150000);
  try {
    const res = await fetch("/ask", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }), signal: stop.signal,
    });
    if (mine !== run) return;
    if (res.status === 503) return say("The assistant isn't available right now. It runs on a free daily limit, so try again tomorrow.", true);
    if (res.status === 422) return say("Questions need to be between 5 and 500 characters.", true);
    if (!res.ok) return say("That question didn't go through. Ask it again in a minute.", true);
    const data = await res.json();
    if (mine !== run) return;
    drawAnswer(data.answer, data.sources.length);
    const used = new Set([...document.querySelectorAll("#answer .cite")].map((e) => Number(e.dataset.n)));
    $("cited").replaceChildren(); $("others").replaceChildren();
    data.sources.forEach((s, i) => $(used.has(i + 1) ? "cited" : "others").append(pageCard(s, i + 1)));
    $("pages").querySelector("h3").hidden = used.size === 0;
    $("others-wrap").hidden = used.size === data.sources.length;
    $("pages").hidden = false;
  } catch (e) {
    if (mine === run) say("Couldn't reach the service. Check your connection and ask again.", true);
  } finally {
    clearTimeout(slow); clearTimeout(limit);
    if (mine === run) { $("go").disabled = false; $("go").textContent = "Ask"; }
  }
}

$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  const q = $("q").value.trim();
  if (q.length >= 5) askQuestion(q);
});
$("q").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("form").requestSubmit(); }
});

// The drawing's measurements, plus the same questions as a plain list on small screens
const list = document.createElement("div");
list.className = "list";
document.querySelectorAll(".ask").forEach((g) => {
  const go = () => { if (!$("go").disabled) askQuestion(g.dataset.q); };
  g.addEventListener("click", go);
  g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); go(); } });
  const b = document.createElement("button");
  b.type = "button"; b.textContent = g.getAttribute("aria-label"); b.onclick = go;
  list.append(b);
});
$("examples").append(list);
