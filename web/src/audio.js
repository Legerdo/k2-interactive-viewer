// Synthesised sounds (no audio files): shot, mechanical clicks, cases landing.
export function createAudio() {
  let context = null;
  let noise = null;
  let enabled = true;

  function ready() {
    if (!enabled) return null;
    if (!context) {
      context = new AudioContext();
      noise = context.createBuffer(1, context.sampleRate * 0.6, context.sampleRate);
      const data = noise.getChannelData(0);
      for (let i = 0; i < data.length; i++) data[i] = Math.random() * 2 - 1;
    }
    if (context.state === 'suspended') context.resume();
    return context;
  }

  function burst({ type = 'lowpass', frequency, q = 0.7, gain, decay, rate = 1, delay = 0 }) {
    const ctx = ready();
    if (!ctx) return;
    const at = ctx.currentTime + delay;
    const source = new AudioBufferSourceNode(ctx, { buffer: noise, playbackRate: rate });
    const filter = new BiquadFilterNode(ctx, { type, frequency: frequency * rate, Q: q });
    const amp = new GainNode(ctx, { gain: 0 });
    amp.gain.setValueAtTime(gain, at);
    amp.gain.exponentialRampToValueAtTime(0.001, at + decay / rate);
    source.connect(filter).connect(amp).connect(ctx.destination);
    source.start(at, Math.random() * 0.2);
    source.stop(at + decay / rate + 0.05);
  }

  function tone(from, to, gain, decay, rate = 1) {
    const ctx = ready();
    if (!ctx) return;
    const at = ctx.currentTime;
    const osc = new OscillatorNode(ctx, { frequency: from * rate });
    const amp = new GainNode(ctx, { gain });
    osc.frequency.exponentialRampToValueAtTime(to * rate, at + decay / rate);
    amp.gain.exponentialRampToValueAtTime(0.001, at + decay / rate);
    osc.connect(amp).connect(ctx.destination);
    osc.start(at);
    osc.stop(at + decay / rate + 0.05);
  }

  return {
    set enabled(on) { enabled = on; },
    shot(rate) {
      burst({ frequency: 3200, gain: 0.5, decay: 0.11, rate });
      burst({ frequency: 700, gain: 0.55, decay: 0.42, rate });
      tone(150, 45, 0.5, 0.2, rate);
    },
    click(pitch = 2400, gain = 0.25, rate = 1) { burst({ type: 'bandpass', frequency: pitch, q: 4, gain, decay: 0.04, rate }); },
    clack(rate = 1) {
      this.click(1500, 0.5, rate);
      burst({ type: 'bandpass', frequency: 3600, q: 6, gain: 0.3, decay: 0.05, rate, delay: 0.035 / rate });
    },
    clink(impact, rate = 1) { tone(5200 + Math.random() * 900, 4800, Math.min(0.07, impact * 0.03), 0.09, rate); },
  };
}
