/**
 * Procedural waterfall sound (no audio files): looping brown noise shaped by filters into a low roar
 * plus a hiss layer, with short splash bursts and a soft chime when the dot lands.
 * Starts muted; browsers only allow audio after a user gesture, which the sound toggle provides.
 */
class WaterAudio {
  private ctx: AudioContext | null = null;
  private master: GainNode | null = null;
  private noise: AudioBuffer | null = null;

  private ensure() {
    if (this.ctx) return this.ctx;
    const ctx = new AudioContext();
    const len = ctx.sampleRate * 4;
    const buf = ctx.createBuffer(2, len, ctx.sampleRate);
    for (let ch = 0; ch < 2; ch++) {
      const d = buf.getChannelData(ch);
      let last = 0;
      for (let i = 0; i < len; i++) {
        const white = Math.random() * 2 - 1;
        last = (last + 0.02 * white) / 1.02;
        d[i] = last * 3.2 + white * 0.08;
      }
    }
    this.noise = buf;
    this.master = ctx.createGain();
    this.master.gain.value = 0;
    this.master.connect(ctx.destination);
    const roar = ctx.createBufferSource();
    roar.buffer = buf;
    roar.loop = true;
    const low = ctx.createBiquadFilter();
    low.type = "lowpass";
    low.frequency.value = 700;
    const hissSrc = ctx.createBufferSource();
    hissSrc.buffer = buf;
    hissSrc.loop = true;
    hissSrc.playbackRate.value = 1.7;
    const band = ctx.createBiquadFilter();
    band.type = "bandpass";
    band.frequency.value = 2600;
    band.Q.value = 0.6;
    const hissGain = ctx.createGain();
    hissGain.gain.value = 0.25;
    roar.connect(low).connect(this.master);
    hissSrc.connect(band).connect(hissGain).connect(this.master);
    roar.start();
    hissSrc.start(0, 1.3);
    this.ctx = ctx;
    return ctx;
  }

  setEnabled(on: boolean) {
    const ctx = this.ensure();
    if (ctx.state === "suspended") void ctx.resume();
    this.master!.gain.setTargetAtTime(on ? 0.55 : 0, ctx.currentTime, 0.4);
  }

  get enabled() {
    return !!this.master && this.master.gain.value > 0.01;
  }

  splash(strength = 1) {
    if (!this.ctx || !this.noise || !this.enabled) return;
    const ctx = this.ctx;
    const src = ctx.createBufferSource();
    src.buffer = this.noise;
    const f = ctx.createBiquadFilter();
    f.type = "bandpass";
    f.frequency.value = 1400;
    const g = ctx.createGain();
    g.gain.setValueAtTime(0.0001, ctx.currentTime);
    g.gain.exponentialRampToValueAtTime(0.5 * strength, ctx.currentTime + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 0.7);
    src.connect(f).connect(g).connect(this.master!);
    src.start(0, Math.random() * 2);
    src.stop(ctx.currentTime + 0.8);
  }

  chime() {
    if (!this.ctx || !this.enabled) return;
    const ctx = this.ctx;
    for (const [freq, amp] of [[880, 0.22], [1320, 0.09], [1760, 0.05]] as const) {
      const o = ctx.createOscillator();
      o.type = "sine";
      o.frequency.value = freq;
      const g = ctx.createGain();
      g.gain.setValueAtTime(0.0001, ctx.currentTime);
      g.gain.exponentialRampToValueAtTime(amp, ctx.currentTime + 0.01);
      g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + 1.6);
      o.connect(g).connect(this.master!);
      o.start();
      o.stop(ctx.currentTime + 1.7);
    }
  }
}

export const waterAudio = new WaterAudio();
