const root = document.documentElement;
const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const LIMIT = 28; // seconds of recording; Saaras takes up to 30
const LANGUAGES = { en: "English", hi: "हिन्दी", mr: "मराठी", gu: "ગુજરાતી", bn: "বাংলা", ta: "தமிழ்", te: "తెలుగు", kn: "ಕನ್ನಡ", ml: "മലയാളം", pa: "ਪੰਜਾਬੀ", od: "ଓଡ଼ିଆ" };

// What this reader has done, kept in their browser only.
const saved = { books: {}, language: "en", size: 1.15, theme: "light" };
try {
  const { at, finished, places, ...rest } = JSON.parse(localStorage.kirdaar);
  Object.assign(saved, rest);
  if (at && !saved.books.dracula) saved.books.dracula = { at, finished, places }; // from before there were two books
} catch {}
const save = () => { try { localStorage.kirdaar = JSON.stringify(saved); } catch {} };

let books, book, mine, talk, recorder, clock, busy = false;
let visit = 0; // goes up on every screen change, so late replies are ignored

async function ask(path, options) {
  let r;
  try { r = await fetch(path, options); } catch (e) {
    if (options?.signal?.aborted) throw e;
    throw new Error(navigator.onLine === false ? "You're offline. You can still read the chapters you've opened, but the characters need a connection." : "Couldn't connect. Check your internet and try again.");
  }
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(typeof d.detail === "string" ? d.detail : "Something went wrong. Try again.");
  }
  return r;
}
const api = async (path, options) => (await ask(path, options)).json();
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/* Screens */

// Put an element in a book's own colours.
function dress(e, b) {
  if (b) e.dataset.book = b.mine ? "own" : b.id; else delete e.dataset.book;
  if (b?.mine) e.dataset.look = b.look; else delete e.dataset.look;
}

function show(id) {
  document.body.dataset.screen = id;
  const inside = book && !["shelf", "books", "add"].includes(id);
  dress(document.body, inside ? book : null);
  for (const m of document.querySelectorAll("main")) m.hidden = m.id !== id;
  document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.body).getPropertyValue(id === "talk" ? "--sky" : "--paper").trim();
  for (const d of document.querySelectorAll("dialog[open]")) d.close();
  for (const e of document.querySelectorAll(`#${id} [data-in]:not(.in)`)) arrivals.observe(e);
}

document.addEventListener("click", e => {
  if (!e.target.closest(".theme")) return;
  saved.theme = saved.theme === "dark" ? "light" : "dark"; save(); theme();
  root.classList.add("turning"); setTimeout(() => root.classList.remove("turning"), 600);
});
function theme() {
  document.documentElement.dataset.theme = saved.theme;
  for (const b of document.querySelectorAll(".theme")) {
    b.setAttribute("aria-label", saved.theme === "dark" ? "Light mode" : "Dark mode");
    b.querySelector(".cap").textContent = saved.theme === "dark" ? "Light" : "Dark";
  }
  const shown = document.body.dataset.screen;
  if (shown) document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.body).getPropertyValue(shown === "talk" ? "--sky" : "--paper").trim();
}
theme();

/* Small movements. Nothing here is needed to use the page. */

const arrivals = new IntersectionObserver(seen => seen.forEach(e => {
  if (e.isIntersecting) { e.target.classList.add("in"); arrivals.unobserve(e.target); }
}));

const STROKES = {
  ring: ["0 0 300 110", "M168 9 C84 2 10 24 9 58 C8 92 88 106 164 102 C240 98 293 78 291 48 C288 18 206 4 122 14", "M150 14 C80 12 20 32 20 58 C20 86 96 98 160 95"],
  under: ["0 0 300 26", "M4 19 C74 7 188 2 296 8", "M60 17 C130 10 210 8 262 12"],
};
function stroke(kind, width = 5) {
  const [box, ...lines] = STROKES[kind];
  const t = make("template", { innerHTML: `<svg class="stroke" viewBox="${box}" preserveAspectRatio="none" aria-hidden="true">${lines.map((d, i) => `<path pathLength="1" vector-effect="non-scaling-stroke" stroke-width="${i ? width * .45 : width}" d="${d}"/>`).join("")}</svg>` });
  return t.content.firstChild;
}

