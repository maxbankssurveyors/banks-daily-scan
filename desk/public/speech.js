// Speak into a typed box: records the microphone, sends it to the board in clips of 28 seconds at most (as WAV,
// 16 kHz mono 16-bit), and adds the words after whatever is in the box, in the order spoken. It never saves an answer
// as final, ticks one or moves on: words go in through the box's own "input" event, as typing does.
//
// speakControl({ key, label, box, send, on, toast, busyChange, small }) -> the button and its status line.
//   key   names the answer, not the box: the page is redrawn often, and a recording or words still being typed up
//         follow the key to the box that replaces this one. With no box on the page they are held until there is one
//         (never written to the saved answer from here: this page's copy of the pack may be old by then).
//   label what to call it in messages
//   send  (wavBlob) -> promise of the words. on: promise of whether the board can do speech.

import { icon } from "./icons.js";

export const RATE = 16000;
export const MAX_CLIP = 28, CUT_FROM = 18, PAUSE = 0.35, SILENCE_STOP = 60, MAX_TOTAL = 600;   // seconds
export const SIGNED_OUT = "You have been signed out. Sign in on another tab, then press Try again.";
export const QUIET = 0.008, HUSH = 0.003;   // loudness (RMS): below QUIET is a pause; never above HUSH is pure silence

// ---------------- the maths ----------------
// To 16 kHz, through a windowed-sinc low-pass so that nothing above what 16 kHz can carry folds back as noise.
// The weights repeat every few samples, so they are worked out once (working them out for each froze the page).
const gcd = (a, b) => (b ? gcd(b, a % b) : a);
export function resample(input, from, to = RATE) {
  from = Math.round(from);
  if (from === to) return Float32Array.from(input);
  const cut = Math.min(1, to / from) * 0.95, half = 12 / cut, reach = Math.floor(half) + 1;
  const g = gcd(from, to), step = from / g, phases = to / g;
  const table = Array.from({ length: phases }, (_, p) => {
    const part = ((p * step) % phases) / phases, w = new Float32Array(2 * reach + 1);
    for (let k = -reach; k <= reach; k++) {
      const d = k - part, x = d * cut * Math.PI;
      if (Math.abs(d) <= half) w[k + reach] = (x ? Math.sin(x) / x : 1) * (0.5 + 0.5 * Math.cos((Math.PI * d) / half));
    }
    return w;
  });
  const out = new Float32Array(Math.floor((input.length * to) / from));
  for (let i = 0; i < out.length; i++) {
    const w = table[i % phases], start = Math.floor((i * step) / phases) - reach;
    let sum = 0, weight = 0;
    for (let k = Math.max(0, -start), end = Math.min(w.length, input.length - start); k < end; k++) { sum += input[start + k] * w[k]; weight += w[k]; }
    out[i] = weight ? sum / weight : 0;
  }
  return out;
}

