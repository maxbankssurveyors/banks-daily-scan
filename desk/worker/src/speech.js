// The Speak button: turns a short recording into text with Cloudflare's own speech service (Workers AI, Whisper:
// https://developers.cloudflare.com/workers-ai/models/whisper-large-v3-turbo/). No key and no other company: the Worker
// asks through its AI binding. The free allowance is about 3.5 hours of sound a day (README, "Speak button").
// Cloudflare says it keeps neither the sound nor the words once it has answered, and trains nothing on them.
// We keep neither: nothing here saves them, and only an error's name and number are ever logged.

export const MAX_SECONDS = 55;
const RATE = 16000, BYTES_A_SECOND = RATE * 2;                     // 16 kHz, mono, 16-bit
export const MAX_WAV = MAX_SECONDS * BYTES_A_SECOND + 4096;        // the sound, and room for the WAV's headers
const MODEL = "@cf/openai/whisper-large-v3-turbo";
const WAIT_MS = 25000;

// General rural surveying words and place names that are easily misheard, as a hint. Never people or clients.
const HINT = "Rural chartered surveyor's notes: Clitheroe, Ribble Valley, Lancashire, curtilage, agricultural tie, hectares, "
  + "Red Book, Class Q, overage, wayleave, easement, SFI, silage clamp, Dutch barn.";

const AGAIN = "Your words could not be typed up. Try again.";
const USED_UP = "Today's free speaking time is used up. It starts again tomorrow. Please type this one.";

export const speechOn = (env) => typeof env.AI?.run === "function";

// Is this a WAV of 16 kHz mono 16-bit PCM with some sound in it? Walks the chunks: each step moves forward by at
// least its 8-byte header, and a chunk that says it is longer than the file is refused.
export function isSpeechWav(bytes) {
  const v = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const tag = (at) => String.fromCharCode(...bytes.subarray(at, at + 4));
  if (bytes.length < 12 || tag(0) !== "RIFF" || tag(8) !== "WAVE") return false;
  let format = false, sound = false;
  for (let at = 12; at + 8 <= bytes.length;) {
    const id = tag(at), size = v.getUint32(at + 4, true), start = at + 8;
    if (size > bytes.length - start) return false;
    if (id === "fmt ") {
      if (format || size < 16) return false;
      format = v.getUint16(start, true) === 1                    // PCM
        && v.getUint16(start + 2, true) === 1                    // mono
        && v.getUint32(start + 4, true) === RATE
        && v.getUint32(start + 8, true) === BYTES_A_SECOND
        && v.getUint16(start + 12, true) === 2                   // bytes a sample
        && v.getUint16(start + 14, true) === 16;                 // bits
      if (!format) return false;
    } else if (id === "data") {
      if (sound || !format || size === 0 || size % 2) return false;
      sound = true;
    }
    at = start + size + (size % 2);                              // chunks are padded to an even length
  }
  return sound;
}

function base64(bytes) {
  if (bytes.toBase64) return bytes.toBase64();   // on Cloudflare: far quicker, which its free plan's time limit needs
  let s = "";
  for (let at = 0; at < bytes.length; at += 0x8000) s += String.fromCharCode.apply(null, bytes.subarray(at, at + 0x8000));
  return btoa(s);
}

// The recording -> {text} ("" when nothing was heard), or {status, error} with words staff can act on.
export async function transcribe(env, wav) {
  let timer, answer;
  try {
    // vad_filter leaves out the stretches with nobody speaking, where Whisper can otherwise make words up
    const asked = env.AI.run(MODEL, { audio: base64(wav), language: "en", vad_filter: true, initial_prompt: HINT });
    const late = new Promise((_, fail) => { timer = setTimeout(() => fail(Object.assign(new Error(), { name: "TimeoutError" })), WAIT_MS); });
    answer = await Promise.race([asked, late]);
  } catch (err) {
    const code = /^\d{3,5}\b/.exec(String(err?.message))?.[0] || "";   // Cloudflare's own number, never its message
    console.error(`desk worker: speech: no answer from Workers AI (${err?.name || "Error"} ${code})`);
    if (code === "4006" || /daily free allocation/i.test(err?.message)) return { status: 429, error: USED_UP };
    return { status: 502, error: AGAIN };
  } finally { clearTimeout(timer); }
  if (typeof answer?.text !== "string") {
    console.error("desk worker: speech: the answer had no text");
    return { status: 502, error: AGAIN };
  }
  return { text: answer.text.replace(/\s+/g, " ").trim() };
}