// The drawings are put in the page itself, so that their parts can move.
const drawings = {};
function draw(name, box) {
  if (name.includes("<svg")) { box.innerHTML = name; return box; } // drawn for a reader's own book
  drawings[name] ??= fetch(`art/${name}.svg`).then(r => r.ok ? r.text() : "").catch(() => "");
  const n = ++drawn; // each copy has its own ids, as a hidden copy cannot lend its colours
  drawings[name].then(svg => { box.innerHTML = svg.replace(/(id="|url\(#)/g, `$1${name}-${n}-`); });
  return box;
}
let drawn = 0;
const portrait = id => book?.mine ? book.state.people[id].portrait : ({ rodion_romanovitch_raskolnikov: "raskolnikov" })[id] || id;
const TITLE = /^(Mr|Mrs|Ms|Miss|Dr|Sir|Lady|Lord|Count|Madam|Madame|Captain|Professor|The)\b/;
const short = name => TITLE.test(name) ? name : name.split(" ")[0];

const steps = title => title.split(" ").reduce((lines, w) => { // a short word stays with the one before it
  if (lines.length && w.length < 4) lines[lines.length - 1] += ` ${w}`; else lines.push(w);
  return lines;
}, []).map(l => make("span", { textContent: `${l} ` }));

/* Every screen fills the window. On a phone, the browser's own bar can be hidden too. */

const calm = matchMedia("(prefers-reduced-motion: reduce)");
const alone = matchMedia("(display-mode: fullscreen), (display-mode: standalone)");
if (root.requestFullscreen && !alone.matches) for (const t of document.querySelectorAll(".tools")) {
  const b = make("button", { className: "chip whole", ariaLabel: "Fill the whole screen" });
  b.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 4.500H4.500V9M15 4.500h4.500V9M9 19.500H4.500V15M15 19.500h4.500V15"/></svg><span class="cap">Full screen</span>';
  b.onclick = () => document.fullscreenElement ? document.exitFullscreen() : root.requestFullscreen({ navigationUI: "hide" }).catch(() => {});
  t.append(b);
}

async function route() {
  const here = ++visit;
  recorder?.stop(); hush();
  let [, slug, screen, number, who, how] = location.hash.split("/");
  if (slug === "read" || slug === "talk") return location.replace(`#/dracula/${[slug, screen, number].filter(Boolean).join("/")}`);
  const n = Number(number);
  try {
    books ??= [...await api("/api/books"), ...await owned.list()];
    for (const b of books) if (b.state && b.state.version !== NOTES) Object.assign(b, { state: null, last_talk: 0, older: true }); // worked out by an older version
    if (here !== visit) return;
    if (slug === "add") { book = null; return add(); }
    const from = document.body.dataset.screen, begun = saved.asked || Object.values(saved.books).some(m => m.finished || Object.keys(m.places || {}).length);
    if (slug === "books" || !slug && begun) { const was = book; book = null; return across(from === "shelf" && was, home); }
    if (slug === "taste") { book = books.find(b => b.id === "dracula"); return taste(); }
    book = books.find(b => b.id === slug);
    if (!book) { shelf(); if (slug === "welcome" || !slug && !saved.opened) opening(); return; }
    mine = saved.books[slug] ??= { at: 1, finished: 0, places: {} };
    if (screen === "read" && n >= 1 && n <= book.labels.length) await read(n, here);
    else if (screen === "talk" && who) await meet(n, who, here, how);
    else await across(from === "books" && book, () => shelf(book));
  } catch (e) {
    if (here !== visit) return;
    $("problemText").textContent = e.message; show("problem");
  }
}

const link = (...parts) => `#/${[book.id, ...parts].join("/")}`;
const label = n => book.labels[n - 1];
const brief = n => label(n).replace(/^(Part .*), chapter /, "$1, ch. ");
const mid = n => label(n).replace(/^Chapter/, "chapter");

/* The days somebody has read, and what came of them. Kept on their device; nothing is sent. */

const dayOf = (back = 0) => { const d = new Date(); d.setDate(d.getDate() - back); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`; };
const today = () => (saved.days ??= {})[dayOf()] ??= { pages: 0, secs: 0, done: 0 };
const read_on = back => { const d = saved.days?.[dayOf(back)]; return !!d && (d.done > 0 || d.pages >= 3); };
function streak() { // today still counts as open until it's over
  let n = 0;
  for (let back = read_on(0) ? 0 : 1; read_on(back); back++) n++;
  return n;
}
const several = (n, one, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
const inARow = n => n > 1 ? `${n} days in a row` : "";

let since = 0; // when the page in front of the reader was opened
function turned(forward) {
  const d = today(), before = read_on(0), now = Date.now(), secs = (now - since) / 1000;
  if (since && secs >= 2) d.secs += Math.round(Math.min(secs, 180)); // a longer pause is probably not reading
  if (forward && secs >= 2) d.pages++;
  since = now; kept(before);
}
document.addEventListener("visibilitychange", () => { since = document.hidden ? 0 : Date.now(); });

function showDays() {
  const n = streak(), ever = Object.keys(saved.days || {}).some(k => saved.days[k].pages || saved.days[k].done);
  for (const b of document.querySelectorAll(".days")) {
    b.hidden = !ever; b.onclick = openDays;
    b.querySelector(".dayCount").replaceChildren(...n ? [several(n, "day"), make("span", { className: "cap", textContent: n > 1 ? " in a row" : " read" })] : ["My reading"]);
    b.ariaLabel = n ? `My reading: ${inARow(n) || "1 day"}` : "My reading";
  }
}
// The first time today that somebody has read enough for the day to count.
function kept(before) {
  if (before || !read_on(0)) return;
  const n = streak(), b = $("kept");
  b.replaceChildren(make("i"), make("span", { textContent: n > 1 ? `${n} days in a row` : "Day 1 of reading" }));
  b.onclick = () => { b.hidden = true; openDays(); }; b.hidden = false;
  clearTimeout(kept.off); kept.off = setTimeout(() => { b.hidden = true; }, 6000);
}
function openDays() {
  const n = streak(), now = read_on(0);
  $("habitTitle").textContent = inARow(n) || (now ? "You read today" : n ? "You read yesterday" : "Welcome back");
  $("habitNote").textContent = now ? "See you tomorrow?" : n ? "A few pages today would keep it going." : "A few pages is a good start.";
  month(); tally();
  $("habit").showModal();
}
// Four weeks, a row each. The more you read, the bigger the bead.
function month() {
  const ns = "http://www.w3.org/2000/svg", el = (tag, attrs, ...kids) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.append(...kids); return e; };
  const svg = el("svg", { viewBox: "0 0 322 232", role: "img", "aria-label": `Days you read in the last four weeks: ${[...Array(28).keys()].filter(read_on).length}` });
  const weekday = (new Date().getDay() + 6) % 7, at = i => [23 + (i % 7) * 46, 56 + Math.floor(i / 7) * 48 + Math.sin(i * 1.15) * 6];
  ["M", "T", "W", "T", "F", "S", "S"].forEach((d, i) => svg.append(el("text", { class: "letter", x: 23 + i * 46, y: 18 }, d)));
  let run = "";
  const beads = [];
  for (let i = 0; i < 28; i++) {
    const back = 21 + weekday - i, [x, y] = at(i), here = back >= 0 && read_on(back), d = saved.days?.[dayOf(back)];
    if (here && i % 7 && read_on(back + 1)) { const [px, py] = at(i - 1); run += `M${px} ${py}C${(px + x) / 2} ${py} ${(px + x) / 2} ${y} ${x} ${y}`; }
    beads.push(el("circle", { class: here ? "did" : back < 0 ? "later" : back ? "not" : "not now", cx: x, cy: y, r: here ? 8 + Math.min(8, d.secs / 60 / 4) : 5 }));
    if (here && !back) beads.push(el("circle", { class: "ring", cx: x, cy: y, r: 13 + Math.min(8, d.secs / 60 / 4) }));
  }
  svg.append(el("path", { class: "gone", d: run }), ...beads);
  $("month").replaceChildren(svg);
}
function tally() {
  const all = Object.values(saved.days || {}), mins = Math.round(all.reduce((t, d) => t + d.secs, 0) / 60), marks = Object.values(saved.books);
  const chapters = marks.reduce((t, m) => t + (m.finished || 0), 0), met = marks.reduce((t, m) => t + (m.met?.length || 0), 0);
  const rows = [[mins >= 60 ? `${Math.floor(mins / 60)}h ${mins % 60}m` : `${mins}m`, "with a book open"], [chapters, chapters === 1 ? "chapter finished" : "chapters finished"], [met, met === 1 ? "character talked to" : "characters talked to"]];
  $("tally").replaceChildren(...rows.map(([n, what]) => make("li", {}, make("strong", { textContent: n }), make("span", { textContent: what }))));
}

/* The books, one to a screen. Swipe, use the arrows, or the arrow keys. */

const ICON = {
  road: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 17.500C9 17.500 8 7 12.500 7S15 13 19 13"/><circle cx="5" cy="17.500" r="2"/><circle cx="12.500" cy="7" r="2"/><circle cx="19" cy="13" r="2"/></svg>',
  folk: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M9 11.500a3.200 3.200 0 1 0 0-6.400 3.200 3.200 0 0 0 0 6.400ZM3.500 19c.4-3.400 2.500-5 5.500-5s5.100 1.600 5.500 5M15.500 5.400a3.200 3.200 0 0 1 0 5.900M17 14.300c2 .6 3.200 2.200 3.500 4.700"/></svg>',
  plus: '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
};

/* Home: every book at once. */
function home() {
  const tile = (href, cover, name, note) => make("a", { className: "tile", href }, make("div", { className: "hold" }, make("div", { className: "leaf", ariaHidden: "true" }), cover), make("p", {}, name, note));
  $("booksTitle").textContent = Object.values(saved.books).some(m => m.finished) ? "What shall we read?" : "Pick a book";
  $("grid").replaceChildren(...books.map(b => {
    const mark = saved.books[b.id], all = b.labels.length, started = mark?.finished || Object.keys(mark?.places || {}).length;
    const cover = draw(b.scene || b.id, make("div", { className: "art" }));
    const box = make("div", { className: "cover" }, cover, make("strong", {}, ...steps(b.title)));
    box.style.setProperty("--long", Math.max(...steps(b.title).map((l, i) => l.textContent.trim().length + (i ? 1.6 : 0)), 5));
    const t = tile(`#/${b.id}`, box, make("span", { textContent: b.author ? b.author.split(",")[0] : b.title }), make("small", { textContent: mark?.finished >= all ? "Finished" : started ? `${b.labels[mark.at - 1]} of ${all}`.replace(/^(Part.*) of \d+$/, "$1") : `${all} chapters` }));
    if (mark?.finished) { const bar = make("i", { className: "bar", ariaHidden: "true" }); bar.style.setProperty("--done", mark.finished / all); t.lastChild.append(bar); }
    t.setAttribute("aria-label", `${b.title}, ${t.lastChild.innerText || t.lastChild.textContent}`);
    dress(t, b); t.dataset.id = b.id;
    return t;
  }), (() => { const plus = make("div", { className: "cover plus" }); plus.innerHTML = ICON.plus; plus.append(make("strong", {}, ...steps("Add your own"))); const t = tile("#/add", plus, make("span", { textContent: "Any English EPUB" }), make("small", { textContent: "It stays on this device" })); t.classList.add("own"); return t; })());
  $("grid").classList.toggle("many", books.length > 3);
  document.title = "Your books, Kirdaar";
  showDays(); show("books");
}

// Between the grid and a book, the cover itself grows into the picture, or shrinks back.
async function across(b, change) {
  if (!b || !document.startViewTransition || calm.matches || document.hidden) return change();
  const picture = () => document.querySelector(document.body.dataset.screen === "books" ? `.tile[data-id="${CSS.escape(b.id)}"] .art` : `.slide[data-id="${CSS.escape(b.id)}"] .art`);
  const old = picture(); if (old) old.style.viewTransitionName = "cover";
  let next;
  const t = document.startViewTransition(async () => {
    if (old) old.style.viewTransitionName = "";
    change(); await drawings[b.scene || b.id];
    next = picture(); if (next) next.style.viewTransitionName = "cover";
  });
  t.finished.catch(() => {}).then(() => { if (next) next.style.viewTransitionName = ""; });
  return t.updateCallbackDone;
}

/* The very first visit: a book opens, and the characters come out of it. Once only; #/welcome shows it again. */
async function opening() {
  saved.opened = 1; save();
  if (calm.matches) return;
  const cast = ["mina", "raskolnikov", "jonathan"], says = [["नमस्ते!", "hi"], ["Hello?", "en"], ["नमस्कार!", "mr"]];
  const actors = cast.map((id, i) => make("div", { className: "actor" }, draw(id, make("div", { className: "who" })), make("span", { className: "says", textContent: says[i][0], lang: says[i][1] })));
  const front = make("div", { className: "front" }, make("b", { textContent: "किरदार", lang: "hi" })), tome = make("div", { className: "tome" }, make("div", { className: "inside" }), front);
  const box = make("div", { id: "opening", ariaHidden: "true" }, make("div", { className: "sheetOf" }), tome, ...actors, make("p", { textContent: "Tap to skip" }));
  document.body.append(box);
  const here = visit, leave = () => { box.getAnimations({ subtree: true }).forEach(a => a.cancel()); box.remove(); document.querySelector("#shelf .cast")?.style.removeProperty("visibility"); removeEventListener("keydown", leave); removeEventListener("hashchange", leave); };
  box.onclick = leave; addEventListener("keydown", leave); addEventListener("hashchange", leave);
  const ready = await Promise.race([Promise.all(cast.map(id => drawings[id])).then(() => true), new Promise(r => setTimeout(r, 2500))]);
  if (!ready || here !== visit || !box.isConnected) return leave();
  const out = "cubic-bezier(.16,1,.3,1)", go = (e, frames, duration, delay, easing = out, fill = "both") => e.animate(frames, { duration, delay, easing, fill });
  const mid = tome.getBoundingClientRect(), cx = mid.left + mid.width / 2, cy = mid.top + mid.height * .35, size = actors[0].offsetWidth, wide = Math.min(innerWidth * .31, size * 1.12);
  go(tome, [{ opacity: 0, transform: "translateY(24px)" }, { opacity: 1, transform: "none" }], 600, 100);
  go(tome, [{ translate: "0 0" }, { translate: `${mid.width * .5}px 0` }], 900, 750, "cubic-bezier(.6,0,.2,1)");
  go(front, [{ transform: "rotateY(0deg)" }, { transform: "rotateY(-172deg)" }], 900, 750, "cubic-bezier(.6,0,.2,1)");
  const homes = [...document.querySelectorAll("#shelf .cast .who")].map(e => { const b = e.getBoundingClientRect(); return { wide: e.offsetWidth, x: b.left + b.width / 2, y: b.top + b.height / 2, turn: getComputedStyle(e).rotate }; });
  document.querySelector("#shelf .cast").style.visibility = "hidden"; // until they have walked there
  let last;
  actors.forEach((a, i) => {
    const x = cx - size / 2 + (i - 1) * wide, y = mid.top - size * (i === 1 ? .86 : .62), from = `translate(${cx - size / 2}px,${cy}px) scale(.12)`, up = `translate(${x}px,${y}px) scale(1)`;
    go(a, [{ transform: from, opacity: 0 }, { opacity: 1, offset: .25 }, { transform: up, opacity: 1 }], 800, 1250 + i * 150);
    go(a.lastChild, [{ opacity: 0, transform: "translateY(8px) scale(.8)" }, { opacity: 1, transform: "none" }], 320, 1900 + i * 230);
    go(a.lastChild, [{ opacity: 1 }, { opacity: 0 }], 200, 3300, "ease-in", "forwards");
    const h = homes[i], there = h.wide ? `translate(${h.x - size / 2}px,${h.y - a.offsetHeight / 2}px) scale(${h.wide / size}) rotate(${h.turn})` : `translate(${x}px,${y - 40}px) scale(1)`;
    last = go(a, h.wide ? [{ transform: up }, { transform: there }] : [{ transform: up, opacity: 1 }, { transform: there, opacity: 0 }], h.wide ? 900 : 450, 3350 + i * 60, "cubic-bezier(.5,0,.15,1)", "forwards");
  });
  go(tome, [{ opacity: 1, scale: 1 }, { opacity: 0, scale: .94 }], 350, 3350, "ease-in", "forwards");
  go(box.firstChild, [{ opacity: 1 }, { opacity: 0 }], 600, 3550, "ease-out", "forwards");
  go(box.lastChild, [{ opacity: 1 }, { opacity: 0 }], 200, 3300, "ease-in", "forwards");
  await last.finished.catch(() => {}); leave();
}

const slides = $("slides");
function shelf(at = null) {
  const about = (cls, ...kids) => { const e = make("section", { className: `slide ${cls}` }, ...kids); return e; };
  const go = make("button", { className: "pill", textContent: "See the books" }); go.onclick = () => { location.hash = "#/books"; };
  const fresh = !saved.asked && !Object.values(saved.books).some(m => m.finished);
  const begin = fresh ? make("div", { className: "begin" }, make("a", { className: "pill", href: "#/taste", textContent: "Try it in a minute" }), go) : go;
  if (fresh) go.className = "chip";
  const talk = make("em", { className: "ringed", textContent: "talk" }); talk.append(stroke("ring", 5));
  const intro = about("words-only", make("h1", { className: "steps" }, make("span", { textContent: "Read a chapter. " }), make("span", {}, "Then ", talk, " to "), make("span", { textContent: "the characters " }), make("span", { textContent: "in it." })),
    make("p", { className: "pencil aside", textContent: "They only know what you've read." }), begin,
    make("div", { className: "cast", ariaHidden: "true" }, ...["mina", "raskolnikov", "jonathan"].map(id => draw(id, make("div", { className: "who" })))));
  const add = about("words-only", make("h2", { className: "steps" }, make("span", { textContent: "Add " }), make("span", { textContent: "your own " }), make("span", { textContent: "book." })),
    make("p", { className: "lead", textContent: "Any English EPUB you're allowed to use. It stays in this browser." }), make("a", { className: "pill", href: "#/add", textContent: "Add a book" }));
  slides.replaceChildren(intro, ...books.map(b => {
    const mark = saved.books[b.id], started = mark?.finished || mark?.places[mark.at], n = mark?.at || 1;
    const title = make("h2", { className: "title" }, ...steps(b.title));
    title.style.setProperty("--long", Math.max(...[...title.children].map((l, i) => l.textContent.trim().length + (i ? 1.6 : 0))));
    const chapters = make("button", { className: "chip" }), folk = make("button", { className: "chip" });
    chapters.innerHTML = `${ICON.road}<span>Chapters</span>`; folk.innerHTML = `${ICON.folk}<span>Characters</span>`;
    chapters.onclick = () => { open_(b); road(); $("chapters").showModal(); };
    folk.onclick = () => { open_(b); $("folk").showModal(); people(b); };
    const s = about("one", draw(b.scene || b.id, make("div", { className: "art" })),
      make("div", { className: "words" }, title, make("p", { className: "by", textContent: b.author ? `by ${b.author.split(",")[0]}` : "" }), started && mark.finished ? remind(b) : make("p", { className: "lead", textContent: b.about }),
        make("div", { className: "acts" }, make("a", { className: "pill", href: `#/${b.id}/read/${n}`, textContent: started ? `Continue ${b.labels[n - 1].replace(/^[A-Z]/, c => /^Chapter/.test(b.labels[n - 1]) ? c.toLowerCase() : c)}` : "Start reading" }), chapters, folk)));
    dress(s, b); s.dataset.id = b.id; s.dataset.tone = ["dracula", "moonlit", "storm"].includes(b.mine ? b.look : b.id) ? "dark" : "light";
    return s;
  }), add);
  document.title = "Kirdaar: talk to the characters in your book";
  showDays();
  show("shelf");
  const start = at;
  const k = start ? 1 + books.indexOf(start) : 0;
  slides.scrollTo({ left: k * slides.clientWidth, behavior: "instant" });
  settle(true);
}

// For a reader who comes back: somebody from the book tells them where things stood.
function remind(b) {
  const who = saved.books[b.id].who || { dracula: "jonathan", crime: "raskolnikov" }[b.id], face = make("div", { className: "who" });
  const art = b.mine ? (b.state?.people?.[who] || Object.values(b.state?.people || {})[0])?.portrait : ({ rodion_romanovitch_raskolnikov: "raskolnikov" })[who] || who;
  if (art) draw(art, face);
  const small = make("small", { textContent: "Hear the story so far." });
  const go = make("button", { className: "remind" }, face, make("span", { className: "asks" }, make("strong", { textContent: "Where were we?" }), small));
  go.onclick = async () => {
    open_(b);
    const n = Math.min(mine.finished, b.last_talk);
    if (b.mine ? (b.state?.prepared || 0) < 1 : !n) { $("folk").showModal(); return people(b); }
    go.disabled = true; small.textContent = "Calling them…";
    try {
      const folk = b.mine ? owned.people(b, n) : (await api(`/api/books/${b.id}/chapters/${n}`)).people;
      if (!folk.length) { $("folk").showModal(); people(b); throw new Error("Nobody can yet. Read on a little."); }
      location.hash = link("talk", n, (folk.find(p => p.id === mine.who) || folk[0]).id, "recap");
      small.textContent = "They're thinking back…";
    } catch (e) { small.textContent = e.message; go.disabled = false; }
  };
  return go;
}

function open_(b) {
  book = b; mine = saved.books[b.id] ??= { at: 1, finished: 0, places: {} };
  dress($("chapters"), b); dress($("folk"), b);
}

let shown = -1;
const nowAt = () => Math.round(slides.scrollLeft / Math.max(1, slides.clientWidth));
function flip(by) { slides.scrollTo({ left: (nowAt() + by) * slides.clientWidth, behavior: calm.matches ? "instant" : "smooth" }); }
function settle(again) {
  const k = nowAt(), s = slides.children[k];
  for (const [i, e] of [...slides.children].entries()) e.style.setProperty("--p", ((slides.scrollLeft / slides.clientWidth - i) * .6).toFixed(3));
  if (k === shown && !again || !s) return;
  shown = k;
  $("shelf").dataset.tone = s.dataset.tone || ""; $("shelf").dataset.kind = s.dataset.id ? "book" : "words";
  $("left").disabled = k === 0; $("right").disabled = k === slides.children.length - 1;
  s.classList.add("in");
  const b = books.find(x => x.id === s.dataset.id);
  if (b) { saved.last = b.id; save(); }
  history.replaceState(null, "", b ? `#/${b.id}` : "#/about");
}
slides.addEventListener("scroll", () => settle(), { passive: true });
$("left").onclick = () => flip(-1); $("right").onclick = () => flip(1);
for (const d of document.querySelectorAll("dialog")) {
  d.querySelector(".shut").onclick = () => d.close();
  d.onclick = e => { if (e.target === d) d.close(); };
}

// The chapters, as beads on a winding road.
function road() {
  const many = book.labels.length, tall = innerWidth < 620;
  const across = tall ? (many > 56 ? 9 : 8) : many > 40 ? 18 : 12, gap = 45, width = gap * across, high = 58, ns = "http://www.w3.org/2000/svg";
  const at = i => {
    const row = Math.floor(i / across), k = i % across, x = gap * (k + .5);
    return [row % 2 ? width - x : x, 30 + row * high + Math.sin(i * 1.15) * 8];
  };
  const el = (tag, attrs, ...kids) => { const e = document.createElementNS(ns, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); e.append(...kids); return e; };
  const points = book.labels.map((_, i) => at(i));
  const curve = ps => ps.map(([x, y], i) => {
    if (!i) return `M${x} ${y}`;
    const [px, py] = ps[i - 1];
    if (Math.abs(x - px) < 2) { const out = x > width / 2 ? gap * .75 : -gap * .75; return `C${px + out} ${py} ${x + out} ${y} ${x} ${y}`; }
    return `C${(px + x) / 2} ${py} ${(px + x) / 2} ${y} ${x} ${y}`;
  }).join(" ");
  const rows = Math.ceil(points.length / across);
  const svg = el("svg", { viewBox: `0 0 ${width} ${rows * high + 14}` }, el("path", { class: "way", d: curve(points) }));
  if (mine.finished > 0) svg.append(el("path", { class: "gone", d: curve(points.slice(0, Math.min(mine.finished + 1, points.length))) }));
  points.forEach(([x, y], i) => {
    const [part, own] = label(i + 1).includes(",") ? label(i + 1).split(", chapter ") : ["", /^chapter \d+$/i.test(label(i + 1)) ? label(i + 1).slice(8) : "•"];
    if (part && own === "1") svg.append(el("text", { class: "part", x, y: y - 19 }, part.replace("Part ", "")));
    svg.append(el("a", { href: link("read", i + 1), "aria-label": `${label(i + 1)}${i < mine.finished ? ", read" : ""}`, class: i < mine.finished ? "done" : i + 1 === mine.at ? "now" : "" },
      el("circle", { cx: x, cy: y, r: 13 }), el("text", { x, y: y + 4 }, String(own))));
  });
  $("road").replaceChildren(svg);
  $("note").hidden = !!book.mine; $("mineNote").hidden = !book.mine;
  if (!book.mine) $("note").textContent = `Before you start: ${book.content_note.replace(/^A (.*?): /, "").replace(/^./, c => c.toLowerCase())}`;
  $("finished").replaceChildren(...["nothing yet", ...book.labels].map((l, i) => make("option", { value: i, textContent: l.replace(/^Chapter/, "chapter") })));
  $("finished").value = mine.finished;
}

// Who can be talked to, in the panel over a book.
async function people(b) {
  const say = (title, text) => $("homePeople").replaceChildren(panel(title, text));
  if (!mine.finished) return say("Nobody yet", "Finish a chapter, and the characters in it will be waiting here.");
  if (b.mine) return $("homePeople").replaceChildren(...found(mine.finished));
  const at = Math.min(mine.finished, b.last_talk);
  $("homePeople").replaceChildren();
  try {
    const c = await api(`/api/books/${b.id}/chapters/${at}`);
    if (book === b) $("homePeople").replaceChildren(...waiting(at, c.people));
  } catch (e) { say("They can't be reached", e.message); }
}

/* A first taste: one scene from Dracula, chapter 2, in Stoker's own sentences, and then Jonathan himself. */

const SCENE = ["Suddenly I felt a hand on my shoulder, and heard the Count’s voice saying to me, “Good-morning.” I started, for it amazed me that I had not seen him, since the reflection of the glass covered the whole room behind me.",
  "This time there could be no error, for the man was close to me, and I could see him over my shoulder. But there was no reflection of him in the mirror!",
  "When the Count saw my face, his eyes blazed with a sort of demoniac fury, and he suddenly made a grab at my throat. I drew away, and his hand touched the string of beads which held the crucifix.",
  "The castle is a veritable prison, and I am a prisoner!"];
const BEFORE = ["Jonathan Harker is a guest in Count Dracula's castle. He is shaving at a little mirror.", "He cuts himself. He looks in the mirror again.", "There is blood on his chin.", "The Count throws the mirror out of the window, and leaves. Jonathan tries the doors."];

function taste(at = 0) {
  document.title = "Meet Jonathan";
  const last = at === SCENE.length;
  const beat = last
    ? [draw("jonathan", make("div", { className: "who" })), make("h1", { textContent: "He's still in there." }), make("p", { className: "lead", textContent: "He knows what you've just read, and nothing of what's coming. Ask him anything, aloud or in writing." }), tongue()]
    : [make("p", { className: "pencil", textContent: BEFORE[at] }), make("p", { className: "scene", textContent: SCENE[at], lang: "en" })];
  const box = make("div", { className: last ? "meet" : "" }, ...beat);
  $("beat").replaceChildren(box);
  $("beatDots").replaceChildren(...SCENE.map((_, i) => make("i", { className: i <= at ? "on" : "" })));
  $("goOn").textContent = last ? "Talk to Jonathan" : "Go on"; $("skipTaste").hidden = last; $("beatDots").hidden = last;
  $("goOn").disabled = false;
  $("goOn").onclick = () => {
    if (!last) return taste(at + 1);
    $("goOn").disabled = true; $("goOn").textContent = "Calling him…";
    location.hash = "#/dracula/talk/2/jonathan/first";
  };
  $("skipTaste").onclick = () => taste(SCENE.length);
  if ($("taste").hidden) show("taste");
}
function tongue() {
  const pick = make("select", { ariaLabel: "Language to talk in" }, ...Object.entries(LANGUAGES).map(([code, label]) => make("option", { value: code, textContent: label })));
  pick.value = saved.language;
  pick.onchange = () => { saved.language = pick.value; save(); };
  return make("label", { className: "tongue" }, "Talk in ", pick);
}

// Something to begin with, for whoever hasn't talked to anybody yet. The last one shows what makes them different.
const ASK = {
  en: ["Where are you now?", "What are you afraid of?", "How does your story end?"],
  hi: ["अभी कहाँ हो तुम?", "तुम्हें सबसे ज़्यादा डर किससे लगता है?", "तुम्हारी कहानी का अंत क्या है?"],
  mr: ["तू आत्ता कुठे आहेस?", "तुला कशाची भीती वाटते?", "तुझ्या गोष्टीचा शेवट काय होतो?"],
  gu: ["તું અત્યારે ક્યાં છે?", "તને શેનો ડર લાગે છે?", "તારી વાર્તાનો અંત શું છે?"],
  bn: ["তুমি এখন কোথায়?", "কীসের ভয় তোমার?", "তোমার গল্পের শেষে কী হয়?"],
  ta: ["நீ இப்ப எங்க இருக்க?", "எதுக்குப் பயப்படுற?", "உன் கதை எப்படி முடியும்?"],
  te: ["నువ్వు ఇప్పుడు ఎక్కడున్నావ్?", "నీకు దేనికి భయం?", "నీ కథ ఎలా ముగుస్తుంది?"],
  kn: ["ನೀನು ಈಗ ಎಲ್ಲಿದ್ದೀಯ?", "ನಿಂಗೆ ಯಾವುದ್ರ ಭಯ?", "ನಿನ್ನ ಕಥೆ ಹೇಗೆ ಮುಗಿಯುತ್ತೆ?"],
  ml: ["നീ ഇപ്പോ എവിടെയാ?", "നിനക്ക് എന്തിനെയാ പേടി?", "നിന്റെ കഥ എങ്ങനെ തീരും?"],
  pa: ["ਤੂੰ ਹੁਣ ਕਿੱਥੇ ਏਂ?", "ਤੈਨੂੰ ਕਿਸ ਗੱਲ ਦਾ ਡਰ ਏ?", "ਤੇਰੀ ਕਹਾਣੀ ਦਾ ਅੰਤ ਕੀ ਏ?"],
  od: ["ତୁମେ ଏବେ କେଉଁଠି ଅଛ?", "କାହାକୁ ଡରୁଛ ତୁମେ?", "ତୁମ କାହାଣୀ କେମିତି ଶେଷ ହେବ?"],
};
function offer(asked = []) {
  $("log").querySelector(".offer")?.remove();
  const left = ASK[talk.language].map((q, i) => [q, i]).filter(([, i]) => !asked.includes(i));
  if (!left.length) return;
  $("log").append(make("div", { className: "offer" }, ...left.map(([q, i]) => {
    const b = make("button", { textContent: q, lang: talk.language });
    b.onclick = async () => {
      if (busy || recorder) return;
      const here = visit;
      await say(q);
      if (here !== visit || !talk) return;
      if (i === 2) $("status").textContent = "See? They only know what you've read.";
      offer([...asked, i]);
      $("log").scrollTop = $("log").scrollHeight;
    };
    return b;
  })));
}

/* Books readers add. They live in this browser only (IndexedDB): the text in one place,
   and what has been worked out about it, chapter by chapter, in another. */

const NOTES = 3; // the version of what the server works out (VERSION in kirdaar/own.py)
const owned = {
  db: null,
  async open() {
    return this.db ??= await new Promise((done, fail) => {
      const r = indexedDB.open("kirdaar", 1);
      r.onupgradeneeded = () => { r.result.createObjectStore("books", { keyPath: "id" }); r.result.createObjectStore("text"); };
      r.onsuccess = () => done(r.result);
      r.onerror = () => fail(new Error("This browser won't let the app store books. A private window can cause that."));
    });
  },
  async run(store, mode, act) {
    const db = await this.open();
    return new Promise((done, fail) => {
      const t = db.transaction(store, mode), r = act(t.objectStore(store));
      t.oncomplete = () => done(r?.result);
      t.onerror = t.onabort = () => fail(new Error("There isn't enough room in this browser to keep the book."));
    });
  },
  async list() { try { return await this.run("books", "readonly", s => s.getAll()); } catch { return []; } },
  keep(b) { return this.run("books", "readwrite", s => s.put(b)); },
  text(id) { return this.run("text", "readonly", s => s.get(id)); },
  async chapter(b, n) {
    const chapters = await this.text(b.id);
    if (!chapters) throw new Error("This book's text is no longer in this browser. Please add it again.");
    return { segments: [{ title: chapters[n - 1].title, paragraphs: chapters[n - 1].paragraphs }] };
  },
  // Who can be talked to after chapter n, with the latest first line each of them has.
  people(b, n) {
    const latest = o => o[Math.max(...Object.keys(o).map(Number).filter(k => k <= n))];
    return Object.entries(b.state?.people || {}).filter(([, p]) => p.from_chapter <= n)
      .map(([id, p]) => ({ id, name: b.state.cast[id].name, opening: latest(p.openings) })).filter(p => p.opening);
  },
  async meet(n, who, language, recap) {
    const chapters = (await this.text(book.id)).slice(0, n).map(c => c.paragraphs);
    const { cast, people, units, facts, names, prepared } = book.state;
    const drawn = Object.fromEntries(Object.entries(people).map(([k, { portrait, ...p }]) => [k, p]));
    return post("/api/own/conversations", { title: book.title, character: who, chapter: n, language, recap, chapters, state: { cast, people: drawn, units, facts, names, prepared } });
  },
  async remove(b) {
    await this.run("books", "readwrite", s => s.delete(b.id)); await this.run("text", "readwrite", s => s.delete(b.id));
    books = books.filter(x => x !== b); delete saved.books[b.id]; save();
  },
};

$("remove").onclick = async () => {
  if (!confirm(`Remove ${book.title} and its conversations' notes from this browser?`)) return;
  await owned.remove(book); location.hash = "#/";
};

// The end of a chapter in a reader's own book: the people in it, or the offer to find them.
let finding = null; // { book, to, step } while chapters are being got ready
function found(n) {
  const ready = book.state?.prepared || 0, folk = owned.people(book, Math.min(n, ready));
  if (ready >= n) return folk.length ? waiting(n, folk) : [panel("Nobody has said enough yet", "Read on a little. Characters can talk once they've had a real part in the story.")];
  const many = n - ready;
  if (finding?.book === book) return [panel("Meeting the characters…", "", "working")];
  const go = make("button", { className: "pill", textContent: many > 1 ? `Find the characters in ${many} chapters` : "Find the characters in it" });
  go.onclick = () => find(n);
  if (book.older) return [panel("Meet them again", `Kirdaar has got better at finding characters since you last talked, so it would like to read ${many > 1 ? `these ${many} chapters` : "this chapter"} again.`, "", go)];
  return [panel("Who did you meet?", many > 1
    ? `Kirdaar reads what you've read and works out who was there and what each of them knows. About ${Math.ceil(many * .4)} minute${many > 2 ? "s" : ""}.`
    : "Kirdaar reads this chapter and works out who was there and what each of them knows. It takes about half a minute.", "", go)];
}

function panel(title, text, kind = "", ...more) {
  const d = make("div", { className: `people ask ${kind}` }, make("h2", { textContent: title }), make("p", { className: "step", role: "status", textContent: text }), ...more);
  if (kind) d.append(make("div", { className: "dots" }, make("i"), make("i"), make("i")));
  return d;
}

async function find(n) {
  const b = book, tell = text => { finding && (finding.step = text); const p = document.querySelector(".ask .step"); if (p && book === b) p.textContent = text; };
  finding = { book: b };
  redraw(b);
  let trouble = "";
  try {
    const chapters = await owned.text(b.id);
    for (let k = (b.state?.prepared || 0) + 1; k <= n; k++) {
      tell(n > k || k > 1 ? `Chapter ${k} of ${n}` : "Opening the chapter");
      const { job } = await post("/api/own/chapters", { title: b.title, author: b.author, number: k, paragraphs: chapters[k - 1].paragraphs, heading: `${b.labels[k - 1]}. ${chapters[k - 1].title}`, state: b.state });
      for (;;) {
        await new Promise(done => setTimeout(done, 1500));
        const j = await api(`/api/own/jobs/${job}`);
        if (j.error) throw new Error(j.error);
        if (j.done) { b.state = j.state; b.older = false; b.last_talk = j.state.prepared; await owned.keep(b); break; }
        tell(n > 1 ? `Chapter ${k}: ${j.step.toLowerCase()}` : j.step);
      }
    }
  } catch (e) { trouble = e.message; }
  finding = null;
  redraw(b);
  if (trouble && book === b) { const p = document.querySelector(".ask .step"); if (p) p.textContent = trouble; }
}

function redraw(b) {
  if (book !== b) return;
  if (!$("read").hidden) $("end").replaceChildren(...found(mine.at));
  else if ($("folk").open && mine.finished) $("homePeople").replaceChildren(...found(mine.finished));
}

/* Adding a book: choose the file, say which book it is, and that's all. */

function add() {
  document.title = "Add your own book";
  document.querySelector("#add .steps").hidden = false;
  const file = make("input", { type: "file", accept: ".epub,application/epub+zip", id: "file", className: "sr" });
  const pick = make("label", { className: "pill", htmlFor: "file", textContent: "Choose an EPUB" });
  const tell = make("p", { className: "pencil tell", role: "status" });
  file.onchange = async () => {
    if (!file.files[0]) return;
    tell.textContent = "Opening the book…"; file.disabled = true;
    const here = visit;
    try {
      const f = file.files[0];
      const got = await api(`/api/own/read?name=${encodeURIComponent(f.name)}`, { method: "POST", body: f });
      if (here !== visit) return;
      if (!got.english) throw new Error("Only books in English work for now. You can still talk about them in Hindi, Marathi or Gujarati.");
      which(got);
    } catch (e) { if (here === visit) { tell.textContent = e.message; file.disabled = false; file.value = ""; } }
  };
  $("addBody").replaceChildren(make("p", { className: "lead", textContent: "Read it here, then talk to the characters you meet in it." }), file, pick, tell,
    make("p", { className: "soft small", textContent: "Only add books you're allowed to use. The book stays in this browser. Each chapter you finish is sent to our server and Sarvam to find its characters, and isn't kept there. An app like Calibre can turn other files into EPUBs." }));
  show("add"); scrollTo(0, 0);
}

function which(got) {
  const title = make("input", { value: got.title, maxLength: 150, id: "bookTitle" }), author = make("input", { value: got.author, maxLength: 100, id: "bookAuthor" });
  const list = make("div", { className: "matches" }), tell = make("p", { className: "pencil tell", role: "status" });
  const use = make("button", { className: "pill", type: "button", textContent: "Add this book" }), again = make("button", { className: "link", textContent: "Search again" });
  const form = make("form", { className: "which" }, make("label", { textContent: "Title", htmlFor: "bookTitle" }), title, make("label", { textContent: "Author", htmlFor: "bookAuthor" }), author, again);
  const look = async () => {
    list.replaceChildren(); tell.textContent = "Looking it up…";
    try {
      const books = await api(`/api/own/search?${new URLSearchParams({ title: title.value.trim(), author: author.value.trim(), isbn: got.isbn })}`);
      tell.textContent = books.length ? "Is it one of these? Tap it to fill in the details." : "Not in the list. Check the words, or just add it as it is.";
      list.replaceChildren(...books.slice(0, 3).map(b => {
        const m = make("button", { type: "button", className: "match" }, b.cover ? make("img", { src: b.cover, alt: "", loading: "lazy", onerror: e => e.target.replaceWith(make("span", { className: "nocover" })) }) : make("span", { className: "nocover" }),
          make("span", {}, make("strong", { textContent: b.title }), make("small", { textContent: [b.author, b.year].filter(Boolean).join(", ") })));
        m.onclick = () => { title.value = b.title; author.value = b.author; got.isbn = ""; for (const x of list.children) x.classList.toggle("chosen", x === m); };
        return m;
      }));
    } catch (e) { tell.textContent = e.message; }
  };
  form.onsubmit = e => { e.preventDefault(); got.isbn = ""; look(); };
  use.onclick = async () => {
    if (!title.value.trim()) { tell.textContent = "It needs a title."; return title.focus(); }
    use.disabled = true; tell.textContent = "Drawing its cover…"; list.replaceChildren();
    const here = visit;
    try {
      const about = { title: title.value.trim(), author: author.value.trim() };
      const cover = await post("/api/own/cover", { ...about, sample: got.chapters[0].paragraphs.join("\n").slice(0, 8000) });
      const b = { id: `own-${Date.now().toString(36)}`, mine: true, ...about, ...cover, labels: got.chapters.map(c => c.label), last_talk: 0, content_note: "", state: null };
      await owned.run("text", "readwrite", s => s.put(got.chapters.map(({ title, paragraphs }) => ({ title, paragraphs })), b.id));
      await owned.keep(b);
      books.push(b);
      navigator.storage?.persist?.().catch(() => {});
      if (here === visit) location.hash = `#/${b.id}`;
    } catch (e) { if (here === visit) { use.disabled = false; tell.textContent = e.message; } }
  };
  document.querySelector("#add .steps").hidden = true;
  $("addBody").replaceChildren(make("p", { className: "lead", textContent: got.sure ? "Is this the book?" : "Which book is this? The file doesn't say clearly." }),
    make("p", { className: "soft small", textContent: `${got.chapters.length} chapters found.` }), form, tell, list, use);
  look();
}

$("finished").onchange = e => {
  if (+e.target.value > mine.finished) today().done++; // read on paper, but read
  mine.finished = +e.target.value;
  mine.at = Math.min(mine.finished + 1, book.labels.length);
  save(); road();
};
$("chapters").addEventListener("close", () => { if (!$("shelf").hidden && book) shelf(book); }); // the button may say another chapter now

/* Reading */

const sentence = t => /[a-z]/.test(t) ? t : t.toLowerCase().replace(/(^|[\s.“(])\p{L}/gu, c => c.toUpperCase());

async function read(n, here) {
  const c = book.mine ? await owned.chapter(book, n) : await api(`/api/books/${book.id}/chapters/${n}`);
  if (here !== visit) return;
  $("toBook").lastChild.textContent = book.title; $("toBook").href = link();
  document.title = `${label(n)}, ${book.title}`;
  const open = make("div", { className: "open" }, make("h1", {}, ...label(n).split(/,? (?=chapter|\d)/).map(l => make("span", { textContent: `${l.replace(/^c/, "C")} ` }))), stroke("under", 5));
  open.dataset.in = "";
  $("page").replaceChildren(open, ...c.segments.flatMap(s =>
    [...(s.title ? [make("h2", { textContent: sentence(s.title) })] : []), ...s.paragraphs.map(p => make("p", { textContent: p }))]));
  $("page").lang = "en";
  [...$("page").querySelectorAll("p")].find(p => p.textContent.length > 120)?.classList.add("first");
  $("end").replaceChildren(...(book.mine ? found(n) : waiting(n, c.people)));
  $("prev").hidden = n === 1; $("prev").href = link("read", n - 1);
  $("next").hidden = n === book.labels.length; $("next").href = link("read", n + 1);
  mine.at = n; save();
  show("read");
  paginate(mine.places[n] || 0);
  if (page < pages) hint();
  ahead(book, n);
}

/* A chapter is laid out in columns as wide as the window, and turned a page at a time.
   After the last page come the people. */

let page = 0, pages = 1, step = 0;
function paginate(place) {
  const view = $("view"), text = $("page");
  if (!view.clientWidth) return;
  const two = view.clientWidth > 840, gap = two ? 88 : 48, width = view.clientWidth - 2 * parseFloat(getComputedStyle(text).paddingLeft);
  text.style.columnGap = `${gap}px`;
  text.style.columnWidth = `${Math.floor(two ? (width - gap) / 2 : width)}px`;
  step = width + gap;
  count();
  turn(place >= 1 ? pages : Math.min(pages - 1, Math.round(place * pages)), true);
}

// Where the last words are. Counted again on every turn: a font that arrives late makes a chapter longer.
function count() {
  const last = document.createRange();
  last.selectNodeContents($("page").lastElementChild);
  const ends = Math.max(...[...last.getClientRects()].map(r => r.right)), start = $("page").getBoundingClientRect().left;
  pages = Math.max(1, Math.ceil((ends - start) / step - .01));
}

function turn(to, at_once = false) {
  if (!at_once && page < pages) count();
  if (at_once) since = Date.now(); else if (page < pages) turned(to > page);
  page = Math.max(0, Math.min(pages, to));
  $("view").classList.toggle("still", at_once);
  $("page").style.transform = `translate3d(${-Math.min(page, pages) * step}px,0,0)`;
  $("read").classList.toggle("over", page === pages);
  $("last").inert = page !== pages; $("page").inert = page === pages;
  if (!at_once || page === pages) shutSlip();
  $("where").textContent = page === pages ? "End of the chapter" : `${label(mine.at)} · ${page + 1} of ${pages}`;
  $("back1").disabled = page === 0; $("on1").disabled = page === pages;
  $("read").style.setProperty("--p", page / pages);
  mine.places[mine.at] = page / pages;
  if (page === pages && mine.at > mine.finished) { const before = read_on(0); mine.finished = mine.at; today().done++; kept(before); } // turning past the last page finishes a chapter
  if (page === pages && read_on(0) && streak() > 1) $("where").textContent = inARow(streak());
  save();
}
$("back1").onclick = () => turn(page - 1); $("on1").onclick = () => turn(page + 1);
addEventListener("resize", () => { if (!$("read").hidden) paginate(page / pages); else if (!$("shelf").hidden) slides.scrollTo({ left: shown * slides.clientWidth, behavior: "instant" }); });
document.fonts?.addEventListener("loadingdone", () => { if (!$("read").hidden) paginate(page / pages); });
addEventListener("keydown", e => {
  if (e.target.closest("input,select,textarea") || document.querySelector("dialog[open]")) return;
  const by = { ArrowRight: 1, PageDown: 1, " ": 1, ArrowLeft: -1, PageUp: -1 }[e.key];
  if (!by || e.key === " " && e.target.closest("button,a")) return;
  if (!$("read").hidden) { e.preventDefault(); turn(page + by); } else if (!$("shelf").hidden) { e.preventDefault(); flip(by); }
});
let from = null;
$("view").addEventListener("touchstart", e => { from = e.touches.length === 1 ? [e.touches[0].clientX, e.touches[0].clientY] : null; }, { passive: true });
$("view").addEventListener("touchend", e => {
  if (!from) return;
  const x = e.changedTouches[0].clientX - from[0], y = e.changedTouches[0].clientY - from[1];
  from = null;
  if (Math.abs(x) > 42 && Math.abs(x) > 1.4 * Math.abs(y)) turn(page + (x < 0 ? 1 : -1));
}, { passive: true });
// On a phone, a tap near the edge of the text turns the page. Any other tap on a sentence shows it in the reader's language.
$("page").addEventListener("click", e => {
  if (String(getSelection())) return;
  const x = e.clientX / innerWidth;
  if (innerWidth < 840 && (x > .8 || x < .2)) return turn(page + (x > .5 ? 1 : -1));
  const s = sentenceAt(e.clientX, e.clientY);
  if (s) translate(s); else shutSlip();
});

const HONORIFIC = /\b(?:Mr|Mrs|Ms|Dr|St|Prof|No|vol|p|m|a)\.$/i;
function sentenceAt(x, y) {
  let node, at;
  if (document.caretPositionFromPoint) { const c = document.caretPositionFromPoint(x, y); node = c?.offsetNode; at = c?.offset; }
  else { const c = document.caretRangeFromPoint?.(x, y); node = c?.startContainer; at = c?.startOffset; }
  if (node?.nodeType !== 3 || !node.parentElement.closest("#page p")) return null;
  const text = node.data, ends = [0];
  for (const m of text.matchAll(/[.!?]+[”’"')]*(?=\s+["“‘(—]*\p{Lu})/gu)) if (!HONORIFIC.test(text.slice(0, m.index + 1))) ends.push(m.index + m[0].length);
  ends.push(text.length);
  const i = ends.findIndex((end, k) => k && at <= end);
  let from = ends[i - 1], to = ends[i];
  while (/\s/.test(text[from])) from++;
  if (to - from > 880) { from = Math.max(from, text.lastIndexOf(" ", at - 300) + 1); to = Math.min(to, text.indexOf(" ", at + 300) + 1 || to); }
  const range = document.createRange(); range.setStart(node, from); range.setEnd(node, to);
  const r = [...range.getClientRects()];
  if (!r.some(b => y > b.top - 12 && y < b.bottom + 12)) return null; // a tap on empty paper
  return { range, text: text.slice(from, to) };
}

const INTO = Object.entries(LANGUAGES).filter(([code]) => code !== "en");
$("into").append(...INTO.map(([code, label]) => make("option", { value: code, textContent: label })));
const into = () => saved.into || (saved.language !== "en" ? saved.language : "hi");
let tapped = null;
async function translate(s) {
  tapped = s;
  const code = into();
  $("into").value = code; $("slip").hidden = false; $("slip").classList.add("wait");
  $("slip").classList.toggle("up", Math.max(...[...s.range.getClientRects()].map(r => r.bottom)) > innerHeight * .6); // never over the sentence itself
  $("slipText").textContent = "…"; $("slipText").lang = code;
  if (window.Highlight) CSS.highlights.set("tapped", new Highlight(s.range));
  try {
    const r = await post("/api/translate", { text: s.text, language: code });
    if (tapped === s && into() === code) $("slipText").textContent = r.text;
  } catch (e) { if (tapped === s) { $("slipText").textContent = e.message; $("slipText").lang = "en"; } }
  if (tapped === s) { $("slip").classList.remove("wait"); saved.slips = (saved.slips || 0) + 1; save(); }
}
function shutSlip() { tapped = null; $("slip").hidden = true; $("slip").classList.remove("up"); window.Highlight && CSS.highlights.delete("tapped"); }
$("into").onchange = () => { saved.into = $("into").value; save(); if (tapped) translate(tapped); else hint(); };
$("slipShut").onclick = () => { saved.slips = (saved.slips || 0) + 1; save(); shutSlip(); };
function hint() { // until they have tried it once
  if (saved.slips) return shutSlip();
  tapped = null; $("into").value = into(); $("slipText").lang = "en";
  $("slipText").textContent = "Stuck on a sentence? Tap it to read it in your language."; $("slip").hidden = false;
}

function resize(by) {
  saved.size = Math.min(1.75, Math.max(.95, saved.size + by)); save();
  root.style.setProperty("--size", `${saved.size}rem`);
  if (by) paginate(page / pages);
}
$("smaller").onclick = () => resize(-.1);
$("bigger").onclick = () => resize(.1);

/* The people waiting at the end of a chapter */

function waiting(n, people) {
  if (!people.length) return [make("p", { className: "nobody", textContent: `For now, you can talk to characters up to the end of ${mid(book.last_talk)}.` })];
  const lines = [];
  // Eleven names fit side by side on a wide screen; a phone gets a list.
  const pick = make("select", { ariaLabel: "Language to talk in" }, ...Object.entries(LANGUAGES).map(([code, label]) => make("option", { value: code, textContent: label })));
  pick.value = saved.language;
  pick.onchange = () => { saved.language = pick.value; save(); for (const c of choose) c.firstChild.checked = c.firstChild.value === pick.value; speakIn(); };
  const choose = Object.entries(LANGUAGES).map(([code, label]) => {
    const input = make("input", { type: "radio", name: "language", value: code, checked: code === saved.language });
    input.onchange = () => { saved.language = pick.value = code; save(); speakIn(); };
    return make("label", { className: "pick" }, input, make("span", { textContent: label, lang: code }));
  });
  const cards = people.map(p => {
    const line = make("q");
    lines.push([line, p.opening]);
    const a = make("a", { className: "person", href: link("talk", n, p.id) }, draw(portrait(p.id), make("div", { className: "who" })),
      make("div", {}, line, make("span", { className: "go", textContent: `Talk to ${short(p.name)}` })));
    return a;
  });
  const speakIn = () => lines.forEach(([line, opening]) => { const known = opening[saved.language] ? saved.language : "en"; line.textContent = opening[known]; line.lang = known; });
  speakIn();
  const heading = people.length > 1 ? "They're here, if you'd like to talk" : `${short(people[0].name)} is here, if you'd like to talk`;
  return [make("div", { className: "people" }, make("h2", { textContent: heading }),
    make("fieldset", { className: "langs" }, make("legend", { className: "sr", textContent: "Language to talk in" }), ...choose), make("label", { className: "tongue" }, "Talk in ", pick), make("div", { className: "folk" }, ...cards))];
}

/* Talking */

// Doodles behind the conversation: which, where (% across and down), how big, and when they start to sway.
const BITS = {
  dracula: [["bat", 80, 37, 2.6, -2], ["star", 40, 34, 1.5, -1], ["bat", 88, 60, 1.8, -4]],
  crime: [["hat", 82, 37, 2.4, -1], ["coin", 42, 34, 1.4, -2], ["soup", 87, 60, 2.2, -3]],
};

async function meet(n, who, here, how) {
  const recap = how === "recap", first = how === "first";
  const language = saved.language;
  const t = book.mine ? await owned.meet(n, who, language, recap) : await post("/api/conversations", { book: book.id, character: who, chapter: n, language, recap });
  if (here !== visit) return;
  if (recap) history.replaceState(null, "", link("talk", n, who)); // loading the page again is an ordinary visit
  mine.who = who; if (!(mine.met ??= []).includes(who)) mine.met.push(who); save();
  talk = { ...t, language };
  document.title = `${talk.name}, ${book.title}`;
  $("who").replaceChildren(...talk.name.split(" ").map(w => make("span", { textContent: `${w} ` })));
  $("portrait").innerHTML = ""; draw(portrait(who), $("portrait"));
  $("talk").classList.remove("deep"); $("talk").dataset.who = book.mine ? "" : portrait(who);
  $("bits").replaceChildren(...(BITS[book.id] || []).map(([name, left, top, size, wait]) => {
    const i = make("img", { src: `art/bits/${name}.svg`, alt: "" });
    i.style.cssText = `left:${left}%;top:${top}%;--w:${size}rem;--d:${wait}s`;
    return i;
  }));
  $("talkWhere").textContent = `${book.title}, end of ${mid(n)}`;
  $("back").href = link("read", n); $("onward").href = link("read", n + 1);
  $("log").replaceChildren(); $("text").value = ""; grow();
  setBusy(false, talk.recap ? "Tell them what you remember, or ask them anything." : `Ask ${short(talk.name)} anything, or tell them something they don't know.`);
  $("back").hidden = first; $("back").lastChild.textContent = brief(n);
  $("onward").firstChild.replaceChildren(...first ? ["Read the book"] : [n < book.labels.length ? brief(n + 1) : ""]); $("onward").hidden = !first && n >= book.labels.length; if (first) $("onward").href = link("read", 1);
  show("talk"); scrollTo(0, 0); $("who").focus();
  answer(talk.opening);
  if (first || !saved.asked) { $("talk").classList.add("deep"); offer(); requestAnimationFrame(() => { $("log").scrollTop = $("log").scrollHeight; }); }
}

function setBusy(on, message = "") {
  busy = on; $("status").textContent = message;
  $("mic").disabled = $("send").disabled = on;
}

function nameMic() {
  $("micName").textContent = recorder ? "Tap when you're done" : speaking ? "Tap to interrupt" : "Tap to speak";
  $("mic").classList.toggle("on", !!recorder); $("mic").classList.toggle("cut", !recorder && !!speaking);
}

function line(kind, text) {
  const d = make("div", { className: kind }, make("p", { textContent: text, lang: talk.language }));
  $("log").append(d);
  return d;
}

function answer(r) {
  const again = make("button", { className: "link", textContent: "Hear again" });
  const share = make("button", { className: "link", textContent: "Share" });
  const now = make("span"), ahead = make("span", { className: "ahead" });
  const said = line("them", ""); said.firstChild.append(now, ahead); said.append(again, share);
  const v = { url: `/api/conversations/${talk.id}`, turn: r.turn, text: r.text, now, ahead, said, fresh: true, sound: [], whole: false };
  again.onclick = () => play(v);
  const asked = [...document.querySelectorAll("#log .you")].at(-1)?.textContent || "";
  share.onclick = () => shareCard(asked, r.text).catch(e => { console.warn("picture:", e); $("status").textContent = "The picture couldn't be made. Try again."; });
  reveal(v, 0);
  $("log").scrollTop = $("log").scrollHeight;
  play(v);
}

/* A reply as a picture: the face, the question, the answer, and how far the reader has read. It is made in the browser. */

async function shareCard(asked, text) {
  const W = 1080, M = 84, c = make("canvas", { width: W, height: 100 }), x = c.getContext("2d");
  const them = document.querySelector("#log .them"), words = getComputedStyle(them.querySelector("p")).fontFamily, display = getComputedStyle($("who")).fontFamily;
  const probe = make("i"); document.body.append(probe);
  const colour = v => { probe.style.color = v; return getComputedStyle(probe).color; };
  const [sky, ground, tint, on, soft, theirs, yours, glow] = ["--sky", "--ground", "--tint", "--on", "--on-soft", "--them", "--you", "--glow"].map(v => colour(`var(${v})`));
  probe.remove();
  const name = portrait(talk.who || mine.who), svg = name.includes("<svg") ? name : await drawings[name];
  await Promise.all([document.fonts.load(`40px ${words}`, text + asked), document.fonts.load(`40px ${display}`, talk.name + "Kirdaar किरदार")]).catch(() => {});
  const face = new Image(), [, , vw, vh] = (svg.match(/viewBox="([^"]+)"/)?.[1] || "0 0 240 280").split(/\s+/).map(Number);
  face.src = `data:image/svg+xml,${encodeURIComponent(svg.replace(/<svg([^>]*)>/, `<svg$1 width="${vw * 3}" height="${vh * 3}"><style>.mouth{display:none}</style>`))}`;
  await face.decode();
  const wrap = (t, size, wide) => {
    x.font = `${size}px ${words}`;
    return t.split(/\s+/).reduce((l, w) => { const last = l.at(-1); if (last && x.measureText(`${last} ${w}`).width <= wide) l[l.length - 1] = `${last} ${w}`; else l.push(w); return l; }, []);
  };
  const bubble = (left, top, w, h, fill, tail) => { x.fillStyle = fill; x.beginPath(); x.roundRect(left, top, w, h, tail === "left" ? [44, 48, 44, 10] : [48, 44, 10, 48]); x.fill(); };
  const put = (lines, left, top, size, lead) => lines.forEach((l, i) => x.fillText(l, left, top + lead * i + size));
  // Measured first: a short answer makes a shorter picture, square at the least.
  const qs = 38, ql = asked ? wrap(asked, qs, 640).slice(0, 4) : [], qw = Math.max(0, ...ql.map(l => x.measureText(l).width)) + 76, qh = ql.length ? ql.length * 54 + 48 + 34 : 0;
  let size = 62, lines;
  do { size -= 2; lines = wrap(text, size, W - 2 * M - 104); } while (size > 26 && lines.length * size * 1.42 + 84 > 806 - qh);
  const w = Math.max(...lines.map(l => x.measureText(l).width)) + 104, h = lines.length * size * 1.42 + 84, spare = Math.max(0, 806 - qh - h), H = Math.round(1350 - Math.min(270, spare)), low = H - 1350;
  c.height = H;
  x.fillStyle = sky; x.fillRect(0, 0, W, H);
  x.fillStyle = ground; x.beginPath(); x.moveTo(0, low + 1070); x.bezierCurveTo(260, low + 985, 760, low + 1000, W, low + 1095); x.lineTo(W, H); x.lineTo(0, H); x.fill();
  let y = low + 890 - h - qh; // the talk sits just above whoever answers
  if (qh) { bubble(W - M - qw, y, qw, qh - 34, yours, "right"); x.fillStyle = on; x.font = `${qs}px ${words}`; put(ql, W - M - qw + 38, y + 18, qs, 54); y += qh; }
  bubble(M, y, w, h, theirs, "left"); x.fillStyle = on; x.font = `${size}px ${words}`; put(lines, M + 52, y + 40, size, size * 1.42);
  const r = 158, cx = M + r, cy = low + 1096;
  x.save(); x.fillStyle = tint; x.beginPath(); x.arc(cx, cy, r, 0, 7); x.fill(); x.clip();
  const fw = r * 2.05, fh = fw * vh / vw; x.drawImage(face, cx - fw / 2, cy + r - fh + 20, fw, fh); x.restore();
  const left = cx + r + 44, fit = (t, most, family) => { let s = most; do x.font = `${s}px ${family}`; while (x.measureText(t).width > W - M - left && --s > 20); };
  x.fillStyle = on; fit(talk.name, 68, display); x.fillText(talk.name, left, low + 1112);
  const where = $("talkWhere").textContent.replace(/Part (.*), chapter /, "part $1, ch. "); x.fillStyle = soft; fit(where, 34, words); x.fillText(where, left, low + 1166);
  x.fillStyle = on; x.font = `40px ${display}`; x.fillText("Kirdaar", M, low + 1306); x.fillStyle = glow; x.fillText("किरदार", M + 164, low + 1306);
  x.fillStyle = soft; x.textAlign = "right"; x.font = `32px ${words}`; x.fillText(location.host, W - M, low + 1304);
  const blob = await new Promise(done => c.toBlob(done, "image/png")), file = new File([blob], "kirdaar.png", { type: "image/png" });
  URL.revokeObjectURL($("cardImage").src); const url = URL.createObjectURL(blob);
  $("cardImage").src = $("cardSave").href = url; $("cardImage").alt = `${talk.name}: ${text}`;
  const can = !!navigator.canShare?.({ files: [file] });
  $("cardShare").hidden = !can;
  $("cardShare").onclick = () => navigator.share({ files: [file], text: `${talk.name}, ${where}. Talk to them: ${location.origin}` }).catch(() => {}); // closing the phone's own panel is no error
  hush(); dress($("card"), book); $("card").showModal();
}

/* The voice. The server sends one continuous take as raw samples, which are
   queued end to end as they arrive. The words appear as they are spoken. */

const RATE = 24000;
const PACE = 14.5; // characters a second, until the real length is known
let sound, speaker, speaking = null, stalls = 0;

// Browsers allow sound only after a tap, so this runs on taps.
function wake() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context || !window.ReadableStream) return;
  if (!sound) {
    sound = new Context({ sampleRate: RATE });
    speaker = sound.createAnalyser(); speaker.fftSize = 512; speaker.connect(sound.destination);
    beat();
  }
  if (navigator.audioSession && !recorder) navigator.audioSession.type = "playback"; // iPhone: play even when the ringer is off
  if (sound.state !== "running") sound.resume().catch(() => {});
}
document.addEventListener("click", e => { if (e.target.closest(".person, .remind, #goOn, #talk")) wake(); }, true);