export function encodeWav(samples, rate = RATE) {
  const bytes = new ArrayBuffer(44 + samples.length * 2), v = new DataView(bytes);
  const text = (at, s) => { for (let i = 0; i < s.length; i++) v.setUint8(at + i, s.charCodeAt(i)); };
  text(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVE");
  text(12, "fmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true);
  text(36, "data"); v.setUint32(40, samples.length * 2, true);
  for (let i = 0; i < samples.length; i++) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(44 + i * 2, Math.round(s < 0 ? s * 0x8000 : s * 0x7fff), true);
  }
  return bytes;
}

export function loudness(block) {
  let sum = 0;
  for (const s of block) sum += s * s;
  return block.length ? Math.sqrt(sum / block.length) : 0;
}

// cut before the next block? From 18 s at the next pause; always before 28 s would be passed
export const shouldCut = (clip, quiet, next) => clip + next > MAX_CLIP || (clip >= CUT_FROM && quiet >= PAUSE);

// blocks of sound in, clips out. push(block) -> { clip, stop }: a finished clip (or null), and why to stop now
// ("silence": nothing said for a minute; "long": 10 minutes; else ""). finish() -> what is left. A clip of pure silence comes out as null.
export function clipper(rate) {
  let blocks = [], length = 0, total = 0, peak = 0, quiet = 0, silent = 0;
  const take = () => {
    let clip = null;
    if (length && peak >= HUSH) {
      clip = new Float32Array(length);
      let at = 0;
      for (const b of blocks) { clip.set(b, at); at += b.length; }
    }
    blocks = []; length = 0; peak = 0;
    return clip;
  };
  return {
    push(block) {
      const secs = block.length / rate, level = loudness(block);
      let clip = null;
      if (shouldCut(length / rate, quiet, secs)) clip = take();
      blocks.push(block); length += block.length; peak = Math.max(peak, level);
      quiet = level < QUIET ? quiet + secs : 0;
      silent = level < QUIET ? silent + secs : 0;
      total += block.length;
      return { clip, stop: silent >= SILENCE_STOP ? "silence" : total >= MAX_TOTAL * rate ? "long" : "" };
    },
    finish: take,
  };
}

// spoken words after what is there, within the box's limit (-1 or 0: none). cut: not all of it fitted
export function joinText(there, spoken, max = -1) {
  const words = String(spoken || "").trim();
  if (!words) return { value: there, cut: false };
  const all = there && !/\s$/.test(there) ? `${there} ${words}` : there + words;
  if (!(max > 0) || all.length <= max) return { value: all, cut: false };
  if (there.length >= max) return { value: there, cut: true };
  return { value: all.slice(0, max).replace(/[\uD800-\uDBFF]$/, ""), cut: true };
}

// into a box, through its own input event. The cursor stays where it was. -> whether it was cut short
export function place(box, words) {
  const was = box.value, at = [box.selectionStart, box.selectionEnd];
  const { value, cut } = joinText(was, words, box.maxLength);
  if (value !== was) {
    box.value = value;
    if (at[0] != null && at[0] < was.length) box.setSelectionRange?.(at[0], at[1]);
    box.dispatchEvent(new Event("input", { bubbles: true }));
  }
  return cut;
}

// clips are typed up one at a time, in order. One that fails stays at the front, with those behind it, until
// retry() (or drop(), when the person chooses to leave it out)
export function clipQueue({ send, deliver, changed = () => {} }) {
  const items = [];
  let running = false, error = "";
  const pump = async () => {
    if (running || error) return;
    running = true;
    while (items.length && !error) {
      let words;
      try { words = await send(items[0]); }
      catch (err) { error = err?.message || "That could not be typed up."; break; }
      items.shift();
      if (words) deliver(words);
      changed();
    }
    running = false;
    changed();
  };
  return {
    add(item) { items.push(item); changed(); return pump(); },
    retry() { error = ""; changed(); return pump(); },
    drop() { items.shift(); error = ""; changed(); return pump(); },
    get pending() { return items.length; },
    get error() { return error; },
  };
}

// ---------------- the microphone ----------------
export const supported = () => !!(globalThis.navigator?.mediaDevices?.getUserMedia && globalThis.AudioWorkletNode);

export function micMessage(err) {
  if (err?.name === "NotAllowedError" || err?.name === "SecurityError") return "The microphone is blocked. Allow it for this site in your browser, then press Speak again.";
  if (err?.name === "NotFoundError" || err?.name === "OverconstrainedError") return "No microphone was found. Plug one in, then press Speak again.";
  return "The microphone could not be started. Close anything else using it, then press Speak again.";
}

const MIC_STOPPED = "The microphone stopped. Press Speak to carry on.";
const GONE = "Speak stopped: the box it was typing into is no longer on the page.";
const STOPS = { silence: "Speak stopped after a minute of silence.", long: "Speak stopped after 10 minutes. Press Speak to carry on." };
const NO_WORDS = "No words were heard. Press Speak to try again.";

// onClip(samples, rate) for each clip as it is cut; onReady() when sound first arrives; onEnd(message, ready) once,
// however it ends. alive() false: stop. -> { stop() }. Every way out stops the mic and closes the AudioContext.
export function record({ onClip, onReady, onEnd, alive = () => true }) {
  let stream = null, ctx = null, node = null, cuts = null, over = false, ready = false;
  const out = (clip) => { if (clip) onClip(clip, ctx.sampleRate); };
  const stop = (message = "") => {
    if (over) return;
    over = true;
    try {
      if (node) node.port.onmessage = null;
      out(cuts?.finish());
    } finally {
      stream?.getTracks().forEach((t) => t.stop());
      ctx?.close().catch(() => {});
      onEnd(message, ready);
    }
  };
  (async () => {
    try {
      ctx = new AudioContext();   // made at once, while the press still counts as the person's own
      const got = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true } });
      if (over) return got.getTracks().forEach((t) => t.stop());
      stream = got;
      await ctx.audioWorklet.addModule(new URL("./speech-worklet.js", import.meta.url));
      await ctx.resume();
      if (over) return;
      if (!alive()) return stop(GONE);
      node = new AudioWorkletNode(ctx, "speech-tap");
      cuts = clipper(ctx.sampleRate);
      node.port.onmessage = (e) => {
        if (!alive()) return stop(GONE);
        if (!ready) { ready = true; onReady?.(); }
        const { clip, stop: why } = cuts.push(e.data);
        out(clip);
        if (why) stop(STOPS[why]);
      };
      ctx.createMediaStreamSource(stream).connect(node);
      node.connect(ctx.destination);
      stream.getAudioTracks()[0].onended = () => stop(MIC_STOPPED);
      ctx.onstatechange = () => { if (ctx.state !== "running") stop(MIC_STOPPED); };   // a phone call and the like
    } catch (err) {
      stop(micMessage(err));
    }
  })();
  return { stop };
}

