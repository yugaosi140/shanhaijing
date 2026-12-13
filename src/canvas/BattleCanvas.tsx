import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { getBeastArtUrl, getSceneArtUrl } from '../assets/artManifest';
import { guofengAudio } from '../audio';
import {
  ArenaIcon,
  BattlePauseIcon,
  BattlePlayIcon,
  BattleSkipIcon,
  BattleSpeedIcon,
  CrownSealIcon,
  ShieldAuraIcon,
  SparkSealIcon,
  TrophyCupIcon,
} from '../components/icons';
import type {
  BattleBuff,
  BattleEvent,
  BattleSnapshot,
  BattleUnitState,
  SkillEffectType,
  StageBackdrop,
  VfxStyle,
} from '../types/game';
import { drawBeast } from './beastRenderer';
import { VfxSystem } from './vfxSystem';

// Module-level async image preload cache (safe in Node / headless environments)
const IMAGE_CACHE = new Map<string, HTMLImageElement>();

function isImageReady(img: HTMLImageElement | null | undefined): img is HTMLImageElement {
  return Boolean(img && img.complete && img.naturalWidth > 0 && img.naturalHeight > 0);
}

function getCachedImage(url: string | null | undefined): HTMLImageElement | null {
  if (!url || typeof Image === 'undefined') {
    return null;
  }
  let img = IMAGE_CACHE.get(url);
  if (!img) {
    img = new Image();
    img.decoding = 'async';
    img.src = url;
    IMAGE_CACHE.set(url, img);
  }
  return isImageReady(img) ? img : null;
}

function preloadImage(url: string | null | undefined): void {
  void getCachedImage(url);
}

export interface BattleCanvasProps {
  snapshot: BattleSnapshot;
  title: string;
  onComplete: (snapshot: BattleSnapshot) => void;
  onClose: () => void;
  artifactName?: string | null;
  relicCount?: number;
  sectTechBonusCount?: number;
  modeLabel?: string;
}

interface RenderUnit extends BattleUnitState {
  baseX: number;
  baseY: number;
  offsetX: number;
  offsetY: number;
  targetOffsetX: number;
  targetOffsetY: number;
  animState: 'idle' | 'attack' | 'hit' | 'ult' | 'ko';
  animTimer: number;
  hitFlashTimer: number;
}

interface BackdropPalette {
  skyTop: string;
  skyMid: string;
  skyBottom: string;
  celestialColor: string;
  celestialGlow: string;
  mountainFar: string;
  mountainMid: string;
  mountainNear: string;
  mistColor: string;
  moteColor: string;
  floorTop: string;
  floorBottom: string;
  isEclipse?: boolean;
}

const BACKDROP_PALETTES: Record<StageBackdrop, BackdropPalette> = {
  nanshan: {
    skyTop: '#0c1c1a',
    skyMid: '#183630',
    skyBottom: '#213c32',
    celestialColor: '#ffe7a8',
    celestialGlow: 'rgba(255, 224, 145, 0.35)',
    mountainFar: '#142a26',
    mountainMid: '#10221e',
    mountainNear: '#0b1714',
    mistColor: 'rgba(176, 232, 212, 0.12)',
    moteColor: '#7ae8c8',
    floorTop: '#162822',
    floorBottom: '#0a120f',
  },
  xishan: {
    skyTop: '#1d0d0c',
    skyMid: '#471f18',
    skyBottom: '#6a2d1b',
    celestialColor: '#ff9c54',
    celestialGlow: 'rgba(255, 118, 61, 0.4)',
    mountainFar: '#3a1a15',
    mountainMid: '#28110e',
    mountainNear: '#190b09',
    mistColor: 'rgba(255, 166, 107, 0.12)',
    moteColor: '#ffae63',
    floorTop: '#26130f',
    floorBottom: '#110907',
  },
  kunlun: {
    skyTop: '#0b1426',
    skyMid: '#172b47',
    skyBottom: '#203b59',
    celestialColor: '#eef8ff',
    celestialGlow: 'rgba(182, 226, 255, 0.42)',
    mountainFar: '#1c324e',
    mountainMid: '#132338',
    mountainNear: '#0c1726',
    mistColor: 'rgba(216, 240, 255, 0.14)',
    moteColor: '#b5e2ff',
    floorTop: '#142436',
    floorBottom: '#0a101a',
  },
  guixu: {
    skyTop: '#06121a',
    skyMid: '#0d2633',
    skyBottom: '#123845',
    celestialColor: '#a8f4ff',
    celestialGlow: 'rgba(90, 214, 245, 0.36)',
    mountainFar: '#0c2733',
    mountainMid: '#081b24',
    mountainNear: '#051218',
    mistColor: 'rgba(104, 224, 245, 0.13)',
    moteColor: '#66e3ff',
    floorTop: '#0b222c',
    floorBottom: '#050d12',
  },
  dahuang: {
    skyTop: '#120a0b',
    skyMid: '#261414',
    skyBottom: '#331d14',
    celestialColor: '#f2b84b',
    celestialGlow: 'rgba(235, 92, 62, 0.42)',
    mountainFar: '#241412',
    mountainMid: '#190e0d',
    mountainNear: '#100908',
    mistColor: 'rgba(230, 174, 96, 0.12)',
    moteColor: '#ffcf70',
    floorTop: '#1d120e',
    floorBottom: '#0b0807',
    isEclipse: true,
  },
};

const BUFF_LABELS: Partial<Record<SkillEffectType, string>> = {
  buff_atk: '攻↑',
  buff_def: '防↑',
  debuff_def: '破甲',
  burn: '灼烧',
  poison: '中毒',
  stun: '眩晕',
  shield: '护盾',
};

function getSlotCoords(
  side: 'ally' | 'enemy',
  slotIndex: number,
  width: number,
  height: number,
): { x: number; y: number } {
  const isFront = slotIndex <= 1;
  const xNorm =
    side === 'ally' ? (isFront ? 0.31 : 0.145) : isFront ? 0.69 : 0.855;

  let yNorm = 0.58;
  if (isFront) {
    yNorm = slotIndex === 0 ? 0.49 : 0.68;
  } else {
    const backIdx = (slotIndex - 2) % 3;
    yNorm = backIdx === 0 ? 0.42 : backIdx === 1 ? 0.59 : 0.76;
  }

  return {
    x: width * xNorm,
    y: height * yNorm,
  };
}