// The rings round the portrait move with the voice.
function beat() {
  const wave = new Float32Array(speaker.fftSize);
  let level = 0;
  const step = () => {
    requestAnimationFrame(step);
    if (!speaking && level < .01) return;
    speaker.getFloatTimeDomainData(wave);
    const now = speaking ? Math.min(1, Math.sqrt(wave.reduce((sum, x) => sum + x * x, 0) / wave.length) * 5) : 0;
    level += (now - level) * .28;
    $("talk").style.setProperty("--loud", level.toFixed(3));
  };
  step();
}

function reveal(v, count) {
  if (count < v.text.length) count = v.text.lastIndexOf(" ", count) + 1; // whole words only
  v.shown = count;
  v.now.textContent = v.text.slice(0, count); v.ahead.textContent = v.text.slice(count);
  const log = $("log"); // follow the words down, unless the reader has scrolled back
  const after = v.said.nextElementSibling; // nothing, or questions to tap
  if ((!after || after.className === "offer") && log.scrollHeight - log.scrollTop - log.clientHeight < 90) log.scrollTop = log.scrollHeight;
}

const played = v => v.begun ? Math.max(0, Math.min(sound.currentTime - v.begun, v.queued)) : 0;
const sounding = () => !!speaking && (speaking.begun ? played(speaking) > 0 : !$("player").paused && $("player").currentTime > 0);

