// Plain node test for Speak (no browser): node desk/test_speech.mjs
// The maths, the queue of clips, and the button's words reaching the right box, with a made-up page and microphone.
import { RATE, resample, encodeWav, loudness, shouldCut, clipper, joinText, place, clipQueue, speakControl, speechBusy, speechWaiting, sweepSpeech, micMessage } from "./public/speech.js";

let failed = 0;
function check(name, got, want) {
  if (got === want) console.log(`PASS ${name}`);
  else { failed++; console.log(`FAIL ${name}: got ${JSON.stringify(got)}, want ${JSON.stringify(want)}`); }
}
const tick = () => new Promise((done) => setTimeout(done, 0));
const tone = (hz, secs, rate, level = 0.5) => Float32Array.from({ length: Math.round(secs * rate) }, (_, i) => level * Math.sin((2 * Math.PI * hz * i) / rate));
const middle = (x) => loudness(x.subarray(200, x.length - 200));

// ---- to 16 kHz
check("48 kHz second -> 16000 samples", resample(tone(440, 1, 48000), 48000).length, RATE);
check("44.1 kHz second -> 16000 samples", resample(tone(440, 1, 44100), 44100).length, RATE);
check("a voice tone keeps its loudness", Math.abs(middle(resample(tone(1000, 1, 48000), 48000)) - 0.3536) < 0.01, true);
check("a tone too high for 16 kHz is taken out, not folded back", middle(resample(tone(12000, 1, 48000), 48000)) < 0.02, true);

// ---- WAV
const wav = new DataView(encodeWav(Float32Array.from([0, 1, -1, 2])));
const word = (at) => String.fromCharCode(...[0, 1, 2, 3].map((i) => wav.getUint8(at + i)));
check("RIFF WAVE data", `${word(0)} ${word(8)} ${word(36)}`, "RIFF WAVE data");
check("PCM, mono, 16 kHz, 16-bit", [wav.getUint16(20, true), wav.getUint16(22, true), wav.getUint32(24, true), wav.getUint16(34, true)].join(), "1,1,16000,16");
check("sizes", `${wav.byteLength},${wav.getUint32(4, true)},${wav.getUint32(40, true)}`, "52,44,8");
check("samples, clipped at full", [44, 46, 48, 50].map((at) => wav.getInt16(at, true)).join(), "0,32767,-32768,32767");

// ---- where to cut
check("no cut in a pause before 18 s", shouldCut(17, 1, 0.1), false);
check("cut at a pause after 18 s", shouldCut(19, 0.5, 0.1), true);
check("no cut mid-word after 18 s", shouldCut(19, 0, 0.1), false);
check("forced so as not to pass 28 s", shouldCut(27.95, 0, 0.1), true);
const second = (level) => Float32Array.from({ length: 100 }, (_, i) => (i % 2 ? level : -level));   // 100 samples a second keeps these quick
function run(plan) {
  const c = clipper(100), clips = [];
  let stoppedAt = 0, t = 0;
  for (const [secs, level] of plan) for (let i = 0; i < secs; i++) { const r = c.push(second(level)); t++; if (r.clip) clips.push(r.clip.length / 100); if (r.stop) stoppedAt ||= t; }
  const last = c.finish();
  if (last) clips.push(last.length / 100);
  return { clips: clips.join(), stoppedAt };
}
check("70 s of talk -> 28, 28, 14", run([[70, 0.3]]).clips, "28,28,14");
check("cut at the pause at 20 s", run([[20, 0.3], [1, 0], [10, 0.3]]).clips, "21,10");
check("silence alone is not sent", run([[30, 0]]).clips, "");
check("quiet speech is still sent", run([[3, 0.006]]).clips, "3");
check("stops after 60 s of silence", run([[5, 0.3], [70, 0]]).stoppedAt, 65);
check("talk resets the 60 s", run([[50, 0], [1, 0.3], [50, 0]]).stoppedAt, 0);
check("says it was silence", clipper(100).push(new Float32Array(6000)).stop, "silence");
check("hard stop at 10 minutes", run([[700, 0.3]]).stoppedAt, 600);
{
  // the best of five, so a busy machine cannot fail it by chance
  const long = new Float32Array(48000 * 28).fill(0.1);
  let best = Infinity;
  for (let i = 0; i < 5 && best >= 1000; i++) { const from = performance.now(); resample(long, 48000); best = Math.min(best, performance.now() - from); }
  check("a 28 s clip does not freeze the page", best < 1000, true);
}

