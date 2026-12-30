/* AudioWorklet processor: downsamples mic stream to 16kHz mono Int16 PCM + RMS level */
class PCM16DownsamplerProcessor extends AudioWorkletProcessor {
  constructor() {
    super();
    this.targetRate = 16000;
    this.buffer = [];
    this.chunkSamples = 1600; // 100ms chunks at 16kHz
    this.ratio = sampleRate / this.targetRate;
    this.phase = 0;
  }

  process(inputs) {
    const input = inputs[0];
    if (!input || !input[0] || input[0].length === 0) return true;
    const channel = input[0];

    let sumSq = 0;
    for (let i = 0; i < channel.length; i++) {
      sumSq += channel[i] * channel[i];
    }
    const rms = Math.sqrt(sumSq / channel.length);

    let idx = this.phase;
    while (idx < channel.length) {
      const s = Math.max(-1, Math.min(1, channel[Math.floor(idx)]));
      this.buffer.push(s < 0 ? Math.round(s * 0x8000) : Math.round(s * 0x7fff));
      idx += this.ratio;
    }
    this.phase = idx - channel.length;

    if (this.buffer.length >= this.chunkSamples) {
      const int16 = new Int16Array(this.buffer.splice(0, this.chunkSamples));
      this.port.postMessage({ pcm: int16.buffer, rms }, [int16.buffer]);
    } else {
      this.port.postMessage({ rms });
    }
    return true;
  }
}

registerProcessor("pcm16-downsampler", PCM16DownsamplerProcessor);