function queue(v, samples) {
  const buffer = sound.createBuffer(1, samples.length, RATE), out = buffer.getChannelData(0);
  for (let i = 0; i < samples.length; i++) out[i] = samples[i] / 32768;
  const source = sound.createBufferSource();
  source.buffer = buffer; source.connect(speaker);
  const now = sound.currentTime;
  if (!v.begun) v.begun = now + .12; // a small reserve against a slow network
  else if (v.begun + v.queued < now) { stalls++; v.begun = now + .2 - v.queued; }
  source.start(v.begun + v.queued);
  v.queued += samples.length / RATE;
  v.sources.push(source);
}

function finish(v) {
  clearInterval(v.timer); v.stop.abort();
  for (const s of v.sources) s.stop();
  $("player").pause();
  if (speaking === v) { speaking = null; nameMic(); }
  v.said.removeAttribute("aria-busy");
}

function heardAll(v, message) {
  finish(v); reveal(v, v.text.length); v.fresh = false;
  if (message) $("status").textContent = message;
}

// Stop the voice. A reply cut off the first time it is heard ends there, for both sides.
function hush() {
  const v = speaking;
  if (!v) return;
  if (v.fresh) {
    v.text = v.text.slice(0, v.shown).trimEnd(); v.fresh = false;
    talk.heard = v.text.length;
    let left = Math.round(played(v) * RATE);
    v.sound = v.sound.map(s => { const part = s.subarray(0, left); left -= part.length; return part; }).filter(s => s.length);
    v.whole = true;
  }
  finish(v); reveal(v, v.text.length);
  if (!v.text) v.now.textContent = "…";
}