function drawBackdrop(
  ctx: CanvasRenderingContext2D,
  backdrop: StageBackdrop,
  w: number,
  h: number,
  time: number,
): void {
  const p = BACKDROP_PALETTES[backdrop] ?? BACKDROP_PALETTES.nanshan;
  const horizonY = h * 0.44;
  const sceneImg = getCachedImage(getSceneArtUrl(backdrop));

  if (sceneImg) {
    // High-res AI Guofeng scene scroll with cover scaling + dark ink-wash vignette for readability
    const scale = Math.max(w / sceneImg.naturalWidth, h / sceneImg.naturalHeight);
    const drawW = sceneImg.naturalWidth * scale;
    const drawH = sceneImg.naturalHeight * scale;
    const dx = (w - drawW) * 0.5;
    const dy = (h - drawH) * 0.36;
    ctx.drawImage(sceneImg, dx, dy, drawW, drawH);

    const veilGrad = ctx.createLinearGradient(0, 0, 0, h);
    veilGrad.addColorStop(0, 'rgba(8, 6, 5, 0.38)');
    veilGrad.addColorStop(0.42, 'rgba(10, 8, 6, 0.24)');
    veilGrad.addColorStop(0.75, 'rgba(10, 8, 6, 0.52)');
    veilGrad.addColorStop(1, 'rgba(7, 5, 4, 0.78)');
    ctx.fillStyle = veilGrad;
    ctx.fillRect(0, 0, w, h);
  } else {
    // Procedural fallback sky & ink-wash mountains while artwork loads
    const skyGrad = ctx.createLinearGradient(0, 0, 0, horizonY + 40);
    skyGrad.addColorStop(0, p.skyTop);
    skyGrad.addColorStop(0.6, p.skyMid);
    skyGrad.addColorStop(1, p.skyBottom);
    ctx.fillStyle = skyGrad;
    ctx.fillRect(0, 0, w, horizonY + 40);

    // Celestial moon / sun / eclipse
    const cx = w * 0.52;
    const cy = h * 0.17;
    const cr = Math.min(w, h) * 0.085;
    const celGlow = ctx.createRadialGradient(cx, cy, cr * 0.2, cx, cy, cr * 2.8);
    celGlow.addColorStop(0, p.celestialGlow);
    celGlow.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = celGlow;
    ctx.beginPath();
    ctx.arc(cx, cy, cr * 2.8, 0, Math.PI * 2);
    ctx.fill();

    ctx.fillStyle = p.celestialColor;
    ctx.beginPath();
    ctx.arc(cx, cy, cr, 0, Math.PI * 2);
    ctx.fill();

    if (p.isEclipse) {
      ctx.fillStyle = p.skyTop;
      ctx.beginPath();
      ctx.arc(cx + cr * 0.12, cy - cr * 0.06, cr * 0.84, 0, Math.PI * 2);
      ctx.fill();
    }

    // Three layered ink-wash mountain ranges
    const drawMountainLayer = (
      baseY: number,
      amp: number,
      freq: number,
      phase: number,
      color: string,
    ) => {
      ctx.fillStyle = color;
      ctx.beginPath();
      ctx.moveTo(0, horizonY + 40);
      for (let x = 0; x <= w; x += 12) {
        const n =
          Math.sin(x * freq + phase) * amp +
          Math.cos(x * freq * 2.1 - phase) * (amp * 0.42);
        ctx.lineTo(x, baseY - Math.abs(n));
      }
      ctx.lineTo(w, horizonY + 40);
      ctx.closePath();
      ctx.fill();
    };

    drawMountainLayer(horizonY * 0.96, 48, 0.012, 0.4, p.mountainFar);
    drawMountainLayer(horizonY * 1.0, 38, 0.017, 1.8, p.mountainMid);
    drawMountainLayer(horizonY * 1.04, 24, 0.023, 3.1, p.mountainNear);

    // Arena floor
    const floorGrad = ctx.createLinearGradient(0, horizonY, 0, h);
    floorGrad.addColorStop(0, p.floorTop);
    floorGrad.addColorStop(1, p.floorBottom);
    ctx.fillStyle = floorGrad;
    ctx.fillRect(0, horizonY, w, h - horizonY);
  }

  // Drifting semi-transparent ink-wash clouds & spirit mist
  for (let i = 0; i < 6; i++) {
    const cloudX = ((time * (9 + i * 3.5) + i * 115) % (w + 180)) - 90;
    const cloudY = h * (0.12 + (i % 4) * 0.085);
    ctx.fillStyle = p.mistColor;
    ctx.beginPath();
    ctx.ellipse(cloudX, cloudY, 68 + i * 9, 14, 0, 0, Math.PI * 2);
    ctx.ellipse(cloudX + 26, cloudY - 6, 42, 11, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Perspective golden Bagua formation ring on battleground floor
  ctx.save();
  ctx.translate(w * 0.5, h * 0.61);
  ctx.scale(1, 0.42);
  ctx.rotate(time * 0.14);
  const ringOuter = w * 0.36;

  ctx.strokeStyle = 'rgba(230, 194, 120, 0.28)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (let i = 0; i < 8; i++) {
    const a = (i * Math.PI) / 4 + Math.PI / 8;
    const px = Math.cos(a) * ringOuter;
    const py = Math.sin(a) * ringOuter;
    if (i === 0) ctx.moveTo(px, py);
    else ctx.lineTo(px, py);
  }
  ctx.closePath();
  ctx.stroke();

  ctx.strokeStyle = 'rgba(230, 194, 120, 0.22)';
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.arc(0, 0, w * 0.29, 0, Math.PI * 2);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, w * 0.17, 0, Math.PI * 2);
  ctx.stroke();

  // 8 trigrams on the arena floor ring
  for (let i = 0; i < 8; i++) {
    ctx.save();
    ctx.rotate((i * Math.PI) / 4);
    ctx.strokeStyle = 'rgba(255, 225, 156, 0.28)';
    ctx.lineWidth = 2;
    for (let bar = 0; bar < 3; bar++) {
      const by = -ringOuter * 0.92 + bar * 7;
      ctx.beginPath();
      ctx.moveTo(-12, by);
      ctx.lineTo(12, by);
      ctx.stroke();
    }
    ctx.restore();
  }
  ctx.restore();

  // Subtle ally vs enemy perspective ground halos
  const drawSideGroundGlow = (cx: number, color: string) => {
    ctx.save();
    ctx.translate(cx, h * 0.61);
    ctx.scale(1, 0.44);
    const g = ctx.createRadialGradient(0, 0, 8, 0, 0, w * 0.24);
    g.addColorStop(0, color);
    g.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = g;
    ctx.beginPath();
    ctx.arc(0, 0, w * 0.24, 0, Math.PI * 2);
    ctx.fill();
    ctx.restore();
  };
  drawSideGroundGlow(w * 0.23, 'rgba(63, 184, 154, 0.12)');
  drawSideGroundGlow(w * 0.77, 'rgba(214, 69, 61, 0.12)');

  // Low horizon drifting spirit mist
  for (let m = 0; m < 3; m++) {
    const mx = ((time * (14 + m * 5) + m * 160) % (w + 220)) - 110;
    const my = horizonY + 14 + m * 22;
    ctx.fillStyle = p.mistColor;
    ctx.beginPath();
    ctx.ellipse(mx, my, 95, 14, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Atmospheric ambient particles tailored to each StageBackdrop
  for (let i = 0; i < 20; i++) {
    const alpha = 0.24 + Math.sin(time * 2.5 + i * 1.1) * 0.16;
    ctx.globalAlpha = Math.max(0.06, alpha);

    if (backdrop === 'dahuang') {
      // Dahuang rising golden-crimson embers (大荒火星)
      const mx = ((i * 67 + Math.sin(time * 1.8 + i) * 18 + time * 8) % (w + 20)) - 10;
      const my = h * 0.92 - ((i * 53 + time * (26 + (i % 4) * 7)) % (h * 0.84));
      ctx.fillStyle = i % 2 === 0 ? '#ffcf56' : '#ff5e36';
      ctx.beginPath();
      ctx.arc(mx, my, 1.5 + (i % 3) * 0.7, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'xishan') {
      // Xishan windblown desert sand & sunset embers (西山落沙)
      const mx = ((i * 71 + time * (28 + (i % 4) * 8)) % (w + 24)) - 12;
      const my = (i * 47 + time * (14 + (i % 3) * 5) + Math.sin(time * 2 + i) * 10) % (h * 0.88);
      ctx.fillStyle = i % 3 === 0 ? '#ff9c54' : '#f2c98a';
      ctx.beginPath();
      ctx.ellipse(mx, my, 2.4, 1.1, 0.25, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'kunlun') {
      // Kunlun golden dust & celestial frost motes (昆仑金尘)
      const mx = ((i * 71 + Math.sin(time * 1.2 + i) * 20) % (w + 20)) - 10;
      const my = (i * 49 + time * (16 + (i % 3) * 6)) % h;
      ctx.fillStyle = i % 3 === 0 ? '#ffe19c' : '#e4f6ff';
      ctx.beginPath();
      ctx.arc(mx, my, 1.5 + (i % 3) * 0.8, 0, Math.PI * 2);
      ctx.fill();
    } else if (backdrop === 'guixu') {
      // Guixu rising abyssal star-foam bubbles (归墟星沫)
      const mx = ((i * 63 + Math.cos(time * 1.5 + i) * 14) % (w + 20)) - 10;
      const my = h * 0.94 - ((i * 57 + time * (18 + (i % 3) * 5)) % (h * 0.78));
      ctx.strokeStyle = i % 3 === 0 ? '#d8b4ff' : '#7ceeff';
      ctx.lineWidth = 1.1;
      ctx.beginPath();
      ctx.arc(mx, my, 2 + (i % 3) * 0.8, 0, Math.PI * 2);
      ctx.stroke();
    } else {
      // Nanshan cyan mist & drifting petals (南山青岚)
      const mx = ((i * 73 + time * (14 + (i % 4) * 5)) % (w + 20)) - 10;
      const my = (i * 59 + time * (10 + (i % 3) * 4)) % (h * 0.85);
      ctx.fillStyle = i % 3 === 0 ? '#ffb7c5' : p.moteColor;
      ctx.save();
      ctx.translate(mx, my);
      ctx.rotate(time + i);
      ctx.beginPath();
      ctx.ellipse(0, 0, 2.6, 1.4, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.restore();
    }
  }
  ctx.globalAlpha = 1;
}

function drawUnitHud(
  ctx: CanvasRenderingContext2D,
  unit: RenderUnit,
  x: number,
  y: number,
  unitSize: number,
): void {
  if (!unit.alive) return;
  const barW = Math.max(46, unitSize * 0.92);
  const hpH = 5.5;
  const rageH = 3;
  const topY = y - unitSize * 0.62;

  ctx.save();
  // Name label
  ctx.font = '600 10px "PingFang SC", "Microsoft YaHei", sans-serif';
  ctx.textAlign = 'center';
  ctx.lineWidth = 2.5;
  ctx.strokeStyle = '#0d0907';
  ctx.strokeText(unit.name, x, topY - 4);
  ctx.fillStyle = unit.side === 'ally' ? '#f6eedc' : '#ffd0c7';
  ctx.fillText(unit.name, x, topY - 4);

  // HP bar background
  const left = x - barW / 2;
  ctx.fillStyle = 'rgba(10, 8, 7, 0.85)';
  ctx.fillRect(left - 1, topY - 1, barW + 2, hpH + rageH + 3);

  const hpRatio = Math.max(0, Math.min(1, unit.hp / Math.max(1, unit.maxHp)));
  ctx.fillStyle = unit.side === 'ally' ? '#3fb89a' : '#d6453d';
  ctx.fillRect(left, topY, barW * hpRatio, hpH);

  // Shield overlay bar
  if (unit.shield > 0) {
    const shieldRatio = Math.min(1, unit.shield / Math.max(1, unit.maxHp));
    ctx.fillStyle = 'rgba(140, 211, 255, 0.85)';
    ctx.fillRect(left, topY, barW * shieldRatio, 2.5);
  }

  // Rage bar
  const rageRatio = Math.max(0, Math.min(1, unit.rage / Math.max(1, unit.maxRage)));
  ctx.fillStyle = '#e6c278';
  ctx.fillRect(left, topY + hpH + 1, barW * rageRatio, rageH);

  // Active buff badges
  if (unit.buffs.length > 0) {
    const shown = unit.buffs.slice(0, 3);
    ctx.font = '600 8.5px "PingFang SC", sans-serif';
    shown.forEach((buff, idx) => {
      const label = BUFF_LABELS[buff.kind] ?? '灵';
      const bx = left + idx * 21;
      const by = topY + hpH + rageH + 4;
      const isDebuff =
        buff.kind === 'burn' ||
        buff.kind === 'poison' ||
        buff.kind === 'stun' ||
        buff.kind === 'debuff_def';
      ctx.fillStyle = isDebuff ? 'rgba(168, 42, 42, 0.88)' : 'rgba(34, 108, 88, 0.88)';
      ctx.fillRect(bx, by, 19, 11);
      ctx.fillStyle = '#fff5e0';
      ctx.textAlign = 'center';
      ctx.fillText(label, bx + 9.5, by + 8.5);
    });
  }
  ctx.restore();
}

function applyBuffUpdate(unit: RenderUnit, kind: SkillEffectType, value: number, turns: number): void {
  const existing = unit.buffs.find((b) => b.kind === kind);
  if (existing) {
    existing.value = value;
    existing.turns = turns;
  } else {
    const next: BattleBuff = { kind, value, turns };
    unit.buffs.push(next);
  }
}

export const BattleCanvas: React.FC<BattleCanvasProps> = ({
  snapshot,
  title,
  onComplete,
  onClose,
  artifactName,
  relicCount,
  sectTechBonusCount,
  modeLabel,
}) => {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const vfxRef = useRef<VfxSystem>(new VfxSystem());

  const hasActiveCombos = (snapshot.activeCombos?.length ?? 0) > 0;
  const [speed, setSpeed] = useState<1 | 2 | 3>(1);
  const [paused, setPaused] = useState(false);
  const [currentRound, setCurrentRound] = useState(1);
  const [actionLog, setActionLog] = useState('灵兽列阵完毕，大战将启！');
  const [comboGauge, setComboGauge] = useState(() => (hasActiveCombos ? 40 : 0));
  const [finished, setFinished] = useState(false);
  const [showHighlights, setShowHighlights] = useState(false);

  const speedRef = useRef(speed);
  speedRef.current = speed;
  const pausedRef = useRef(paused);
  pausedRef.current = paused;
  const finishedRef = useRef(finished);
  finishedRef.current = finished;
  const completedSentRef = useRef(false);
  const ultFlashRef = useRef(0);
  const zoomPulseRef = useRef(0);
  const lastActionStyleRef = useRef<VfxStyle>('gold');

  const unitsRef = useRef<Map<string, RenderUnit>>(new Map());
  const eventIndexRef = useRef(0);
  const eventTimerRef = useRef(0.35);
  const canvasSizeRef = useRef({ width: 430, height: 560 });

  // Compute combat summary stats & highlight events directly from snapshot.events
  const combatSummary = useMemo(() => {
    const unitNameByUid = new Map<string, string>();
    for (const u of [...snapshot.initialAllies, ...snapshot.initialEnemies]) {
      unitNameByUid.set(u.uid, u.name);
    }

    const dmgByUid = new Map<string, number>();
    const healByUid = new Map<string, number>();
    const highlights: string[] = [];
    for (const ev of snapshot.events) {
      if (ev.type === 'damage') {
        dmgByUid.set(ev.sourceUid, (dmgByUid.get(ev.sourceUid) ?? 0) + ev.amount);
      } else if (ev.type === 'heal') {
        healByUid.set(ev.sourceUid, (healByUid.get(ev.sourceUid) ?? 0) + ev.amount);
      } else if (ev.type === 'combo_ult' && highlights.length < 10) {
        const roundStr = ev.round ? `第${ev.round}回合` : '合击时刻';
        highlights.push(
          `${roundStr} · 上古合击「${ev.comboName}」(${ev.casterNames.join('·')})`,
        );
      } else if (ev.type === 'action' && ev.isUltimate && highlights.length < 10) {
        const actorName = unitNameByUid.get(ev.actorUid) ?? '灵兽';
        highlights.push(`第${ev.round}回合 · ${actorName} 释放必杀「${ev.skillName}」`);
      } else if (ev.type === 'unit_ko' && highlights.length < 10) {
        const targetName = unitNameByUid.get(ev.unitUid) ?? '异兽';
        const killerName = ev.killerUid ? unitNameByUid.get(ev.killerUid) : undefined;
        highlights.push(
          killerName
            ? `第${ev.round}回合 · ${killerName} 击败 ${targetName}`
            : `第${ev.round}回合 · ${targetName} 退场`,
        );
      }
    }
    const allyRows = snapshot.initialAllies
      .map((u) => ({
        uid: u.uid,
        name: u.name,
        damage: dmgByUid.get(u.uid) ?? 0,
        heal: healByUid.get(u.uid) ?? 0,
        totalScore: (dmgByUid.get(u.uid) ?? 0) + (healByUid.get(u.uid) ?? 0),
      }))
      .sort((a, b) => b.totalScore - a.totalScore);

    const maxScore = Math.max(1, ...allyRows.map((r) => r.totalScore));
    const mvpUid = allyRows[0]?.uid ?? null;

    const koAllies = new Set(
      snapshot.events
        .filter((e): e is Extract<BattleEvent, { type: 'unit_ko' }> => e.type === 'unit_ko')
        .map((e) => e.unitUid),
    );
    const survivingAllies = snapshot.initialAllies.filter((u) => !koAllies.has(u.uid)).length;
    return { allyRows, survivingAllies, maxScore, mvpUid, highlights };
  }, [snapshot]);

  const initUnits = useCallback(() => {
    preloadImage(getSceneArtUrl(snapshot.backdrop));
    const map = new Map<string, RenderUnit>();
    const { width, height } = canvasSizeRef.current;
    const allUnits = [...snapshot.initialAllies, ...snapshot.initialEnemies];
    for (const u of allUnits) {
      preloadImage(getBeastArtUrl(u.templateId));
      const coords = getSlotCoords(u.side, u.slotIndex, width, height);
      map.set(u.uid, {
        ...u,
        buffs: u.buffs.map((b) => ({ ...b })),
        baseX: coords.x,
        baseY: coords.y,
        offsetX: 0,
        offsetY: 0,
        targetOffsetX: 0,
        targetOffsetY: 0,
        animState: u.alive ? 'idle' : 'ko',
        animTimer: 0,
        hitFlashTimer: 0,
      });
    }
    unitsRef.current = map;
    eventIndexRef.current = 0;
    eventTimerRef.current = 0.35;
    vfxRef.current.clear();
    setComboGauge(hasActiveCombos ? 40 : 0);
  }, [hasActiveCombos, snapshot]);

  const processEvent = useCallback(
    (ev: BattleEvent, fastForward: boolean): number => {
      const units = unitsRef.current;
      const vfx = vfxRef.current;

      switch (ev.type) {
        case 'round_start': {
          setCurrentRound(ev.round);
          if (!fastForward) {
            vfx.triggerRoundBanner(ev.round);
            setActionLog(`第 ${ev.round} 回合 · 灵气交锋`);
          }
          // Decrement buff durations visually at start of round
          for (const u of units.values()) {
            u.buffs = u.buffs
              .map((b) => ({ ...b, turns: b.turns - 1 }))
              .filter((b) => b.turns > 0);
          }
          return 0.25;
        }
        case 'action': {
          const actor = units.get(ev.actorUid);
          if (actor) {
            actor.rage = ev.isUltimate ? 0 : Math.min(actor.maxRage, actor.rage + 25);
            if (hasActiveCombos && actor.side === 'ally') {
              setComboGauge((prev) => Math.min(100, prev + 20));
            }
            if (!fastForward) {
              const firstTarget = ev.targetUids.length > 0 ? units.get(ev.targetUids[0]) : undefined;
              const dir = actor.side === 'ally' ? 1 : -1;
              actor.targetOffsetX = firstTarget
                ? (firstTarget.baseX - actor.baseX) * 0.34
                : dir * 36;
              actor.targetOffsetY = firstTarget
                ? (firstTarget.baseY - actor.baseY) * 0.28
                : 0;
              actor.animState = ev.isUltimate ? 'ult' : 'attack';
              actor.animTimer = ev.isUltimate ? 0.55 : 0.35;
              lastActionStyleRef.current = ev.vfxStyle;

              if (ev.isUltimate) {
                ultFlashRef.current = 0.28;
                vfx.triggerHitStop(55);
                vfx.triggerUltBanner(actor.name, ev.skillName, ev.vfxStyle, actor.visual, {
                  isCombo: false,
                  portraitImg: getCachedImage(getBeastArtUrl(actor.templateId)),
                });
              }

              const isMeleeAttack =
                actor.role === 'tank' ||
                actor.role === 'warrior' ||
                actor.role === 'assassin' ||
                ev.vfxStyle === 'wind' ||
                ev.vfxStyle === 'ink';

              for (const tUid of ev.targetUids) {
                const tgt = units.get(tUid);
                if (tgt) {
                  if (isMeleeAttack) {
                    const slashAngle = Math.atan2(tgt.baseY - actor.baseY, tgt.baseX - actor.baseX);
                    vfx.spawnSlashArc(tgt.baseX, tgt.baseY, slashAngle, ev.vfxStyle, ev.isUltimate);
                  } else {
                    vfx.spawnProjectile(
                      actor.baseX,
                      actor.baseY - 12,
                      tgt.baseX,
                      tgt.baseY - 6,
                      ev.vfxStyle,
                      ev.isUltimate,
                    );
                  }
                  vfx.spawnSkillVfx(
                    ev.vfxStyle,
                    actor.baseX,
                    actor.baseY,
                    tgt.baseX,
                    tgt.baseY,
                    ev.isUltimate,
                  );
                }
              }
              setActionLog(
                `${actor.name} 施展${ev.isUltimate ? '奥义' : ''}「${ev.skillName}」`,
              );
              try {
                guofengAudio.playSkill(ev.vfxStyle, ev.isUltimate);
              } catch {
                // Safe no-op in headless/test environment
              }
            }
          }
          return ev.isUltimate ? 0.55 : 0.32;
        }
        case 'damage': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            target.shield = ev.targetShieldAfter;
            if (hasActiveCombos && target.side === 'ally') {
              setComboGauge((prev) => Math.min(100, prev + 10));
            }
            if (!fastForward) {
              target.animState = 'hit';
              target.animTimer = 0.26;
              target.hitFlashTimer = ev.isCrit ? 0.16 : 0.11;
              target.offsetX += target.side === 'ally' ? -10 : 10;
              vfx.spawnHitFlash(target.baseX, target.baseY - 6, lastActionStyleRef.current, ev.isCrit);
              const prefix = ev.isCrit ? '暴击 ' : ev.isAdvantage ? '克制 ' : '';
              const kind = ev.isCrit ? 'crit' : ev.isAdvantage ? 'advantage' : 'damage';
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 24,
                `${prefix}-${ev.amount.toLocaleString('zh-CN')}`,
                kind,
              );
              if (ev.isCrit) {
                vfx.triggerShake(6.5, 200);
                vfx.triggerHitStop(45);
              }
              try {
                guofengAudio.playHit(ev.isCrit);
              } catch {
                // Safe no-op
              }
            }
          }
          return 0.14;
        }
        case 'heal': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            if (!fastForward) {
              vfx.spawnHealMotes(target.baseX, target.baseY, 10);
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 26,
                `+${ev.amount.toLocaleString('zh-CN')}`,
                'heal',
              );
            }
          }
          return 0.14;
        }
        case 'shield': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.shield = ev.targetShieldAfter;
            if (!fastForward) {
              vfx.spawnShieldBarrier(target.baseX, target.baseY, 32);
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 26,
                `护盾 +${ev.amount.toLocaleString('zh-CN')}`,
                'shield',
              );
            }
          }
          return 0.12;
        }
        case 'status': {
          const target = units.get(ev.targetUid);
          if (target) {
            applyBuffUpdate(target, ev.kind, ev.value, ev.turns);
            if (!fastForward) {
              const label = BUFF_LABELS[ev.kind] ?? ev.kind;
              vfx.spawnFloatingText(target.baseX, target.baseY - 34, label, 'status');
            }
          }
          return 0.1;
        }
        case 'dot_tick': {
          const target = units.get(ev.targetUid);
          if (target) {
            target.hp = ev.targetHpAfter;
            if (!fastForward) {
              vfx.spawnBurst(
                target.baseX,
                target.baseY,
                ev.kind === 'burn' ? 'fire' : 'void',
                8,
              );
              vfx.spawnFloatingText(
                target.baseX,
                target.baseY - 22,
                `${ev.kind === 'burn' ? '灼烧' : '毒伤'} -${ev.amount}`,
                'dot',
              );
            }
          }
          return 0.14;
        }
        case 'unit_ko': {
          const target = units.get(ev.unitUid);
          if (target) {
            target.alive = false;
            target.hp = 0;
            target.animState = 'ko';
            if (!fastForward) {
              vfx.spawnKoScatter(target.baseX, target.baseY);
              setActionLog(`${target.name} 力竭退场！`);
              try {
                (guofengAudio as { playKoImpact?: () => void }).playKoImpact?.();
              } catch {
                // Safe no-op
              }
            }
          }
          return 0.25;
        }
        case 'combo_ult': {
          setComboGauge(0);
          if (!fastForward) {
            const { width, height } = canvasSizeRef.current;
            const cx = width * 0.5;
            const cy = height * 0.55;
            for (const cUid of ev.casterUids) {
              const caster = units.get(cUid);
              if (caster) {
                caster.animState = 'ult';
                caster.animTimer = 0.72;
                caster.targetOffsetX = (cx - caster.baseX) * 0.25;
                caster.targetOffsetY = (cy - caster.baseY) * 0.22;
              }
            }
            const firstCaster = ev.casterUids[0] ? units.get(ev.casterUids[0]) : undefined;
            const secondCaster = ev.casterUids[1] ? units.get(ev.casterUids[1]) : undefined;
            const portraitImg = firstCaster
              ? getCachedImage(getBeastArtUrl(firstCaster.templateId))
              : null;
            const partnerImg = secondCaster
              ? getCachedImage(getBeastArtUrl(secondCaster.templateId))
              : null;

            ultFlashRef.current = 0.42;
            zoomPulseRef.current = 0.28;
            lastActionStyleRef.current = ev.vfxStyle;
            vfx.triggerHitStop(70);
            vfx.triggerUltBanner(
              firstCaster?.name ?? ev.casterNames[0] ?? '神兽',
              ev.comboName,
              ev.vfxStyle,
              firstCaster?.visual ?? {
                primaryColor: '#e6c278',
                secondaryColor: '#f2a93b',
                accentColor: '#fff5cc',
                auraColor: '#ffd466',
                motif: 'dragon',
              },
              {
                isCombo: true,
                portraitImg,
                partnerName: secondCaster?.name ?? ev.casterNames[1],
                partnerImg,
              },
            );
            vfx.spawnComboShockwave(cx, cy, ev.vfxStyle);
            for (const tUid of ev.targetUids) {
              const tgt = units.get(tUid);
              if (tgt) {
                vfx.spawnProjectile(cx, cy, tgt.baseX, tgt.baseY - 6, ev.vfxStyle, true);
                vfx.spawnSkillVfx(ev.vfxStyle, cx, cy, tgt.baseX, tgt.baseY, true);
              }
            }
            setActionLog(
              `上古合击「${ev.comboName}」(${ev.casterNames.join('·')}) 破空降临！`,
            );
            try {
              (guofengAudio as { playComboUltimate?: () => void }).playComboUltimate?.();
            } catch {
              // Safe no-op
            }
          }
          return 0.85;
        }
        case 'battle_end': {
          setFinished(true);
          finishedRef.current = true;
          const { width, height } = canvasSizeRef.current;
          vfx.spawnCelebrationPetals(width, height, ev.winner === 'ally');
          setActionLog(ev.winner === 'ally' ? '大胜而归，凯旋山海！' : '惜败退场，重整旗鼓！');
          try {
            if (ev.winner === 'ally') guofengAudio.playVictory();
            else guofengAudio.playDefeat();
          } catch {
            // Safe no-op
          }
          return 0.4;
        }
      }
    },
    [hasActiveCombos],
  );

  const handleSkip = useCallback(() => {
    if (finishedRef.current) return;
    vfxRef.current.clear();
    while (eventIndexRef.current < snapshot.events.length) {
      const ev = snapshot.events[eventIndexRef.current++];
      processEvent(ev, true);
    }
    if (!finishedRef.current) {
      setFinished(true);
      finishedRef.current = true;
      const { width, height } = canvasSizeRef.current;
      vfxRef.current.spawnCelebrationPetals(width, height, snapshot.winner === 'ally');
      try {
        if (snapshot.winner === 'ally') guofengAudio.playVictory();
        else guofengAudio.playDefeat();
      } catch {
        // Safe no-op
      }
    }
  }, [processEvent, snapshot.events, snapshot.winner]);

  const handleFinishConfirm = useCallback(() => {
    if (!completedSentRef.current) {
      completedSentRef.current = true;
      onComplete(snapshot);
    }
    onClose();
  }, [onClose, onComplete, snapshot]);

  useEffect(() => {
    initUnits();
  }, [initUnits]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const resize = () => {
      const rect = canvas.getBoundingClientRect();
      const width = Math.max(300, Math.round(rect.width || 430));
      const height = Math.max(360, Math.round(rect.height || 560));
      const dpr = Math.min(2, window.devicePixelRatio || 1);
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      canvasSizeRef.current = { width, height };

      for (const u of unitsRef.current.values()) {
        const coords = getSlotCoords(u.side, u.slotIndex, width, height);
        u.baseX = coords.x;
        u.baseY = coords.y;
      }
    };

    resize();
    window.addEventListener('resize', resize);

    let rafId = 0;
    let lastTs = performance.now();
    let elapsedTime = 0;

    const tick = (now: number) => {
      const rawDt = Math.min(0.05, Math.max(0.001, (now - lastTs) / 1000));
      lastTs = now;

      const vfx = vfxRef.current;
      const timeScale = pausedRef.current ? 0 : vfx.getTimeScale();
      const dt = pausedRef.current ? 0 : rawDt * speedRef.current * timeScale;
      elapsedTime += pausedRef.current ? rawDt * 0.25 : rawDt * (timeScale === 0 ? 0.15 : 1);

      // Advance battle events
      if (!pausedRef.current && !finishedRef.current) {
        eventTimerRef.current -= dt;
        while (eventTimerRef.current <= 0 && !finishedRef.current) {
          if (eventIndexRef.current >= snapshot.events.length) {
            setFinished(true);
            finishedRef.current = true;
            const { width, height } = canvasSizeRef.current;
            vfx.spawnCelebrationPetals(width, height, snapshot.winner === 'ally');
            break;
          }
          const nextEv = snapshot.events[eventIndexRef.current++];
          const delay = processEvent(nextEv, false);
          eventTimerRef.current += delay;
        }
      }

      // Update unit lunge, hit-flash & state timers
      for (const u of unitsRef.current.values()) {
        if (u.hitFlashTimer > 0 && !pausedRef.current) {
          u.hitFlashTimer = Math.max(0, u.hitFlashTimer - rawDt * speedRef.current);
        }
        if (u.animTimer > 0 && !pausedRef.current) {
          u.animTimer -= dt;
          if (u.animTimer <= 0) {
            u.targetOffsetX = 0;
            u.targetOffsetY = 0;
            u.animState = u.alive ? 'idle' : 'ko';
          }
        }
        const lerpRate = Math.min(1, rawDt * 12 * speedRef.current * (timeScale === 0 ? 0.2 : 1));
        u.offsetX += (u.targetOffsetX - u.offsetX) * lerpRate;
        u.offsetY += (u.targetOffsetY - u.offsetY) * lerpRate;
      }

      if (!pausedRef.current) {
        vfx.update(dt);
      }

      // Render frame
      const ctx = canvas.getContext('2d');
      if (ctx) {
        const { width, height } = canvasSizeRef.current;
        const dpr = canvas.width / Math.max(1, width);
        ctx.save();
        ctx.imageSmoothingEnabled = true;
        ctx.imageSmoothingQuality = 'high';
        ctx.scale(dpr, dpr);

        const shake = vfxRef.current.getShakeOffset();
        if (zoomPulseRef.current > 0) {
          zoomPulseRef.current = Math.max(0, zoomPulseRef.current - rawDt);
          const zoomAmt = 1 + (zoomPulseRef.current / 0.28) * 0.045;
          ctx.translate(width * 0.5, height * 0.5);
          ctx.scale(zoomAmt, zoomAmt);
          ctx.translate(-width * 0.5, -height * 0.5);
        }
        ctx.translate(shake.x, shake.y);

        drawBackdrop(ctx, snapshot.backdrop, width, height, elapsedTime);

        const unitSize = Math.min(width * 0.215, height * 0.178);
        const sortedUnits = Array.from(unitsRef.current.values()).sort(
          (a, b) => a.baseY - b.baseY,
        );

        for (const u of sortedUnits) {
          const ux = u.baseX + u.offsetX;
          const uy = u.baseY + u.offsetY;

          // Subtle pulsing golden aura ring when full rage (ready to cast Ultimate)
          if (u.alive && u.rage >= u.maxRage) {
            const pulse = 0.5 + 0.5 * Math.sin(elapsedTime * 6.2);
            const ringR = unitSize * (0.54 + pulse * 0.08);
            ctx.save();
            const rageAura = ctx.createRadialGradient(ux, uy, ringR * 0.45, ux, uy, ringR * 1.15);
            rageAura.addColorStop(0, 'rgba(255, 224, 140, 0)');
            rageAura.addColorStop(0.7, `rgba(255, 215, 110, ${0.22 + pulse * 0.16})`);
            rageAura.addColorStop(1, 'rgba(255, 215, 110, 0)');
            ctx.fillStyle = rageAura;
            ctx.beginPath();
            ctx.arc(ux, uy, ringR * 1.15, 0, Math.PI * 2);
            ctx.fill();

            ctx.strokeStyle = `rgba(255, 229, 154, ${0.48 + pulse * 0.36})`;
            ctx.lineWidth = 1.8;
            ctx.beginPath();
            ctx.ellipse(ux, uy + unitSize * 0.28, ringR * 0.92, ringR * 0.3, 0, 0, Math.PI * 2);
            ctx.stroke();
            ctx.restore();
          }

          // Attack lunge motion afterimages
          if (
            u.alive &&
            (u.animState === 'attack' || u.animState === 'ult') &&
            (Math.abs(u.offsetX) > 4 || Math.abs(u.offsetY) > 4)
          ) {
            for (let g = 2; g >= 1; g--) {
              const frac = g * 0.34;
              ctx.save();
              ctx.globalAlpha = g === 2 ? 0.18 : 0.32;
              drawBeast(ctx, u.visual, {
                x: u.baseX + u.offsetX * (1 - frac),
                y: u.baseY + u.offsetY * (1 - frac),
                size: unitSize,
                time: elapsedTime,
                evolution: u.evolution,
                rarity: u.rarity,
                facing: u.side === 'ally' ? 1 : -1,
                state: u.animState,
                hpRatio: u.hp / Math.max(1, u.maxHp),
                templateId: u.templateId,
                skin: u.skin,
              });
              ctx.restore();
            }
          }

          drawBeast(ctx, u.visual, {
            x: ux,
            y: uy,
            size: unitSize,
            time: elapsedTime,
            evolution: u.evolution,
            rarity: u.rarity,
            facing: u.side === 'ally' ? 1 : -1,
            state: u.alive ? u.animState : 'ko',
            hpRatio: u.hp / Math.max(1, u.maxHp),
            templateId: u.templateId,
            skin: u.skin,
          });

          // Crisp impact hit-flash pulse overlay
          if (u.hitFlashTimer > 0 && u.alive) {
            const flashRatio = Math.min(1, u.hitFlashTimer / 0.14);
            ctx.save();
            ctx.globalAlpha = flashRatio * 0.68;
            const hitGrad = ctx.createRadialGradient(ux, uy, 2, ux, uy, unitSize * 0.56);
            hitGrad.addColorStop(0, '#ffffff');
            hitGrad.addColorStop(0.45, 'rgba(255, 224, 156, 0.72)');
            hitGrad.addColorStop(1, 'rgba(255, 112, 56, 0)');
            ctx.fillStyle = hitGrad;
            ctx.beginPath();
            ctx.arc(ux, uy, unitSize * 0.56, 0, Math.PI * 2);
            ctx.fill();
            ctx.restore();
          }
          drawUnitHud(ctx, u, ux, uy, unitSize);
        }

        vfxRef.current.render(ctx, width, height);

        if (ultFlashRef.current > 0) {
          ultFlashRef.current = Math.max(0, ultFlashRef.current - rawDt);
          const flashAlpha = (ultFlashRef.current / 0.28) * 0.26;
          const flashGrad = ctx.createRadialGradient(
            width * 0.5,
            height * 0.45,
            width * 0.1,
            width * 0.5,
            height * 0.5,
            width * 0.85,
          );
          flashGrad.addColorStop(0, `rgba(255, 242, 188, ${flashAlpha})`);
          flashGrad.addColorStop(1, `rgba(242, 169, 59, ${flashAlpha * 0.45})`);
          ctx.fillStyle = flashGrad;
          ctx.fillRect(0, 0, width, height);
        }

        ctx.restore();
      }

      rafId = window.requestAnimationFrame(tick);
    };

    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('resize', resize);
    };
  }, [processEvent, snapshot]);

  const isVictory = snapshot.winner === 'ally';

  return (
    <div
      style={{
        position: 'relative',
        width: '100%',
        height: '100%',
        display: 'flex',
        flexDirection: 'column',
        background: '#090706',
        overflow: 'hidden',
      }}
    >
      {/* Top Battle HUD */}
      <div
        style={{
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'space-between',
          gap: '8px',
          padding: '10px 12px',
          background: 'linear-gradient(180deg, rgba(18,14,11,0.96), rgba(12,9,7,0.88))',
          borderBottom: '1px solid rgba(230, 194, 120, 0.35)',
          zIndex: 5,
        }}
      >
        <div style={{ minWidth: 0 }}>
          <div
            style={{
              fontFamily: 'var(--font-serif)',
              fontSize: '14px',
              fontWeight: 700,
              color: '#ffe19c',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {title}
          </div>
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              flexWrap: 'wrap',
              gap: '6px',
              fontSize: '11px',
              color: '#c9bba2',
              marginTop: '3px',
            }}
          >
            <span>
              第 {currentRound} / {snapshot.totalRounds} 回合
            </span>
            {artifactName && (
              <span
                data-testid="battle-hud-artifact"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(230, 194, 120, 0.16)',
                  border: '1px solid rgba(230, 194, 120, 0.48)',
                  color: '#ffe19c',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                法宝 · {artifactName}
              </span>
            )}
            {typeof relicCount === 'number' && relicCount > 0 && (
              <span
                data-testid="battle-hud-relics"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(63, 184, 154, 0.16)',
                  border: '1px solid rgba(63, 184, 154, 0.48)',
                  color: '#6ce3c4',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                秘境遗物 ×{relicCount}
              </span>
            )}
            {modeLabel && (
              <span
                data-testid="battle-hud-mode"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(201, 64, 56, 0.2)',
                  border: '1px solid rgba(239, 92, 82, 0.5)',
                  color: '#ffb4aa',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                {modeLabel}
              </span>
            )}
            {typeof sectTechBonusCount === 'number' && sectTechBonusCount > 0 && (
              <span
                data-testid="battle-hud-sect"
                style={{
                  padding: '1px 6px',
                  borderRadius: '999px',
                  background: 'rgba(158, 108, 230, 0.18)',
                  border: '1px solid rgba(185, 117, 245, 0.48)',
                  color: '#e0c0ff',
                  fontSize: '10px',
                  fontWeight: 600,
                  lineHeight: 1.35,
                  whiteSpace: 'nowrap',
                }}
              >
                仙盟加持 +{sectTechBonusCount}
              </span>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '6px', flexShrink: 0 }}>
          <button
            type="button"
            data-testid="btn-battle-speed"
            onClick={() => setSpeed((s) => (s === 1 ? 2 : s === 2 ? 3 : 1))}
            style={{
              padding: '5px 9px',
              borderRadius: '6px',
              border: '1px solid rgba(230, 194, 120, 0.45)',
              background: 'rgba(38, 29, 22, 0.92)',
              color: '#ffe19c',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '12px',
              fontWeight: 700,
            }}
          >
            <BattleSpeedIcon size={13} color="#ffe19c" />
            <span>{speed}x</span>
          </button>

          <button
            type="button"
            data-testid="btn-battle-pause"
            onClick={() => setPaused((p) => !p)}
            aria-label={paused ? '继续' : '暂停'}
            style={{
              padding: '5px 8px',
              borderRadius: '6px',
              border: '1px solid rgba(230, 194, 120, 0.45)',
              background: 'rgba(38, 29, 22, 0.92)',
              color: '#f6eedc',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '3px',
              fontSize: '12px',
            }}
          >
            {paused ? <BattlePlayIcon size={13} /> : <BattlePauseIcon size={13} />}
          </button>

          <button
            type="button"
            data-testid="btn-battle-skip"
            onClick={handleSkip}
            style={{
              padding: '5px 9px',
              borderRadius: '6px',
              border: '1px solid rgba(239, 92, 82, 0.55)',
              background: 'rgba(130, 34, 28, 0.72)',
              color: '#fff2e6',
              display: 'inline-flex',
              alignItems: 'center',
              gap: '4px',
              fontSize: '12px',
              fontWeight: 600,
            }}
          >
            <BattleSkipIcon size={13} color="#fff2e6" />
            <span>跳过</span>
          </button>
        </div>
      </div>

      {/* 60fps Canvas Arena */}
      <div style={{ position: 'relative', flex: 1, minHeight: 0 }}>
        <canvas
          ref={canvasRef}
          data-testid="battle-canvas"
          style={{
            display: 'block',
            width: '100%',
            height: '100%',
          }}
        />

        {/* Bottom Live Combat Ticker & Combo Gauge */}
        <div
          style={{
            position: 'absolute',
            left: '12px',
            right: '12px',
            bottom: '12px',
            display: 'flex',
            flexDirection: 'column',
            gap: '6px',
            pointerEvents: 'none',
          }}
        >
          {hasActiveCombos && (
            <div
              data-testid="battle-combo-gauge"
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                padding: '4px 10px',
                borderRadius: '999px',
                background: 'rgba(18, 13, 10, 0.88)',
                border: '1px solid rgba(230, 194, 120, 0.35)',
              }}
            >
              <span
                style={{
                  fontSize: '10px',
                  fontWeight: 700,
                  color: '#ffe19c',
                  whiteSpace: 'nowrap',
                }}
              >
                合击灵力
              </span>
              <div
                style={{
                  flex: 1,
                  height: '6px',
                  borderRadius: '999px',
                  background: 'rgba(255, 255, 255, 0.1)',
                  overflow: 'hidden',
                }}
              >
                <div
                  style={{
                    width: `${comboGauge}%`,
                    height: '100%',
                    borderRadius: '999px',
                    background: 'linear-gradient(90deg, #c9882c, #ffe19c)',
                    transition: 'width 0.2s ease',
                  }}
                />
              </div>
              <span
                style={{
                  fontSize: '10px',
                  fontWeight: 700,
                  color: '#f6eedc',
                  minWidth: '30px',
                  textAlign: 'right',
                }}
              >
                {comboGauge}%
              </span>
            </div>
          )}

          <div
            style={{
              padding: '7px 12px',
              borderRadius: '999px',
              background: 'rgba(14, 11, 9, 0.84)',
              border: '1px solid rgba(230, 194, 120, 0.28)',
              color: '#f6eedc',
              fontSize: '12px',
              textAlign: 'center',
              whiteSpace: 'nowrap',
              overflow: 'hidden',
              textOverflow: 'ellipsis',
            }}
          >
            {actionLog}
          </div>
        </div>
      </div>

      {/* Ornate Victory / Defeat Result Modal */}
      {finished && (
        <div
          data-testid="battle-result-modal"
          style={{
            position: 'absolute',
            inset: 0,
            zIndex: 20,
            background: 'rgba(7, 5, 4, 0.82)',
            backdropFilter: 'blur(6px)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            padding: '16px',
          }}
        >
          <div
            style={{
              width: '100%',
              maxWidth: '370px',
              maxHeight: '90%',
              overflowY: 'auto',
              borderRadius: '14px',
              background:
                'linear-gradient(165deg, rgba(36, 27, 21, 0.98), rgba(16, 12, 10, 0.99))',
              border: `1.5px solid ${isVictory ? '#e6c278' : '#c94038'}`,
              boxShadow: isVictory
                ? '0 0 32px rgba(230, 194, 120, 0.28)'
                : '0 0 28px rgba(201, 64, 56, 0.25)',
              padding: '18px 16px',
              display: 'flex',
              flexDirection: 'column',
              gap: '12px',
            }}
          >
            <div style={{ textAlign: 'center' }}>
              <div
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  width: '48px',
                  height: '48px',
                  borderRadius: '999px',
                  background: isVictory
                    ? 'radial-gradient(circle, rgba(230, 194, 120, 0.3), rgba(230, 194, 120, 0.05))'
                    : 'radial-gradient(circle, rgba(201, 64, 56, 0.3), rgba(201, 64, 56, 0.05))',
                  border: `1px solid ${isVictory ? '#e6c278' : '#c94038'}`,
                  color: isVictory ? '#ffe19c' : '#ef5c52',
                  marginBottom: '6px',
                }}
              >
                {isVictory ? <TrophyCupIcon size={24} /> : <ArenaIcon size={24} />}
              </div>
              <h2
                style={{
                  fontFamily: 'var(--font-serif)',
                  fontSize: '22px',
                  color: isVictory ? '#ffe19c' : '#ef5c52',
                  letterSpacing: '0.12em',
                }}
              >
                {isVictory ? '大胜而归' : '惜败退场'}
              </h2>
              <div style={{ fontSize: '12px', color: '#c9bba2', marginTop: '4px' }}>
                {title}
              </div>
            </div>

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
                gap: '8px',
              }}
            >
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>激战回合</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#f6eedc' }}>
                  {snapshot.totalRounds}
                </div>
              </div>
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>我方总伤</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#ffe19c' }}>
                  {snapshot.totalDamageDealt.toLocaleString('zh-CN')}
                </div>
              </div>
              <div
                style={{
                  background: 'rgba(20, 16, 13, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.22)',
                  borderRadius: '8px',
                  padding: '8px 6px',
                  textAlign: 'center',
                }}
              >
                <div style={{ fontSize: '10px', color: '#8a7c66' }}>存活异兽</div>
                <div style={{ fontSize: '14px', fontWeight: 700, color: '#6ce3c4' }}>
                  {combatSummary.survivingAllies}/{snapshot.initialAllies.length}
                </div>
              </div>
            </div>

            {/* Unit Combat Contribution Breakdown with MVP & Output Bars */}
            <div
              style={{
                background: 'rgba(14, 11, 9, 0.78)',
                border: '1px solid rgba(230, 194, 120, 0.2)',
                borderRadius: '10px',
                padding: '10px',
                display: 'flex',
                flexDirection: 'column',
                gap: '8px',
              }}
            >
              <div
                style={{
                  fontSize: '11px',
                  color: '#ffe19c',
                  fontWeight: 700,
                  display: 'flex',
                  alignItems: 'center',
                  gap: '5px',
                }}
              >
                <SparkSealIcon size={13} color="#e6c278" />
                <span>本场MVP与输出统计</span>
              </div>
              {combatSummary.allyRows.slice(0, 5).map((row) => {
                const isMvp = row.uid === combatSummary.mvpUid && row.totalScore > 0;
                const pct = Math.max(6, Math.round((row.totalScore / combatSummary.maxScore) * 100));
                return (
                  <div
                    key={row.uid}
                    style={{
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '3px',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        fontSize: '12px',
                        color: '#f6eedc',
                      }}
                    >
                      <span style={{ display: 'inline-flex', alignItems: 'center', gap: '5px', fontWeight: 600 }}>
                        {isMvp && (
                          <span
                            style={{
                              padding: '1px 5px',
                              borderRadius: '4px',
                              background: 'linear-gradient(90deg, #e6c278, #f2a93b)',
                              color: '#1b1208',
                              fontSize: '9px',
                              fontWeight: 800,
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: '2px',
                            }}
                          >
                            <CrownSealIcon size={10} color="#1b1208" />
                            <span>MVP</span>
                          </span>
                        )}
                        <span>{row.name}</span>
                      </span>
                      <span style={{ color: '#c9bba2', fontSize: '11px' }}>
                        伤 {row.damage.toLocaleString('zh-CN')}
                        {row.heal > 0 ? ` · 疗 ${row.heal.toLocaleString('zh-CN')}` : ''}
                      </span>
                    </div>
                    <div
                      style={{
                        height: '5px',
                        borderRadius: '999px',
                        background: 'rgba(255, 255, 255, 0.08)',
                        overflow: 'hidden',
                      }}
                    >
                      <div
                        style={{
                          width: `${pct}%`,
                          height: '100%',
                          borderRadius: '999px',
                          background: isMvp
                            ? 'linear-gradient(90deg, #e6c278, #ffcf56)'
                            : 'linear-gradient(90deg, #3fb89a, #6ce3c4)',
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Collapsible 战况简报 (Top Ultimates & KOs) */}
            {combatSummary.highlights.length > 0 && (
              <div
                style={{
                  background: 'rgba(14, 11, 9, 0.65)',
                  border: '1px solid rgba(230, 194, 120, 0.16)',
                  borderRadius: '8px',
                  padding: '7px 10px',
                }}
              >
                <button
                  type="button"
                  data-testid="btn-battle-highlights"
                  onClick={() => setShowHighlights((prev) => !prev)}
                  style={{
                    width: '100%',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    fontSize: '11px',
                    fontWeight: 700,
                    color: '#e6c278',
                  }}
                >
                  <span>战况简报 ({combatSummary.highlights.length})</span>
                  <span>{showHighlights ? '收起 ▲' : '展开 ▼'}</span>
                </button>
                {showHighlights && (
                  <div
                    style={{
                      marginTop: '6px',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '4px',
                      maxHeight: '110px',
                      overflowY: 'auto',
                      fontSize: '11px',
                      color: '#c9bba2',
                    }}
                  >
                    {combatSummary.highlights.map((line, idx) => (
                      <div key={idx}>• {line}</div>
                    ))}
                  </div>
                )}
              </div>
            )}

            <button
              type="button"
              data-testid="btn-battle-continue"
              onClick={handleFinishConfirm}
              style={{
                width: '100%',
                padding: '11px 14px',
                borderRadius: '10px',
                background: isVictory
                  ? 'linear-gradient(90deg, #b8883b, #e6c278, #b8883b)'
                  : 'linear-gradient(90deg, #8f2d27, #c94038)',
                color: isVictory ? '#181109' : '#fff6eb',
                fontFamily: 'var(--font-serif)',
                fontSize: '15px',
                fontWeight: 700,
                letterSpacing: '0.1em',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '6px',
              }}
            >
              <ShieldAuraIcon size={15} />
              <span>{isVictory ? '凯旋领赏' : '重整旗鼓'}</span>
            </button>
          </div>
        </div>
      )}
    </div>
  );
};
