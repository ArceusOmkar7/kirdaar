const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const LIMIT = 28; // seconds of recording; Saaras takes up to 30
const LANGUAGES = { en: "English", hi: "हिन्दी", mr: "मराठी", gu: "ગુજરાતી" };

// What this reader has done, kept in their browser only.
const saved = { at: 1, finished: 0, places: {}, language: "en", size: 1.15 };
try { Object.assign(saved, JSON.parse(localStorage.kirdaar)); } catch {}
const save = () => { try { localStorage.kirdaar = JSON.stringify(saved); } catch {} };

let book, talk, recorder, clock, busy = false;
let visit = 0; // goes up on every screen change, so late replies are ignored
let watcher;

async function api(path, options) {
  let r;
  try { r = await fetch(path, options); } catch { throw new Error("Couldn't connect. Check your internet and try again."); }
  if (!r.ok) {
    const d = await r.json().catch(() => ({}));
    throw new Error(typeof d.detail === "string" ? d.detail : "Something went wrong. Try again.");
  }
  return r.json();
}
const post = (path, body) => api(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/* Screens */

function show(id) {
  for (const m of document.querySelectorAll("main")) m.hidden = m.id !== id;
}

async function route() {
  const here = ++visit;
  recorder?.stop(); hush(); watcher?.disconnect();
  const [, screen, number, who] = location.hash.split("/");
  const n = Number(number);
  try {
    book ??= await api("/api/book");
    if (here !== visit) return;
    if (screen === "read" && n >= 1 && n <= book.chapters) await read(n, here);
    else if (screen === "talk" && who) await meet(n, who, here);
    else await home(here);
  } catch (e) {
    if (here !== visit) return;
    $("problemText").textContent = e.message; show("problem");
  }
}

async function home(here) {
  $("title").textContent = book.title;
  $("author").textContent = book.author;
  $("note").textContent = book.content_note;
  $("resume").textContent = saved.finished || saved.places[saved.at] ? `Continue chapter ${saved.at}` : "Start reading";
  $("resume").href = `#/read/${saved.at}`;
  $("finished").replaceChildren(...Array.from({ length: book.chapters + 1 }, (_, i) =>
    make("option", { value: i, textContent: i ? `chapter ${i}` : "nothing yet" })));
  $("finished").value = saved.finished;
  $("homePeople").replaceChildren();
  show("home"); scrollTo(0, 0);
  if (!saved.finished) return;
  const { people } = await api(`/api/chapters/${Math.min(saved.finished, book.last_talk)}`);
  if (here === visit) $("homePeople").replaceChildren(...waiting(Math.min(saved.finished, book.last_talk), people));
}

$("finished").onchange = e => {
  saved.finished = +e.target.value;
  saved.at = Math.min(saved.finished + 1, book.chapters);
  save(); route();
};

/* Reading */

const sentence = t => /[a-z]/.test(t) ? t : t.toLowerCase().replace(/(^|[\s.“(])\p{L}/gu, c => c.toUpperCase());

async function read(n, here) {
  const c = await api(`/api/chapters/${n}`);
  if (here !== visit) return;
  $("readWhere").textContent = `Chapter ${n}`;
  $("page").replaceChildren(make("h1", { textContent: `Chapter ${n}` }), ...c.segments.flatMap(s =>
    [make("h2", { textContent: sentence(s.title) }), ...s.paragraphs.map(p => make("p", { textContent: p }))]));
  $("page").lang = "en";
  $("end").replaceChildren(...waiting(n, c.people));
  $("prev").hidden = n === 1; $("prev").href = `#/read/${n - 1}`;
  $("next").hidden = n === book.chapters; $("next").href = `#/read/${n + 1}`;
  saved.at = n; save();
  show("read");
  const place = saved.places[n] || 0;
  scrollTo(0, place * $("page").offsetHeight);
  // Reaching the end of the text is what finishes a chapter.
  watcher = new IntersectionObserver(([e]) => {
    if (!e.isIntersecting || here !== visit) return;
    if (n > saved.finished) { saved.finished = n; save(); }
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
    saved.places[saved.at] = Math.min(scrollY / $("page").offsetHeight, 1); save();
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
  if (!people.length) return [make("p", { className: "soft people", textContent: `For now, you can talk to people up to chapter ${book.last_talk}.` })];
  const lines = [];
  const choose = Object.entries(LANGUAGES).map(([code, label]) => {
    const input = make("input", { type: "radio", name: "language", value: code, checked: code === saved.language });
    input.onchange = () => { saved.language = code; save(); speakIn(); };
    return make("label", { className: "pick" }, input, make("span", { textContent: label, lang: code }));
  });
  const cards = people.map(p => {
    const line = make("q");
    lines.push([line, p.opening]);
    return make("a", { className: "button person", href: `#/talk/${n}/${p.id}` }, line, make("span", { textContent: `Talk to ${p.name}` }));
  });
  const speakIn = () => lines.forEach(([line, opening]) => { line.textContent = opening[saved.language]; line.lang = saved.language; });
  speakIn();
  return [make("div", { className: "people" },
    make("h2", { textContent: people.length > 1 ? "They're here, if you'd like to talk" : `${people[0].name} is here, if you'd like to talk` }),
    make("fieldset", { className: "row" }, make("legend", { className: "sr", textContent: "Language to talk in" }), ...choose),
    ...cards)];
}

/* Talking */

async function meet(n, who, here) {
  const language = saved.language;
  const t = await post("/api/conversations", { character: who, chapter: n, language });
  if (here !== visit) return;
  talk = { ...t, language };
  $("who").textContent = talk.name;
  $("talkWhere").textContent = `${book.title}, end of chapter ${n}`;
  $("back").href = `#/read/${n}`; $("onward").href = `#/read/${n + 1}`;
  $("log").replaceChildren(); $("text").value = "";
  setBusy(false, "Ask them anything, or tell them something they don't know.");
  show("talk"); scrollTo(0, 0); $("who").focus();
  answer(talk.opening);
}

function setBusy(on, message = "") {
  busy = on; $("status").textContent = message;
  $("mic").disabled = $("send").disabled = on;
}

function line(kind, text) {
  const d = make("div", { className: kind }, make("p", { textContent: text, lang: talk.language }));
  $("log").append(d);
  return d;
}

function answer(r) {
  const base = `/api/conversations/${talk.id}/audio/${r.turn}`, clips = [];
  const again = make("button", { className: "link", textContent: "Hear again" });
  again.onclick = () => play(base, r.parts, clips);
  const said = line("them", r.text); said.append(again);
  if (r.turn) said.scrollIntoView({ block: "center" });
  play(base, r.parts, clips);
}

// Plays a reply sentence by sentence, fetching the next one while this one plays.
let playing = 0;
function hush() { playing++; $("player").pause(); }
async function clip(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("no audio");
  return URL.createObjectURL(await r.blob());
}
async function play(base, parts, clips) {
  hush();
  const mine = playing, player = $("player");
  const get = i => clips[i] ??= clip(`${base}/${i}`).catch(e => { delete clips[i]; throw e; });
  try {
    for (let i = 0; i < parts; i++) {
      const src = await get(i);
      if (mine !== playing) return;
      if (i + 1 < parts) get(i + 1).catch(() => {});
      player.src = src;
      await player.play();
      await new Promise(done => { player.onended = player.onpause = player.onerror = done; });
      if (mine !== playing) return;
    }
  } catch { if (mine === playing) $("status").textContent = "The voice didn't play. Tap “Hear again”."; }
}

async function say(text) {
  const here = visit;
  hush();
  line("you", text).scrollIntoView({ block: "center" });
  setBusy(true, `${talk.name} is thinking…`);
  try {
    const r = await post(`/api/conversations/${talk.id}/say`, { text });
    if (here !== visit) return;
    setBusy(false); answer(r);
  } catch (e) { if (here === visit) setBusy(false, e.message); }
}

async function heard(blob) {
  const here = visit;
  setBusy(true, "Listening back…");
  try {
    const r = await api(`/api/conversations/${talk.id}/listen`, { method: "POST", body: blob });
    if (here !== visit) return;
    if (!r.text) return setBusy(false, "I didn't catch that. Try again.");
    await say(r.text);
  } catch (e) { if (here === visit) setBusy(false, e.message); }
}

$("mic").onclick = async () => {
  if (recorder) return recorder.stop();
  hush();
  const here = visit;
  $("mic").disabled = true;
  let stream;
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch {
    if (here === visit) { $("mic").disabled = false; $("status").textContent = "The microphone is blocked. Allow it in your browser, or type instead."; }
    return;
  }
  if (here !== visit) return stream.getTracks().forEach(t => t.stop());
  const parts = [], mine = recorder = new MediaRecorder(stream);
  mine.ondataavailable = e => parts.push(e.data);
  mine.onstop = () => {
    clearInterval(clock); stream.getTracks().forEach(t => t.stop());
    recorder = null;
    $("mic").textContent = "Tap to speak"; $("mic").classList.remove("on");
    if (here === visit) heard(new Blob(parts, { type: mine.mimeType }));
  };
  mine.start();
  let left = LIMIT;
  $("status").textContent = "Listening…";
  $("mic").disabled = false; $("send").disabled = true;
  $("mic").textContent = "Tap when you're done"; $("mic").classList.add("on");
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