async function play(v) {
  hush();
  if (v.whole && !v.sound.length) return;
  Object.assign(v, { begun: 0, queued: 0, sources: [], stop: new AbortController(), ended: false });
  speaking = v; nameMic(); v.said.setAttribute("aria-busy", "true");
  const mine = v.stop.signal;
  if (!sound) {
    if (window.AudioContext || window.webkitAudioContext) return heardAll(v, "Tap “Hear again” to hear them."); // opened from a link: no tap yet
    return playFile(v, mine);
  }
  v.timer = setInterval(() => {
    if (!v.begun) return;
    if (v.ended && played(v) >= v.queued) return heardAll(v);
    const total = v.ended ? v.queued : Math.max(v.queued, v.text.length / PACE);
    if (v.fresh) reveal(v, Math.max(v.shown, Math.floor(played(v) / total * v.text.length)));
  }, 60);
  try {
    if (v.whole) v.sound.forEach(s => queue(v, s));
    else {
      v.sound = [];
      const reader = (await ask(`${v.url}/voice/${v.turn}`, { signal: mine })).body.getReader();
      let odd = new Uint8Array();
      for (;;) {
        const { done, value } = await reader.read();
        if (mine.aborted) return;
        if (done) break;
        const bytes = new Uint8Array(odd.length + value.length); // a copy, so samples line up
        bytes.set(odd); bytes.set(value, odd.length);
        odd = bytes.slice(bytes.length & ~1);
        const samples = new Int16Array(bytes.buffer, 0, bytes.length >> 1);
        if (!samples.length) continue;
        // Without a tap first (a page opened from a link), the browser stays silent.
        if (!v.begun && sound.state !== "running") {
          await new Promise(done => setTimeout(done, 300));
          if (mine.aborted) return;
          if (sound.state !== "running") return heardAll(v, "Tap “Hear again” to hear them.");
        }
        v.sound.push(samples); queue(v, samples);
      }
      v.whole = true;
    }
    v.ended = true;
  } catch (e) {
    if (!mine.aborted) heardAll(v, v.begun ? "The voice broke off. Tap “Hear again”." : e.message);
  }
}