// ---- after what is there
check("into an empty box", joinText("", " Roof replaced. ").value, "Roof replaced.");
check("after what is there, with a space", joinText("Barn.", "Roof replaced.").value, "Barn. Roof replaced.");
check("after a new line, no space", joinText("Barn.\n", "Roof.").value, "Barn.\nRoof.");
check("nothing heard leaves it alone", joinText("Barn. ", "").value, "Barn. ");
check("what fits goes in", JSON.stringify(joinText("abc", "defgh", 6)), '{"value":"abc de","cut":true}');
check("a full box is not altered", JSON.stringify(joinText("abcdef", "g", 4)), '{"value":"abcdef","cut":true}');
check("no limit (-1)", joinText("a", "b", -1).cut, false);
const fakeBox = (value, maxLength = -1) => ({ value, maxLength, selectionStart: value.length, selectionEnd: value.length, inputs: 0, isConnected: true, disabled: false, dispatchEvent(e) { if (e.type === "input") this.inputs++; } });
const limited = fakeBox("x".repeat(195), 200);
check("place says when cut", place(limited, "more words"), true);
check("place stops at the limit", limited.value.length, 200);
check("place goes through input", limited.inputs, 1);
check("blocked microphone", micMessage({ name: "NotAllowedError" }), "The microphone is blocked. Allow it for this site in your browser, then press Speak again.");

// ---- the queue
{
  const sent = [], got = [];
  let online = true, release;
  const q = clipQueue({ send: async (x) => { sent.push(x); if (x === 1) await new Promise((r) => (release = r)); if (!online) throw new Error("The connection was lost."); return `w${x}`; }, deliver: (w) => got.push(w) });
  q.add(1); q.add(2); q.add(3);
  await tick();
  check("one at a time", sent.join(), "1");
  release(); await tick();
  check("in the order spoken", got.join(), "w1,w2,w3");
  online = false; q.add(4); q.add(5); await tick();
  check("a failure is said", q.error, "The connection was lost.");
  check("nothing behind it is sent or lost", `${sent.slice(3).join()}/${q.pending}`, "4/2");
  online = true; q.retry(); await tick();
  check("try again sends them in order", got.join(), "w1,w2,w3,w4,w5");
  check("then nothing left", `${q.pending}${q.error}`, "0");
  online = false; q.add(6); await tick(); q.drop(); await tick();
  check("leaving one out clears it", `${q.pending}${q.error}`, "0");
}

// ---- the button, on a made-up page with a made-up microphone
const node = () => ({
  isConnected: true, hidden: false, kids: [], textContent: "", append(...k) { this.kids.push(...k); }, setAttribute() {}, addEventListener() {},
  contains(x) { return this.kids.includes(x); }, closest() { return null; }, getClientRects() { return this.isConnected ? [1] : []; },
});
globalThis.document = { createElement: node };
let port, ctx, stopped = 0, closed = 0;
Object.defineProperty(globalThis, "navigator", { configurable: true, value: { mediaDevices: { getUserMedia: async () => {
  const track = { stop: () => stopped++ };
  return { getTracks: () => [track], getAudioTracks: () => [track] };
} } } });
globalThis.AudioContext = class { sampleRate = RATE; state = "running"; audioWorklet = { addModule: async () => {} }; constructor() { ctx = this; } async resume() {} async close() { closed++; } createMediaStreamSource() { return { connect() {} }; } };
globalThis.AudioWorkletNode = class { constructor() { this.port = port = {}; } connect() {} };
const page = (value) => Object.assign(fakeBox(value), { hidden: false, closest() { return this.hidden ? {} : null; } });

let words = "Roof replaced in 2019.", offline = false;
const waiting = [], toasts = [];
const send = () => new Promise((ok, no) => waiting.push(() => (offline ? no(new Error("The connection was lost.")) : ok(words))));
const answerAll = async () => { while (waiting.length) { waiting.shift()(); await tick(); } };
async function control(box, key = "rep|q:a") {
  const c = { busy: [] };
  c.wrap = speakControl({ key, box, send, on: true, label: `"${key}"`, toast: (m) => toasts.push(m), busyChange: (b) => c.busy.push(b) });
  await tick();
  [c.btn, c.status, c.fail] = c.wrap.kids;
  c.gone = () => { c.wrap.isConnected = box.isConnected = false; };
  return c;
}
const block = () => port.onmessage({ data: tone(200, 1, RATE, 0.3) });
const talk = async () => { await tick(); block(); };