// ---------------- the button ----------------
const jobs = new Map();   // key -> what is being said or typed up for that answer; it outlives a redraw
let recording = null;     // the one job recording now

const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
// on the page and showing: not replaced, on a hidden page or inside a closed "More"
const there = (node) => node.isConnected && !node.closest?.("details:not([open])") && node.getClientRects().length > 0;
const busy = (job) => !!(job.rec || job.queue.pending || job.held);

// is there still something spoken for this answer that is not in its box yet?
export const speechWaiting = (key) => !!jobs.get(key) && busy(jobs.get(key));
// the name of the first answer under this prefix with words still to come, or ""
export const speechBusy = (prefix) => [...jobs].find(([k, job]) => k.startsWith(prefix) && busy(job))?.[1].label || "";

// after a redraw, once the new buttons are built: a recording whose box has really gone stops (and is still typed up)
export function sweepSpeech() {
  setTimeout(() => { if (recording && !there(recording.view.wrap)) recording.rec.stop(GONE); });
}

function jobFor(key, send) {
  if (jobs.has(key)) return jobs.get(key);
  const job = { key, label: "", rec: null, ready: false, view: null, held: "", heard: false, check: false, note: "" };
  job.queue = clipQueue({
    send,
    deliver: (words) => deliver(job, words),
    changed: () => {
      if (job.queue.error && job.view && !there(job.view.wrap)) job.view.toast?.(`What you said for ${job.label} is not typed up yet. Go back to it and press Try again.`);
      paint(job);
    },
  });
  jobs.set(key, job);
  return job;
}

function deliver(job, words) {
  const { box, toast } = job.view, all = job.held ? `${job.held} ${words}` : words;
  job.held = ""; job.heard = true;
  // a box on a hidden page belongs to a copy of the pack that may be old by now, so it is not written to
  if (box.isConnected && !box.disabled && !box.closest?.("[hidden]")) {
    if (place(box, all)) note(job, `Only part of that fitted: this box holds ${box.maxLength} characters.`);
  } else {
    job.held = all;
    toast?.(`What you said for ${job.label} is kept. Open that box to see it.`);
  }
}

function note(job, text) {
  job.note = text;
  if (!there(job.view.wrap)) job.view.toast?.(text);
}