// For browsers without streaming sound: one MP3, with the words shown at once.
async function playFile(v, mine) {
  const player = $("player"), missing = "The voice didn't play. Tap “Hear again”.";
  reveal(v, v.text.length); v.fresh = false;
  player.onended = () => { if (!mine.aborted) heardAll(v); };
  player.onerror = () => { if (!mine.aborted) heardAll(v, missing); };
  player.src = `${v.url}/audio/${v.turn}`;
  try { await player.play(); } catch { if (!mine.aborted) heardAll(v, missing); }
}
addEventListener("pagehide", hush);

async function say(text) {
  const here = visit;
  hush();
  $("talk").classList.add("deep"); $("log").querySelector(".offer")?.remove(); saved.asked = true; save();
  line("you", text);
  const think = make("div", { className: "think", role: "img", ariaLabel: `${talk.name} is thinking` }, make("i"), make("i"), make("i"));
  $("log").append(think); $("log").scrollTop = $("log").scrollHeight;
  setBusy(true);
  try {
    const r = await post(`/api/conversations/${talk.id}/say`, { text, heard: talk.heard });
    if (here !== visit) return;
    talk.heard = undefined; think.remove();
    setBusy(false); answer(r);
  } catch (e) { think.remove(); if (here === visit) setBusy(false, e.message); }
}

