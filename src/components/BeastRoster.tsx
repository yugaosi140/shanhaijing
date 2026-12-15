import React, { useEffect, useMemo, useState } from 'react';
import { getArtifactArtUrl, getBeastArtUrl } from '../assets/artManifest';
import { getRuneSetArtUrl } from '../assets/brandArtPack';
import { getRuneSlotArtUrl } from '../assets/extendedArtPack';
import { guofengAudio } from '../audio';
import { renderBeastPortraitDataUrl } from '../canvas';
import {
  ARTIFACT_MAP,
  BEAST_MAP,
  RUNE_SET_MAP,
  RUNE_SLOT_META,
  SKILL_MAP,
} from '../data';
import { BEAST_BUILD_GUIDES } from '../data/metaGuide';
import { useEscapeKey } from '../hooks/useEscapeKey';
import {
  calculateDevourResult,
  calculateRebirthRefund,
  computeBeastStats,
  computeRuneStatsAtLevel,
  getActiveRuneSetBonuses,
  getBeastEquippedRunes,
  getExpCostForLevel,
  getNextEvolutionPreview,
  getStarUpCost,
  getStoneCostForLevel,
} from '../engine';
import { useGameStore } from '../state/gameStore';
import {
  getBatchRecommendations,
  getBeastUpgradeStatus,
} from '../state/selectors';
import type {
  BeastSkin,
  BeastTemplate,
  EvolutionStage,
  Faction,
  OwnedBeast,
  OwnedRune,
  Rarity,
  RuneSlot,
} from '../types/game';
import {
  BeastCard,
  EVO_STAGE_LABELS,
  FACTION_LABELS,
  RARITY_COLORS,
  SKIN_LABELS,
  formatPower,
} from './BeastCard';
import type { ScreenProps } from './HomeHub';
import {
  CloseSealIcon,
  CrownSealIcon,
  DevourCauldronIcon,
  FactionCrestIcon,
  LockSealIcon,
  PowerEmblemIcon,
  RebirthLotusIcon,
  RoleEmblemIcon,
  RuneSlotIcon,
  SkinMirrorIcon,
  SparkSealIcon,
  StarJadeIcon,
  UnlockSealIcon,
  UpgradeArrowIcon,
} from './icons';

const RARITY_RANK: Record<Rarity, number> = {
  SP: 5,
  UR: 4,
  SSR: 3,
  SR: 2,
  R: 1,
};

const RARITY_FILTERS: ('ALL' | Rarity)[] = ['ALL', 'SP', 'UR', 'SSR', 'SR', 'R'];
const FACTION_FILTERS: ('ALL' | Faction)[] = [
  'ALL',
  'sihai',
  'bahuang',
  'jiuzhou',
  'taigu',
  'hundun',
];

type RosterSortKey = 'power' | 'rarity' | 'level';
const SORT_OPTIONS: { key: RosterSortKey; label: string }[] = [
  { key: 'power', label: '按战力' },
  { key: 'rarity', label: '按品质' },
  { key: 'level', label: '按等级' },
];

const RUNE_SLOTS: RuneSlot[] = ['jiao', 'zhao', 'yu', 'jia'];

function getSkinImgFilter(skin: BeastSkin = 'classic'): string | undefined {
  if (skin === 'gilded') {
    return 'sepia(0.55) saturate(2.05) brightness(1.08) contrast(1.08) drop-shadow(0 0 10px rgba(255, 212, 102, 0.52))';
  }
  if (skin === 'ink') {
    return 'grayscale(0.9) contrast(1.26) brightness(1.05) drop-shadow(0 0 8px rgba(227, 66, 52, 0.34))';
  }
  return undefined;
}

function getEvoPedestalStyle(evolution: EvolutionStage): React.CSSProperties {
  if (evolution >= 3) {
    return {
      borderColor: '#ffcf6e',
      boxShadow:
        '0 0 22px rgba(242, 169, 59, 0.45), inset 0 0 16px rgba(242, 82, 68, 0.24)',
    };
  }
  if (evolution === 2) {
    return {
      borderColor: 'rgba(255, 224, 150, 0.85)',
      boxShadow: '0 0 16px rgba(242, 169, 59, 0.32)',
    };
  }
  if (evolution === 1) {
    return {
      borderColor: 'rgba(108, 227, 196, 0.65)',
      boxShadow: '0 0 12px rgba(63, 184, 154, 0.24)',
    };
  }
  return {};
}

function formatRuneMainStat(rune: OwnedRune): string {
  const st = computeRuneStatsAtLevel(rune);
  const parts: string[] = [];
  if (st.atk > 0) parts.push(`攻+${st.atk}`);
  if (st.hp > 0) parts.push(`血+${st.hp}`);
  if (st.def > 0) parts.push(`防+${st.def}`);
  if (st.spd > 0) parts.push(`速+${st.spd}`);
  if (st.crit > 0) parts.push(`暴+${Math.round(st.crit * 100)}%`);
  return parts.join(' ');
}

interface EvolutionCeremony {
  template: BeastTemplate;
  fromStage: EvolutionStage;
  toStage: EvolutionStage;
  expGained: number;
  bonusGainedPct: number;
}

