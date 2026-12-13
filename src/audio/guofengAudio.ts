import type { AudioSettings, Rarity, VfxStyle } from '../types/game';

export type BgmMode = 'home' | 'battle' | 'boss' | 'summon' | 'victory';

export interface AudioDiagnostics {
  unlocked: boolean;
  contextState: AudioContextState | 'uninitialized';
  currentBgmMode: BgmMode | null;
  pendingBgmMode: BgmMode | null;
  tensionLevel: 0 | 1 | 2;
  reverbReady: boolean;
  pannerSupported: boolean;
  settings: AudioSettings;
}

const PENTATONIC_SCALE: readonly number[] = [
  293.66, // 0: D4
  329.63, // 1: E4
  392.0, // 2: G4
  440.0, // 3: A4
  493.88, // 4: B4
  587.33, // 5: D5
  659.25, // 6: E5
  783.99, // 7: G5
  880.0, // 8: A5
];

const NOTE = {
  D2: 73.42,
  G2: 98.0,
  A2: 110.0,
  B2: 123.47,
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
  B5: 987.77,
  D6: 1174.66,
  E6: 1318.51,
} as const;

type SettingsListener = (settings: AudioSettings) => void;

type WindowWithWebkitAudio = Window & {
  AudioContext?: typeof AudioContext;
  webkitAudioContext?: typeof AudioContext;
};

// 64-step A / B / C three-section pentatonic arrangements (-1 = rest)
const HOME_MELODY_64: readonly number[] = [
  // A (0..15): Ethereal mountain opening
  0, -1, 2, 3, 5, -1, 4, 2, 3, -1, 5, 6, 5, -1, 3, -1,
  // A' (16..31): Gentle answering motif
  2, -1, 3, 5, 7, -1, 6, 5, 4, -1, 3, 2, 0, -1, 2, -1,
  // B (32..47): Elevated Zhi/Yu lyrical wandering
  3, -1, 5, 7, 8, -1, 7, 6, 5, 6, 7, -1, 5, 4, 3, -1,
  // C (48..63): High harmonic bloom & peaceful Gong cadence
  8, -1, 7, 5, 6, -1, 5, 3, 4, 2, 3, -1, 2, 0, 0, -1,
];

const BATTLE_MELODY_64: readonly number[] = [
  // A (0..15): Brisk martial drive
  0, 3, 2, 5, 3, 4, 2, 0, 1, 3, 5, 6, 5, 3, 2, 3,
  // B (16..31): Rising vanguard charge
  5, 3, 5, 7, 6, 5, 4, 3, 2, 4, 5, 7, 8, 7, 5, 3,
  // B' (32..47): Fierce counter-rhythm
  0, 2, 3, 5, 7, 6, 5, 4, 3, 5, 6, 8, 7, 5, 4, 2,
  // C (48..63): Climax & drum-fill turnaround
  5, 6, 7, 8, 7, 5, 6, 3, 4, 5, 3, 2, 1, 2, 3, 0,
];

const BOSS_MELODY_64: readonly number[] = [
  // A (0..15): Primordial beast confrontation
  0, 3, 4, 3, 5, 4, 2, 1, 0, 3, 6, 5, 8, 6, 4, 3,
  // B (16..31): Oppressive low-to-high surge
  0, 1, 3, 1, 4, 3, 2, 0, 3, 4, 6, 4, 7, 6, 5, 3,
  // B' (32..47): Relentless flurry
  5, 4, 3, 5, 6, 5, 4, 2, 3, 6, 7, 6, 8, 7, 5, 4,
  // C (48..63): Cataclysmic climax & descent
  8, 7, 6, 8, 7, 5, 6, 4, 5, 3, 4, 2, 3, 1, 2, 0,
];

const SUMMON_MELODY_64: readonly number[] = [
  // A (0..15): Mystic altar awakening
  0, -1, 3, -1, 5, -1, 7, -1, 5, -1, 4, 3, 2, -1, 3, -1,
  // B (16..31): Swirling spirit resonance
  2, 3, 5, -1, 6, 7, 8, -1, 7, 5, 6, -1, 4, 3, 5, -1,
  // B' (32..47): Celestial mirror shimmer
  3, 5, 7, 8, 7, -1, 5, 4, 2, 4, 5, 7, 6, -1, 5, 3,
  // C (48..63): Sacred seal completion
  5, -1, 7, 8, 5, -1, 3, 2, 3, -1, 5, -1, 0, -1, -1, -1,
];

