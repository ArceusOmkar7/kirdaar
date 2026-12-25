const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const LIMIT = 28; // seconds of recording; Saaras takes up to 30
const LANGUAGES = { en: "English", hi: "हिन्दी", mr: "मराठी", gu: "ગુજરાતી" };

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
let watcher;

async function ask(path, options) {
  let r;
  try { r = await fetch(path, options); } catch (e) {
    if (options?.signal?.aborted) throw e;
    throw new Error("Couldn't connect. Check your internet and try again.");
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

function show(id) {
  document.body.dataset.screen = id;
  const inside = book && id !== "shelf" && id !== "add";
  if (inside) document.body.dataset.book = book.mine ? "own" : book.id; else delete document.body.dataset.book;
  if (inside && book.mine) document.body.dataset.look = book.look; else delete document.body.dataset.look;
  for (const m of document.querySelectorAll("main")) m.hidden = m.id !== id;
  document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.body).getPropertyValue(id === "talk" ? "--sky" : "--paper").trim();
  for (const e of document.querySelectorAll(`#${id} [data-in]:not(.in)`)) arrivals.observe(e);
  slide();
}

document.addEventListener("click", e => {
  if (!e.target.closest(".theme")) return;
  saved.theme = saved.theme === "dark" ? "light" : "dark"; save(); theme();
});
function theme() {
  document.documentElement.dataset.theme = saved.theme;
  for (const b of document.querySelectorAll(".theme")) b.setAttribute("aria-label", saved.theme === "dark" ? "Light mode" : "Dark mode");
  const shown = document.body.dataset.screen;
  if (shown) document.querySelector("meta[name=theme-color]").content = getComputedStyle(document.body).getPropertyValue(shown === "talk" ? "--sky" : "--paper").trim();
}
theme();

/* Small movements. Nothing here is needed to use the page. */

const arrivals = new IntersectionObserver(seen => seen.forEach(e => {
  if (e.isIntersecting) { e.target.classList.add("in"); arrivals.unobserve(e.target); }
}), { rootMargin: "0px 0px -8% 0px" });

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
  drawings[name].then(svg => { box.innerHTML = svg.replace(/(id="|url\(#)/g, `$1${name}${++drawn}-`.replace(/\d+-$/, "-")); });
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

let sliding;
function slide() {
  if (sliding) return;
  sliding = requestAnimationFrame(() => {
    sliding = 0;
    if (!$("read").hidden) $("read").style.setProperty("--p", Math.min(1, scrollY / Math.max(1, $("page").offsetHeight - innerHeight * .6)));
    else for (const a of document.querySelectorAll("#home .art, #shelf .art")) {
      const r = a.getBoundingClientRect();
      if (r.bottom > 0 && r.top < innerHeight) a.style.setProperty("--p", a.id === "scene" ? Math.min(1, scrollY / r.height) : (Math.max(-1, Math.min(1, 1 - (r.top + r.height / 2) / (innerHeight / 2))) * .5).toFixed(3));
    }
  });
}
addEventListener("scroll", slide, { passive: true });

async function route() {
  const here = ++visit;
  recorder?.stop(); hush(); watcher?.disconnect();
  let [, slug, screen, number, who] = location.hash.split("/");
  if (slug === "read" || slug === "talk") return location.replace(`#/dracula/${[slug, screen, number].filter(Boolean).join("/")}`);
  const n = Number(number);
  try {
    books ??= [...await api("/api/books"), ...await owned.list()];
    for (const b of books) if (b.state && b.state.version !== NOTES) Object.assign(b, { state: null, last_talk: 0, older: true }); // worked out by an older version
    if (here !== visit) return;
    if (slug === "add") { book = null; return add(); }
    book = books.find(b => b.id === slug);
    if (!book) return shelf();
    mine = saved.books[slug] ??= { at: 1, finished: 0, places: {} };
    if (screen === "read" && n >= 1 && n <= book.labels.length) await read(n, here);
    else if (screen === "talk" && who) await meet(n, who, here);
    else await home(here);
  } catch (e) {
    if (here !== visit) return;
    $("problemText").textContent = e.message; show("problem");
  }
}

const link = (...parts) => `#/${[book.id, ...parts].join("/")}`;
const label = n => book.labels[n - 1];
const mid = n => label(n).replace(/^Chapter/, "chapter");

function shelf() {
  $("books").replaceChildren(...books.map(b => {
    const at = saved.books[b.id], started = at?.finished || at?.places[at.at];
    const a = make("a", { className: "book", href: `#/${b.id}` },
      draw(b.scene || b.id, make("div", { className: "art" })), make("strong", {}, ...steps(b.title)),
      make("small", { textContent: b.author.split(",")[0] || "Your book" }),
      ...(started ? [make("small", { className: "at", textContent: `You're at ${b.labels[at.at - 1].replace(/^Chapter/, "chapter")}` })] : []));
    a.dataset.book = b.mine ? "own" : b.id; if (b.mine) a.dataset.look = b.look;
    a.dataset.in = "";
    return a;
  }));
  const ring = document.querySelector("#shelf .ringed");
  if (!ring.querySelector("svg")) ring.append(stroke("ring", 5));
  document.querySelector("#shelf .steps").dataset.in = "";
  document.title = "Kirdaar: talk to the people in your book";
  show("shelf"); scrollTo(0, 0);
}

// The chapters, as beads on a winding road.
function road() {
  const width = 360, across = 8, gap = width / across, high = 58, ns = "http://www.w3.org/2000/svg";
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
}

async function home(here) {
  document.title = `${book.title}, Kirdaar`;
  $("title").replaceChildren(...steps(book.title));
  $("title").style.setProperty("--long", Math.max(...[...$("title").children].map((l, i) => l.textContent.trim().length + (i ? 1.6 : 0))));
  $("author").textContent = book.author ? `by ${book.author}` : "";
  $("about").textContent = book.about;
  $("note").hidden = !!book.mine; $("mineNote").hidden = !book.mine;
  if (!book.mine) $("note").textContent = `Before you start: ${book.content_note.replace(/^A (.*?): /, "").replace(/^./, c => c.toLowerCase())}`;
  $("resume").textContent = mine.finished || mine.places[mine.at] ? `Continue ${mid(mine.at)}` : "Start reading";
  $("resume").href = link("read", mine.at);
  $("finished").replaceChildren(...["nothing yet", ...book.labels].map((l, i) =>
    make("option", { value: i, textContent: l.replace(/^Chapter/, "chapter") })));
  $("finished").value = mine.finished;
  $("homePeople").replaceChildren();
  if ($("scene").dataset.of !== book.id) { $("scene").dataset.of = book.id; $("scene").innerHTML = ""; draw(book.scene || book.id, $("scene")); }
  road();
  show("home"); scrollTo(0, 0);
  if (!mine.finished) return;
  if (book.mine) { $("homePeople").replaceChildren(...found(mine.finished)); return show("home"); }
  const at = Math.min(mine.finished, book.last_talk);
  const { people } = await api(`/api/books/${book.id}/chapters/${at}`);
  if (here !== visit) return;
  $("homePeople").replaceChildren(...waiting(at, people)); show("home");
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
  async meet(n, who, language) {
    const chapters = (await this.text(book.id)).slice(0, n).map(c => c.paragraphs);
    const { cast, people, units, facts, names, prepared } = book.state;
    const drawn = Object.fromEntries(Object.entries(people).map(([k, { portrait, ...p }]) => [k, p]));
    return post("/api/own/conversations", { title: book.title, character: who, chapter: n, language, chapters, state: { cast, people: drawn, units, facts, names, prepared } });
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
  if (ready >= n) return folk.length ? waiting(n, folk) : [panel("Nobody has said enough yet", "Read on a little. People can talk once they've had a real part in the story.")];
  const many = n - ready;
  if (finding?.book === book) return [panel("Meeting the people…", "", "working")];
  const go = make("button", { className: "pill", textContent: many > 1 ? `Find the people in ${many} chapters` : "Find the people in it" });
  go.onclick = () => find(n);
  if (book.older) return [panel("Meet them again", `Kirdaar has got better at finding people since you last talked, so it would like to read ${many > 1 ? `these ${many} chapters` : "this chapter"} again.`, "", go)];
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
  if (!$("read").hidden) { $("end").replaceChildren(...found(mine.at)); show("read"); }
  else if (!$("home").hidden && mine.finished) { $("homePeople").replaceChildren(...found(mine.finished)); show("home"); }
}

/* Adding a book: choose the file, say which book it is, and that's all. */

function add() {
  document.title = "Add your own book";
  document.querySelector("#add .steps").dataset.in = "";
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
  $("addBody").replaceChildren(make("p", { className: "lead", textContent: "Read it here, then talk to the people you meet in it." }), file, pick, tell,
    make("p", { className: "soft small", textContent: "Only add books you're allowed to use. The book stays in this browser. Each chapter you finish is sent to our server and Sarvam to find its people, and isn't kept there. An app like Calibre can turn other files into EPUBs." }));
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
      list.replaceChildren(...books.map(b => {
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
  $("addBody").replaceChildren(make("p", { className: "lead", textContent: got.sure ? "Is this the book?" : "Which book is this? The file doesn't say clearly." }),
    make("p", { className: "soft small", textContent: `${got.chapters.length} chapters found.` }), form, tell, list, use);
  look();
}

$("finished").onchange = e => {
  mine.finished = +e.target.value;
  mine.at = Math.min(mine.finished + 1, book.labels.length);
  save(); route();
};

/* Reading */

const sentence = t => /[a-z]/.test(t) ? t : t.toLowerCase().replace(/(^|[\s.“(])\p{L}/gu, c => c.toUpperCase());

async function read(n, here) {
  const c = book.mine ? await owned.chapter(book, n) : await api(`/api/books/${book.id}/chapters/${n}`);
  if (here !== visit) return;
  $("readWhere").textContent = label(n);
  $("toBook").textContent = book.title; $("toBook").href = link();
  document.title = `${label(n)}, ${book.title}`;
  const open = make("div", { className: "open" }, make("h1", {}, ...label(n).split(/,? (?=chapter|\d)/).map(l => make("span", { textContent: `${l.replace(/^c/, "C")} ` }))), stroke("under", 5));
  open.dataset.in = "";
  $("page").replaceChildren(open, ...c.segments.flatMap(s =>
    [...(s.title ? [make("h2", { textContent: sentence(s.title) })] : []), ...s.paragraphs.map(p => make("p", { textContent: p }))]));
  $("page").lang = "en";
  [...$("page").querySelectorAll("p")].find(p => p.textContent.length > 120)?.classList.add("first");
  $("read").classList.toggle("nobody-here", !book.mine && !c.people.length);
  $("end").replaceChildren(...(book.mine ? found(n) : waiting(n, c.people)));
  $("prev").hidden = n === 1; $("prev").href = link("read", n - 1);
  $("next").hidden = n === book.labels.length; $("next").href = link("read", n + 1);
  mine.at = n; save();
  show("read");
  const place = mine.places[n] || 0;
  scrollTo(0, place * $("page").offsetHeight);
  // Reaching the end of the text is what finishes a chapter.
  watcher = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting || here !== visit) return;
    if (n > mine.finished) { mine.finished = n; save(); }
  });
  watcher.observe($("end").firstChild || $("next"));
}

let resting;
addEventListener("scroll", () => {
  if ($("read").hidden) return;
  clearTimeout(resting);
  const here = visit;
  resting = setTimeout(() => {
    if (here !== visit) return;
    mine.places[mine.at] = Math.min(scrollY / $("page").offsetHeight, 1); save();
  }, 200);
}, { passive: true });

function resize(by) {
  const place = scrollY / $("page").offsetHeight;
  saved.size = Math.min(1.75, Math.max(.95, saved.size + by)); save();
  document.documentElement.style.setProperty("--size", `${saved.size}rem`);
  if (by) scrollTo(0, place * $("page").offsetHeight);
}
$("smaller").onclick = () => resize(-.1);
$("bigger").onclick = () => resize(.1);

/* The people waiting at the end of a chapter */

function waiting(n, people) {
  if (!people.length) return [make("p", { className: "nobody", textContent: `For now, you can talk to people up to the end of ${mid(book.last_talk)}.` })];
  const lines = [];
  const choose = Object.entries(LANGUAGES).map(([code, label]) => {
    const input = make("input", { type: "radio", name: "language", value: code, checked: code === saved.language });
    input.onchange = () => { saved.language = code; save(); speakIn(); };
    return make("label", { className: "pick" }, input, make("span", { textContent: label, lang: code }));
  });
  const cards = people.map((p, i) => {
    const line = make("q");
    lines.push([line, p.opening]);
    const a = make("a", { className: "person", href: link("talk", n, p.id) }, draw(portrait(p.id), make("div", { className: "who" })),
      make("div", {}, line, make("span", { className: "go", textContent: `Talk to ${short(p.name)}` })));
    a.dataset.in = ""; a.style.setProperty("--wait", `${i * .12}s`);
    return a;
  });
  const speakIn = () => lines.forEach(([line, opening]) => { line.textContent = opening[saved.language]; line.lang = saved.language; });
  speakIn();
  const heading = people.length > 1 ? "They're here, if you'd like to talk" : `${short(people[0].name)} is here, if you'd like to talk`;
  return [make("div", { className: "people" }, make("h2", { textContent: heading }),
    make("fieldset", { className: "langs" }, make("legend", { className: "sr", textContent: "Language to talk in" }), ...choose), ...cards)];
}

/* Talking */

// Doodles behind the conversation: which, where (% across and down), how big, and when they start to sway.
const BITS = {
  dracula: [["bat", 80, 37, 2.6, -2], ["star", 40, 34, 1.5, -1], ["bat", 88, 60, 1.8, -4]],
  crime: [["hat", 82, 37, 2.4, -1], ["coin", 42, 34, 1.4, -2], ["soup", 87, 60, 2.2, -3]],
};

async function meet(n, who, here) {
  const language = saved.language;
  const t = book.mine ? await owned.meet(n, who, language) : await post("/api/conversations", { book: book.id, character: who, chapter: n, language });
  if (here !== visit) return;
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
  $("log").replaceChildren(); $("text").value = "";
  setBusy(false, `Ask ${short(talk.name)} anything, or tell them something they don't know.`);
  show("talk"); scrollTo(0, 0); $("who").focus();
  answer(talk.opening);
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
  const now = make("span"), ahead = make("span", { className: "ahead" });
  const said = line("them", ""); said.firstChild.append(now, ahead); said.append(again);
  const v = { url: `/api/conversations/${talk.id}`, turn: r.turn, text: r.text, now, ahead, said, fresh: true, sound: [], whole: false };
  again.onclick = () => play(v);
  reveal(v, 0);
  $("log").scrollTop = $("log").scrollHeight;
  play(v);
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
document.addEventListener("click", e => { if (e.target.closest(".person, #talk")) wake(); }, true);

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
  if (v.said === log.lastChild && log.scrollHeight - log.scrollTop - log.clientHeight < 90) log.scrollTop = log.scrollHeight;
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
  $("talk").classList.add("deep");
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
    await say(r.text);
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

$("form").onsubmit = e => {
  e.preventDefault();
  const text = $("text").value.trim();
  if (!text || busy || recorder) return;
  $("text").value = ""; say(text);
};

resize(0);
history.scrollRestoration = "manual";
addEventListener("hashchange", route);
route();