function paint(job) {
  const v = job.view;
  if (!v) return;
  const rec = !!job.rec, pending = job.queue.pending, failed = job.queue.error;
  if (job.check && !rec && !pending) {   // a whole recording typed up
    job.check = false;
    if (!job.heard) note(job, [job.note, NO_WORDS].filter(Boolean).join(" "));
  }
  const typing = !rec && !!pending && !failed;
  const shown = rec ? (job.ready ? "live" : "starting") : typing ? "typing" : "speak";
  if (v.shown !== shown) {
    v.shown = shown;
    v.btn.innerHTML = rec ? `${job.ready ? `<span class="speak-dot" aria-hidden="true"></span>` : ""}${icon("stop")}<span>Stop</span>`
      : typing ? "<span>Typing up…</span>" : `${icon("microphone")}<span>Speak</span>`;
  }
  v.btn.disabled = !rec && !!pending;
  v.btn.setAttribute("aria-pressed", rec);
  const text = failed ? `${failed} Your words are kept.`
    : rec ? (!job.ready ? "Starting…" : pending ? "Listening. Typing up…" : "Listening…")
      : typing ? "Typing up what you said…" : job.note;
  if (v.status.textContent !== text) v.status.textContent = text;
  v.status.className = "speak-status" + (failed || (!rec && !typing && job.note) ? " is-error" : typing ? " sr" : "");
  v.fail.hidden = !failed;
  v.busyChange?.(busy(job));
}

function toggle(job) {
  if (job.rec) return job.rec.stop();
  recording?.rec.stop();   // one recording at a time across the page
  Object.assign(job, { note: "", heard: false, check: false, ready: false });
  let ended = false;
  const rec = record({
    alive: () => there(job.view.wrap),   // the button for this answer as it is drawn now
    onClip: (samples, rate) => job.queue.add(new Blob([encodeWav(resample(samples, rate))], { type: "audio/wav" })),
    onReady: () => { job.ready = true; paint(job); },
    onEnd: (message, ready) => {
      ended = true;
      job.rec = null; job.check = ready;
      if (recording === job) recording = null;
      if (message) note(job, message);
      paint(job);
    },
  });
  if (!ended) { job.rec = rec; recording = job; }
  paint(job);
}

export function speakControl({ key, label = "a box", box, send, on, toast, busyChange, small = false }) {
  const wrap = el("div", "speak" + (small ? " speak-small" : ""));
  wrap.hidden = true;
  const build = () => {
    const job = jobFor(key, send);
    job.label = label;
    const btn = el("button", `btn speak-btn${small ? " btn-quiet btn-small" : ""}`); btn.type = "button";
    // a press must not move the focus out of the box: leaving an edited box redraws the list under the pointer
    btn.addEventListener("mousedown", (e) => e.preventDefault());
    btn.onclick = () => toggle(job);
    const status = el("span", "speak-status sr"); status.setAttribute("role", "status"); status.setAttribute("aria-live", "polite");
    const fail = el("span", "speak-fail"); fail.hidden = true;
    const again = el("button", "btn btn-small", "Try again"); again.type = "button";
    again.onclick = () => job.queue.retry();
    const leave = el("button", "btn btn-quiet btn-small", "Leave it out"); leave.type = "button";
    leave.onclick = () => { job.check = false; job.queue.drop(); };
    fail.append(again, leave);
    wrap.append(btn, status, fail);
    wrap.hidden = false;
    job.view = { wrap, box, toast, busyChange, btn, status, fail };
    paint(job);
    // words that arrived while there was no box for them go in now that there is one
    if (job.held) queueMicrotask(() => { if (job.held && box.isConnected) { deliver(job, ""); paint(job); } });
  };
  if (supported()) Promise.resolve(on).then((yes) => { if (yes) build(); }, () => {});
  return wrap;
}

if (typeof window !== "undefined") {
  addEventListener("pagehide", () => recording?.rec.stop());
  addEventListener("hashchange", () => setTimeout(sweepSpeech));
  // words not yet typed up live only in this page: the browser asks before it is closed or left
  addEventListener("beforeunload", (e) => { if (speechBusy("")) e.preventDefault(); });
}