const VICTORY_MELODY_64: readonly number[] = [
  // A (0..15): Triumphant fanfare
  0, 1, 2, 3, 5, -1, 5, 3, 5, 6, 7, 8, 7, -1, 5, -1,
  // B (16..31): Radiant celebration
  5, 7, 8, -1, 7, 6, 5, 3, 2, 3, 5, 7, 8, -1, 8, -1,
  // B' (32..47): Heroic reflection
  3, 5, 6, 5, 7, 6, 5, 4, 2, 4, 5, 6, 5, 3, 2, 3,
  // C (48..63): Grand cadence
  0, 2, 3, 5, 7, 8, 7, 5, 6, 5, 3, 5, 8, -1, 5, -1,
];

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
  private reverbConvolver: ConvolverNode | null = null;
  private reverbWetGain: GainNode | null = null;
  private bgmReverbSend: GainNode | null = null;
  private sfxReverbSend: GainNode | null = null;
  private noiseBuffer: AudioBuffer | null = null;

  private settings: AudioSettings = {
    bgmEnabled: true,
    sfxEnabled: true,
    volume: 0.7,
  };

  private unlocked = false;
  private gestureHooked = false;
  private visibilityHooked = false;
  private pausedByVisibility = false;
  private pannerSupported = false;
  private tensionLevel: 0 | 1 | 2 = 0;
  private bgmTimer: ReturnType<typeof setInterval> | null = null;
  private currentBgmMode: BgmMode | null = null;
  private pendingBgmMode: BgmMode | null = null;
  private bgmStep = 0;
  private nextNoteTime = 0;
  private padStopTime = 0;
  private listeners = new Set<SettingsListener>();
  private lastSfxTimes = new Map<string, number>();

  constructor() {
    this.hookVisibilityChange();
  }

  public getSettings(): AudioSettings {
    return { ...this.settings };
  }

  public getAudioDiagnostics(): AudioDiagnostics {
    return {
      unlocked: this.unlocked,
      contextState: this.ctx ? this.ctx.state : 'uninitialized',
      currentBgmMode: this.currentBgmMode,
      pendingBgmMode: this.pendingBgmMode,
      tensionLevel: this.tensionLevel,
      reverbReady: Boolean(this.reverbConvolver && this.reverbWetGain),
      pannerSupported: this.pannerSupported,
      settings: this.getSettings(),
    };
  }

  public setBattleTension(level: 0 | 1 | 2): void {
    this.tensionLevel = level === 2 ? 2 : level === 1 ? 1 : 0;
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
      this.pausedByVisibility = false;
      this.stopSchedulerOnly();
      this.fadeOutCurrentBgmSession();
      this.currentBgmMode = null;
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
    this.hookVisibilityChange();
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

    if (
      this.settings.bgmEnabled &&
      this.pendingBgmMode &&
      !this.bgmTimer &&
      !this.isDocumentHidden()
    ) {
      const mode = this.pendingBgmMode;
      this.startBgm(mode);
    }

    return true;
  }

  public startBgm(mode: BgmMode): void {
    this.pendingBgmMode = mode;
    if (mode === 'home') {
      this.tensionLevel = 0;
    }
    this.hookFirstGesture();
    this.hookVisibilityChange();

    if (!this.settings.bgmEnabled) {
      this.stopSchedulerOnly();
      this.fadeOutCurrentBgmSession();
      this.currentBgmMode = null;
      return;
    }

    if (!this.unlocked) {
      return;
    }

    if (this.isDocumentHidden()) {
      this.pausedByVisibility = true;
      this.stopSchedulerOnly();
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

    this.createBgmSessionGain(ctx);
    this.syncGains();
    this.startBgmSchedulerLoop(mode);
  }

  public stopBgm(): void {
    this.pendingBgmMode = null;
    this.currentBgmMode = null;
    this.pausedByVisibility = false;
    this.tensionLevel = 0;
    this.stopSchedulerOnly();
    this.fadeOutCurrentBgmSession();
  }

  public playClick(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('click', 28)) return;

    try {
      const t = ctx.currentTime;
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.G5, 0.075, 0.22);
      this.triggerSineTone(ctx, this.sfxGain, t + 0.012, NOTE.D6, 0.06, 0.09);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playTabSwitch(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('tab', 35)) return;

    try {
      const t = ctx.currentTime;
      // Bamboo-slip page turn rustle + soft dry wood tap
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.085, 1600, 2.2, 0.11, 'bandpass', 2900);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.014, NOTE.E5, 0.065, 0.13);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playEggShake(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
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
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playSummonReveal(rarity: Rarity): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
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
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playDevour(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // Swirling 炼妖壶 vortex sweep
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.55, 420, 4.0, 0.25, 'bandpass', 1800);
      this.triggerPitchSweep(ctx, this.sfxGain, t, 360, 110, 0.42, 'triangle', 0.26);
      this.triggerPitchSweep(ctx, this.sfxGain, t + 0.08, 220, 620, 0.36, 'sine', 0.18);
      // Sealing chime
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.38, NOTE.A2, 1.1, 0.28);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.42, NOTE.D5, 0.9, 0.26);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playEvolution(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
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
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playSkill(style: VfxStyle, isUltimate: boolean, pan?: number): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const scale = isUltimate ? 1.3 : 0.95;
      const dest = this.resolvePanDest(ctx, this.sfxGain, pan, 1600);

      switch (style) {
        case 'fire': {
          this.triggerFilteredNoise(
            ctx,
            dest,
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
            dest,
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
            dest,
            t,
            isUltimate ? 0.48 : 0.28,
            500,
            4.5,
            0.22 * scale,
            'bandpass',
            1500,
          );
          this.triggerSineTone(ctx, dest, t + 0.04, NOTE.G5, 0.22, 0.18 * scale);
          if (isUltimate) {
            this.triggerSineTone(ctx, dest, t + 0.11, NOTE.D5, 0.32, 0.2);
            this.triggerGuzhengPluck(ctx, dest, t + 0.16, NOTE.A5, 0.85, 0.24);
          }
          break;
        }
        case 'thunder': {
          this.triggerFilteredNoise(
            ctx,
            dest,
            t,
            isUltimate ? 0.38 : 0.22,
            2800,
            1.2,
            0.28 * scale,
            'highpass',
            700,
          );
          this.triggerPitchSweep(ctx, dest, t, 960, 120, 0.16, 'sawtooth', 0.2 * scale);
          this.triggerDrumHit(
            ctx,
            dest,
            t + 0.03,
            110,
            38,
            isUltimate ? 0.45 : 0.26,
            0.34,
          );
          break;
        }
        case 'wind': {
          this.triggerFilteredNoise(
            ctx,
            dest,
            t,
            isUltimate ? 0.5 : 0.28,
            750,
            3.2,
            0.24 * scale,
            'bandpass',
            2200,
          );
          this.triggerBambooFlute(ctx, dest, t + 0.02, NOTE.E5, 0.24, 0.16 * scale);
          if (isUltimate) {
            this.triggerBambooFlute(ctx, dest, t + 0.14, NOTE.A5, 0.42, 0.22);
          }
          break;
        }
        case 'ink': {
          this.triggerFilteredNoise(
            ctx,
            dest,
            t,
            isUltimate ? 0.42 : 0.24,
            1200,
            1.8,
            0.22 * scale,
            'bandpass',
            320,
          );
          this.triggerGuzhengPluck(ctx, dest, t + 0.02, NOTE.D3, 0.85, 0.32 * scale);
          if (isUltimate) {
            this.triggerGuzhengPluck(ctx, dest, t + 0.1, NOTE.A3, 1.0, 0.3);
            this.triggerTempleGong(ctx, dest, t + 0.14, NOTE.D2, 1.4, 0.26);
          }
          break;
        }
        case 'gold': {
          this.triggerGuzhengPluck(ctx, dest, t, NOTE.D5, 0.9, 0.28 * scale);
          this.triggerSineTone(ctx, dest, t + 0.03, NOTE.A5, 0.45, 0.2 * scale);
          if (isUltimate) {
            this.triggerTempleGong(ctx, dest, t + 0.04, NOTE.D3, 1.7, 0.32);
            this.triggerSineTone(ctx, dest, t + 0.1, NOTE.D6, 0.6, 0.18);
          }
          break;
        }
        case 'void': {
          this.triggerPitchSweep(
            ctx,
            dest,
            t,
            280,
            52,
            isUltimate ? 0.55 : 0.32,
            'triangle',
            0.3 * scale,
          );
          this.triggerPitchSweep(
            ctx,
            dest,
            t + 0.03,
            292,
            49,
            isUltimate ? 0.55 : 0.3,
            'sine',
            0.24 * scale,
          );
          this.triggerFilteredNoise(ctx, dest, t, 0.36, 360, 2.5, 0.18 * scale, 'lowpass');
          break;
        }
        case 'jade': {
          this.triggerWoodblockOrJade(ctx, dest, t, NOTE.D5, 0.35, 0.26 * scale);
          this.triggerSineTone(ctx, dest, t + 0.04, NOTE.G5, 0.45, 0.18 * scale);
          if (isUltimate) {
            this.triggerGuzhengPluck(ctx, dest, t + 0.08, NOTE.B4, 1.1, 0.26);
            this.triggerBambooFlute(ctx, dest, t + 0.14, NOTE.D5, 0.6, 0.18);
          }
          break;
        }
      }

      if (isUltimate) {
        this.triggerDrumHit(ctx, dest, t, 145, 45, 0.32, 0.28);
      }
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playHit(isCrit: boolean, pan?: number): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('hit', 45)) return;

    try {
      const t = ctx.currentTime;
      const dest = this.resolvePanDest(ctx, this.sfxGain, pan, 800);
      if (isCrit) {
        this.triggerDrumHit(ctx, dest, t, 190, 44, 0.24, 0.36);
        this.triggerFilteredNoise(ctx, dest, t, 0.12, 2400, 1.4, 0.22, 'highpass', 900);
        this.triggerSineTone(ctx, dest, t + 0.01, NOTE.A5, 0.18, 0.16);
      } else {
        this.triggerDrumHit(ctx, dest, t, 150, 56, 0.16, 0.24);
        this.triggerFilteredNoise(ctx, dest, t, 0.07, 1300, 1.8, 0.14, 'bandpass');
      }
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playShield(pan?: number): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('shield', 60)) return;

    try {
      const t = ctx.currentTime;
      const dest = this.resolvePanDest(ctx, this.sfxGain, pan, 1400);
      // 玄甲凝盾清磬声: resonant stone chime + firm low barrier pulse
      this.triggerBianzhong(ctx, dest, t, NOTE.A4, 0.95, 0.24);
      this.triggerWoodblockOrJade(ctx, dest, t + 0.015, NOTE.E5, 0.32, 0.2);
      this.triggerDrumHit(ctx, dest, t, 118, 62, 0.18, 0.18);
      this.triggerShimmerHarmonic(ctx, dest, t + 0.03, NOTE.A4, 0.7, 0.12);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playHeal(pan?: number): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('heal', 60)) return;

    try {
      const t = ctx.currentTime;
      const dest = this.resolvePanDest(ctx, this.sfxGain, pan, 1200);
      // 甘露回春水滴玉音: bright upward droplet pop + jade dew harmonics
      this.triggerPitchSweep(ctx, dest, t, NOTE.D5, NOTE.D6, 0.12, 'sine', 0.18);
      this.triggerWoodblockOrJade(ctx, dest, t + 0.04, NOTE.G5, 0.35, 0.17);
      this.triggerSineTone(ctx, dest, t + 0.09, NOTE.A5, 0.42, 0.14);
      this.triggerShimmerHarmonic(ctx, dest, t + 0.08, NOTE.D5, 0.65, 0.1);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playBuff(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('buff', 60)) return;

    try {
      const t = ctx.currentTime;
      // 灵气振奋上扬宫商: brisk ascending pentatonic uplift
      const rise = [NOTE.D5, NOTE.E5, NOTE.G5, NOTE.A5];
      rise.forEach((freq, idx) => {
        const offset = idx * 0.042;
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + offset, freq, 0.55, 0.18);
      });
      this.triggerBambooFlute(ctx, this.sfxGain, t + 0.08, NOTE.A5, 0.45, 0.14);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.12, NOTE.D5, 0.6, 0.1);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playDebuff(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('debuff', 60)) return;

    try {
      const t = ctx.currentTime;
      // 破甲厄音下行弦震: descending string bend + eerie metallic damp
      this.triggerPitchSweep(ctx, this.sfxGain, t, NOTE.A4, NOTE.E4, 0.24, 'triangle', 0.2);
      this.triggerPitchSweep(ctx, this.sfxGain, t + 0.05, NOTE.G4, NOTE.D4, 0.28, 'sawtooth', 0.1);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.18, 950, 2.4, 0.12, 'bandpass', 360);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playArtifactCast(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // 太古法宝钟鼎齐鸣: bronze cauldron gong + bianzhong chord + golden guzheng sweep
      this.triggerDrumHit(ctx, this.sfxGain, t, 140, 42, 0.34, 0.34);
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.02, NOTE.D3, 1.9, 0.3);
      this.triggerBianzhong(ctx, this.sfxGain, t + 0.05, NOTE.D5, 1.35, 0.24);
      this.triggerBianzhong(ctx, this.sfxGain, t + 0.12, NOTE.A5, 1.4, 0.2);
      const chord = [NOTE.D4, NOTE.G4, NOTE.A4, NOTE.D5, NOTE.A5];
      chord.forEach((freq, idx) => {
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + 0.04 + idx * 0.045, freq, 1.25, 0.22);
      });
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.16, NOTE.D5, 1.2, 0.16);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playStarUp(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // 升星凝元五声清响: pure 5-tone crystalline pentatonic ascent
      const fiveTones = [NOTE.D5, NOTE.E5, NOTE.G5, NOTE.A5, NOTE.D6];
      fiveTones.forEach((freq, idx) => {
        const offset = idx * 0.055;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.3, 0.2);
        this.triggerGuzhengPluck(ctx, this.sfxGain!, t + offset, freq, 0.8, 0.18);
      });
      this.triggerBianzhong(ctx, this.sfxGain, t + 0.22, NOTE.D5, 1.15, 0.2);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.24, NOTE.A5, 1.1, 0.14);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playRebirth(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      // 重塑还元水袖风铃: flowing silk breeze + cascading wind chimes + gentle flute
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.42, 650, 2.8, 0.14, 'bandpass', 2400);
      const chimes = [NOTE.D6, NOTE.A5, NOTE.G5, NOTE.E5, NOTE.D5, NOTE.G5, NOTE.D6];
      chimes.forEach((freq, idx) => {
        const offset = 0.03 + idx * 0.052;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.34, 0.17);
        this.triggerSineTone(ctx, this.sfxGain!, t + offset, freq, 0.45, 0.1);
      });
      this.triggerBambooFlute(ctx, this.sfxGain, t + 0.18, NOTE.D5, 0.7, 0.15);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.24, NOTE.D5, 1.0, 0.13);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playDotTick(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('dot', 65)) return;

    try {
      const t = ctx.currentTime;
      // 灼烧/剧毒轻微蚀音: subtle dry fizz + brief low tick
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.075, 2200, 2.6, 0.09, 'bandpass', 1100);
      this.triggerPitchSweep(ctx, this.sfxGain, t, 310, 140, 0.08, 'sine', 0.08);
    } catch {
      // Safe no-op when audio nodes fail
    }
  }

  public playVictory(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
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
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playDefeat(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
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
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playReward(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const chimes = [NOTE.D5, NOTE.G5, NOTE.A5, NOTE.D6];
      chimes.forEach((freq, idx) => {
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + idx * 0.065, freq, 0.28, 0.22);
        this.triggerSineTone(ctx, this.sfxGain!, t + idx * 0.065, freq, 0.34, 0.12);
      });
    } catch {
      // Safe no-op in headless/restricted contexts
    }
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
      this.triggerWarHorn(ctx, this.sfxGain, t, NOTE.D3, 0.95, 0.26);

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

  public playKoImpact(pan?: number): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;

    try {
      const t = ctx.currentTime;
      const dest = this.resolvePanDest(ctx, this.sfxGain, pan, 1600);
      // Low resonant taiko slam
      this.triggerDrumHit(ctx, dest, t, NOTE.D2 * 1.45, 30, 0.45, 0.42);
      // Ink-whoosh decay
      this.triggerFilteredNoise(ctx, dest, t + 0.01, 0.48, 1400, 1.8, 0.22, 'bandpass', 220);
      this.triggerPitchSweep(ctx, dest, t, 180, 46, 0.36, 'triangle', 0.2);
      this.triggerTempleGong(ctx, dest, t + 0.02, NOTE.D2, 1.35, 0.22);
    } catch {
      // Safe no-op if audio nodes fail when triggered rapidly
    }
  }

  public playBossRoar(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('boss_roar', 120)) return;

    try {
      const t = ctx.currentTime;
      // 洪荒凶兽震啸: deep beast growl + sub taiko + bronze gong rumble
      this.triggerDrumHit(ctx, this.sfxGain, t, NOTE.D2 * 1.4, 28, 0.55, 0.42);
      this.triggerPitchSweep(ctx, this.sfxGain, t, 165, 58, 0.65, 'sawtooth', 0.18);
      this.triggerPitchSweep(ctx, this.sfxGain, t + 0.04, 148, 49, 0.62, 'triangle', 0.24);
      this.triggerFilteredNoise(ctx, this.sfxGain, t, 0.55, 520, 1.8, 0.22, 'bandpass', 180);
      this.triggerTempleGong(ctx, this.sfxGain, t + 0.03, NOTE.D2, 2.0, 0.28);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playRuneSalvage(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('rune_salvage', 60)) return;

    try {
      const t = ctx.currentTime;
      // 符印熔炼分解: jade crack + descending metallic sparks + essence absorption
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.A5, 0.16, 0.2);
      this.triggerFilteredNoise(ctx, this.sfxGain, t + 0.01, 0.22, 2400, 1.9, 0.15, 'bandpass', 620);
      this.triggerPitchSweep(ctx, this.sfxGain, t + 0.04, NOTE.D5, NOTE.D4, 0.28, 'triangle', 0.18);
      this.triggerBianzhong(ctx, this.sfxGain, t + 0.08, NOTE.G4, 0.75, 0.18);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.12, NOTE.D5, 0.65, 0.11);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playPresetSwitch(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('preset_switch', 45)) return;

    try {
      const t = ctx.currentTime;
      // 阵型预设切换: crisp jade seal double-tap + fifth lift
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t, NOTE.D5, 0.14, 0.18);
      this.triggerWoodblockOrJade(ctx, this.sfxGain, t + 0.055, NOTE.A5, 0.2, 0.18);
      this.triggerGuzhengPluck(ctx, this.sfxGain, t + 0.03, NOTE.D5, 0.55, 0.15);
    } catch {
      // Safe no-op in headless/restricted contexts
    }
  }

  public playComboChargeReady(): void {
    const ctx = this.prepareSfxContext();
    if (!ctx || !this.sfxGain) return;
    if (!this.canPlayThrottled('combo_ready', 120)) return;

    try {
      const t = ctx.currentTime;
      // 合击蓄能就绪: crystalline bianzhong + bright pentatonic triad shimmer
      const triad = [NOTE.G5, NOTE.A5, NOTE.D6];
      triad.forEach((freq, idx) => {
        const offset = idx * 0.055;
        this.triggerWoodblockOrJade(ctx, this.sfxGain!, t + offset, freq, 0.32, 0.18);
        this.triggerSineTone(ctx, this.sfxGain!, t + offset, freq, 0.42, 0.12);
      });
      this.triggerBianzhong(ctx, this.sfxGain, t + 0.06, NOTE.D5, 1.15, 0.2);
      this.triggerShimmerHarmonic(ctx, this.sfxGain, t + 0.12, NOTE.A5, 0.95, 0.14);
    } catch {
      // Safe no-op in headless/restricted contexts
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

  private isDocumentHidden(): boolean {
    return typeof document !== 'undefined' && Boolean(document.hidden);
  }

  private hookVisibilityChange(): void {
    if (this.visibilityHooked || typeof document === 'undefined') return;
    if (typeof document.addEventListener !== 'function') return;
    this.visibilityHooked = true;

    const onVisibilityChange = () => {
      try {
        if (document.hidden) {
          this.handleVisibilityHidden();
        } else {
          this.handleVisibilityVisible();
        }
      } catch {
        // Ignore visibility errors in restricted or mocked environments
      }
    };

    try {
      document.addEventListener('visibilitychange', onVisibilityChange);
    } catch {
      // Ignore in non-DOM test mocks
    }
  }

  private handleVisibilityHidden(): void {
    const hadActiveBgm =
      this.bgmTimer !== null ||
      (this.settings.bgmEnabled &&
        (this.currentBgmMode !== null || this.pendingBgmMode !== null));
    this.pausedByVisibility = hadActiveBgm;
    this.stopSchedulerOnly();

    if (this.ctx && this.ctx.state === 'running' && typeof this.ctx.suspend === 'function') {
      try {
        void this.ctx.suspend().catch(() => {
          // Ignore suspend errors in restricted/headless environments
        });
      } catch {
        // Ignore suspend errors
      }
    }
  }

  private handleVisibilityVisible(): void {
    const resumeMode = this.currentBgmMode ?? this.pendingBgmMode;
    const shouldResumeBgm =
      this.settings.bgmEnabled &&
      resumeMode !== null &&
      (this.pausedByVisibility || this.unlocked);
    this.pausedByVisibility = false;

    if (!this.ctx || !shouldResumeBgm || !resumeMode) return;

    try {
      if (this.ctx.state === 'suspended' && typeof this.ctx.resume === 'function') {
        void this.ctx
          .resume()
          .then(() => {
            if (this.isDocumentHidden()) return;
            if (!this.ctx || !this.settings.bgmEnabled) return;
            const activeMode = this.currentBgmMode ?? this.pendingBgmMode;
            if (!activeMode) return;
            this.nextNoteTime = this.ctx.currentTime + 0.06;
            this.padStopTime = 0;
            this.scheduleBgmWindow(activeMode);
          })
          .catch(() => {
            // Ignore resume errors
          });
      }
    } catch {
      // Ignore resume errors
    }

    if (!this.unlocked) return;

    this.nextNoteTime = this.ctx.currentTime + 0.06;
    this.padStopTime = 0;
    if (this.currentBgmMode === resumeMode && this.bgmSessionGain) {
      this.startBgmSchedulerLoop(resumeMode);
    } else {
      this.startBgm(resumeMode);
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

  private canPlayThrottled(category: string, cooldownMs: number): boolean {
    if (cooldownMs <= 0) return true;
    const now = Date.now();
    const prev = this.lastSfxTimes.get(category);
    if (prev !== undefined && now - prev < cooldownMs) {
      return false;
    }
    this.lastSfxTimes.set(category, now);
    return true;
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
    this.hookVisibilityChange();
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
      this.pannerSupported = typeof ctx.createStereoPanner === 'function';
      this.initReverbBus(ctx, masterGain);

      this.syncGains();
      return ctx;
    } catch {
      return null;
    }
  }

  private initReverbBus(ctx: AudioContext, masterGain: GainNode): void {
    try {
      if (typeof ctx.createConvolver !== 'function') return;
      const convolver = ctx.createConvolver();
      convolver.buffer = this.createImpulseResponseBuffer(ctx, 1.3, 2.6);
      const wetGain = ctx.createGain();
      wetGain.gain.value = 0.18;

      const bgmSend = ctx.createGain();
      bgmSend.gain.value = this.settings.bgmEnabled ? 1 : 0;

      const sfxSend = ctx.createGain();
      sfxSend.gain.value = this.settings.sfxEnabled ? 1 : 0;

      bgmSend.connect(convolver);
      sfxSend.connect(convolver);
      convolver.connect(wetGain);
      wetGain.connect(masterGain);

      this.reverbConvolver = convolver;
      this.reverbWetGain = wetGain;
      this.bgmReverbSend = bgmSend;
      this.sfxReverbSend = sfxSend;
    } catch {
      // Zero-error fallback in mock/headless or unsupported environments
      this.reverbConvolver = null;
      this.reverbWetGain = null;
      this.bgmReverbSend = null;
      this.sfxReverbSend = null;
    }
  }

  private createImpulseResponseBuffer(
    ctx: AudioContext,
    durationSec: number,
    decayCurve: number,
  ): AudioBuffer {
    const sampleRate = Math.max(8000, ctx.sampleRate || 44100);
    const length = Math.max(1, Math.floor(sampleRate * durationSec));
    const buffer = ctx.createBuffer(2, length, sampleRate);
    const fadeInSamples = Math.max(1, Math.floor(sampleRate * 0.008));

    for (let ch = 0; ch < 2; ch += 1) {
      const data = buffer.getChannelData(ch);
      let lp = 0;
      for (let i = 0; i < length; i += 1) {
        const progress = i / length;
        const env = Math.pow(1 - progress, decayCurve);
        const attack = i < fadeInSamples ? i / fadeInSamples : 1;
        const white = Math.random() * 2 - 1;
        // Mild high-frequency damping for warm wooden temple-hall acoustics
        lp = lp * 0.35 + white * 0.65;
        data[i] = lp * env * attack;
      }
    }

    return buffer;
  }

  private resolvePanDest(
    ctx: AudioContext,
    baseDest: AudioNode,
    pan?: number,
    cleanupMs = 1800,
  ): AudioNode {
    if (
      typeof pan !== 'number' ||
      !Number.isFinite(pan) ||
      Math.abs(pan) <= 0.005 ||
      !this.pannerSupported ||
      typeof ctx.createStereoPanner !== 'function'
    ) {
      return baseDest;
    }

    try {
      const panner = ctx.createStereoPanner();
      const clamped = Math.max(-1, Math.min(1, pan));
      if (panner.pan && typeof panner.pan.setValueAtTime === 'function') {
        panner.pan.setValueAtTime(clamped, ctx.currentTime);
      } else if (panner.pan) {
        panner.pan.value = clamped;
      }
      panner.connect(baseDest);

      const timer = setTimeout(() => {
        try {
          panner.disconnect();
        } catch {
          // Ignore disconnect errors if context closed
        }
      }, cleanupMs);
      if (
        typeof timer === 'object' &&
        timer !== null &&
        'unref' in timer &&
        typeof (timer as { unref?: () => void }).unref === 'function'
      ) {
        (timer as { unref: () => void }).unref();
      }

      return panner;
    } catch {
      return baseDest;
    }
  }

  private connectWithReverb(node: AudioNode, dest: AudioNode, sendWet: boolean): void {
    node.connect(dest);
    if (!sendWet || !this.reverbConvolver || !this.reverbWetGain) return;
    try {
      const isBgm = dest === this.bgmSessionGain || dest === this.bgmGain;
      const sendNode = isBgm ? this.bgmReverbSend : this.sfxReverbSend;
      if (sendNode) {
        node.connect(sendNode);
      }
    } catch {
      // Ignore reverb routing errors in mock contexts
    }
  }

  private autoDisconnectOnEnded(
    source: AudioScheduledSourceNode,
    nodesToDisconnect: AudioNode[] = [],
  ): void {
    try {
      source.onended = () => {
        try {
          source.disconnect();
        } catch {
          // Ignore disconnect errors if context closed
        }
        for (const node of nodesToDisconnect) {
          try {
            node.disconnect();
          } catch {
            // Ignore disconnect errors
          }
        }
      };
    } catch {
      // Ignore in environments where onended is unsupported
    }
  }

  private syncGains(): void {
    if (!this.ctx || !this.masterGain || !this.bgmGain || !this.sfxGain) return;
    const now = this.ctx.currentTime;
    const master = clampVolume(this.settings.volume);
    const bgm = this.settings.bgmEnabled ? 0.42 : 0;
    const sfx = this.settings.sfxEnabled ? 0.85 : 0;

    this.masterGain.gain.setTargetAtTime(master, now, 0.02);
    this.bgmGain.gain.setTargetAtTime(bgm, now, this.settings.bgmEnabled ? 0.03 : 0.14);
    this.sfxGain.gain.setTargetAtTime(sfx, now, 0.02);

    if (this.bgmReverbSend) {
      this.bgmReverbSend.gain.setTargetAtTime(
        this.settings.bgmEnabled ? 1 : 0,
        now,
        this.settings.bgmEnabled ? 0.03 : 0.14,
      );
    }
    if (this.sfxReverbSend) {
      this.sfxReverbSend.gain.setTargetAtTime(this.settings.sfxEnabled ? 1 : 0, now, 0.02);
    }
  }

  private createBgmSessionGain(ctx: AudioContext): void {
    if (!this.bgmGain) return;
    const now = ctx.currentTime;
    const sessionGain = ctx.createGain();
    sessionGain.gain.setValueAtTime(0.0001, now);
    sessionGain.gain.linearRampToValueAtTime(1.0, now + 0.45);
    sessionGain.connect(this.bgmGain);
    this.bgmSessionGain = sessionGain;
  }

  private startBgmSchedulerLoop(mode: BgmMode): void {
    this.stopSchedulerOnly();
    const lookaheadMs = 180;
    this.scheduleBgmWindow(mode);
    this.bgmTimer = setInterval(() => {
      this.scheduleBgmWindow(mode);
    }, lookaheadMs);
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

  private getStepDuration(mode: BgmMode): number {
    switch (mode) {
      case 'home':
        return 0.42;
      case 'battle':
        return this.tensionLevel === 2 ? 0.21 : this.tensionLevel === 1 ? 0.225 : 0.24;
      case 'boss':
        return this.tensionLevel === 2 ? 0.185 : this.tensionLevel === 1 ? 0.198 : 0.21;
      case 'summon':
        return 0.34;
      case 'victory':
        return 0.27;
    }
  }

  private scheduleBgmWindow(mode: BgmMode): void {
    const dest = this.bgmSessionGain ?? this.bgmGain;
    if (!this.ctx || !dest || !this.settings.bgmEnabled) return;
    if (this.isDocumentHidden()) return;
    if (this.ctx.state !== 'running') return;

    if (this.nextNoteTime < this.ctx.currentTime - 0.1) {
      this.nextNoteTime = this.ctx.currentTime + 0.04;
    }

    const stepSec = this.getStepDuration(mode);
    const horizon = this.ctx.currentTime + 0.45;
    while (this.nextNoteTime < horizon) {
      this.scheduleBgmBeat(mode, dest, this.nextNoteTime, this.bgmStep);
      this.nextNoteTime += stepSec;
      this.bgmStep += 1;
    }
  }

  private scheduleBgmBeat(mode: BgmMode, dest: AudioNode, t: number, step: number): void {
    if (!this.ctx) return;
    const s64 = ((step % 64) + 64) % 64;

    // Warm ambient pad gently shifting across A/B/C sections
    if (t >= this.padStopTime - 0.35) {
      const padDur = mode === 'home' || mode === 'summon' ? 3.8 : 2.6;
      const root =
        mode === 'boss'
          ? s64 >= 32 && s64 < 48
            ? NOTE.G2
            : NOTE.D3
          : s64 < 16
            ? NOTE.D3
            : s64 < 32
              ? NOTE.G3
              : s64 < 48
                ? NOTE.E3
                : NOTE.A3;
      const fifth =
        mode === 'boss'
          ? s64 >= 32 && s64 < 48
            ? NOTE.D3
            : NOTE.A3
          : s64 < 16
            ? NOTE.A3
            : s64 < 32
              ? NOTE.D4
              : s64 < 48
                ? NOTE.B3
                : NOTE.E4;
      const padGain = mode === 'home' || mode === 'summon' ? 0.14 : 0.11;
      this.triggerAmbientPad(this.ctx, dest, t, root, fifth, padDur, padGain);
      this.padStopTime = t + padDur;
    }

    if (mode === 'home') {
      const idx = HOME_MELODY_64[s64];
      if (idx >= 0) {
        const gain = s64 >= 48 ? 0.25 : 0.23;
        this.triggerGuzhengPluck(this.ctx, dest, t, PENTATONIC_SCALE[idx], 1.4, gain);
      }
      // Subtle bass drone pluck per half-bar
      if (s64 % 8 === 0) {
        const bass = s64 >= 16 && s64 < 32 ? NOTE.G3 : s64 >= 32 && s64 < 48 ? NOTE.E3 : NOTE.D3;
        this.triggerGuzhengPluck(this.ctx, dest, t, bass, 1.85, 0.17);
      }
      // Bamboo flute call-and-response across A/B/C
      if (s64 === 4 || s64 === 36) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 1.15, 0.12);
      } else if (s64 === 12 || s64 === 28) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.D5, 1.05, 0.12);
      } else if (s64 === 20 || s64 === 44) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.E5, 1.1, 0.12);
      } else if (s64 === 52) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.G5, 1.25, 0.13);
      }
      // Occasional Bianzhong harmonic overtones
      if (s64 === 16 || s64 === 48) {
        this.triggerBianzhong(this.ctx, dest, t, s64 === 48 ? NOTE.D5 : NOTE.A4, 2.2, 0.11);
      } else if (s64 === 32 || s64 === 56) {
        this.triggerShimmerHarmonic(this.ctx, dest, t, NOTE.D5, 1.4, 0.08);
      }
      return;
    }

    if (mode === 'battle') {
      const idx = BATTLE_MELODY_64[s64];
      const freq = PENTATONIC_SCALE[idx];
      const tensionBoost = this.tensionLevel * 0.025;

      // Section B / C feature brisk guzheng tremolo (疾风古筝轮指) on accented beats
      if (
        (s64 >= 16 && s64 < 48 && s64 % 8 === 0) ||
        s64 === 48 ||
        s64 === 56 ||
        (this.tensionLevel === 2 && s64 % 8 === 4)
      ) {
        this.triggerGuzhengTremolo(this.ctx, dest, t, freq, 3, 0.055, 0.18 + tensionBoost);
      } else {
        this.triggerGuzhengPluck(this.ctx, dest, t, freq, 0.72, 0.22 + tensionBoost);
      }

      // War drum groove + dramatic drum fill turnaround (战鼓过门) + dynamic tension pulse
      if (s64 >= 58) {
        this.triggerDrumHit(this.ctx, dest, t, 140 + (s64 - 58) * 12, 48, 0.16, 0.26);
      } else if (s64 % 4 === 0) {
        this.triggerDrumHit(this.ctx, dest, t, 125, 46, 0.22, 0.28 + tensionBoost);
      } else if (s64 % 4 === 2) {
        this.triggerDrumHit(this.ctx, dest, t, 165, 70, 0.12, 0.16 + tensionBoost * 0.6);
      } else if (this.tensionLevel >= 1 && s64 % 4 === 3) {
        this.triggerDrumHit(this.ctx, dest, t, 185, 82, 0.09, 0.11 + this.tensionLevel * 0.03);
      }

      // Bamboo flute phrases
      if (s64 === 0 || s64 === 32) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.D5, 0.65, 0.15);
      } else if (s64 === 8 || s64 === 40) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 0.6, 0.15);
      } else if (s64 === 20 || s64 === 52) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.G5, 0.6, 0.15);
      }

      // Battle war horn calls entering B and C sections (and extra call at tension 2)
      if (s64 === 16 || s64 === 48 || (this.tensionLevel === 2 && s64 === 32)) {
        this.triggerWarHorn(this.ctx, dest, t, s64 === 48 ? NOTE.A2 * 2 : NOTE.D3, 0.85, 0.16);
      }
      return;
    }

    if (mode === 'boss') {
      const idx = BOSS_MELODY_64[s64];
      const freq = PENTATONIC_SCALE[idx];
      const tensionBoost = this.tensionLevel * 0.025;

      if ((s64 >= 32 && s64 % 8 === 4) || (this.tensionLevel === 2 && s64 % 8 === 0)) {
        this.triggerGuzhengTremolo(this.ctx, dest, t, freq, 3, 0.048, 0.2 + tensionBoost);
      } else {
        this.triggerGuzhengPluck(this.ctx, dest, t, freq, 0.58, 0.24 + tensionBoost);
      }

      // Heavy primordial taiko + syncopated oppression + climax fill
      if (s64 >= 56 && s64 % 2 === 0) {
        this.triggerDrumHit(this.ctx, dest, t, NOTE.D2 * 1.5, 34, 0.28, 0.4);
      } else if (s64 % 4 === 0) {
        this.triggerDrumHit(this.ctx, dest, t, NOTE.D2 * 1.35, 34, 0.34, 0.42 + tensionBoost);
        this.triggerFilteredNoise(this.ctx, dest, t, 0.055, 680, 1.6, 0.14, 'bandpass');
      } else if (s64 % 4 === 2) {
        this.triggerDrumHit(this.ctx, dest, t, NOTE.A2, 52, 0.2, 0.26 + tensionBoost * 0.6);
      } else if (s64 % 8 === 7 || (this.tensionLevel >= 1 && s64 % 4 === 3)) {
        this.triggerDrumHit(this.ctx, dest, t, NOTE.E3, 68, 0.12, 0.18);
      }

      // Deep bronze bell tolls across sections
      if (s64 === 0 || s64 === 32 || s64 === 48) {
        this.triggerTempleGong(this.ctx, dest, t, NOTE.D2, 2.0, 0.22);
      } else if (s64 === 16) {
        this.triggerTempleGong(this.ctx, dest, t, NOTE.A2, 1.8, 0.18);
      }

      if (s64 % 8 === 0) {
        this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.D2, 1.15, 0.25);
      } else if (s64 % 8 === 4) {
        this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.A2, 0.9, 0.2);
      }

      if (s64 === 2 || s64 === 34) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.E5, 0.55, 0.16);
      } else if (s64 === 10 || s64 === 42 || s64 === 50) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 0.65, 0.18);
      }
      if (s64 === 24 || s64 === 48 || (this.tensionLevel === 2 && s64 === 8)) {
        this.triggerWarHorn(this.ctx, dest, t, NOTE.D3, 0.9, 0.18);
      }
      return;
    }

    if (mode === 'summon') {
      const idx = SUMMON_MELODY_64[s64];
      if (idx >= 0) {
        this.triggerGuzhengPluck(this.ctx, dest, t, PENTATONIC_SCALE[idx], 1.35, 0.22);
      }
      if (s64 % 16 === 0) {
        this.triggerBianzhong(this.ctx, dest, t, s64 === 32 ? NOTE.G4 : NOTE.D4, 1.9, 0.15);
      }
      if (s64 % 8 === 4) {
        this.triggerShimmerHarmonic(this.ctx, dest, t, NOTE.D5, 1.2, 0.1);
      }
      if (s64 === 8 || s64 === 40) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 1.0, 0.13);
      } else if (s64 === 24 || s64 === 52) {
        this.triggerBambooFlute(this.ctx, dest, t, NOTE.D5, 1.05, 0.13);
      }
      return;
    }

    // 'victory' mode: celebratory 64-step pentatonic triumph
    const idx = VICTORY_MELODY_64[s64];
    if (idx >= 0) {
      this.triggerGuzhengPluck(this.ctx, dest, t, PENTATONIC_SCALE[idx], 1.05, 0.24);
    }
    if (s64 % 8 === 0) {
      this.triggerDrumHit(this.ctx, dest, t, 130, 48, 0.22, 0.22);
      this.triggerGuzhengPluck(this.ctx, dest, t, NOTE.D3, 1.2, 0.18);
    } else if (s64 % 8 === 4) {
      this.triggerDrumHit(this.ctx, dest, t, 160, 68, 0.14, 0.15);
    }
    if (s64 === 0 || s64 === 48) {
      this.triggerTempleGong(this.ctx, dest, t, NOTE.D3, 1.8, 0.2);
    }
    if (s64 === 4 || s64 === 28 || s64 === 56) {
      this.triggerBambooFlute(this.ctx, dest, t, NOTE.A5, 0.85, 0.16);
    } else if (s64 === 16 || s64 === 40) {
      this.triggerBianzhong(this.ctx, dest, t, NOTE.D5, 1.4, 0.15);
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
    filter.frequency.exponentialRampToValueAtTime(
      Math.max(380, freq * 1.4),
      time + duration * 0.55,
    );

    env.gain.setValueAtTime(0.0001, time);
    env.gain.linearRampToValueAtTime(gainAmount, time + 0.006);
    env.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    osc1.connect(filter);
    osc2.connect(osc2Gain);
    osc2Gain.connect(filter);
    filter.connect(env);
    this.connectWithReverb(env, dest, true);

    this.autoDisconnectOnEnded(osc1, [filter, env]);
    this.autoDisconnectOnEnded(osc2, [osc2Gain]);

    osc1.start(time);
    osc2.start(time);
    osc1.stop(time + duration + 0.03);
    osc2.stop(time + duration + 0.03);
  }

  private triggerGuzhengTremolo(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    freq: number,
    count: number,
    spacing: number,
    gainAmount: number,
  ): void {
    for (let i = 0; i < count; i += 1) {
      const weight = i === 0 ? 1 : 0.72 + i * 0.08;
      this.triggerGuzhengPluck(ctx, dest, time + i * spacing, freq, 0.55, gainAmount * weight);
    }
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
    this.connectWithReverb(env, dest, true);

    this.autoDisconnectOnEnded(oscA, [filter, env]);
    this.autoDisconnectOnEnded(oscB);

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
    this.connectWithReverb(env, dest, true);

    this.autoDisconnectOnEnded(osc, [env]);
    this.autoDisconnectOnEnded(lfo, [lfoGain]);

    osc.start(time);
    lfo.start(time);
    osc.stop(time + duration + 0.04);
    lfo.stop(time + duration + 0.04);

    // Soft breathy onset (kept dry for crisp articulation)
    this.triggerFilteredNoise(
      ctx,
      dest,
      time,
      Math.min(0.18, duration * 0.3),
      freq * 2.2,
      3.5,
      gainAmount * 0.2,
      'bandpass',
    );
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
    // Dry transient impact
    env.connect(dest);

    this.autoDisconnectOnEnded(osc, [env]);
    this.autoDisconnectOnEnded(overtone, [overGain]);

    osc.start(time);
    overtone.start(time);
    osc.stop(time + duration + 0.02);
    overtone.stop(time + duration + 0.02);
  }

  private triggerBianzhong(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    baseFreq: number,
    duration: number,
    gainAmount: number,
  ): void {
    // Ancient bronze Bianzhong chime: dual-tone elliptic bell partials
    const partials = [
      { ratio: 1, weight: 0.56, type: 'triangle' as OscillatorType },
      { ratio: 2.0, weight: 0.24, type: 'sine' as OscillatorType },
      { ratio: 2.4, weight: 0.14, type: 'sine' as OscillatorType },
      { ratio: 3.16, weight: 0.08, type: 'sine' as OscillatorType },
    ];

    partials.forEach((p, idx) => {
      const osc = ctx.createOscillator();
      const env = ctx.createGain();
      osc.type = p.type;
      osc.frequency.setValueAtTime(baseFreq * p.ratio, time);

      const peak = gainAmount * p.weight;
      env.gain.setValueAtTime(0.0001, time);
      env.gain.linearRampToValueAtTime(peak, time + 0.008);
      env.gain.exponentialRampToValueAtTime(0.0001, time + duration * (1 - idx * 0.12));

      osc.connect(env);
      this.connectWithReverb(env, dest, true);
      this.autoDisconnectOnEnded(osc, [env]);

      osc.start(time);
      osc.stop(time + duration + 0.04);
    });
  }

  private triggerWarHorn(
    ctx: AudioContext,
    dest: AudioNode,
    time: number,
    baseFreq: number,
    duration: number,
    gainAmount: number,
  ): void {
    const hornOsc1 = ctx.createOscillator();
    const hornOsc2 = ctx.createOscillator();
    const hornFilter = ctx.createBiquadFilter();
    const hornEnv = ctx.createGain();

    hornOsc1.type = 'sawtooth';
    hornOsc1.frequency.setValueAtTime(baseFreq * 0.92, time);
    hornOsc1.frequency.exponentialRampToValueAtTime(baseFreq, time + 0.14);

    hornOsc2.type = 'triangle';
    hornOsc2.frequency.setValueAtTime(baseFreq * 1.5 * 0.95, time);
    hornOsc2.frequency.exponentialRampToValueAtTime(baseFreq * 1.5, time + 0.16);

    hornFilter.type = 'lowpass';
    hornFilter.Q.setValueAtTime(1.8, time);
    hornFilter.frequency.setValueAtTime(420, time);
    hornFilter.frequency.linearRampToValueAtTime(980, time + 0.18);
    hornFilter.frequency.exponentialRampToValueAtTime(480, time + duration * 0.95);

    hornEnv.gain.setValueAtTime(0.0001, time);
    hornEnv.gain.linearRampToValueAtTime(gainAmount, time + 0.12);
    hornEnv.gain.setValueAtTime(gainAmount * 0.92, time + duration * 0.58);
    hornEnv.gain.exponentialRampToValueAtTime(0.0001, time + duration);

    hornOsc1.connect(hornFilter);
    hornOsc2.connect(hornFilter);
    hornFilter.connect(hornEnv);
    this.connectWithReverb(hornEnv, dest, true);

    this.autoDisconnectOnEnded(hornOsc1, [hornFilter, hornEnv]);
    this.autoDisconnectOnEnded(hornOsc2);

    hornOsc1.start(time);
    hornOsc2.start(time);
    hornOsc1.stop(time + duration + 0.05);
    hornOsc2.stop(time + duration + 0.05);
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
      this.connectWithReverb(env, dest, true);
      this.autoDisconnectOnEnded(osc, [env]);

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
    // Percussion kept dry for punchy transient impact
    env.connect(dest);
    this.autoDisconnectOnEnded(osc, [env]);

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
      this.connectWithReverb(env, dest, true);
      this.autoDisconnectOnEnded(osc, [env]);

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
    this.autoDisconnectOnEnded(osc, [env]);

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
    this.autoDisconnectOnEnded(osc, [env]);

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
    // Dry noise bursts keep attack crisp
    env.connect(dest);
    this.autoDisconnectOnEnded(src, [filter, env]);

    src.start(time);
    src.stop(time + duration + 0.03);
  }
}

export const guofengAudio = new GuofengAudio();