/* Listening. The reader usually stops talking a moment before tapping the button. So at
   each pause what has been said so far is sent off, and if nothing more was said by the
   tap, the words are already there. Otherwise the whole recording is sent. */

const listenTo = blob => api(`/api/conversations/${talk.id}/listen`, { method: "POST", body: blob });
const PAUSE = 400, DRAFTS = 4; // milliseconds of quiet; most early tries in one recording

async function heard(blob, early) {
  const here = visit;
  if (blob.size < 800) return setBusy(false, "Nothing was recorded. Hold the phone closer, and check that no other app has the microphone.");
  setBusy(true, "Listening back…");
  try {
    let r = await early?.catch(() => null);
    if (here !== visit) return;
    if (!r?.text) r = await listenTo(blob);
    if (here !== visit) return;
    if (!r.text) return setBusy(false, "I didn't catch that. Try again.");
    // Into the box, not straight to them: a misheard word can be put right first.
    $("text").value = `${$("text").value.trim()} ${r.text}`.trim().slice(0, 600);
    grow(); setBusy(false, "Is that right? Change it if not, then send."); $("send").focus();
  } catch (e) { if (here === visit) setBusy(false, e.message); }
}

// Calls back about every 40ms with how loud the microphone is. Never, if it can't be measured.
function loudness(stream, tell) {
  try {
    const from = sound.createMediaStreamSource(stream), meter = sound.createAnalyser();
    meter.fftSize = 1024; from.connect(meter);
    const wave = new Float32Array(meter.fftSize);
    const timer = setInterval(() => {
      meter.getFloatTimeDomainData(wave);
      tell(Math.sqrt(wave.reduce((sum, x) => sum + x * x, 0) / wave.length));
    }, 40);
    return () => { clearInterval(timer); from.disconnect(); };
  } catch { return () => {}; }
}

