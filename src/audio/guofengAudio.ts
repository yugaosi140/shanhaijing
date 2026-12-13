import type { AudioSettings, Rarity, VfxStyle } from '../types/game';

export type BgmMode = 'home' | 'battle' | 'boss';

const PENTATONIC_SCALE = [
  293.66, // D4
  329.63, // E4
  392.0, // G4
  440.0, // A4
  493.88, // B4
  587.33, // D5
  659.25, // E5
  783.99, // G5
  880.0, // A5
] as const;

const NOTE = {
  D2: 73.42,
  A2: 110.0,
  D3: 146.83,
  E3: 164.81,
  G3: 196.0,
  A3: 220.0,
  B3: 246.94,
  D4: 293.66,
  E4: 329.63,
  G4: 392.0,
  A4: 440.0,
  B4: 493.88,
  D5: 587.33,
  E5: 659.25,
  G5: 783.99,
  A5: 880.0,
  D6: 1174.66,
} as const;

type SettingsListener = (settings: AudioSettings) => void;

type WindowWithWebkitAudio = Window & {
  AudioContext?: typeof AudioContext;
  webkitAudioContext?: typeof AudioContext;
};

function clampVolume(value: number): number {
  if (!Number.isFinite(value)) return 0.7;
  return Math.max(0, Math.min(1, value));
}

function getAudioContextConstructor(): typeof AudioContext | null {
  if (typeof window === 'undefined') return null;
  const win = window as WindowWithWebkitAudio;
  return win.AudioContext ?? win.webkitAudioContext ?? null;
}

export class GuofengAudio {
  private ctx: AudioContext | null = null;
  private masterGain: GainNode | null = null;
  private bgmGain: GainNode | null = null;
  private bgmSessionGain: GainNode | null = null;
  private sfxGain: GainNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;

  private settings: AudioSettings = {
    bgmEnabled: true,
    sfxEnabled: true,
    volume: 0.7,
  };

  private unlocked = false;
  private gestureHooked = false;
  private bgmTimer: ReturnType<typeof setInterval> | null = null;
  private currentBgmMode: BgmMode | null = null;
  private pendingBgmMode: BgmMode | null = null;
  private bgmStep = 0;
  private nextNoteTime = 0;
  private padStopTime = 0;
  private listeners = new Set<SettingsListener>();

  public getSettings(): AudioSettings {
    return { ...this.settings };
  }

  public subscribe(listener: SettingsListener): () => void {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  }

  public setSettings(next: Partial<AudioSettings>): void {
    const prevBgm = this.settings.bgmEnabled;
    const prevSfx = this.settings.sfxEnabled;
    const prevVol = this.settings.volume;

    this.settings = {
      bgmEnabled:
        typeof next.bgmEnabled === 'boolean' ? next.bgmEnabled : this.settings.bgmEnabled,
      sfxEnabled:
        typeof next.sfxEnabled === 'boolean' ? next.sfxEnabled : this.settings.sfxEnabled,
      volume: typeof next.volume === 'number' ? clampVolume(next.volume) : this.settings.volume,
    };

    this.syncGains();

    if (!this.settings.bgmEnabled) {
      this.stopSchedulerOnly();
    } else if (!prevBgm && this.pendingBgmMode && this.unlocked) {
      this.startBgm(this.pendingBgmMode);
    }

    if (
      prevBgm !== this.settings.bgmEnabled ||
      prevSfx !== this.settings.sfxEnabled ||
      prevVol !== this.settings.volume
    ) {
      const snapshot = this.getSettings();
      this.listeners.forEach((fn) => fn(snapshot));
    }
  }

  public unlock(): boolean {
    this.unlocked = true;
    const ctx = this.ensureContext();
    if (!ctx) return false;

    try {
      if (ctx.state === 'suspended') {
        void ctx.resume().catch(() => {
          // Ignore autoplay restriction errors in headless/restricted environments
        });
      }
    } catch {
      return false;
    }

    if (this.settings.bgmEnabled && this.pendingBgmMode && !this.bgmTimer) {
      const mode = this.pendingBgmMode;
      this.startBgm(mode);
    }

    return true;
  }

  public startBgm(mode: BgmMode): void {
    this.pendingBgmMode = mode;
    this.hookFirstGesture();

    if (!this.settings.bgmEnabled) {
      this.stopSchedulerOnly();
      return;
    }

    if (!this.unlocked) {
      return;
    }

    const ctx = this.ensureContext();
    if (!ctx) return;

    if (this.currentBgmMode === mode && this.bgmTimer !== null) {
      return;
    }

    this.stopSchedulerOnly();
    this.fadeOutCurrentBgmSession();
    this.currentBgmMode = mode;
    this.bgmStep = 0;
    this.nextNoteTime = ctx.currentTime + 0.06;
    this.padStopTime = 0;

    if (this.bgmGain) {
      const now = ctx.currentTime;
      const sessionGain = ctx.createGain();
      sessionGain.gain.setValueAtTime(0.0001, now);
      sessionGain.gain.linearRampToValueAtTime(1.0, now + 0.45);
      sessionGain.connect(this.bgmGain);
      this.bgmSessionGain = sessionGain;
    }

    const lookaheadMs = 180;
    this.scheduleBgmWindow(mode);
    this.bgmTimer = setInterval(() => {
      this.scheduleBgmWindow(mode);
    }, lookaheadMs);
  }

  public stopBgm(): void {
    this.pendingBgmMode = null;
    this.currentBgmMode = null;
    this.stopSchedulerOnly();
    this.fadeOutCurrentBgmSession();
  }