const off = speakControl({ key: "rep|q:off", box: page(""), send, on: false });
await tick();
check("no button when the board cannot do speech", off.kids.length, 0);

const box = page("Typed first.");
const a = await control(box);
a.btn.onclick();
check("starting until sound arrives", a.status.textContent, "Starting…");
await talk();
check("then listening", a.status.textContent.startsWith("Listening"), true);
check("recording: waiting for words", !!speechBusy("rep|") && a.busy.at(-1), true);
a.btn.onclick();
check("mic and audio closed on Stop", `${stopped},${closed}`, "1,1");
check("button says typing up", a.btn.innerHTML.includes("Typing up"), true);
box.value = "Typed first. And edited.";
await answerAll();
check("added to what is there now", box.value, "Typed first. And edited. Roof replaced in 2019.");
check("then free again", speechBusy("rep|") || a.busy.at(-1), false);

// a second press while starting cancels
a.btn.onclick(); a.btn.onclick(); await tick(); await tick();
check("cancel while starting: all closed, nothing said", `${stopped},${closed},${waiting.length},${a.status.textContent}`, "2,2,0,");

// the page is redrawn mid-recording: it carries on in the new box
const b1 = page("Kept."), b = await control(b1);
b.btn.onclick(); await talk();
b.gone(); sweepSpeech();
const b2 = page("Kept."), c = await control(b2);
await tick(); block();
check("a redraw does not stop the recording", stopped, 2);
check("the new button is the Stop button", c.btn.innerHTML.includes("Stop"), true);
c.btn.onclick(); await answerAll();
check("words reach the box that replaced it", `${b2.value}|${b1.value}`, "Kept. Roof replaced in 2019.|Kept.");

// the box really goes: stop, say so, hold the words until it is drawn again
c.btn.onclick(); await talk();
toasts.length = 0; c.gone(); sweepSpeech(); await tick();
check("gone box stops the microphone", stopped, 4);
check("and says so", toasts.some((m) => m.startsWith("Speak stopped")), true);
await answerAll();
check("held while there is no box, and named", speechBusy("rep|"), '"rep|q:a"');
check("the toast names it", toasts.some((m) => m.includes('"rep|q:a"')), true);
const b3 = page(""), d = await control(b3);
await tick();
check("put in when the box is drawn again", `${b3.value}|${speechWaiting("rep|q:a")}`, "Roof replaced in 2019.|false");

// a box on a hidden page is an old copy of the pack: not written to
d.btn.onclick(); await talk(); d.btn.onclick();
b3.value = ""; b3.hidden = true;
await answerAll();
check("not written into a hidden page", `${b3.value}|${speechWaiting("rep|q:a")}`, "|true");
await control(page(""));
await tick();

// a clip that fails is kept, said, and tried again
const b4 = page(""), f = await control(b4, "rep|q:f");
offline = true;
f.btn.onclick(); await talk(); f.btn.onclick();
await answerAll();
check("the failure is shown", `${f.fail.hidden}|${f.status.textContent}`, "false|The connection was lost. Your words are kept.");
check("Save stays held", f.busy.at(-1), true);
offline = false; f.fail.kids[0].onclick(); await tick(); await answerAll();
check("Try again puts the words in", `${b4.value}|${f.fail.hidden}|${f.busy.at(-1)}`, "Roof replaced in 2019.|true|false");

// no words came back
words = "";
f.btn.onclick(); await talk(); f.btn.onclick(); await answerAll();
check("no words is said", f.status.textContent, "No words were heard. Press Speak to try again.");
words = "Roof replaced in 2019.";

// the sound is interrupted
f.btn.onclick(); await talk();
ctx.state = "interrupted"; ctx.onstatechange(); await answerAll();
check("interrupted sound stops and says", f.status.textContent, "The microphone stopped. Press Speak to carry on.");

// one recording at a time
const g = await control(page(""), "rep|q:g"), h = await control(page(""), "rep|q:h");
g.btn.onclick(); await talk();
const before = stopped;
h.btn.onclick();
check("starting one stops the other", stopped - before, 1);
h.btn.onclick(); await tick(); await answerAll();

if (failed) { console.log(`${failed} failed`); process.exit(1); }
console.log("All passed");
