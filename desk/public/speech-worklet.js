// Hands the microphone's sound to speech.js in blocks of 1024 samples (about 21 ms). It writes nothing out, so
// nothing is played back.
class SpeechTap extends AudioWorkletProcessor {
  constructor() { super(); this.block = new Float32Array(1024); this.n = 0; }
  process(inputs) {
    const ch = inputs[0]?.[0];
    if (ch) {
      for (let i = 0; i < ch.length; i++) {
        this.block[this.n++] = ch[i];
        if (this.n === this.block.length) { this.port.postMessage(this.block.slice()); this.n = 0; }
      }
    }
    return true;
  }
}
registerProcessor("speech-tap", SpeechTap);
