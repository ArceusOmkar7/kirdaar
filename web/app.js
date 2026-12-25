const $ = id => document.getElementById(id);
const make = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids); return e; };
const LIMIT = 28; // seconds of recording; Saaras takes up to 30
const LANGUAGES = { en: "English", hi: "हिन्दी", mr: "मराठी", gu: "ગુજરાતી" };

// What this reader has done, kept in their browser only.
const saved = { books: {}, language: "en", size: 1.15 };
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
  for (const m of document.querySelectorAll("main")) m.hidden = m.id !== id;
}

async function route() {
  const here = ++visit;
  recorder?.stop(); hush(); watcher?.disconnect();
  let [, slug, screen, number, who] = location.hash.split("/");
  if (slug === "read" || slug === "talk") return location.replace(`#/dracula/${[slug, screen, number].filter(Boolean).join("/")}`);
  const n = Number(number);
  try {
    books ??= await api("/api/books");
    if (here !== visit) return;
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
    const at = saved.books[b.id];
    return make("a", { className: "button book", href: `#/${b.id}` },
      make("strong", { textContent: b.title }), make("span", { textContent: b.author }),
      make("span", { className: "soft", textContent: at?.finished || at?.places[at.at] ? `You're at ${b.labels[at.at - 1].replace(/^Chapter/, "chapter")}` : b.about }));
  }));
  show("shelf"); scrollTo(0, 0);
}

async function home(here) {
  $("title").textContent = book.title;
  $("author").textContent = book.author;
  $("about").textContent = book.about;
  $("note").textContent = book.content_note;
  $("resume").textContent = mine.finished || mine.places[mine.at] ? `Continue ${mid(mine.at)}` : "Start reading";
  $("resume").href = link("read", mine.at);
  $("finished").replaceChildren(...["nothing yet", ...book.labels].map((l, i) =>
    make("option", { value: i, textContent: l.replace(/^Chapter/, "chapter") })));
  $("finished").value = mine.finished;
  $("homePeople").replaceChildren();
  show("home"); scrollTo(0, 0);
  if (!mine.finished) return;
  const { people } = await api(`/api/books/${book.id}/chapters/${Math.min(mine.finished, book.last_talk)}`);
  if (here === visit) $("homePeople").replaceChildren(...waiting(Math.min(mine.finished, book.last_talk), people));
}

$("finished").onchange = e => {
  mine.finished = +e.target.value;
  mine.at = Math.min(mine.finished + 1, book.labels.length);
  save(); route();
};

/* Reading */