export const BeastRoster: React.FC<ScreenProps> = ({ onNotify }) => {
  const {
    state,
    levelUpBeast,
    starUpBeast,
    devourBeasts,
    batchDevourLowRarity,
    rebirthBeast,
    toggleLockBeast,
    setLeaderBeast,
    cycleBeastSkin,
    setBeastSkin,
    equipRune,
    unequipRune,
    enhanceRune,
    autoEquipRunes,
    forgeRune,
    batchSalvageRunes,
    focusedBeastUid,
    clearFocusedBeast,
  } = useGameStore();

  const [rarityFilter, setRarityFilter] = useState<'ALL' | Rarity>('ALL');
  const [factionFilter, setFactionFilter] = useState<'ALL' | Faction>('ALL');
  const [sortBy, setSortBy] = useState<RosterSortKey>('power');
  const [selectedUid, setSelectedUid] = useState<string>(
    () =>
      (focusedBeastUid && state.beasts.some((b) => b.uid === focusedBeastUid)
        ? focusedBeastUid
        : null) ??
      state.formation.find(Boolean) ??
      state.beasts[0]?.uid ??
      ''
  );
  const [devourMode, setDevourMode] = useState(false);
  const [fodderUids, setFodderUids] = useState<string[]>([]);
  const [activeRuneSlot, setActiveRuneSlot] = useState<RuneSlot | null>(null);
  const [evoCeremony, setEvoCeremony] = useState<EvolutionCeremony | null>(
    null
  );

  useEscapeKey(Boolean(evoCeremony), () => setEvoCeremony(null));

  useEffect(() => {
    if (focusedBeastUid && state.beasts.some((b) => b.uid === focusedBeastUid)) {
      setSelectedUid(focusedBeastUid);
      setRarityFilter('ALL');
      setFactionFilter('ALL');
      setDevourMode(false);
      setFodderUids([]);
      clearFocusedBeast();
    } else if (focusedBeastUid) {
      clearFocusedBeast();
    }
  }, [focusedBeastUid, state.beasts, clearFocusedBeast]);

  useEffect(() => {
    if (!state.beasts.some((b) => b.uid === selectedUid)) {
      setSelectedUid(state.beasts[0]?.uid ?? '');
      setDevourMode(false);
      setFodderUids([]);
    }
  }, [state.beasts, selectedUid]);

  useEffect(() => {
    const validSet = new Set(
      state.beasts
        .filter((b) => b.uid !== selectedUid && !b.locked)
        .map((b) => b.uid)
    );
    setFodderUids((prev) => prev.filter((id) => validSet.has(id)));
  }, [state.beasts, selectedUid]);

  const deployedSet = useMemo(
    () => new Set(state.formation.filter(Boolean) as string[]),
    [state.formation]
  );

  const filteredBeasts = useMemo(() => {
    const codexCount = state.codexUnlocked.length;
    return state.beasts
      .filter((b) => {
        const tpl = BEAST_MAP[b.templateId];
        if (!tpl) return false;
        if (rarityFilter !== 'ALL' && tpl.rarity !== rarityFilter) return false;
        if (factionFilter !== 'ALL' && tpl.faction !== factionFilter) return false;
        return true;
      })
      .sort((a, b) => {
        const aDep = deployedSet.has(a.uid) ? 1 : 0;
        const bDep = deployedSet.has(b.uid) ? 1 : 0;
        if (aDep !== bDep) return bDep - aDep;

        const eqA = getBeastEquippedRunes(a.uid, state.runes, state.equippedRunes);
        const eqB = getBeastEquippedRunes(b.uid, state.runes, state.equippedRunes);
        const pA = computeBeastStats(a, codexCount, undefined, undefined, undefined, undefined, undefined, eqA, state.sectTech).power;
        const pB = computeBeastStats(b, codexCount, undefined, undefined, undefined, undefined, undefined, eqB, state.sectTech).power;
        const tA = BEAST_MAP[a.templateId];
        const tB = BEAST_MAP[b.templateId];
        const rA = tA ? RARITY_RANK[tA.rarity] : 0;
        const rB = tB ? RARITY_RANK[tB.rarity] : 0;

        if (sortBy === 'rarity') {
          if (rA !== rB) return rB - rA;
          if (pA !== pB) return pB - pA;
          return b.level - a.level;
        }
        if (sortBy === 'level') {
          if (a.level !== b.level) return b.level - a.level;
          if (pA !== pB) return pB - pA;
          return rB - rA;
        }
        if (pA !== pB) return pB - pA;
        return rB - rA;
      });
  }, [
    state.beasts,
    state.codexUnlocked.length,
    rarityFilter,
    factionFilter,
    sortBy,
    deployedSet,
    state.runes,
    state.equippedRunes,
    state.sectTech,
  ]);

  const selectedBeast: OwnedBeast | undefined = useMemo(
    () => state.beasts.find((b) => b.uid === selectedUid) ?? state.beasts[0],
    [state.beasts, selectedUid]
  );

  const selectedTemplate = selectedBeast
    ? BEAST_MAP[selectedBeast.templateId]
    : undefined;

  const selectedEquippedRunes = useMemo(() => {
    if (!selectedBeast) return [];
    return getBeastEquippedRunes(
      selectedBeast.uid,
      state.runes,
      state.equippedRunes
    );
  }, [selectedBeast, state.runes, state.equippedRunes]);

  const selectedRuneSetBonuses = useMemo(
    () => getActiveRuneSetBonuses(selectedEquippedRunes),
    [selectedEquippedRunes]
  );

  const runeOwnerByUid = useMemo(() => {
    const map = new Map<string, string>();
    for (const [bUid, slots] of Object.entries(state.equippedRunes)) {
      if (!slots) continue;
      for (const s of RUNE_SLOTS) {
        const rUid = slots[s];
        if (rUid) map.set(rUid, bUid);
      }
    }
    return map;
  }, [state.equippedRunes]);

  const selectedStats = useMemo(() => {
    if (!selectedBeast) return null;
    return computeBeastStats(
      selectedBeast,
      state.codexUnlocked.length,
      undefined,
      undefined,
      undefined,
      undefined,
      undefined,
      selectedEquippedRunes,
      state.sectTech
    );
  }, [selectedBeast, state.codexUnlocked.length, selectedEquippedRunes, state.sectTech]);

  const upgradeStatus = useMemo(
    () => (selectedBeast ? getBeastUpgradeStatus(state, selectedBeast.uid) : null),
    [state, selectedBeast]
  );

  const batchRec = useMemo(() => getBatchRecommendations(state), [state]);

  const nextEvoPreview = useMemo(
    () => (selectedBeast ? getNextEvolutionPreview(selectedBeast) : null),
    [selectedBeast]
  );

  const selectedAiArtUrl = useMemo(
    () => (selectedTemplate ? getBeastArtUrl(selectedTemplate.id) : null),
    [selectedTemplate]
  );

  const selectedPortrait = useMemo(() => {
    if (!selectedTemplate || !selectedBeast) return '';
    return (
      selectedAiArtUrl ??
      renderBeastPortraitDataUrl(
        selectedTemplate,
        selectedBeast.evolution,
        180,
        selectedBeast.skin ?? 'classic'
      )
    );
  }, [selectedTemplate, selectedBeast, selectedAiArtUrl]);

  const fodderBeasts = useMemo(() => {
    const set = new Set(fodderUids);
    return state.beasts.filter((b) => set.has(b.uid) && !b.locked);
  }, [state.beasts, fodderUids]);

  const devourPreview = useMemo(() => {
    if (!selectedBeast || fodderBeasts.length === 0) return null;
    return calculateDevourResult(selectedBeast, fodderBeasts);
  }, [selectedBeast, fodderBeasts]);

  const eligibleFodder = useMemo(() => {
    if (!selectedBeast) return [];
    return state.beasts.filter(
      (b) => b.uid !== selectedBeast.uid && !b.locked
    );
  }, [state.beasts, selectedBeast]);

  const availableRFodderCount = useMemo(
    () =>
      eligibleFodder.filter(
        (b) => !deployedSet.has(b.uid) && BEAST_MAP[b.templateId]?.rarity === 'R'
      ).length,
    [eligibleFodder, deployedSet]
  );

  const handleBatchDevourR = () => {
    if (!selectedBeast) return;
    const prevStage = selectedBeast.evolution;
    const tplSnapshot = selectedTemplate;
    const res = batchDevourLowRarity(selectedBeast.uid, 'R', 6);
    if (!res) {
      guofengAudio.playClick();
      onNotify?.('暂无未锁定且未上阵的 R 阶闲置狗粮');
      return;
    }
    guofengAudio.playDevour();
    if (res.evolved) {
      guofengAudio.playEvolution();
      if (tplSnapshot) {
        setEvoCeremony({
          template: tplSnapshot,
          fromStage: prevStage,
          toStage: res.newEvolution,
          expGained: res.expGained,
          bonusGainedPct: res.bonusGainedPct,
        });
      }
      onNotify?.(
        `一键吞噬 ${res.consumedCount} 只 R 狗粮！${tplSnapshot?.name ?? '异兽'} 蜕变为「${EVO_STAGE_LABELS[res.newEvolution]}」形态！`
      );
    } else {
      onNotify?.(
        `一键吞噬 ${res.consumedCount} 只 R 狗粮：修为+${res.expGained}，吞噬增幅+${res.bonusGainedPct}%`
      );
    }
    setFodderUids([]);
  };

  const handleBatchDevourLow = () => {
    if (!selectedBeast) return;
    const prevStage = selectedBeast.evolution;
    const tplSnapshot = selectedTemplate;
    const res = batchDevourLowRarity(selectedBeast.uid, 'SR', 6);
    if (!res) {
      guofengAudio.playClick();
      onNotify?.('暂无未锁定且未上阵的 ≤SR 阶闲置异兽');
      return;
    }
    guofengAudio.playDevour();
    if (res.evolved) {
      guofengAudio.playEvolution();
      if (tplSnapshot) {
        setEvoCeremony({
          template: tplSnapshot,
          fromStage: prevStage,
          toStage: res.newEvolution,
          expGained: res.expGained,
          bonusGainedPct: res.bonusGainedPct,
        });
      }
      onNotify?.(
        `一键吞低阶 ${res.consumedCount} 兽！${tplSnapshot?.name ?? '异兽'} 蜕变为「${EVO_STAGE_LABELS[res.newEvolution]}」形态！`
      );
    } else {
      onNotify?.(
        `一键吞低阶 ${res.consumedCount} 兽：修为+${res.expGained}，吞噬增幅+${res.bonusGainedPct}%`
      );
    }
    setFodderUids([]);
  };

  const handleLevelUp = (levels: number) => {
    if (!selectedBeast) return;
    const ok = levelUpBeast(selectedBeast.uid, levels);
    if (!ok) {
      guofengAudio.playClick();
      onNotify?.('灵石或修为丹不足（或已达等级上限）');
      return;
    }
    guofengAudio.playLevelUp();
    onNotify?.(`${selectedTemplate?.name ?? '异兽'} 境界提升！`);
  };

  const handleStarUp = () => {
    if (!selectedBeast) return;
    guofengAudio.playClick();
    const ok = starUpBeast(selectedBeast.uid);
    if (!ok) {
      const cost = getStarUpCost(selectedBeast.stars);
      onNotify?.(
        cost.sameTemplateNeeded
          ? `升星失败：需 ${cost.stones} 灵石、${cost.expCost} 修为及 ${cost.sameTemplateNeeded} 只未锁定同名异兽`
          : `升星失败：需 ${cost.stones} 灵石与 ${cost.expCost} 修为`
      );
      return;
    }
    (guofengAudio as { playStarUp?: () => void }).playStarUp?.() ??
      guofengAudio.playEvolution();
    onNotify?.(`${selectedTemplate?.name ?? '异兽'} 升至 ${selectedBeast.stars + 1} 星！`);
  };

  const handleAutoSelectFodder = () => {
    if (!selectedBeast) return;
    guofengAudio.playClick();
    const candidates = eligibleFodder
      .filter((b) => {
        if (deployedSet.has(b.uid)) return false;
        const tpl = BEAST_MAP[b.templateId];
        return tpl ? tpl.rarity === 'R' || tpl.rarity === 'SR' : true;
      })
      .slice(0, 5)
      .map((b) => b.uid);

    if (candidates.length === 0) {
      const fallback = eligibleFodder
        .filter((b) => !deployedSet.has(b.uid))
        .slice(0, 3)
        .map((b) => b.uid);
      if (fallback.length === 0) {
        onNotify?.('暂无可吞噬的未锁定闲置异兽，可先去祭坛孵蛋');
        return;
      }
      setFodderUids(fallback);
      return;
    }
    setFodderUids(candidates);
  };

  const handleConfirmDevour = () => {
    if (!selectedBeast || fodderUids.length === 0) {
      onNotify?.('请先选择要吞噬的祭品异兽');
      return;
    }
    const prevStage = selectedBeast.evolution;
    const tplSnapshot = selectedTemplate;
    const res = devourBeasts(selectedBeast.uid, fodderUids);
    if (!res) {
      onNotify?.('吞噬失败，请检查所选祭品是否已解锁');
      return;
    }
    guofengAudio.playDevour();
    if (res.evolved) {
      guofengAudio.playEvolution();
      if (tplSnapshot) {
        setEvoCeremony({
          template: tplSnapshot,
          fromStage: prevStage,
          toStage: res.newEvolution,
          expGained: res.expGained,
          bonusGainedPct: res.bonusGainedPct,
        });
      }
      onNotify?.(
        `炼妖进化成功！${tplSnapshot?.name ?? '异兽'} 蜕变为「${EVO_STAGE_LABELS[res.newEvolution]}」形态！`
      );
    } else {
      onNotify?.(
        `炼妖吞噬完成！修为+${res.expGained}，吞噬增幅+${res.bonusGainedPct}%`
      );
    }
    setFodderUids([]);
    setDevourMode(false);
  };

  const handleRebirth = () => {
    if (!selectedBeast) return;
    guofengAudio.playClick();
    const refund = rebirthBeast(selectedBeast.uid);
    if (!refund) {
      onNotify?.('1级异兽无需重生');
      return;
    }
    (guofengAudio as { playRebirth?: () => void }).playRebirth?.() ??
      guofengAudio.playReward();
    onNotify?.(
      `100% 重生返还：灵石+${refund.spiritStones} · 修为丹+${refund.beastExp}`
    );
  };

  const handleCardClick = (beast: OwnedBeast) => {
    guofengAudio.playClick();
    if (devourMode) {
      if (!selectedBeast || beast.uid === selectedBeast.uid) return;
      if (beast.locked) {
        onNotify?.('已锁定异兽无法作为吞噬祭品');
        return;
      }
      setFodderUids((prev) =>
        prev.includes(beast.uid)
          ? prev.filter((id) => id !== beast.uid)
          : [...prev, beast.uid]
      );
      return;
    }
    setSelectedUid(beast.uid);
  };

  const expNeed = selectedBeast ? getExpCostForLevel(selectedBeast.level) : 0;
  const stoneNeed = selectedBeast ? getStoneCostForLevel(selectedBeast.level) : 0;
  const starCost = selectedBeast ? getStarUpCost(selectedBeast.stars) : null;
  const rebirthPreview = selectedBeast
    ? calculateRebirthRefund(selectedBeast)
    : null;

  const selectedEvoDef =
    selectedBeast && selectedTemplate
      ? selectedTemplate.evolutions.find(
          (e) => e.stage === selectedBeast.evolution
        ) ?? selectedTemplate.evolutions[0]
      : undefined;

  const skills = selectedTemplate
    ? [
        { tag: '普攻', skill: SKILL_MAP[selectedTemplate.basicSkillId] },
        { tag: '必杀', skill: SKILL_MAP[selectedTemplate.ultimateSkillId] },
        { tag: '被动', skill: SKILL_MAP[selectedTemplate.passiveSkillId] },
      ].filter((item) => Boolean(item.skill))
    : [];

  return (
    <div className="screen-stack" data-testid="screen-beasts">
      {/* Detail Inspector */}
      {selectedBeast && selectedTemplate && selectedStats && (
        <section className="gf-panel" data-testid="beast-inspector">
          <div className="inspector-hero">
            <div
              className={`inspector-portrait-box skin-${selectedBeast.skin ?? 'classic'} evo-stage-${selectedBeast.evolution}`}
              style={{
                ...getEvoPedestalStyle(selectedBeast.evolution),
                position: 'relative',
                overflow: 'hidden',
              }}
            >
              {selectedPortrait ? (
                <img
                  src={selectedPortrait}
                  alt={selectedEvoDef?.name ?? selectedTemplate.name}
                  style={{
                    width: selectedAiArtUrl ? '100%' : '92%',
                    height: selectedAiArtUrl ? '100%' : '92%',
                    objectFit: selectedAiArtUrl ? 'cover' : 'contain',
                    borderRadius: selectedAiArtUrl ? 8 : undefined,
                    filter: selectedAiArtUrl
                      ? getSkinImgFilter(selectedBeast.skin ?? 'classic')
                      : undefined,
                    transition: 'filter 0.25s ease, transform 0.25s ease',
                  }}
                />
              ) : (
                <SparkSealIcon size={28} />
              )}
              <span
                className="beast-card-rarity-seal"
                style={{ background: RARITY_COLORS[selectedTemplate.rarity].bg }}
              >
                {selectedTemplate.rarity}
              </span>
              <span
                className="beast-card-evo-pill"
                style={{ bottom: 3, left: 3 }}
              >
                {EVO_STAGE_LABELS[selectedBeast.evolution]}
              </span>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                <h2
                  className="guofeng-title"
                  style={{ fontSize: 16, color: 'var(--ink-gold-bright)', minWidth: 0, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}
                >
                  {selectedEvoDef?.name ?? selectedTemplate.name}
                </h2>
                <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexShrink: 0 }}>
                  {(() => {
                    const isLeader = state.formation[0] === selectedBeast.uid;
                    return (
                      <button
                        type="button"
                        className={`gf-btn gf-btn-sm ${
                          isLeader ? 'gf-btn-gold' : 'gf-btn-ghost'
                        }`}
                        disabled={isLeader}
                        data-testid="btn-set-leader"
                        onClick={() => {
                          guofengAudio.playClick();
                          setLeaderBeast(selectedBeast.uid);
                          guofengAudio.playReward();
                          onNotify?.(
                            `已将「${selectedEvoDef?.name ?? selectedTemplate.name}」设为山海主将！`
                          );
                        }}
                      >
                        <CrownSealIcon size={12} />
                        {isLeader ? '当前主将' : '设为主将'}
                      </button>
                    );
                  })()}
                  <button
                    type="button"
                    className="gf-btn gf-btn-sm gf-btn-ghost"
                    data-testid="btn-toggle-lock"
                    onClick={() => {
                      guofengAudio.playClick();
                      toggleLockBeast(selectedBeast.uid);
                      onNotify?.(selectedBeast.locked ? '已解锁异兽' : '已锁定异兽');
                    }}
                  >
                    {selectedBeast.locked ? (
                      <LockSealIcon size={12} />
                    ) : (
                      <UnlockSealIcon size={12} />
                    )}
                    {selectedBeast.locked ? '已锁' : '未锁'}
                  </button>
                </div>
              </div>

              <div
                className="gf-muted"
                style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}
              >
                <FactionCrestIcon faction={selectedTemplate.faction} size={13} />
                <RoleEmblemIcon role={selectedTemplate.role} size={13} />
                <span>
                  {selectedEvoDef?.title ?? selectedTemplate.title} · {FACTION_LABELS[selectedTemplate.faction]} · Lv.{selectedBeast.level} ·{' '}
                  <strong style={{ color: '#ffd788' }}>
                    {EVO_STAGE_LABELS[selectedBeast.evolution]}
                  </strong>
                </span>
              </div>

              <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                <span style={{ color: '#f6bf4f', fontSize: 12, fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                  <StarJadeIcon size={12} />
                  {selectedBeast.stars}星
                </span>
                <span style={{ color: 'var(--ink-gold-bright)', fontSize: 12, fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: 2 }}>
                  <PowerEmblemIcon size={12} />
                  战力 {formatPower(selectedStats.power)}
                </span>
                {selectedBeast.devourCount > 0 && (
                  <span style={{ color: '#ff8a7a', fontSize: 11, fontWeight: 700 }}>
                    吞噬 {selectedBeast.devourCount}次 (+{selectedBeast.devourBonusPct}%)
                  </span>
                )}
              </div>
            </div>
          </div>

          {/* Stats Grid */}
          <div className="inspector-stats-grid" style={{ marginTop: 9 }}>
            <div className="stat-chip">
              <span className="stat-chip-k">气血</span>
              <span className="stat-chip-v">{selectedStats.maxHp}</span>
            </div>
            <div className="stat-chip">
              <span className="stat-chip-k">攻击</span>
              <span className="stat-chip-v">{selectedStats.atk}</span>
            </div>
            <div className="stat-chip">
              <span className="stat-chip-k">防御</span>
              <span className="stat-chip-v">{selectedStats.def}</span>
            </div>
            <div className="stat-chip">
              <span className="stat-chip-k">速度</span>
              <span className="stat-chip-v">{selectedStats.spd}</span>
            </div>
            <div className="stat-chip">
              <span className="stat-chip-k">暴击</span>
              <span className="stat-chip-v">{Math.round(selectedStats.crit * 100)}%</span>
            </div>
            <div className="stat-chip">
              <span className="stat-chip-k">暴伤</span>
              <span className="stat-chip-v">{Math.round(selectedStats.critDmg * 100)}%</span>
            </div>
          </div>

          {/* Upgrade & Cultivation Actions */}
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 6, marginTop: 9 }}>
            <button
              type="button"
              className="gf-btn gf-btn-gold"
              style={{ position: 'relative' }}
              data-testid="btn-level-up"
              onClick={() => handleLevelUp(1)}
            >
              <UpgradeArrowIcon size={14} />
              升级 ({stoneNeed}石/{expNeed}丹)
              {upgradeStatus?.canLevelUp && (
                <span
                  className="btn-red-dot"
                  aria-label="可升级"
                  style={{
                    position: 'absolute',
                    top: 4,
                    right: 4,
                    width: 7,
                    height: 7,
                    borderRadius: '50%',
                    background: '#ff4d42',
                    boxShadow: '0 0 6px #ff4d42',
                  }}
                />
              )}
            </button>

            <button
              type="button"
              className="gf-btn gf-btn-ghost"
              data-testid="btn-level-up-5"
              onClick={() => handleLevelUp(5)}
            >
              <UpgradeArrowIcon size={14} />
              连升5级
            </button>

            <button
              type="button"
              className="gf-btn gf-btn-violet"
              style={{ position: 'relative' }}
              data-testid="btn-star-up"
              disabled={selectedBeast.stars >= 10}
              onClick={handleStarUp}
            >
              <StarJadeIcon size={14} />
              {selectedBeast.stars >= 10
                ? '已满10星'
                : `升星 (${starCost?.stones ?? 0}石${
                    starCost?.sameTemplateNeeded
                      ? `+${starCost.sameTemplateNeeded}同名`
                      : ''
                  })`}
              {upgradeStatus?.canStarUp && (
                <span
                  className="btn-red-dot"
                  aria-label="可升星"
                  style={{
                    position: 'absolute',
                    top: 4,
                    right: 4,
                    width: 7,
                    height: 7,
                    borderRadius: '50%',
                    background: '#ff4d42',
                    boxShadow: '0 0 6px #ff4d42',
                  }}
                />
              )}
            </button>

            <button
              type="button"
              className={`gf-btn ${devourMode ? 'gf-btn-crimson' : 'gf-btn-jade'}`}
              style={{ position: 'relative' }}
              data-testid="btn-toggle-devour"
              onClick={() => {
                guofengAudio.playClick();
                setDevourMode((prev) => !prev);
                setFodderUids([]);
              }}
            >
              <DevourCauldronIcon size={14} />
              {devourMode ? '退出炼妖壶' : '炼妖壶吞噬进化'}
              {upgradeStatus?.canDevourEvolve && !devourMode && (
                <span
                  className="btn-red-dot"
                  aria-label="可吞噬进化"
                  style={{
                    position: 'absolute',
                    top: 4,
                    right: 4,
                    width: 7,
                    height: 7,
                    borderRadius: '50%',
                    background: '#ff4d42',
                    boxShadow: '0 0 6px #ff4d42',
                  }}
                />
              )}
            </button>
          </div>

          {/* 100% Rebirth & Skin Shift row */}
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 6,
              marginTop: 7,
              paddingTop: 7,
              borderTop: '1px solid var(--border-subtle)',
              flexWrap: 'wrap',
            }}
          >
            <span className="gf-muted" style={{ flex: 1, minWidth: 120 }}>
              {selectedBeast.level > 1 && rebirthPreview
                ? `重生100%返还：${rebirthPreview.spiritStones}石+${rebirthPreview.beastExp}丹`
                : '升级后支持100%无损重生'}
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap', flexShrink: 0 }}>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                data-testid="btn-cycle-skin"
                onClick={() => {
                  const nextSkin = cycleBeastSkin(selectedBeast.uid);
                  guofengAudio.playSkinShift();
                  if (nextSkin) {
                    onNotify?.(
                      `法相幻化为「${SKIN_LABELS[nextSkin]}」形态！`
                    );
                  }
                }}
              >
                <SkinMirrorIcon size={13} />
                幻化法相 ({SKIN_LABELS[selectedBeast.skin ?? 'classic']})
              </button>
              <div
                data-testid="skin-direct-selector"
                style={{ display: 'inline-flex', alignItems: 'center', gap: 3 }}
              >
                {(['classic', 'gilded', 'ink'] as const).map((skinKey) => {
                  const isActiveSkin = (selectedBeast.skin ?? 'classic') === skinKey;
                  const shortLabel =
                    skinKey === 'classic'
                      ? '原初'
                      : skinKey === 'gilded'
                        ? '鎏金'
                        : '水墨';
                  return (
                    <button
                      key={skinKey}
                      type="button"
                      className={`gf-btn gf-btn-sm ${
                        isActiveSkin ? 'gf-btn-gold' : 'gf-btn-ghost'
                      }`}
                      style={{ padding: '2px 6px', fontSize: 10 }}
                      data-testid={`btn-skin-${skinKey}`}
                      onClick={() => {
                        if (setBeastSkin(selectedBeast.uid, skinKey)) {
                          guofengAudio.playSkinShift();
                          onNotify?.(
                            `法相已切换为「${SKIN_LABELS[skinKey]}」形态！`
                          );
                        }
                      }}
                    >
                      {shortLabel}
                    </button>
                  );
                })}
              </div>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                data-testid="btn-rebirth"
                disabled={selectedBeast.level <= 1}
                onClick={handleRebirth}
              >
                <RebirthLotusIcon size={13} />
                重生
              </button>
            </div>
          </div>

          {/* 炼妖壶吞噬进化 Cauldron Panel */}
          {devourMode && (
            <div
              className="devour-cauldron-panel"
              style={{ marginTop: 9 }}
              data-testid="devour-panel"
            >
              <div className="gf-panel-header" style={{ marginBottom: 0 }}>
                <span
                  style={{
                    fontWeight: 700,
                    fontSize: 13,
                    color: '#ff9b92',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 5,
                  }}
                >
                  <DevourCauldronIcon size={15} />
                  炼妖壶吞噬阵（已选 {fodderBeasts.length} 只祭品）
                </span>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-ghost"
                  data-testid="btn-auto-select-fodder"
                  onClick={handleAutoSelectFodder}
                >
                  快选低阶祭品
                </button>
              </div>

              <div className="gf-muted">
                点选下方未锁定异兽作为灵材投入炼妖壶；吞噬越多可解锁「初生 → 灵化 → 觉醒 → 真身」形态蜕变！
              </div>

              {nextEvoPreview && (
                <div
                  data-testid="next-evo-preview"
                  style={{
                    background: 'rgba(16, 12, 10, 0.88)',
                    border: '1px solid rgba(242, 169, 59, 0.34)',
                    borderRadius: 8,
                    padding: '6px 9px',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 6,
                    flexWrap: 'wrap',
                    fontSize: 11,
                  }}
                >
                  {nextEvoPreview.isMaxEvolution ? (
                    <span style={{ color: '#ffe19c', fontWeight: 700 }}>
                      已臻终极形态「{nextEvoPreview.currentName}」· 吞噬仍可累加全属性增幅
                    </span>
                  ) : (
                    <>
                      <span style={{ color: 'var(--text-primary)' }}>
                        下阶蜕变：<strong style={{ color: '#ffe19c' }}>{nextEvoPreview.nextName}</strong>
                        {nextEvoPreview.nextTitle ? `（${nextEvoPreview.nextTitle}）` : ''} · 基础倍率{' '}
                        <strong style={{ color: '#6ce3c4' }}>+{nextEvoPreview.statMultGainPct}%</strong>
                      </span>
                      <span style={{ color: nextEvoPreview.canEvolve ? '#6ce3c4' : '#ffcb6b', fontWeight: 700 }}>
                        {nextEvoPreview.remainingDevours === 0
                          ? '可立即蜕变'
                          : `还需吞噬 ${nextEvoPreview.remainingDevours} 兽（${selectedBeast.devourCount}/${nextEvoPreview.requiredDevourCount}）`}
                      </span>
                    </>
                  )}
                </div>
              )}

              {devourPreview ? (
                <div
                  style={{
                    background: 'rgba(12, 9, 8, 0.85)',
                    borderRadius: 8,
                    padding: '7px 9px',
                    border: '1px solid rgba(230, 194, 120, 0.25)',
                    fontSize: 12,
                  }}
                >
                  <div>
                    修为收益：<strong style={{ color: '#6ce3c4' }}>+{devourPreview.expGained}</strong> · 吞噬属性增幅：
                    <strong style={{ color: '#ffcb6b' }}>+{devourPreview.bonusGainedPct}%</strong>
                  </div>
                  <div style={{ marginTop: 3 }}>
                    形态预览：
                    <span style={{ color: 'var(--text-secondary)' }}>
                      {EVO_STAGE_LABELS[selectedBeast.evolution]}
                    </span>
                    {' → '}
                    <strong
                      style={{
                        color: devourPreview.evolved
                          ? '#ff8a7a'
                          : 'var(--ink-gold-bright)',
                      }}
                    >
                      {EVO_STAGE_LABELS[devourPreview.newEvolution]}
                      {devourPreview.evolved ? '（突破进化！）' : ''}
                    </strong>
                  </div>
                </div>
              ) : (
                <div className="gf-muted" style={{ color: '#ffcb6b' }}>
                  当前可选祭品：{eligibleFodder.length} 只（点击下方卡片勾选）
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 5 }}>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-crimson"
                  data-testid="btn-confirm-devour"
                  disabled={fodderBeasts.length === 0}
                  onClick={handleConfirmDevour}
                >
                  <DevourCauldronIcon size={13} />
                  确认 ({fodderBeasts.length})
                </button>
                <button
                  type="button"
                  className={`gf-btn gf-btn-sm ${
                    availableRFodderCount > 0 ? 'gf-btn-gold' : 'gf-btn-ghost'
                  }`}
                  data-testid="btn-batch-devour-r"
                  disabled={availableRFodderCount === 0}
                  onClick={handleBatchDevourR}
                >
                  <SparkSealIcon size={12} />
                  一键吞 R ({availableRFodderCount})
                </button>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-jade"
                  data-testid="btn-batch-devour-low"
                  disabled={eligibleFodder.filter((b) => !deployedSet.has(b.uid) && (BEAST_MAP[b.templateId]?.rarity === 'R' || BEAST_MAP[b.templateId]?.rarity === 'SR')).length === 0}
                  onClick={handleBatchDevourLow}
                >
                  <DevourCauldronIcon size={12} />
                  一键吞低阶
                </button>
              </div>
            </div>
          )}

          {/* 四象符印 (4-Slot Rune Panel) */}
          <div className="rune-panel" data-testid="rune-panel">
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <div>
                <div
                  style={{
                    fontSize: 13,
                    fontWeight: 700,
                    color: 'var(--ink-gold-bright)',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 5,
                  }}
                >
                  <SparkSealIcon size={14} />
                  四象符印 ({selectedEquippedRunes.length}/4 · 符库 {state.runes.length})
                </div>
                <div className="gf-muted">点击印位可替换或强化，凑齐2/4件激发套装神效</div>
              </div>

              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap', flexShrink: 0 }}>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-jade"
                  data-testid="btn-auto-runes"
                  onClick={() => {
                    const cnt = autoEquipRunes(selectedBeast.uid);
                    guofengAudio.playRuneEquip();
                    onNotify?.(
                      cnt > 0
                        ? `已为「${selectedTemplate.name}」一键穿戴 ${cnt} 枚最强符印！`
                        : '暂无空闲可用符印，可先锻造符印'
                    );
                  }}
                >
                  <SparkSealIcon size={12} />
                  一键穿戴
                </button>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-gold"
                  data-testid="btn-forge-rune"
                  onClick={() => {
                    const forged = forgeRune();
                    if (!forged) {
                      guofengAudio.playClick();
                      onNotify?.('灵石不足（锻造符印需 500 灵石）');
                      return;
                    }
                    guofengAudio.playRuneForge();
                    const setDef = RUNE_SET_MAP[forged.setId];
                    const slotMeta = RUNE_SLOT_META[forged.slot];
                    onNotify?.(
                      `锻造出 [${forged.rarity}] ${setDef?.name ?? forged.setId}·${slotMeta?.label ?? forged.slot}！`
                    );
                  }}
                >
                  <DevourCauldronIcon size={12} />
                  锻造符印 (500石)
                </button>
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 6,
                flexWrap: 'wrap',
              }}
            >
              <span className="gf-muted" style={{ fontSize: 10.5 }}>
                低品闲置符印可一键熔炼返还灵石与灵萃（已佩戴受保护）：
              </span>
              <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-ghost"
                  data-testid="btn-salvage-runes-r"
                  disabled={batchRec.salvageableRRunesCount === 0}
                  onClick={() => {
                    const res = batchSalvageRunes('R');
                    if (res.salvagedCount === 0) {
                      guofengAudio.playClick();
                      onNotify?.('暂无可熔炼的闲置 R 级符印');
                      return;
                    }
                    guofengAudio.playRuneSalvage();
                    onNotify?.(
                      `熔炼 ${res.salvagedCount} 枚 R 符印：灵石+${res.spiritStones} · 灵萃+${res.artifactEssence}`
                    );
                  }}
                >
                  熔炼闲置 R ({batchRec.salvageableRRunesCount})
                </button>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-ghost"
                  data-testid="btn-salvage-runes-sr"
                  disabled={batchRec.salvageableSRRunesCount === 0}
                  onClick={() => {
                    const res = batchSalvageRunes('SR');
                    if (res.salvagedCount === 0) {
                      guofengAudio.playClick();
                      onNotify?.('暂无可熔炼的闲置 ≤SR 级符印');
                      return;
                    }
                    guofengAudio.playRuneSalvage();
                    onNotify?.(
                      `分解 ${res.salvagedCount} 枚 ≤SR 符印：灵石+${res.spiritStones} · 灵萃+${res.artifactEssence}`
                    );
                  }}
                >
                  分解低阶 ≤SR ({batchRec.salvageableSRRunesCount})
                </button>
              </div>
            </div>

            {selectedRuneSetBonuses.length > 0 && (
              <div className="gf-pill-row">
                {selectedRuneSetBonuses.map(({ setDef, count, has2pc, has4pc }) => (
                  <span
                    key={setDef.id}
                    className="gf-badge"
                    style={{
                      background:
                        has2pc || has4pc
                          ? 'rgba(63,184,154,0.2)'
                          : 'rgba(255,255,255,0.06)',
                      border: `1px solid ${
                        has4pc
                          ? 'var(--ink-gold-bright)'
                          : has2pc
                            ? 'rgba(63,184,154,0.55)'
                            : 'rgba(255,255,255,0.12)'
                      }`,
                      color: has4pc
                        ? 'var(--ink-gold-bright)'
                        : has2pc
                          ? 'var(--ink-jade-bright)'
                          : 'var(--text-muted)',
                    }}
                  >
                    <img
                      src={getRuneSetArtUrl(setDef.id)}
                      alt={setDef.name}
                      style={{ width: 14, height: 14, borderRadius: '50%', objectFit: 'cover' }}
                    />
                    {setDef.name} ({count}/4)
                    {has4pc ? ' · 2+4件激活' : has2pc ? ' · 2件激活' : ''}
                  </span>
                ))}
              </div>
            )}

            <div className="rune-slot-grid">
              {RUNE_SLOTS.map((slot) => {
                const slotMeta = RUNE_SLOT_META[slot];
                const eqUid = state.equippedRunes[selectedBeast.uid]?.[slot];
                const eqRune = eqUid
                  ? state.runes.find((r) => r.uid === eqUid)
                  : undefined;
                const setDef = eqRune ? RUNE_SET_MAP[eqRune.setId] : undefined;
                const isSlotOpen = activeRuneSlot === slot;
                const slotArtUrl = getRuneSlotArtUrl(slot);

                return (
                  <button
                    key={slot}
                    type="button"
                    className={`rune-slot-card ${eqRune ? 'equipped' : ''} ${
                      isSlotOpen ? 'selected' : ''
                    }`}
                    data-testid={`rune-slot-${slot}`}
                    onClick={() => {
                      guofengAudio.playClick();
                      setActiveRuneSlot((prev) => (prev === slot ? null : slot));
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 4,
                      }}
                    >
                      <span
                        style={{
                          fontSize: 11,
                          fontWeight: 700,
                          color: eqRune
                            ? setDef?.color ?? 'var(--ink-gold-bright)'
                            : 'var(--text-secondary)',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: 5,
                          minWidth: 0,
                        }}
                      >
                        {slotArtUrl ? (
                          <img
                            src={slotArtUrl}
                            alt={slotMeta.label}
                            className="rune-slot-art"
                            loading="lazy"
                            style={{
                              width: 22,
                              height: 22,
                              borderRadius: 6,
                              objectFit: 'cover',
                              border: `1px solid ${
                                eqRune
                                  ? setDef?.color ?? '#e6c278'
                                  : 'rgba(230,194,120,0.28)'
                              }`,
                              flexShrink: 0,
                            }}
                          />
                        ) : (
                          <RuneSlotIcon slot={slot} size={14} />
                        )}
                        {eqRune && (
                          <img
                            src={getRuneSetArtUrl(eqRune.setId)}
                            alt={setDef?.name ?? eqRune.setId}
                            style={{
                              width: 14,
                              height: 14,
                              borderRadius: '50%',
                              objectFit: 'cover',
                              border: `1px solid ${setDef?.color ?? '#e6c278'}`,
                              flexShrink: 0,
                            }}
                          />
                        )}
                        <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                          [{slotMeta.shortLabel}] {eqRune ? `${setDef?.name}` : slotMeta.label}
                        </span>
                      </span>
                      {eqRune && (
                        <span
                          className="gf-badge"
                          style={{
                            background: RARITY_COLORS[eqRune.rarity].bg,
                            color: '#fff',
                          }}
                        >
                          {eqRune.rarity} +{eqRune.level}
                        </span>
                      )}
                    </div>

                    {eqRune ? (
                      <div style={{ fontSize: 10, color: '#6ce3c4' }}>
                        {formatRuneMainStat(eqRune)}
                      </div>
                    ) : (
                      <div className="gf-muted" style={{ fontSize: 10 }}>
                        {slotMeta.statHint} · 点击装配
                      </div>
                    )}
                  </button>
                );
              })}
            </div>

            {activeRuneSlot && (() => {
              const slotMeta = RUNE_SLOT_META[activeRuneSlot];
              const equippedUidInSlot =
                state.equippedRunes[selectedBeast.uid]?.[activeRuneSlot];
              const slotRunes = state.runes.filter(
                (r) => r.slot === activeRuneSlot
              );

              return (
                <div
                  style={{
                    borderTop: '1px solid var(--border-subtle)',
                    paddingTop: 7,
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 6,
                  }}
                >
                  <div className="gf-panel-header" style={{ marginBottom: 0 }}>
                    <span
                      className="gf-muted"
                      style={{
                        fontWeight: 700,
                        color: 'var(--ink-gold)',
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: 5,
                      }}
                    >
                      {getRuneSlotArtUrl(activeRuneSlot) && (
                        <img
                          src={getRuneSlotArtUrl(activeRuneSlot)!}
                          alt={slotMeta.label}
                          loading="lazy"
                          style={{
                            width: 18,
                            height: 18,
                            borderRadius: 4,
                            objectFit: 'cover',
                            border: '1px solid rgba(230, 194, 120, 0.35)',
                          }}
                        />
                      )}
                      {slotMeta.label}仓库 ({slotRunes.length} 枚)
                    </span>
                    <div style={{ display: 'flex', gap: 5 }}>
                      {equippedUidInSlot && (
                        <button
                          type="button"
                          className="gf-btn gf-btn-sm gf-btn-ghost"
                          onClick={() => {
                            guofengAudio.playClick();
                            unequipRune(selectedBeast.uid, activeRuneSlot);
                            onNotify?.(`已卸下${slotMeta.label}`);
                          }}
                        >
                          卸下
                        </button>
                      )}
                      <button
                        type="button"
                        className="gf-btn gf-btn-sm gf-btn-ghost"
                        onClick={() => setActiveRuneSlot(null)}
                      >
                        收起
                      </button>
                    </div>
                  </div>

                  {slotRunes.length === 0 ? (
                    <div className="gf-muted">
                      暂无{slotMeta.label}符印，点击上方「锻造符印」获取！
                    </div>
                  ) : (
                    <div className="rune-picker-list">
                      {slotRunes.map((r) => {
                        const setDef = RUNE_SET_MAP[r.setId];
                        const isHere = equippedUidInSlot === r.uid;
                        const ownerUid = runeOwnerByUid.get(r.uid);
                        const ownerBeast =
                          ownerUid && ownerUid !== selectedBeast.uid
                            ? state.beasts.find((b) => b.uid === ownerUid)
                            : undefined;
                        const ownerName = ownerBeast
                          ? BEAST_MAP[ownerBeast.templateId]?.name
                          : undefined;
                        const enhanceCost = 200 * r.level;

                        return (
                          <div key={r.uid} className="rune-picker-item">
                            <div style={{ minWidth: 0, flex: 1 }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 4, flexWrap: 'wrap' }}>
                                <span
                                  className="gf-badge"
                                  style={{
                                    background: RARITY_COLORS[r.rarity].bg,
                                    color: '#fff',
                                  }}
                                >
                                  {r.rarity}
                                </span>
                                <span
                                  style={{
                                    fontSize: 12,
                                    fontWeight: 700,
                                    color: setDef?.color ?? 'var(--text-primary)',
                                    display: 'inline-flex',
                                    alignItems: 'center',
                                    gap: 4,
                                  }}
                                >
                                  <img
                                    src={getRuneSetArtUrl(r.setId)}
                                    alt={setDef?.name ?? r.setId}
                                    style={{
                                      width: 15,
                                      height: 15,
                                      borderRadius: '50%',
                                      objectFit: 'cover',
                                    }}
                                  />
                                  {setDef?.name} Lv.{r.level}
                                </span>
                                {ownerName && (
                                  <span className="gf-muted" style={{ fontSize: 10 }}>
                                    ({ownerName}佩戴中)
                                  </span>
                                )}
                              </div>
                              <div style={{ fontSize: 10, color: '#6ce3c4', marginTop: 2 }}>
                                {formatRuneMainStat(r)}
                              </div>
                            </div>

                            <div style={{ display: 'flex', gap: 4, flexShrink: 0 }}>
                              <button
                                type="button"
                                className="gf-btn gf-btn-sm gf-btn-ghost"
                                disabled={r.level >= 15}
                                data-testid={`btn-enhance-rune-${r.uid}`}
                                onClick={() => {
                                  const ok = enhanceRune(r.uid);
                                  if (!ok) {
                                    guofengAudio.playClick();
                                    onNotify?.(`灵石不足（强化需 ${enhanceCost} 灵石）`);
                                    return;
                                  }
                                  guofengAudio.playRuneEquip();
                                  onNotify?.(
                                    `${setDef?.name ?? '符印'} 强化至 Lv.${r.level + 1}！`
                                  );
                                }}
                              >
                                {r.level >= 15 ? '满级' : `+1 (${enhanceCost}石)`}
                              </button>
                              <button
                                type="button"
                                className={`gf-btn gf-btn-sm ${
                                  isHere ? 'gf-btn-ghost' : 'gf-btn-jade'
                                }`}
                                disabled={isHere}
                                onClick={() => {
                                  equipRune(selectedBeast.uid, r.uid);
                                  guofengAudio.playRuneEquip();
                                  onNotify?.(
                                    `已装备「${setDef?.name ?? '符印'}·${slotMeta.label}」`
                                  );
                                }}
                              >
                                {isHere ? '已装备' : '装配'}
                              </button>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  )}
                </div>
              );
            })()}
          </div>

          {/* Skills Preview */}
          <div className="screen-stack" style={{ gap: 5, marginTop: 9 }}>
            {skills.map(({ tag, skill }) =>
              skill ? (
                <div key={skill.id} className="skill-item-card">
                  <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                    <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
                      [{tag}] {skill.name}
                    </span>
                    <span className="gf-muted">
                      倍率 {Math.round(skill.multiplier * 100)}%
                    </span>
                  </div>
                  <div className="gf-muted">{skill.description}</div>
                </div>
              ) : null
            )}
          </div>

          {(() => {
            const buildGuide = BEAST_BUILD_GUIDES[selectedTemplate.id];
            if (!buildGuide) return null;
            const recRuneSet = RUNE_SET_MAP[buildGuide.recommendedRuneSet];
            const recArtifact = ARTIFACT_MAP[buildGuide.recommendedArtifactId];
            const recArtUrl = recArtifact ? getArtifactArtUrl(recArtifact.id) : null;
            const partnerNames = buildGuide.keyPartners
              .map((pid) => BEAST_MAP[pid]?.name ?? pid)
              .join('、');
            return (
              <div
                data-testid="beast-build-guide"
                style={{
                  marginTop: 8,
                  padding: '8px 10px',
                  borderRadius: 10,
                  background: 'rgba(18, 14, 11, 0.9)',
                  border: '1px solid rgba(230, 194, 120, 0.26)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 5,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
                    太古养成秘策 · 推荐{buildGuide.preferredRow === 'front' ? '前排承伤' : '后排输出/辅助'}
                  </span>
                  {upgradeStatus && (
                    <span style={{ fontSize: 10, color: '#6ce3c4' }}>
                      可连升 {upgradeStatus.maxAffordableLevels} 级
                    </span>
                  )}
                </div>
                <div className="gf-pill-row">
                  {recRuneSet && (
                    <span className="gf-badge" style={{ background: 'rgba(63,184,154,0.14)', color: 'var(--ink-jade-bright)' }}>
                      <img
                        src={getRuneSetArtUrl(buildGuide.recommendedRuneSet)}
                        alt={recRuneSet.name}
                        style={{ width: 13, height: 13, borderRadius: '50%', objectFit: 'cover' }}
                      />
                      符印：{recRuneSet.name}
                    </span>
                  )}
                  {recArtifact && (
                    <span className="gf-badge" style={{ background: 'rgba(242,169,59,0.14)', color: '#ffe19c' }}>
                      {recArtUrl && (
                        <img
                          src={recArtUrl}
                          alt={recArtifact.name}
                          style={{ width: 13, height: 13, borderRadius: 3, objectFit: 'cover' }}
                        />
                      )}
                      法宝：{recArtifact.name}
                    </span>
                  )}
                </div>
                <div className="gf-muted" style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
                  {buildGuide.roleSummary}
                </div>
                <div className="gf-muted" style={{ fontSize: 10 }}>
                  黄金搭档：{partnerNames}
                </div>
              </div>
            );
          })()}
        </section>
      )}

      {/* Filters + Roster Grid */}
      <section className="gf-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">
            异兽录 ({filteredBeasts.length}/{state.beasts.length})
          </h3>
          {devourMode && (
            <span style={{ fontSize: 11, color: '#ff8a7a', fontWeight: 700 }}>
              吞噬选择中
            </span>
          )}
        </div>

        <div className="gf-pill-row" style={{ marginBottom: 6 }}>
          {RARITY_FILTERS.map((r) => (
            <button
              key={r}
              type="button"
              className={`gf-pill ${rarityFilter === r ? 'active' : ''}`}
              onClick={() => {
                guofengAudio.playClick();
                setRarityFilter(r);
              }}
            >
              {r === 'ALL' ? '全部品质' : r}
            </button>
          ))}
        </div>

        <div className="gf-pill-row" style={{ marginBottom: 6 }}>
          {FACTION_FILTERS.map((f) => (
            <button
              key={f}
              type="button"
              className={`gf-pill ${factionFilter === f ? 'active' : ''}`}
              onClick={() => {
                guofengAudio.playClick();
                setFactionFilter(f);
              }}
            >
              {f === 'ALL' ? '全阵营' : FACTION_LABELS[f]}
            </button>
          ))}
        </div>

        <div
          className="gf-pill-row"
          style={{ marginBottom: 9 }}
          data-testid="sort-roster"
        >
          {SORT_OPTIONS.map((opt) => (
            <button
              key={opt.key}
              type="button"
              className={`gf-pill ${sortBy === opt.key ? 'active' : ''}`}
              data-testid={`sort-${opt.key}`}
              onClick={() => {
                guofengAudio.playClick();
                setSortBy(opt.key);
              }}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div className="beast-grid-3" data-testid="beast-roster-grid">
          {filteredBeasts.map((beast) => {
            const isTarget = selectedBeast?.uid === beast.uid;
            const isFodder = fodderUids.includes(beast.uid);
            return (
              <BeastCard
                key={beast.uid}
                beast={beast}
                codexCount={state.codexUnlocked.length}
                equippedRunes={getBeastEquippedRunes(
                  beast.uid,
                  state.runes,
                  state.equippedRunes
                )}
                sectTech={state.sectTech}
                selected={!devourMode && isTarget}
                fodderSelected={devourMode && isFodder}
                deployed={deployedSet.has(beast.uid)}
                onClick={() => handleCardClick(beast)}
                testId={`roster-card-${beast.uid}`}
              />
            );
          })}
        </div>
      </section>

      {/* 境界蜕变 进化庆贺弹窗 (Positioned between Top HUD and Bottom Nav) */}
      {evoCeremony && (() => {
        const beforeEvo =
          evoCeremony.template.evolutions.find(
            (e) => e.stage === evoCeremony.fromStage
          ) ?? evoCeremony.template.evolutions[0];
        const afterEvo =
          evoCeremony.template.evolutions.find(
            (e) => e.stage === evoCeremony.toStage
          ) ?? evoCeremony.template.evolutions[0];
        const evoAiArt = getBeastArtUrl(evoCeremony.template.id);
        const upgradedPortrait =
          evoAiArt ??
          renderBeastPortraitDataUrl(
            evoCeremony.template,
            evoCeremony.toStage,
            200
          );

        return (
          <div
            className="gf-evo-overlay"
            data-testid="evolution-celebration-modal"
            role="dialog"
            aria-modal="true"
            onClick={() => setEvoCeremony(null)}
          >
            <div className="gf-evo-card" onClick={(e) => e.stopPropagation()}>
              <div
                style={{
                  width: '100%',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                }}
              >
                <span
                  className="gf-badge"
                  style={{
                    background: 'rgba(242, 169, 59, 0.25)',
                    color: '#ffe19c',
                    border: '1px solid var(--ink-gold)',
                  }}
                >
                  <CrownSealIcon size={12} />
                  炼妖壶 · 境界蜕变
                </span>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-ghost"
                  onClick={() => setEvoCeremony(null)}
                  aria-label="关闭进化庆贺"
                >
                  <CloseSealIcon size={13} />
                </button>
              </div>

              <h3
                className="guofeng-title"
                style={{ fontSize: 18, color: 'var(--ink-gold-bright)' }}
              >
                {afterEvo?.name ?? evoCeremony.template.name} · 形态觉醒！
              </h3>

              <div
                style={{
                  position: 'relative',
                  width: 144,
                  height: 144,
                  display: 'grid',
                  placeItems: 'center',
                }}
              >
                <div
                  className="evo-starburst-halo"
                  aria-hidden="true"
                  style={{
                    position: 'absolute',
                    inset: -6,
                    borderRadius: '50%',
                    background:
                      'conic-gradient(from 0deg, rgba(255,224,140,0.45), transparent 22%, rgba(242,169,59,0.5) 45%, transparent 68%, rgba(255,224,140,0.42) 88%, transparent)',
                    filter: 'blur(4px)',
                    pointerEvents: 'none',
                  }}
                />
                <div
                  className={`evo-stage-${evoCeremony.toStage}`}
                  style={{
                    position: 'relative',
                    zIndex: 1,
                    width: 122,
                    height: 122,
                    borderRadius: 14,
                    border: '1.5px solid var(--ink-gold-bright)',
                    background:
                      'radial-gradient(circle at 50% 50%, rgba(242,169,59,0.28), rgba(12,9,8,0.94))',
                    boxShadow: '0 0 28px rgba(242, 169, 59, 0.48)',
                    display: 'grid',
                    placeItems: 'center',
                    overflow: 'hidden',
                  }}
                >
                  <img
                    src={upgradedPortrait}
                    alt={afterEvo?.name ?? evoCeremony.template.name}
                    style={{
                      width: evoAiArt ? '100%' : 108,
                      height: evoAiArt ? '100%' : 108,
                      objectFit: evoAiArt ? 'cover' : 'contain',
                    }}
                  />
                </div>
              </div>

              <div
                style={{
                  width: '100%',
                  padding: '8px 10px',
                  borderRadius: 9,
                  background: 'rgba(14, 10, 9, 0.85)',
                  border: '1px solid rgba(230, 194, 120, 0.3)',
                  fontSize: 12,
                }}
              >
                <div>
                  <span style={{ color: 'var(--text-secondary)' }}>
                    {beforeEvo?.name}（{EVO_STAGE_LABELS[evoCeremony.fromStage]}）
                  </span>
                  <span style={{ color: 'var(--ink-gold)', margin: '0 6px' }}>
                    →
                  </span>
                  <strong style={{ color: '#ffe19c' }}>
                    {afterEvo?.name}（{EVO_STAGE_LABELS[evoCeremony.toStage]}）
                  </strong>
                </div>
                <div className="gf-muted" style={{ marginTop: 3 }}>
                  {afterEvo?.title} · 修为+{evoCeremony.expGained} · 吞噬加成+{evoCeremony.bonusGainedPct}%
                </div>
              </div>

              <button
                type="button"
                className="gf-btn gf-btn-gold"
                style={{ width: '100%' }}
                data-testid="btn-close-evolution-modal"
                onClick={() => setEvoCeremony(null)}
              >
                收入麾下
              </button>
            </div>
          </div>
        );
      })()}
    </div>
  );
};