async function openMic() {
  if (!navigator.mediaDevices?.getUserMedia) throw Object.assign(new Error("not offered"), { name: "Missing" });
  const tidy = { echoCancellation: true, noiseSuppression: true, autoGainControl: true };
  try { return await navigator.mediaDevices.getUserMedia({ audio: tidy }); }
  catch (e) {
    if (["NotAllowedError", "SecurityError", "NotFoundError"].includes(e.name)) throw e;
    // Some Android phones refuse while sound is still playing, or dislike the settings above.
    await sound?.suspend().catch(() => {});
    await new Promise(done => setTimeout(done, 350));
    return navigator.mediaDevices.getUserMedia({ audio: true });
  }
}

function micTrouble(e) {
  const inApp = /; wv\)|FBAN|FBAV|Instagram|LinkedInApp|Line\//.test(navigator.userAgent);
  if (inApp || e.name === "Missing") return "This app's built-in browser can't use the microphone. Open the page in Chrome, or write to them.";
  if (e.name === "NotAllowedError" || e.name === "SecurityError") return "The microphone is off for this site. Tap the icon beside the address, turn on Microphone, then try again.";
  if (e.name === "NotFoundError") return "No microphone was found. You can write to them instead.";
  return `Another app may be using the microphone. Close it and try again, or write to them. (${e.name})`;
}

function startable(stream) {
  const kinds = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus", ""];
  const kind = kinds.find(k => !k || MediaRecorder.isTypeSupported?.(k));
  return new MediaRecorder(stream, kind ? { mimeType: kind } : undefined);
}

$("mic").onclick = async () => {
  if (recorder) return recorder.stop();
  hush();
  const here = visit;
  $("mic").disabled = true;
  let stream;
  if (navigator.audioSession) navigator.audioSession.type = "auto";
  try { stream = await openMic(); }
  catch (e) {
    console.warn("microphone:", e);
    if (here === visit) { $("mic").disabled = false; $("status").textContent = micTrouble(e); }
    return;
  }
  if (here !== visit) return stream.getTracks().forEach(t => t.stop());
  const parts = [];
  let mine;
  try { mine = recorder = startable(stream); }
  catch (e) {
    console.warn("recording:", e);
    stream.getTracks().forEach(t => t.stop());
    $("mic").disabled = false; $("status").textContent = "This browser can't record sound. Try Chrome, or write to them instead.";
    return;
  }
  let voiceAt = 0, partAt = 0, loud = 0, quietest = 1, draft = null, drafts = 0;
  const unmeter = loudness(stream, level => {
    $("mic").style.setProperty("--mic-loud", Math.min(1, level * 9).toFixed(3));
    quietest = Math.min(level, quietest * 1.01 + 1e-5);
    loud = level > Math.max(.006, quietest * 2.5) ? loud + 1 : 0; // easily set off on purpose: a miss would lose words
    const now = performance.now();
    if (loud >= 3) voiceAt = now;
    else if (voiceAt && now - voiceAt > PAUSE && partAt - voiceAt > PAUSE / 2 && draft?.at !== voiceAt && drafts < DRAFTS) {
      drafts++;
      draft = { at: voiceAt, words: listenTo(new Blob(parts, { type: mine.mimeType })) };
      draft.words.catch(() => {}); // the whole recording is sent instead
    }
  });
  mine.ondataavailable = e => { parts.push(e.data); partAt = performance.now(); };
  mine.onstop = () => {
    clearInterval(clock); unmeter(); $("mic").style.removeProperty("--mic-loud"); stream.getTracks().forEach(t => t.stop());
    recorder = null; nameMic(); wake();
    if (here === visit) heard(new Blob(parts, { type: mine.mimeType }), draft?.at === voiceAt ? draft?.words : null);
  };
  mine.start(200);
  let left = LIMIT;
  $("status").textContent = "Listening…";
  $("mic").disabled = false; $("send").disabled = true;
  nameMic();
  clock = setInterval(() => {
    left--; if (left <= 8) $("status").textContent = `Listening… ${left}s left`;
    if (left <= 0) recorder?.stop();
  }, 1000);
};

const grow = () => {
  const t = $("text");
  $("form").classList.toggle("ready", !!t.value.trim()); // first, as it makes the box narrower
  t.style.height = "auto"; t.style.height = `${Math.min(t.scrollHeight, 132)}px`;
};
$("text").oninput = grow;
$("send").onpointerdown = e => e.preventDefault(); // keep the keyboard, and the layout, still until the tap lands
$("text").onkeydown = e => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("form").requestSubmit(); } };
$("form").onsubmit = e => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text || busy || recorder) return;
  $("text").value = ""; grow(); say(text);
  if (matchMedia("(pointer: coarse)").matches) document.activeElement.blur(); // put the phone's keyboard away, so they can be seen
};

/* A press can be seen, and on a phone that allows it, felt. */
const PRESS = ".chip, .pill, .round, .remind, .tile, .person, .line, .link, .offer button, .match, .road a, #send, #mic, #kept, .them button";
let pressed, pressedAt;
addEventListener("pointerdown", e => {
  pressed = e.target.closest?.(PRESS); if (!pressed || pressed.disabled) return;
  pressed.classList.add("pressed"); pressedAt = performance.now();
}, { passive: true });
const letGo = () => { const p = pressed; pressed = null; if (p) setTimeout(() => p.classList.remove("pressed"), Math.max(0, 130 - (performance.now() - pressedAt))); }; // a quick tap still shows
for (const end of ["pointerup", "pointercancel", "dragend"]) addEventListener(end, letGo);
addEventListener("click", e => { if (e.pointerType === "touch" && e.target.closest?.(PRESS)) navigator.vibrate?.(8); });

/* Kept on the phone like an app. The browser says when it can be installed; Safari never does, so there we explain. */
let install;
const offerInstall = on => { $("install").hidden = !on; $("books").classList.toggle("can", on); };
addEventListener("beforeinstallprompt", e => { e.preventDefault(); install = e; offerInstall(true); });
addEventListener("appinstalled", () => { install = null; offerInstall(false); });
if (navigator.standalone === false) offerInstall(true);
$("install").onclick = async () => {
  if (!install) return $("how").showModal();
  install.prompt(); await install.userChoice; install = null; offerInstall(false); // it can be asked only once
};
navigator.serviceWorker?.register("sw.js").catch(e => console.warn("offline:", e));
// The next chapters are fetched early, so that a train tunnel is no trouble.
function ahead(b, n) {
  if (b.mine || !navigator.serviceWorker?.controller || navigator.connection?.saveData) return;
  for (let k = n + 1; k <= Math.min(n + 3, b.labels.length); k++) fetch(`/api/books/${b.id}/chapters/${k}`).catch(() => {});
}

resize(0);
history.scrollRestoration = "manual";
addEventListener("hashchange", route);
route();