  public playClick(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.G5, 0.075, 0.22);
    this.triggerSineTone(ctx, this.sfxGain, t + 0.012, NOTE.D6, 0.06, 0.09);
  }

  public playEggShake(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    const knocks = [0, 0.085, 0.175];
    const pitches = [NOTE.E4, NOTE.G4, NOTE.D4];

    knocks.forEach((offset, idx) => {
      this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, pitches[idx], 0.09, 0.26);
      this.triggerFilteredNoise(
        ctx,
        this.sfxGain!,
        t + offset,
        0.045,
        1800 + idx * 450,
        2.2,
        0.1,
        'bandpass',
      );
    });
  }

  public playSummonReveal(rarity: Rarity): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;

    switch (rarity) {
      case 'R': {
        this.triggerGuzhengPluck(ctx, this.sfxGain, t, NOTE.D5, 0.65, 0.28);
        this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.1, NOTE.A5, 0.8, 0.26);
        break;
      }
      case 'SR': {
        const notes = [NOTE.D4, NOTE.G4, NOTE.A4, NOTE.D5];
        notes.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.085, freq, 0.9, 0.28);
        });
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.22, NOTE.A5, 0.55, 0.16);
        break;
      }
      case 'SSR': {
        const notes = [NOTE.D4, NOTE.E4, NOTE.G4, NOTE.A4, NOTE.D5, NOTE.A5];
        notes.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.075, freq, 1.15, 0.3);
        });
        this.triggerTempleGong(ctx, this.sfxGain, t + 0.18, NOTE.D3, 1.6, 0.24);
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.3, NOTE.D5, 0.75, 0.18);
        break;
      }
      case 'UR': {
        const lowerLayer = [NOTE.D3, NOTE.G3, NOTE.A3, NOTE.D4];
        lowerLayer.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.11, freq, 1.5, 0.24);
        });
        const sweep = [NOTE.D4, NOTE.E4, NOTE.G4, NOTE.A4, NOTE.B4, NOTE.D5, NOTE.E5, NOTE.A5];
        sweep.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.055, freq, 1.45, 0.28);
        });
        this.triggerTempleGong(ctx, this.sfxGain, t + 0.1, NOTE.D2, 2.3, 0.34);
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.3, NOTE.G5, 0.95, 0.2);
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.44, NOTE.A5, 0.95, 0.18);
        this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.36, NOTE.D5, 1.3, 0.16);
        this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.48, NOTE.A5, 1.25, 0.14);
        break;
      }
      case 'SP': {
        const counterLayer = [NOTE.D3, NOTE.A3, NOTE.D4, NOTE.G4, NOTE.A4, NOTE.D5];
        counterLayer.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.09, freq, 1.75, 0.26);
        });
        PENTATONIC_SCALE.forEach((freq, i) => {
          this.triggerGuzhengPluck(ctx, this.sfxGain!, t + i * 0.05, freq, 1.75, 0.3);
        });
        this.triggerTempleGong(ctx, this.sfxGain, t + 0.04, NOTE.D2, 2.8, 0.4);
        this.triggerTempleGong(ctx, this.sfxGain, t + 0.28, NOTE.A2, 2.3, 0.28);
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.34, NOTE.A5, 1.2, 0.22);
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.5, NOTE.D6, 1.15, 0.18);
        this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.26, NOTE.D5, 1.5, 0.18);
        this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.44, NOTE.A5, 1.6, 0.18);
        this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.56, NOTE.D6, 1.5, 0.14);
        break;
      }
    }
  }

  public playDevour(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    // Swirling 炼妖壶 vortex sweep
    this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.55, 420, 4.0, 0.25, 'bandpass', 1800);
    this.triggerPitchSweep(ctx, this.sfxGain, t, 360, 110, 0.42, 'triangle', 0.26);
    this.triggerPitchSweep(ctx, this.sfxGain, t + 0.08, 220, 620, 0.36, 'sine', 0.18);
    // Sealing chime
    this.triggerTempleGong(ctx, this.sfxGain, t + 0.38, NOTE.A2, 1.1, 0.28);
    this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.42, NOTE.D5, 0.9, 0.26);
  }

  public playEvolution(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    // Deep aura bloom into dual-octave pentatonic ascent
    this.triggerPitchSweep(ctx, this.sfxGain, t, NOTE.D3, NOTE.D4, 0.38, 'triangle', 0.2);
    const lowAscent = [NOTE.D3, NOTE.G3, NOTE.A3, NOTE.D4, NOTE.G4];
    lowAscent.forEach((freq, idx) => {
      this.triggerGuzhengPluck(ctx, this.sfxGain!, t + idx * 0.095, freq, 1.4, 0.24);
    });
    const ascent = [NOTE.D4, NOTE.E4, NOTE.G4, NOTE.A4, NOTE.B4, NOTE.D5, NOTE.G5, NOTE.A5];
    ascent.forEach((freq, idx) => {
      this.triggerGuzhengPluck(ctx, this.sfxGain!, t + 0.04 + idx * 0.06, freq, 1.45, 0.28);
    });
    this.triggerTempleGong(ctx, this.sfxGain, t + 0.24, NOTE.D2, 2.2, 0.34);
    this.triggerTempleGong(ctx, this.sfxGain, t + 0.38, NOTE.D3, 1.9, 0.24);
    this.triggerBambooFlute(ctx, this.sfxGain, t + 0.34, NOTE.D5, 0.95, 0.2);
    this.triggerBambooFlute(ctx, this.sfxGain, t + 0.5, NOTE.A5, 1.1, 0.22);
    this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.4, NOTE.D5, 1.4, 0.16);
    this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.54, NOTE.A5, 1.45, 0.16);
  }

  public playSkill(style: VfxStyle, isUltimate: boolean): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    const scale = isUltimate ? 1.3 : 0.95;

    switch (style) {
      case 'fire': {
        this.triggerFilteredNoise(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 0.52 : 0.3,
          1600,
          1.4,
          0.26 * scale,
          'lowpass',
          260,
        );
        this.triggerPitchSweep(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 540 : 400,
          95,
          0.32,
          'sawtooth',
          0.16 * scale,
        );
        break;
      }
      case 'water': {
        this.triggerFilteredNoise(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 0.48 : 0.28,
          500,
          4.5,
          0.22 * scale,
          'bandpass',
          1500,
        );
        this.triggerSineTone(ctx, this.sfxGain, t + 0.04, NOTE.G5, 0.22, 0.18 * scale);
        if (isUltimate) {
          this.triggerSineTone(ctx, this.sfxGain, t + 0.11, NOTE.D5, 0.32, 0.2);
          this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.16, NOTE.A5, 0.85, 0.24);
        }
        break;
      }
      case 'thunder': {
        this.triggerFilteredNoise(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 0.38 : 0.22,
          2800,
          1.2,
          0.28 * scale,
          'highpass',
          700,
        );
        this.triggerPitchSweep(ctx, this.sfxGain, t, 960, 120, 0.16, 'sawtooth', 0.2 * scale);
        this.triggerDrumHit(ctx, this.sfxGain, t + 0.03, 110, 38, isUltimate ? 0.45 : 0.26, 0.34);
        break;
      }
      case 'wind': {
        this.triggerFilteredNoise(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 0.5 : 0.28,
          750,
          3.2,
          0.24 * scale,
          'bandpass',
          2200,
        );
        this.triggerBambooFlute(ctx, this.sfxGain, t + 0.02, NOTE.E5, 0.24, 0.16 * scale);
        if (isUltimate) {
          this.triggerBambooFlute(ctx, this.sfxGain, t + 0.14, NOTE.A5, 0.42, 0.22);
        }
        break;
      }
      case 'ink': {
        this.triggerFilteredNoise(
          ctx,
          this.sfxGain,
          t,
          isUltimate ? 0.42 : 0.24,
          1200,
          1.8,
          0.22 * scale,
          'bandpass',
          320,
        );
        this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.02, NOTE.D3, 0.85, 0.32 * scale);
        if (isUltimate) {
          this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.1, NOTE.A3, 1.0, 0.3);
          this.triggerTempleGong(ctx, this.sfxGain, t + 0.14, NOTE.D2, 1.4, 0.26);
        }
        break;
      }
      case 'gold': {
        this.triggerGuzhengPluck(ctx, this.sfxGain, t, NOTE.D5, 0.9, 0.28 * scale);
        this.triggerSineTone(ctx, this.sfxGain, t + 0.03, NOTE.A5, 0.45, 0.2 * scale);
        if (isUltimate) {
          this.triggerTempleGong(ctx, this.sfxGain, t + 0.04, NOTE.D3, 1.7, 0.32);
          this.triggerSineTone(ctx, this.sfxGain, t + 0.1, NOTE.D6, 0.6, 0.18);
        }
        break;
      }
      case 'void': {
        this.triggerPitchSweep(
          ctx,
          this.sfxGain,
          t,
          280,
          52,
          isUltimate ? 0.55 : 0.32,
          'triangle',
          0.3 * scale,
        );
        this.triggerPitchSweep(
          ctx,
          this.sfxGain,
          t + 0.03,
          292,
          49,
          isUltimate ? 0.55 : 0.3,
          'sine',
          0.24 * scale,
        );
        this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.36, 360, 2.5, 0.18 * scale, 'lowpass');
        break;
      }
      case 'jade': {
        this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.D5, 0.35, 0.26 * scale);
        this.triggerSineTone(ctx, this.sfxGain, t + 0.04, NOTE.G5, 0.45, 0.18 * scale);
        if (isUltimate) {
          this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.08, NOTE.B4, 1.1, 0.26);
          this.triggerBambooFlute(ctx, this.sfxGain, t + 0.14, NOTE.D5, 0.6, 0.18);
        }
        break;
      }
    }

    if (isUltimate) {
      this.triggerDrumHit(ctx, this.sfxGain, t, 145, 45, 0.32, 0.28);
    }
  }

  public playHit(isCrit: boolean): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    if (isCrit) {
      this.triggerDrumHit(ctx, this.sfxGain, t, 190, 44, 0.24, 0.36);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.12, 2400, 1.4, 0.22, 'highpass', 900);
      this.triggerSineTone(ctx, this.sfxGain, t + 0.01, NOTE.A5, 0.18, 0.16);
    } else {
      this.triggerDrumHit(ctx, this.sfxGain, t, 150, 56, 0.16, 0.24);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.07, 1300, 1.8, 0.14, 'bandpass');
    }
  }

  public playVictory(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    const fanfare = [
      { freq: NOTE.D4, delay: 0, dur: 0.9 },
      { freq: NOTE.E4, delay: 0.11, dur: 0.9 },
      { freq: NOTE.G4, delay: 0.22, dur: 0.95 },
      { freq: NOTE.A4, delay: 0.33, dur: 1.0 },
      { freq: NOTE.D5, delay: 0.45, dur: 1.4 },
      { freq: NOTE.A5, delay: 0.58, dur: 1.6 },
    ];
    fanfare.forEach((n) => {
      this.triggerGuzhengPluck(ctx, this.sfxGain!, t + n.delay, n.freq, n.dur, 0.28);
    });
    this.triggerBambooFlute(ctx, this.sfxGain, t + 0.46, NOTE.D5, 0.95, 0.2);
    this.triggerTempleGong(ctx, this.sfxGain, t + 0.44, NOTE.D3, 2.0, 0.3);
  }

  public playDefeat(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    const notes = [
      { freq: NOTE.A4, delay: 0, dur: 0.8 },
      { freq: NOTE.G4, delay: 0.2, dur: 0.8 },
      { freq: NOTE.E4, delay: 0.4, dur: 0.9 },
      { freq: NOTE.D4, delay: 0.62, dur: 1.4 },
    ];
    notes.forEach((n) => {
      this.triggerGuzhengPluck(ctx, this.sfxGain!, t + n.delay, n.freq, n.dur, 0.24);
    });
    this.triggerBambooFlute(ctx, this.sfxGain, t + 0.4, NOTE.D4, 0.95, 0.15);
  }

  public playReward(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    const t = ctx.currentTime;
    const chimes = [NOTE.D5, NOTE.G5, NOTE.A5, NOTE.D6];
    chimes.forEach((freq, idx) => {
      this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + idx * 0.065, freq, 0.28, 0.22);
      this.triggerSineTone(ctx, this.sfxGain!, t + idx * 0.065, freq, 0.34, 0.12);
    });
  }

  public playCheckIn(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const auspiciousNotes = [NOTE.D5, NOTE.E5, NOTE.G5, NOTE.A5, NOTE.D6];
      auspiciousNotes.forEach((freq, idx) => {
        const offset = idx * 0.055;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.32, 0.2);
        this.triggerSineTone(ctx, this.sfxGain!, t + offset, freq, 0.38, 0.11);
      });
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.04, NOTE.D5, 0.85, 0.2);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.22, NOTE.A5, 0.85, 0.11);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playStanceSwitch(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.D5, 0.18, 0.18);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.06, NOTE.A5, 0.22, 0.16);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.02, NOTE.D4, 0.55, 0.14);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playSweep(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.2, 700, 2.4, 0.14, 'bandpass', 2100);
      const sweepChimes = [NOTE.G5, NOTE.A5, NOTE.D6];
      sweepChimes.forEach((freq, idx) => {
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + 0.04 + idx * 0.045, freq, 0.2, 0.17);
      });
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playQuestClaimAll(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const cascade = [
        NOTE.D4,
        NOTE.G4,
        NOTE.A4,
        NOTE.D5,
        NOTE.E5,
        NOTE.G5,
        NOTE.A5,
        NOTE.D6,
      ];
      cascade.forEach((freq, idx) => {
        const offset = idx * 0.048;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.34, 0.19);
        this.triggerSineTone(ctx, this.sfxGain!, t + offset, freq, 0.4, 0.1);
      });
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.02, NOTE.D4, 1.0, 0.22);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.14, NOTE.A4, 1.05, 0.22);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.26, NOTE.D5, 1.2, 0.24);
      this.triggerBambooFlute(ctx, this.sfxGain, t + 0.24, NOTE.A5, 0.75, 0.16);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.28, NOTE.D5, 1.15, 0.13);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.36, NOTE.A5, 1.2, 0.13);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playSkinShift(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const jadeBells = [NOTE.B4, NOTE.D5, NOTE.G5, NOTE.A5];
      jadeBells.forEach((freq, idx) => {
        const offset = idx * 0.05;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.38, 0.18);
        this.triggerSineTone(ctx, this.sfxGain!, t + offset, freq, 0.48, 0.11);
      });
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.28, 950, 3.2, 0.1, 'bandpass', 2400);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.08, NOTE.D5, 1.05, 0.14);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.18, NOTE.G5, 1.15, 0.12);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playLevelUp(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const flourish = [NOTE.D5, NOTE.E5, NOTE.G5, NOTE.A5];
      flourish.forEach((freq, idx) => {
        const offset = idx * 0.045;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.24, 0.19);
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + offset, freq, 0.55, 0.15);
      });
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.14, NOTE.A5, 0.65, 0.11);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playComboUltimate(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Deep taiko slam + impact burst
      this.triggerDrumHit(ctx, this.sfxGain, t, NOTE.D2 * 1.5, 32, 0.44, 0.46);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.14, 920, 1.3, 0.24, 'bandpass', 240);

      // Sweeping dual-octave pentatonic guzheng glissando
      const lowerGliss = [NOTE.D3, NOTE.E3, NOTE.G3, NOTE.A3, NOTE.B3, NOTE.D4, NOTE.G4, NOTE.A4];
      lowerGliss.forEach((freq, idx) => {
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + 0.03 + idx * 0.038, freq, 1.45, 0.24);
      });
      PENTATONIC_SCALE.forEach((freq, idx) => {
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + 0.05 + idx * 0.036, freq, 1.6, 0.28);
      });

      // Bronze temple bell resonance + radiant shimmer
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.06, NOTE.D2, 2.5, 0.38);
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.22, NOTE.A2, 2.0, 0.26);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.34, NOTE.D6, 0.55, 0.2);
      this.triggerBambooFlute(ctx, this.sfxGain, t + 0.26, NOTE.A5, 0.95, 0.2);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.3, NOTE.D5, 1.4, 0.16);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.38, NOTE.A5, 1.5, 0.16);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playRuneEquip(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Crisp jade seal click
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.G5, 0.16, 0.22);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.04, NOTE.D6, 0.22, 0.16);
      // Harmonic bell resonance
      this.triggerSineTone(ctx, this.sfxGain, t + 0.03, NOTE.D5, 0.52, 0.15);
      this.triggerSineTone(ctx, this.sfxGain, t + 0.06, NOTE.A5, 0.58, 0.14);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.06, NOTE.D5, 0.65, 0.11);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playRuneForge(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Metallic bronze anvil strike
      this.triggerDrumHit(ctx, this.sfxGain, t, 240, 72, 0.18, 0.32);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.11, 2600, 1.5, 0.2, 'highpass', 1200);
      this.triggerTempleGong(ctx, this.sfxGain, t, NOTE.D4, 1.4, 0.28);

      // Rising pentatonic shimmer
      const rise = [NOTE.D5, NOTE.E5, NOTE.G5, NOTE.A5, NOTE.D6];
      rise.forEach((freq, idx) => {
        const offset = 0.09 + idx * 0.048;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.3, 0.16);
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + offset, freq, 0.7, 0.15);
      });
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.22, NOTE.A5, 1.05, 0.14);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playArenaHorn(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Deep resonant war horn (filtered sawtooth/triangle blend on D3 + A3)
      const hornOsc1 = ctx.createOscillator();
      const hornOsc2 = ctx.createOscillator();
      const hornFilter = ctx.createBiquadFilter();
      const hornEnv = ctx.createGain();

      hornOsc1.type = 'sawtooth';
      hornOsc1.frequency.setValueAtTime(NOTE.D3 * 0.92, t);
      hornOsc1.frequency.exponentialRampToValueAtTime(NOTE.D3, t + 0.14);

      hornOsc2.type = 'triangle';
      hornOsc2.frequency.setValueAtTime(NOTE.A3 * 0.95, t);
      hornOsc2.frequency.exponentialRampToValueAtTime(NOTE.A3, t + 0.16);

      hornFilter.type = 'lowpass';
      hornFilter.Q.setValueAtTime(1.8, t);
      hornFilter.frequency.setValueAtTime(420, t);
      hornFilter.frequency.linearRampToValueAtTime(980, t + 0.18);
      hornFilter.frequency.exponentialRampToValueAtTime(480, t + 0.9);

      hornEnv.gain.setValueAtTime(0.0001, t);
      hornEnv.gain.linearRampToValueAtTime(0.26, t + 0.12);
      hornEnv.gain.setValueAtTime(0.24, t + 0.55);
      hornEnv.gain.exponentialRampToValueAtTime(0.0001, t + 0.95);

      hornOsc1.connect(hornFilter);
      hornOsc2.connect(hornFilter);
      hornFilter.connect(hornEnv);
      hornEnv.connect(this.sfxGain);

      hornOsc1.start(t);
      hornOsc2.start(t);
      hornOsc1.stop(t + 1.0);
      hornOsc2.stop(t + 1.0);

      // Taiko war-drum double pulse
      this.triggerDrumHit(ctx, this.sfxGain, t, 120, 36, 0.32, 0.36);
      this.triggerDrumHit(ctx, this.sfxGain, t + 0.24, 132, 38, 0.34, 0.38);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.18, 620, 1.4, 0.14, 'bandpass', 320);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playSectPray(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Resonant temple bell
      this.triggerTempleGong(ctx, this.sfxGain, t, NOTE.D3, 1.9, 0.28);

      // Ascending serene pentatonic triad (D4 - A4 - D5 - G5)
      const triad = [NOTE.D4, NOTE.A4, NOTE.D5, NOTE.G5];
      triad.forEach((freq, idx) => {
        const offset = 0.08 + idx * 0.095;
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + offset, freq, 1.25, 0.2);
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.36, 0.14);
      });
      this.triggerBambooFlute(ctx, this.sfxGain, t + 0.28, NOTE.D5, 0.85, 0.15);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.34, NOTE.A5, 1.15, 0.12);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playKoImpact(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Low resonant taiko slam
      this.triggerDrumHit(ctx, this.sfxGain, t, NOTE.D2 * 1.45, 30, 0.45, 0.42);
      // Ink-whoosh decay
      this.triggerFilteredNoise(ctx, this.sfxGain, t + 0.01, 0.48, 1400, 1.8, 0.22, 'bandpass', 220);
      this.triggerPitchSweep(ctx, this.sfxGain, t, 180, 46, 0.36, 'triangle', 0.2);
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.02, NOTE.D2, 1.35, 0.22);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playMerchantBuy(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Crisp jade-coin clinks + bell chime
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.A5, 0.2, 0.2);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.055, NOTE.D6, 0.26, 0.21);
      this.triggerSineTone(ctx, this.sfxGain, t + 0.04, NOTE.D5, 0.45, 0.14);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.09, NOTE.G5, 0.72, 0.18);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.11, NOTE.A5, 0.8, 0.12);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  private hookFirstGesture(): void {
    if (this.gestureHooked || typeof window === 'undefined') return;
    this.gestureHooked = true;

    const onGesture = () => {
      this.unlock();
      window.removeEventListener('pointerdown', onGesture, true);
      window.removeEventListener('keydown', onGesture, true);
      window.removeEventListener('touchstart', onGesture, true);
    };

    try {
      window.addEventListener('pointerdown', onGesture, { capture: true, passive: true });
      window.addEventListener('keydown', onGesture, { capture: true, passive: true });
      window.addEventListener('touchstart', onGesture, { capture: true, passive: true });
    } catch {
      // Ignore in non-DOM test mocks
    }
  }

  private prepareSfxContext(): AudioContext | null {
    if (!this.settings.sfxEnabled || this.settings.volume <= 0) {
      return null;
    }

    if (!this.unlocked) {
      this.unlock();
    }

    const ctx = this.ensureContext();
    if (!ctx) return null;

    if (ctx.state === 'suspended') {
      try {
        void ctx.resume().catch(() => {});
      } catch {
        return null;
      }
    }

    return ctx;
  }

  private ensureContext(): AudioContext | null {
    if (this.ctx) return this.ctx;

    const Ctor = getAudioContextConstructor();
    if (!Ctor) return null;

    try {
      const ctx = new Ctor();
      const masterGain = ctx.createGain();
      const bgmGain = ctx.createGain();
      const sfxGain = ctx.createGain();
      const compressor = ctx.createDynamicsCompressor();

      compressor.threshold.value = -14;
      compressor.knee.value = 16;
      compressor.ratio.value = 6;
      compressor.attack.value = 0.005;
      compressor.release.value = 0.2;

      bgmGain.connect(masterGain);
      sfxGain.connect(masterGain);
      masterGain.connect(compressor);
      compressor.connect(ctx.destination);

      this.ctx = ctx;
      this.masterGain = masterGain;
      this.bgmGain = bgmGain;
      this.sfxGain = sfxGain;
      this.noiseBuffer = this.createNoiseBuffer(ctx);

      this.syncGains();
      return ctx;
    } catch {
      return null;
    }
  }

  private syncGains(): void {
    if (!this.ctx || !this.masterGain || !this.bgmGain || !this.sfxGain) return;
    const now = this.ctx.currentTime;
    const master = clampVolume(this.settings.volume);
    const bgm = this.settings.bgmEnabled ? 0.42 : 0;
    const sfx = this.settings.sfxEnabled ? 0.85 : 0;

    this.masterGain.gain.setTargetAtTime(master, now, 0.02);
    this.bgmGain.gain.setTargetAtTime(bgm, now, 0.03);
    this.sfxGain.gain.setTargetAtTime(sfx, now, 0.02);
  }

  private stopSchedulerOnly(): void {
    if (this.bgmTimer !== null) {
      clearInterval(this.bgmTimer);
      this.bgmTimer = null;
    }
  }

  private fadeOutCurrentBgmSession(): void {
    if (!this.ctx || !this.bgmSessionGain) return;
    const prev = this.bgmSessionGain;
    this.bgmSessionGain = null;
    const now = this.ctx.currentTime;
    try {
      prev.gain.cancelScheduledValues(now);
      prev.gain.setValueAtTime(Math.max(0.0001, prev.gain.value), now);
      prev.gain.exponentialRampToValueAtTime(0.0001, now + 0.38);
      setTimeout(() => {
        try {
          prev.disconnect();
        } catch {
          // Ignore disconnect errors if context closed
        }
      }, 450);
    } catch {
      // Ignore Web Audio parameter errors
    }
  }

  private scheduleBgmWindow(mode: BgmMode): void {
    const dest = this.bgmSessionGain ?? this.bgmGain;
    if (!this.ctx || !dest || !this.settings.bgmEnabled) return;
    if (this.ctx.state !== 'running') return;

    if (this.nextNoteTime < this.ctx.currentTime - 0.1) {
      this.nextNoteTime = this.ctx.currentTime + 0.04;
    }

    const horizon = this.ctx.currentTime + 0.45;
    while (this.nextNoteTime < horizon) {
      this.scheduleBgmBeat(mode, dest, this.nextNoteTime, this.bgmStep);
      const stepSec = mode === 'home' ? 0.42 : mode === 'battle' ? 0.25 : 0.21;
      this.nextNoteTime += stepSec;
      this.bgmStep += 1;
    }
  }

  private scheduleBgmBeat(mode: BgmMode, dest: AudioNode, t: number, step: number): void {
    if (!this.ctx) return;

    // Warm ambient pad re-triggered gently every bar
    if (t >= this.padStopTime - 0.35) {
      const padDur = mode === 'home' ? 3.8 : 2.6;
      const root = mode === 'boss' ? NOTE.D3 : step % 32 < 16 ? NOTE.D3 : NOTE.G3;
      const fifth = mode === 'boss' ? NOTE.A3 : step % 32 < 16 ? NOTE.A3 : NOTE.D4;
      this.triggerAmbientPad(this.ctx, dest, t, root, fifth, padDur, mode === 'home' ? 0.14 : 0.11);
      this.padStopTime = t + padDur;
    }

    if (mode === 'home') {
      const melodyPattern = [0, -1, 2, 3, 5, -1, 4, 2, 3, -1, 5, 6, 8, -1, 5, 3];
      const idx = melodyPattern[step % melodyPattern.length];
      if (idx >= 0) {
        const freq = PENTATONIC_SCALE[idx];
        this.triggerGuzhengPluck(this.ctx, dest, t, freq, 1.35, 0.24);
      }
      if (step % 8 === 0) {
        this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.D3, 1.8, 0.18);
      }
      if (step % 16 === 4) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 1.15, 0.12);
      } else if (step % 16 === 12) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.D5, 1.05, 0.12);
      }
      return;
    }

    if (mode === 'battle') {
      const ostinato = [0, 3, 2, 5, 3, 4, 2, 0, 1, 3, 5, 6, 5, 3, 2, 3];
      const idx = ostinato[step % ostinato.length];
      this.triggerGuzhengPluck(this.ctx, dest, t, PENTATONIC_SCALE[idx], 0.72, 0.22);

      if (step % 4 === 0) {
        this.triggerDrumHit(this.ctx, dest, t, 125, 46, 0.22, 0.28);
      } else if (step % 4 === 2) {
        this.triggerDrumHit(this.ctx, dest, t, 165, 70, 0.12, 0.16);
      }

      if (step % 16 === 0) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.D5, 0.65, 0.15);
      } else if (step % 16 === 8) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 0.6, 0.15);
      } else if (step % 16 === 12) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.G5, 0.55, 0.14);
      }
      return;
    }

    // 'boss' mode: urgent, dramatic 洪荒凶兽 confrontation with deep pentatonic taiko/frame-drum pulse
    const bossPattern = [0, 3, 4, 3, 5, 4, 2, 1, 0, 3, 6, 5, 8, 6, 4, 3];
    const bIdx = bossPattern[step % bossPattern.length];
    this.triggerGuzhengPluck(this.ctx, dest, t, PENTATONIC_SCALE[bIdx], 0.58, 0.24);

    if (step % 4 === 0) {
      // Deep Taiko root thump (D2 -> sub) + crisp frame-drum head transient
      this.triggerDrumHit(this.ctx, dest, t, NOTE.D2 * 1.35, 34, 0.34, 0.42);
      this.triggerFilteredNoise(this.ctx, dest, t, 0.055, 680, 1.6, 0.14, 'bandpass');
    } else if (step % 4 === 2) {
      // Pentatonic fifth frame-drum pulse (A2 -> 55Hz)
      this.triggerDrumHit(this.ctx, dest, t, NOTE.A2, 52, 0.2, 0.26);
    } else if (step % 8 === 7) {
      // Syncopated pre-bar frame-drum double pulse
      this.triggerDrumHit(this.ctx, dest, t, NOTE.E3, 68, 0.12, 0.17);
    }

    if (step % 16 === 0) {
      this.triggerTempleGong(this.ctx, dest, t, NOTE.D2, 1.9, 0.2);
    }
    if (step % 8 === 0) {
      this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.D2, 1.15, 0.25);
    } else if (step % 8 === 4) {
      this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.A2, 0.9, 0.2);
    }
    if (step % 16 === 2) {
      this.triggerBambooFlute(this.ctx, dest, t, NOTE.E5, 0.55, 0.16);
    } else if (step % 16 === 10) {
      this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 0.65, 0.18);
    }
  }

  private createNoiseBuffer(ctx: AudioContext): AudioBuffer {
    const length = Math.max(1, Math.floor(ctx.sampleRate * 1.0));
    const buffer = ctx.createBuffer(1, length, ctx.sampleRate);
    const data = buffer.getChannelData(0);
    for (let i = 0; i < length; i += 1) {
      data[i] = Math.random() * 2 - 1;
    }
    return buffer;
  }

  private triggerGuzhengPluck(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const osc1 = ctx.createOscillator();
    const osc2 = ctx.createOscillator();
    const filter = ctx.createBiquadFilter();
    const env = ctx.createGain();

    osc1.type = 'triangle';
    osc1.frequency.setValueAtTime(freq * 0.992, time);
    osc1.frequency.exponentialRampToValueAtTime(freq, time + 0.035);

    osc2.type = 'sawtooth';
    osc2.frequency.setValueAtTime(freq * 2, time);

    const osc2Gain = ctx.createGain();
    osc2Gain.gain.setValueAtTime(0.22, time);

    filter.type = 'lowpass';
    filter.Q.setValueAtTime(2.4, time);
    filter.frequency.setValueAtTime(Math.min(5200, freq * 6.5), time);
    filter.frequency.exponentialRampToValueAtTime(Math.max(380, freq * 1.4), time + duration * 0.55);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.006);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(env);
    env.connect(dest);

    osc1.start(time);
    osc2.start(time);
    osc1.stop(time + duration + 0.03);
    osc2.stop(time + duration + 0.03);
  }

  private triggerAmbientPad(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freqA: number,
    freqB: number,
    duration: number,
    gainAmount: number,
  ): void {
    const oscA = ctx.createOscillator();
    const oscB = ctx.createOscillator();
    const filter = ctx.createBiquadFilter();
    const env = ctx.createGain();

    oscA.type = 'sine';
    oscA.frequency.setValueAtTime(freqA, time);

    oscB.type = 'triangle';
    oscB.frequency.setValueAtTime(freqB, time);

    filter.type = 'lowpass';
    filter.frequency.setValueAtTime(520, time);

    const attack = Math.min(0.9, duration * 0.3);
    const releaseStart = Math.max(time + attack, time + duration - 0.8);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + attack);
    env.gain.setValueAtTime(gainAmount, releaseStart);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    oscA.connect(filter);
    oscB.connect(filter);
    filter.connect(env);
    env.connect(dest);

    oscA.start(time);
    oscB.start(time);
    oscA.stop(time + duration + 0.05);
    oscB.stop(time + duration + 0.05);
  }

  private triggerBambooFlute(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const osc = ctx.createOscillator();
    const lfo = ctx.createOscillator();
    const lfoGain = ctx.createGain();
    const env = ctx.createGain();

    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq * 0.985, time);
    osc.frequency.linearRampToValueAtTime(freq, time + 0.08);

    lfo.type = 'sine';
    lfo.frequency.setValueAtTime(5.2, time);
    lfoGain.gain.setValueAtTime(freq * 0.009, time);

    lfo.connect(lfoGain);
    lfoGain.connect(osc.frequency);

    const attack = Math.min(0.14, duration * 0.25);
    const sustainEnd = Math.max(time + attack, time + duration * 0.72);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + attack);
    env.gain.setValueAtTime(gainAmount * 0.88, sustainEnd);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc.connect(env);
    env.connect(dest);

    osc.start(time);
    lfo.start(time);
    osc.stop(time + duration + 0.04);
    lfo.stop(time + duration + 0.04);

    // Soft breathy onset
    this.triggerFilteredNoise(ctx, dest, time, Math.min(0.18, duration * 0.3), freq * 2.2, 3.5, gainAmount * 0.2, 'bandpass');
  }

  private triggerWoodblockOrJade(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const osc = ctx.createOscillator();
    const overtone = ctx.createOscillator();
    const env = ctx.createGain();

    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq, time);

    overtone.type = 'triangle';
    overtone.frequency.setValueAtTime(freq * 2.41, time);

    const overGain = ctx.createGain();
    overGain.gain.setValueAtTime(0.25, time);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.004);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc.connect(env);
    overtone.connect(overGain);
    overGain.connect(env);
    env.connect(dest);

    osc.start(time);
    overtone.start(time);
    osc.stop(time + duration + 0.02);
    overtone.stop(time + duration + 0.02);
  }

  private triggerTempleGong(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    baseFreq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const partials = [1, 1.5, 2.02, 2.98];
    const weights = [0.55, 0.25, 0.14, 0.08];

    partials.forEach((ratio, idx) => {
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = idx === 0 ? 'triangle' : 'sine';
      osc.frequency.setValueAtTime(baseFreq * ratio, time);

      const g = gainAmount * weights[idx];
      env.gain.setValueAtTime(0.0001, time);
      env.gain.linearRampToValueAtTime(g, time + 0.015);
      env.gain.exponentialRampToValueAtTime(0.0001, time + duration * (1 - idx * 0.14));

      osc.connect(env);
      env.connect(dest);
      osc.start(time);
      osc.stop(time + duration + 0.04);
    });
  }

  private triggerDrumHit(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    startFreq: number,
    endFreq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const osc = ctx.createOscillator();
    const env = ctx.createGain();

    osc.type = 'sine';
    osc.frequency.setValueAtTime(startFreq, time);
    osc.frequency.exponentialRampToValueAtTime(Math.max(24, endFreq), time + duration * 0.75);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.005);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc.connect(env);
    env.connect(dest);

    osc.start(time);
    osc.stop(time + duration + 0.02);
  }

  private triggerShimmerHarmonic(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    baseFreq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const partials = [
      { ratio: 2, detune: -3, weight: 0.55 },
      { ratio: 2, detune: 4, weight: 0.45 },
      { ratio: 3, detune: 0, weight: 0.28 },
      { ratio: 4, detune: 2, weight: 0.18 },
    ];

    partials.forEach((p) => {
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(baseFreq * p.ratio, time);
      osc.detune.setValueAtTime(p.detune, time);

      const peak = gainAmount * p.weight;
      const bloom = Math.min(0.18, duration * 0.2);
      env.gain.setValueAtTime(0.0001, time);
      env.gain.linearRampToValueAtTime(peak, time + bloom);
      env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

      osc.connect(env);
      env.connect(dest);
      osc.start(time);
      osc.stop(time + duration + 0.04);
    });
  }

  private triggerSineTone(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const osc = ctx.createOscillator();
    const env = ctx.createGain();
    osc.type = 'sine';
    osc.frequency.setValueAtTime(freq, time);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.008);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc.connect(env);
    env.connect(dest);
    osc.start(time);
    osc.stop(time + duration + 0.02);
  }

  private triggerPitchSweep(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    startFreq: number,
    endFreq: number,
    duration: number,
    type: OscillatorType,
    gainAmount: number,
  ): void {
    const osc = ctx.createOscillator();
    const env = ctx.createGain();

    osc.type = type;
    osc.frequency.setValueAtTime(Math.max(20, startFreq), time);
    osc.frequency.exponentialRampToValueAtTime(Math.max(20, endFreq), time + duration);

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.015);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc.connect(env);
    env.connect(dest);

    osc.start(time);
    osc.stop(time + duration + 0.03);
  }

  private triggerFilteredNoise(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    duration: number,
    freq: number,
    q: number,
    gainAmount: number,
    filterType: BiquadFilterType,
    endFreq?: number,
  ): void {
    if (!this.noiseBuffer) return;

    const src = ctx.createBufferSource();
    src.buffer = this.noiseBuffer;

    const filter = ctx.createBiquadFilter();
    filter.type = filterType;
    filter.Q.setValueAtTime(q, time);
    filter.frequency.setValueAtTime(Math.max(40, freq), time);
    if (typeof endFreq === 'number') {
      filter.frequency.exponentialRampToValueAtTime(Math.max(40, endFreq), time + duration);
    }

    const env = ctx.createGain();
    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + Math.min(0.02, duration * 0.25));
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    src.connect(filter);
    filter.connect(env);
    env.connect(dest);

    src.start(time);
    src.stop(time + duration + 0.03);
  }
}

export const guofengAudio = new GuofengAudio();