const sentence = t => /[a-z]/.test(t) ? t : t.toLowerCase().replace(/(^|[\s.“(])\p{L}/gu, c => c.toUpperCase());

async function read(n, here) {
  const c = await api(`/api/books/${book.id}/chapters/${n}`);
  if (here !== visit) return;
  $("readWhere").textContent = label(n);
  $("toBook").textContent = book.title; $("toBook").href = link();
  $("page").replaceChildren(make("h1", { textContent: label(n) }), ...c.segments.flatMap(s =>
    [...(s.title ? [make("h2", { textContent: sentence(s.title) })] : []), ...s.paragraphs.map(p => make("p", { textContent: p }))]));
  $("page").lang = "en";
  $("end").replaceChildren(...waiting(n, c.people));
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
  if (!people.length) return [make("p", { className: "soft people", textContent: `For now, you can talk to people up to the end of ${mid(book.last_talk)}.` })];
  const lines = [];
  const choose = Object.entries(LANGUAGES).map(([code, label]) => {
    const input = make("input", { type: "radio", name: "language", value: code, checked: code === saved.language });
    input.onchange = () => { saved.language = code; save(); speakIn(); };
    return make("label", { className: "pick" }, input, make("span", { textContent: label, lang: code }));
  });
  const cards = people.map(p => {
    const line = make("q");
    lines.push([line, p.opening]);
    return make("a", { className: "button person", href: link("talk", n, p.id) }, line, make("span", { textContent: `Talk to ${p.name}` }));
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
  const t = await post("/api/conversations", { book: book.id, character: who, chapter: n, language });
  if (here !== visit) return;
  talk = { ...t, language };
  $("who").textContent = talk.name;
  $("talkWhere").textContent = `${book.title}, end of ${mid(n)}`;
  $("back").href = link("read", n); $("onward").href = link("read", n + 1);
  $("log").replaceChildren(); $("text").value = "";
  setBusy(false, "Ask them anything, or tell them something they don't know.");
  show("talk"); scrollTo(0, 0); $("who").focus();
  answer(talk.opening);
}

function setBusy(on, message = "") {
  busy = on; $("status").textContent = message;
  $("mic").disabled = $("send").disabled = on;
}

function nameMic() {
  $("mic").textContent = recorder ? "Tap when you're done" : speaking ? "Tap to interrupt" : "Tap to speak";
  $("mic").classList.toggle("on", !!recorder);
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
  if (r.turn) said.scrollIntoView({ block: "center" });
  play(v);
}

/* The voice. The server sends one continuous take as raw samples, which are
   queued end to end as they arrive. The words appear as they are spoken. */

const RATE = 24000;
const PACE = 14.5; // characters a second, until the real length is known
let sound, speaking = null, stalls = 0;

// Browsers allow sound only after a tap, so this runs on taps.
function wake() {
  const Context = window.AudioContext || window.webkitAudioContext;
  if (!Context || !window.ReadableStream) return;
  sound ??= new Context({ sampleRate: RATE });
  if (navigator.audioSession && !recorder) navigator.audioSession.type = "playback"; // iPhone: play even when the ringer is off
  if (sound.state !== "running") sound.resume().catch(() => {});
}
document.addEventListener("click", e => { if (e.target.closest(".person, #talk")) wake(); }, true);

function reveal(v, count) {
  if (count < v.text.length) count = v.text.lastIndexOf(" ", count) + 1; // whole words only
  v.shown = count;
  v.now.textContent = v.text.slice(0, count); v.ahead.textContent = v.text.slice(count);
}

const played = v => v.begun ? Math.max(0, Math.min(sound.currentTime - v.begun, v.queued)) : 0;
const sounding = () => !!speaking && (speaking.begun ? played(speaking) > 0 : !$("player").paused && $("player").currentTime > 0);

function queue(v, samples) {
  const buffer = sound.createBuffer(1, samples.length, RATE), out = buffer.getChannelData(0);
  for (let i = 0; i < samples.length; i++) out[i] = samples[i] / 32768;
  const source = sound.createBufferSource();
  source.buffer = buffer; source.connect(sound.destination);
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
  line("you", text).scrollIntoView({ block: "center" });
  setBusy(true, `${talk.name} is thinking…`);
  try {
    const r = await post(`/api/conversations/${talk.id}/say`, { text, heard: talk.heard });
    if (here !== visit) return;
    talk.heard = undefined;
    setBusy(false); answer(r);
  } catch (e) { if (here === visit) setBusy(false, e.message); }
}

/* Listening. The reader usually stops talking a moment before tapping the button. So at
   each pause what has been said so far is sent off, and if nothing more was said by the
   tap, the words are already there. Otherwise the whole recording is sent. */

const listenTo = blob => api(`/api/conversations/${talk.id}/listen`, { method: "POST", body: blob });
const PAUSE = 400, DRAFTS = 4; // milliseconds of quiet; most early tries in one recording

async function heard(blob, early) {
  const here = visit;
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

$("mic").onclick = async () => {
  if (recorder) return recorder.stop();
  hush();
  const here = visit;
  $("mic").disabled = true;
  let stream;
  if (navigator.audioSession) navigator.audioSession.type = "auto";
  try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); }
  catch {
    if (here === visit) { $("mic").disabled = false; $("status").textContent = "The microphone is blocked. Allow it in your browser, or type instead."; }
    return;
  }
  if (here !== visit) return stream.getTracks().forEach(t => t.stop());
  const parts = [], mine = recorder = new MediaRecorder(stream);
  let voiceAt = 0, partAt = 0, loud = 0, quietest = 1, draft = null, drafts = 0;
  const unmeter = loudness(stream, level => {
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
    clearInterval(clock); unmeter(); stream.getTracks().forEach(t => t.stop());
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
