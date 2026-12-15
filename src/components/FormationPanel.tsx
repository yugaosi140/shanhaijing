import React, { useMemo, useState } from 'react';
import { getArtifactArtUrl, getBeastArtUrl } from '../assets/artManifest';
import {
  getFactionEmblemUrl,
  getRuneSetArtUrl,
  getStanceArtUrl,
} from '../assets/brandArtPack';
import { guofengAudio } from '../audio';
import { renderBeastPortraitDataUrl } from '../canvas';
import {
  ARTIFACTS,
  ARTIFACT_MAP,
  BEAST_MAP,
  BONDS,
  CHAPTER_STAGES,
  COMBO_ULTS,
  RUNE_SET_MAP,
  STANCES,
  STANCE_MAP,
} from '../data';
import { RECOMMENDED_LINEUPS } from '../data/metaGuide';
import { useEscapeKey } from '../hooks/useEscapeKey';
import {
  computeBeastStats,
  computeTeamPower,
  getActiveBonds,
  getActiveCombos,
  getBeastEquippedRunes,
} from '../engine';
import { useGameStore } from '../state/gameStore';
import {
  getBatchRecommendations,
  getFormationSynergyReport,
} from '../state/selectors';
import {
  recommendCounterFormation,
  simulateStageClearReadiness,
  type CounterFormationRecommendation,
} from '../strategy';
import type {
  ArtifactDef,
  BeastSkin,
  FormationPresetId,
  OwnedBeast,
} from '../types/game';
import {
  BeastCard,
  FACTION_LABELS,
  RARITY_COLORS,
  formatPower,
} from './BeastCard';
import type { ScreenProps } from './HomeHub';
import {
  ArtifactIcon,
  CheckSealIcon,
  CloseSealIcon,
  DevourCauldronIcon,
  PlusSealIcon,
  PowerEmblemIcon,
  ShieldAuraIcon,
  SparkSealIcon,
  StanceIcon,
  TrashSealIcon,
  TrophyCupIcon,
  UpgradeArrowIcon,
} from './icons';

function getSkinImgFilter(skin: BeastSkin = 'classic'): string | undefined {
  if (skin === 'gilded') {
    return 'sepia(0.55) saturate(2.05) brightness(1.08) contrast(1.08)';
  }
  if (skin === 'ink') {
    return 'grayscale(0.9) contrast(1.26) brightness(1.05)';
  }
  return undefined;
}

export const FormationPanel: React.FC<ScreenProps> = ({ onNotify }) => {
  const {
    state,
    setFormationSlot,
    autoBestFormation,
    applyFormationPreset,
    saveFormationPreset,
    loadFormationPreset,
    quickUpgradeFormation,
    equipArtifact,
    upgradeArtifact,
    forgeArtifact,
    setFormationStance,
  } = useGameStore();
  const [activeSlot, setActiveSlot] = useState<number>(0);
  const [showLineupModal, setShowLineupModal] = useState(false);
  const [lineupModalTab, setLineupModalTab] = useState<'lineups' | 'advisor'>(
    'lineups'
  );
  const [advisorBrief, setAdvisorBrief] =
    useState<CounterFormationRecommendation | null>(null);

  useEscapeKey(showLineupModal, () => setShowLineupModal(false));

  const synergyReport = useMemo(
    () => getFormationSynergyReport(state),
    [state]
  );

  const batchRec = useMemo(() => getBatchRecommendations(state), [state]);

  const beastByUid = useMemo(
    () => new Map(state.beasts.map((b) => [b.uid, b])),
    [state.beasts]
  );

  const slotBeasts = useMemo(
    () => state.formation.map((uid) => (uid ? beastByUid.get(uid) ?? null : null)),
    [state.formation, beastByUid]
  );

  const deployedEntries = useMemo(() => {
    const entries: { beast: OwnedBeast; slotIndex: number }[] = [];
    slotBeasts.forEach((b, slotIndex) => {
      if (b) entries.push({ beast: b, slotIndex });
    });
    return entries;
  }, [slotBeasts]);

  const deployedBeasts = useMemo(
    () => deployedEntries.map((e) => e.beast),
    [deployedEntries]
  );

  const allySlotIndices = useMemo(
    () => deployedEntries.map((e) => e.slotIndex),
    [deployedEntries]
  );

  const deployedUidSet = useMemo(
    () => new Set(deployedBeasts.map((b) => b.uid)),
    [deployedBeasts]
  );

  const activeBonds = useMemo(
    () => getActiveBonds(deployedBeasts),
    [deployedBeasts]
  );

  const activeBondIdSet = useMemo(
    () => new Set(activeBonds.map((b) => b.id)),
    [activeBonds]
  );

  const activeCombos = useMemo(
    () => getActiveCombos(deployedBeasts),
    [deployedBeasts]
  );

  const activeComboIdSet = useMemo(
    () => new Set(activeCombos.map((c) => c.id)),
    [activeCombos]
  );

  const deployedTemplateSet = useMemo(
    () => new Set(deployedBeasts.map((b) => b.templateId)),
    [deployedBeasts]
  );

  const equippedArtifactObj = useMemo(() => {
    if (!state.equippedArtifactId) return null;
    const def = ARTIFACT_MAP[state.equippedArtifactId];
    const owned = state.artifacts.find(
      (a) => a.artifactId === state.equippedArtifactId
    );
    if (!def || !owned) return null;
    return { def, level: owned.level };
  }, [state.equippedArtifactId, state.artifacts]);

  const activeStance = useMemo(
    () => STANCE_MAP[state.stanceId] ?? STANCE_MAP.bagua ?? STANCES[0],
    [state.stanceId]
  );

  const teamPower = useMemo(
    () =>
      computeTeamPower(
        deployedBeasts,
        state.codexUnlocked.length,
        equippedArtifactObj,
        undefined,
        activeStance,
        { runes: state.runes, equippedRunes: state.equippedRunes },
        state.sectTech,
        allySlotIndices
      ),
    [
      deployedBeasts,
      state.codexUnlocked.length,
      equippedArtifactObj,
      activeStance,
      state.runes,
      state.equippedRunes,
      state.sectTech,
      allySlotIndices,
    ]
  );

  const handleForgeArtifact = () => {
    guofengAudio.playClick();
    if (state.artifactEssence < 150) {
      onNotify?.('太古灵萃不足（天工铸器需 150 灵萃）');
      return;
    }
    const res = forgeArtifact();
    if (!res) {
      onNotify?.('铸器失败，请检查太古灵萃数量');
      return;
    }
    const def = ARTIFACT_MAP[res.artifactId];
    (guofengAudio as { playArtifactCast?: () => void }).playArtifactCast?.();
    if (res.isNew) {
      guofengAudio.playEvolution();
      onNotify?.(`天工铸器出世！获得太古法宝「${def?.name ?? res.artifactId}」！`);
    } else {
      guofengAudio.playReward();
      onNotify?.(`铸器淬炼成功！获得「${def?.name ?? res.artifactId}」灵器碎片！`);
    }
  };

  const handleUpgradeArtifact = (artifactId: string) => {
    guofengAudio.playClick();
    const ok = upgradeArtifact(artifactId);
    if (!ok) {
      onNotify?.('灵石或太古灵萃不足，无法温养法宝');
      return;
    }
    (guofengAudio as { playArtifactCast?: () => void }).playArtifactCast?.() ??
      guofengAudio.playReward();
    const def = ARTIFACT_MAP[artifactId];
    onNotify?.(`「${def?.name ?? '太古法宝'}」温养升阶！`);
  };

  const formatArtifactStatSummary = (def: ArtifactDef, level: number) => {
    const mult = 1 + Math.max(0, level - 1) * 0.15;
    const parts: string[] = [];
    if (def.baseStatBonus.hpPct)
      parts.push(`血+${Math.round(def.baseStatBonus.hpPct * mult)}%`);
    if (def.baseStatBonus.atkPct)
      parts.push(`攻+${Math.round(def.baseStatBonus.atkPct * mult)}%`);
    if (def.baseStatBonus.defPct)
      parts.push(`防+${Math.round(def.baseStatBonus.defPct * mult)}%`);
    if (def.baseStatBonus.spdFlat)
      parts.push(`速+${Math.round(def.baseStatBonus.spdFlat * mult)}`);
    if (def.baseStatBonus.critPct)
      parts.push(`暴+${Math.round(def.baseStatBonus.critPct * mult)}%`);
    return parts.join(' · ');
  };

  const sortedBeasts = useMemo(() => {
    const codexCount = state.codexUnlocked.length;
    return [...state.beasts].sort((a, b) => {
      const eqA = getBeastEquippedRunes(a.uid, state.runes, state.equippedRunes);
      const eqB = getBeastEquippedRunes(b.uid, state.runes, state.equippedRunes);
      const pA = computeBeastStats(
        a,
        codexCount,
        undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        eqA,
        state.sectTech
      ).power;
      const pB = computeBeastStats(
        b,
        codexCount,
        undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        eqB,
        state.sectTech
      ).power;
      return pB - pA;
    });
  }, [
    state.beasts,
    state.codexUnlocked.length,
    state.runes,
    state.equippedRunes,
    state.sectTech,
  ]);

  const handleAutoBest = () => {
    guofengAudio.playClick();
    autoBestFormation();
    guofengAudio.playReward();
    onNotify?.('已按战力与前/后排定位一键最强布阵！');
  };

  const handleQuickUpgradeFormation = () => {
    const res = quickUpgradeFormation(20);
    if (res.upgradedSteps <= 0) {
      guofengAudio.playClick();
      onNotify?.('灵石或修为不足（或上阵异兽已满级），暂无法均衡升级');
      return;
    }
    guofengAudio.playLevelUp();
    const nextMinLv = res.lowestDeployedLevel;
    onNotify?.(
      `均衡升级完成：共提升 ${res.upgradedSteps} 级（消耗 ${res.spentStones} 灵石/${res.spentExp} 修为${
        nextMinLv !== null ? ` · 最低Lv.${nextMinLv}` : ''
      }）`
    );
  };

  const PRESET_TABS: { id: FormationPresetId; label: string }[] = [
    { id: 'main', label: '主线' },
    { id: 'arena', label: '演武' },
    { id: 'boss', label: '凶兽' },
  ];

  const handleSavePreset = (presetId: FormationPresetId, label: string) => {
    saveFormationPreset(presetId, `${label}战阵`);
    guofengAudio.playPresetSwitch();
    onNotify?.(`已将当前阵型、阵法与法宝保存至「${label}」预设`);
  };

  const handleLoadPreset = (presetId: FormationPresetId, label: string) => {
    const ok = loadFormationPreset(presetId);
    if (!ok) {
      guofengAudio.playClick();
      onNotify?.(`「${label}」预设尚未保存，请先点击保存`);
      return;
    }
    guofengAudio.playPresetSwitch();
    onNotify?.(`已切换至「${label}」预设战阵！`);
  };

  const handleCounterFormation = () => {
    guofengAudio.playClick();
    const targetStage =
      CHAPTER_STAGES[
        Math.min(state.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
      ] ?? CHAPTER_STAGES[0];
    const levelMap: Record<string, number> = {};
    for (const art of state.artifacts) {
      levelMap[art.artifactId] = art.level;
    }
    const rec = recommendCounterFormation(state.beasts, targetStage, {
      codexCount: state.codexUnlocked.length,
      ownedArtifactIds: state.artifacts.map((a) => a.artifactId),
      equippedArtifactLevelMap: levelMap,
      runeData: { runes: state.runes, equippedRunes: state.equippedRunes },
      sectTech: state.sectTech,
    });
    const ok = applyFormationPreset(
      rec.formationUids,
      rec.recommendedStanceId,
      rec.recommendedArtifactId
    );
    if (ok) {
      setAdvisorBrief(rec);
      (guofengAudio as { playArtifactCast?: () => void }).playArtifactCast?.() ??
        guofengAudio.playReward();
      onNotify?.(
        `山海智囊已针对「${targetStage.name}」布阵（预计胜率 ${Math.round(
          rec.estimatedWinRate * 100
        )}%）`
      );
    } else {
      onNotify?.('暂无可出战异兽，请先孵化异兽');
    }
  };

  const handleAssignBeast = (uid: string) => {
    guofengAudio.playClick();
    setFormationSlot(activeSlot, uid);
    const nextEmpty = state.formation.findIndex(
      (id, idx) => idx !== activeSlot && id === null
    );
    if (nextEmpty >= 0) {
      setActiveSlot(nextEmpty);
    }
    const tpl = BEAST_MAP[beastByUid.get(uid)?.templateId ?? ''];
    onNotify?.(
      `已将 ${tpl?.name ?? '异兽'} 调遣至${activeSlot < 2 ? '前排' : '后排'} ${activeSlot + 1} 号位`
    );
  };

  const renderSlot = (slotIdx: number, rowLabel: string) => {
    const beast = slotBeasts[slotIdx];
    const tpl = beast ? BEAST_MAP[beast.templateId] : undefined;
    const isSelected = activeSlot === slotIdx;
    const aiArt = tpl ? getBeastArtUrl(tpl.id) : null;
    const portrait =
      beast && tpl
        ? aiArt ??
          renderBeastPortraitDataUrl(
            tpl,
            beast.evolution,
            120,
            beast.skin ?? 'classic'
          )
        : '';
    const stats = beast
      ? computeBeastStats(
          beast,
          state.codexUnlocked.length,
          undefined,
          undefined,
          undefined,
          undefined,
          undefined,
          getBeastEquippedRunes(beast.uid, state.runes, state.equippedRunes),
          state.sectTech
        )
      : null;

    return (
      <div
        key={slotIdx}
        role="button"
        tabIndex={0}
        className={`formation-slot ${beast ? 'filled' : ''} ${
          isSelected ? 'active-slot' : ''
        }`}
        data-testid={`formation-slot-${slotIdx}`}
        onClick={() => {
          guofengAudio.playClick();
          setActiveSlot(slotIdx);
        }}
        onKeyDown={(e) => {
          if (e.key === 'Enter' || e.key === ' ') {
            e.preventDefault();
            setActiveSlot(slotIdx);
          }
        }}
      >
        {beast && tpl && stats ? (
          <>
            <img
              src={portrait}
              alt={tpl.name}
              style={{
                width: 52,
                height: 52,
                objectFit: aiArt ? 'cover' : 'contain',
                borderRadius: aiArt ? 8 : undefined,
                filter: aiArt ? getSkinImgFilter(beast.skin ?? 'classic') : undefined,
              }}
            />
            <div
              style={{
                fontFamily: 'var(--font-serif)',
                fontSize: 11,
                fontWeight: 700,
                color: 'var(--text-primary)',
                maxWidth: '100%',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
                whiteSpace: 'nowrap',
              }}
            >
              {tpl.name}
            </div>
            <div style={{ fontSize: 9, color: RARITY_COLORS[tpl.rarity].color }}>
              {FACTION_LABELS[tpl.faction]} · {formatPower(stats.power)}
            </div>
            {deployedBeasts.length > 1 && (
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                style={{ padding: '2px 6px', fontSize: 9, marginTop: 1 }}
                onClick={(e) => {
                  e.stopPropagation();
                  guofengAudio.playClick();
                  setFormationSlot(slotIdx, null);
                }}
              >
                <TrashSealIcon size={10} />
                下阵
              </button>
            )}
          </>
        ) : (
          <>
            <PlusSealIcon size={18} />
            <span style={{ fontSize: 11, color: 'var(--text-muted)' }}>
              {rowLabel} {slotIdx + 1}位
            </span>
            <span style={{ fontSize: 9, color: 'var(--text-muted)' }}>
              点击选位
            </span>
          </>
        )}
      </div>
    );
  };

  return (
    <div className="screen-stack" data-testid="screen-formation">
      {/* Header + Auto Best */}
      <section className="gf-panel">
        <div
          className="gf-panel-header"
          style={{ flexDirection: 'column', alignItems: 'stretch', gap: 7, marginBottom: 8 }}
        >
          <div style={{ display: 'flex', alignItems: 'baseline', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap' }}>
            <h2
              className="guofeng-title"
              style={{ fontSize: 16, color: 'var(--ink-gold-bright)' }}
            >
              五兽山海战阵
            </h2>
            <div className="gf-muted" style={{ whiteSpace: 'nowrap' }}>
              出战 {deployedBeasts.length}/5 · 战力{' '}
              <strong style={{ color: 'var(--ink-gold-bright)' }}>
                {formatPower(teamPower)}
              </strong>
            </div>
          </div>

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, minmax(0, 1fr))', gap: 6 }}>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-ghost"
              data-testid="btn-open-lineup-guide"
              onClick={() => {
                guofengAudio.playClick();
                setShowLineupModal(true);
              }}
            >
              <TrophyCupIcon size={12} />
              流派宝典
            </button>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-jade"
              data-testid="btn-counter-formation"
              onClick={handleCounterFormation}
            >
              <ShieldAuraIcon size={12} />
              智囊克制
            </button>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-gold"
              data-testid="btn-auto-formation"
              onClick={handleAutoBest}
            >
              <SparkSealIcon size={13} />
              最强布阵
            </button>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 6,
              flexWrap: 'wrap',
              padding: '6px 8px',
              borderRadius: 9,
              background: 'rgba(18, 13, 10, 0.84)',
              border: '1px solid rgba(230, 194, 120, 0.22)',
              boxSizing: 'border-box',
              minWidth: 0,
            }}
          >
            <div style={{ fontSize: 11, color: 'var(--text-secondary)', minWidth: 0 }}>
              {batchRec.canQuickUpgradeFormation ? (
                <span>
                  阵中最低 <strong style={{ color: '#ffe19c' }}>Lv.{batchRec.lowestDeployedLevel ?? 1}</strong> · 可均衡连升{' '}
                  <strong style={{ color: '#6ce3c4' }}>{batchRec.quickUpgradeAffordableSteps}</strong> 步
                </span>
              ) : (
                <span>
                  {batchRec.lowestDeployedLevel !== null
                    ? `阵中最低 Lv.${batchRec.lowestDeployedLevel}（灵石/修为暂不足）`
                    : '请先上阵异兽'}
                </span>
              )}
            </div>
            <button
              type="button"
              className={`gf-btn gf-btn-sm ${
                batchRec.canQuickUpgradeFormation ? 'gf-btn-gold' : 'gf-btn-ghost'
              }`}
              data-testid="btn-quick-upgrade-formation"
              onClick={handleQuickUpgradeFormation}
            >
              <UpgradeArrowIcon size={12} />
              一键均衡升级
            </button>
          </div>

          <div
            data-testid="formation-presets-bar"
            className="preset-pill-bar"
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
              gap: 6,
              minWidth: 0,
              boxSizing: 'border-box',
            }}
          >
            {PRESET_TABS.map(({ id, label }) => {
              const saved = (state.formationPresets ?? []).find((p) => p.id === id);
              return (
                <div
                  key={id}
                  style={{
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 4,
                    padding: '5px 6px',
                    borderRadius: 8,
                    background: saved
                      ? 'rgba(230, 194, 120, 0.08)'
                      : 'rgba(14, 11, 9, 0.72)',
                    border: `1px solid ${
                      saved
                        ? 'rgba(230, 194, 120, 0.36)'
                        : 'rgba(255, 240, 210, 0.12)'
                    }`,
                    minWidth: 0,
                    boxSizing: 'border-box',
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 3,
                      fontSize: 10.5,
                      fontWeight: 700,
                      color: saved ? 'var(--ink-gold-bright)' : 'var(--text-secondary)',
                      minWidth: 0,
                    }}
                  >
                    <span style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                      {label}预设
                    </span>
                    <span style={{ fontSize: 9, color: saved ? '#6ce3c4' : 'var(--text-muted)', flexShrink: 0 }}>
                      {saved ? '已存' : '空'}
                    </span>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 4 }}>
                    <button
                      type="button"
                      className="gf-btn gf-btn-sm gf-btn-ghost"
                      style={{ padding: '2px 4px', fontSize: 10, minWidth: 0 }}
                      data-testid={`btn-save-preset-${id}`}
                      onClick={() => handleSavePreset(id, label)}
                    >
                      保存
                    </button>
                    <button
                      type="button"
                      className={`gf-btn gf-btn-sm ${
                        saved ? 'gf-btn-jade' : 'gf-btn-ghost'
                      }`}
                      style={{ padding: '2px 4px', fontSize: 10, minWidth: 0 }}
                      disabled={!saved}
                      data-testid={`btn-load-preset-${id}`}
                      onClick={() => handleLoadPreset(id, label)}
                    >
                      切阵
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {advisorBrief && (
          <div
            data-testid="advisor-brief-banner"
            style={{
              marginBottom: 8,
              padding: '7px 9px',
              borderRadius: 9,
              background: 'rgba(63, 184, 154, 0.1)',
              border: '1px solid rgba(63, 184, 154, 0.35)',
              display: 'flex',
              flexDirection: 'column',
              gap: 3,
              fontSize: 11,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 6 }}>
              <strong style={{ color: 'var(--ink-jade-bright)' }}>
                山海智囊推演 · 预计胜率 {Math.round(advisorBrief.estimatedWinRate * 100)}%（约 {advisorBrief.avgRounds} 回合）
              </strong>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                style={{ padding: '1px 6px', fontSize: 10 }}
                onClick={() => setAdvisorBrief(null)}
              >
                收起
              </button>
            </div>
            {advisorBrief.reasons.slice(0, 2).map((reason, idx) => (
              <div key={idx} className="gf-muted" style={{ fontSize: 10.5, color: 'var(--text-secondary)' }}>
                • {reason}
              </div>
            ))}
          </div>
        )}

        {/* 5-Slot Formation Arena */}
        <div className="formation-arena" style={{ position: 'relative' }}>
          <svg
            aria-hidden="true"
            viewBox="0 0 360 190"
            preserveAspectRatio="none"
            style={{
              position: 'absolute',
              inset: 0,
              width: '100%',
              height: '100%',
              pointerEvents: 'none',
              opacity: 0.32,
            }}
          >
            <line x1="115" y1="54" x2="245" y2="54" stroke="#e6c278" strokeWidth="1.2" strokeDasharray="4 4" />
            <line x1="115" y1="54" x2="72" y2="144" stroke="#6ce3c4" strokeWidth="1" />
            <line x1="115" y1="54" x2="180" y2="144" stroke="#e6c278" strokeWidth="1" />
            <line x1="245" y1="54" x2="180" y2="144" stroke="#e6c278" strokeWidth="1" />
            <line x1="245" y1="54" x2="288" y2="144" stroke="#6ce3c4" strokeWidth="1" />
          </svg>
          <div className="formation-row-label" style={{ position: 'relative', zIndex: 1 }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <ShieldAuraIcon size={13} />
              前排承伤位（优先承伤：坦/战）
            </span>
            <span className="gf-muted">
              当前选中：{activeSlot < 2 ? '前排' : '后排'} {activeSlot + 1}号位
            </span>
          </div>
          <div className="formation-row-front" style={{ position: 'relative', zIndex: 1 }}>
            {renderSlot(0, '前排')}
            {renderSlot(1, '前排')}
          </div>

          <div className="formation-row-label" style={{ marginTop: 2, position: 'relative', zIndex: 1 }}>
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
              <PowerEmblemIcon size={13} />
              后排输出/辅助位（法/刺/辅）
            </span>
          </div>
          <div className="formation-row-back" style={{ position: 'relative', zIndex: 1 }}>
            {renderSlot(2, '后排')}
            {renderSlot(3, '后排')}
            {renderSlot(4, '后排')}
          </div>
        </div>
      </section>

      {/* 太古阵法 (4 Battle Stances) */}
      <section className="gf-panel" data-testid="stances-panel">
        <div className="gf-panel-header">
          <div>
            <h3 className="gf-section-title">太古阵法</h3>
            <div className="gf-muted">
              当前激活：<strong style={{ color: 'var(--ink-gold-bright)' }}>{activeStance?.name}</strong>（{activeStance?.subtitle}）
            </div>
          </div>
        </div>

        <div className="stance-grid-2">
          {STANCES.map((stance) => {
            const isSelected = state.stanceId === stance.id;
            return (
              <button
                key={stance.id}
                type="button"
                className={`stance-card-btn ${isSelected ? 'active' : ''}`}
                data-testid={`stance-${stance.id}`}
                onClick={() => {
                  guofengAudio.playStanceSwitch();
                  setFormationStance(stance.id);
                  onNotify?.(`切换战阵为「${stance.name}」`);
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
                      fontFamily: 'var(--font-serif)',
                      fontSize: 13,
                      fontWeight: 700,
                      color: isSelected
                        ? 'var(--ink-gold-bright)'
                        : 'var(--text-primary)',
                      display: 'inline-flex',
                      alignItems: 'center',
                      gap: 6,
                    }}
                  >
                    <img
                      src={getStanceArtUrl(stance.id)}
                      alt={stance.name}
                      style={{
                        width: 22,
                        height: 22,
                        borderRadius: '50%',
                        objectFit: 'cover',
                        border: isSelected
                          ? '1px solid var(--ink-gold-bright)'
                          : '1px solid rgba(230,194,120,0.35)',
                      }}
                    />
                    {stance.name}
                  </span>
                  {isSelected && (
                    <span
                      className="gf-badge"
                      style={{
                        background: 'rgba(230,194,120,0.24)',
                        color: 'var(--ink-gold-bright)',
                      }}
                    >
                      启用
                    </span>
                  )}
                </div>
                <div className="gf-muted" style={{ fontSize: 10 }}>
                  {stance.subtitle}
                </div>
                <div style={{ fontSize: 10, color: '#6ce3c4', lineHeight: 1.35 }}>
                  {stance.description}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* 太古法宝·镇阵灵器 */}
      <section className="gf-panel" data-testid="artifacts-panel">
        <div className="gf-panel-header">
          <div>
            <h3 className="gf-section-title">太古法宝·镇阵灵器</h3>
            <div className="gf-muted">
              太古灵萃：<strong style={{ color: '#6ce3c4' }}>{state.artifactEssence}</strong> · 已收集 {state.artifacts.length}/{ARTIFACTS.length}
            </div>
          </div>

          <button
            type="button"
            className="gf-btn gf-btn-sm gf-btn-gold"
            data-testid="btn-forge-artifact"
            onClick={handleForgeArtifact}
          >
            <DevourCauldronIcon size={13} />
            天工铸器 (150萃)
          </button>
        </div>

        {equippedArtifactObj ? (() => {
          const eqArtUrl = getArtifactArtUrl(equippedArtifactObj.def.id);
          return (
            <div className="artifact-equipped-card" data-testid="equipped-artifact-card">
              <div
                className="artifact-seal-icon"
                style={{
                  borderColor: equippedArtifactObj.def.visualColor,
                  overflow: 'hidden',
                }}
              >
                {eqArtUrl ? (
                  <img
                    src={eqArtUrl}
                    alt={equippedArtifactObj.def.name}
                    style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                  />
                ) : (
                  <ArtifactIcon artifactId={equippedArtifactObj.def.id} size={24} />
                )}
              </div>
              <div style={{ minWidth: 0, flex: 1 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                  <span
                    className="gf-badge"
                    style={{
                      background: RARITY_COLORS[equippedArtifactObj.def.rarity].bg,
                      color: '#fff',
                    }}
                  >
                    {equippedArtifactObj.def.rarity}
                  </span>
                  <span
                    style={{
                      fontFamily: 'var(--font-serif)',
                      fontSize: 14,
                      fontWeight: 700,
                      color: 'var(--ink-gold-bright)',
                    }}
                  >
                    {equippedArtifactObj.def.name} Lv.{equippedArtifactObj.level}
                  </span>
                </div>
                <div className="gf-muted" style={{ marginTop: 2 }}>
                  {equippedArtifactObj.def.description}（当前效应 +
                  {equippedArtifactObj.def.effectBaseValue +
                    equippedArtifactObj.def.effectPerLevel *
                      (equippedArtifactObj.level - 1)}
                  {equippedArtifactObj.def.passiveKind === 'team_rage_start'
                    ? '怒气'
                    : '%'}
                  ）
                </div>
                <div style={{ fontSize: 10, color: '#6ce3c4', marginTop: 2 }}>
                  全队加成：{formatArtifactStatSummary(equippedArtifactObj.def, equippedArtifactObj.level)}
                </div>
              </div>
            </div>
          );
        })() : (
          <div className="gf-muted" style={{ marginBottom: 8 }}>
            暂未佩戴镇阵法宝，点击下方已拥有灵器即可佩戴。
          </div>
        )}

        <div className="screen-stack" style={{ gap: 6 }}>
          {state.artifacts.map((owned) => {
            const def = ARTIFACT_MAP[owned.artifactId];
            if (!def) return null;
            const isEquipped = state.equippedArtifactId === owned.artifactId;
            const isMaxLevel = owned.level >= 20;
            const upgradeEssence = 80 * owned.level;
            const upgradeStones = 400 * owned.level;
            const artUrl = getArtifactArtUrl(def.id);

            return (
              <div
                key={owned.artifactId}
                className={`artifact-list-item ${isEquipped ? 'equipped' : ''}`}
              >
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                  }}
                >
                  <div
                    style={{
                      width: 36,
                      height: 36,
                      borderRadius: 8,
                      border: `1px solid ${def.visualColor}`,
                      background: 'rgba(12, 9, 8, 0.9)',
                      display: 'grid',
                      placeItems: 'center',
                      overflow: 'hidden',
                      flexShrink: 0,
                    }}
                  >
                    {artUrl ? (
                      <img
                        src={artUrl}
                        alt={def.name}
                        style={{ width: '100%', height: '100%', objectFit: 'cover' }}
                      />
                    ) : (
                      <ArtifactIcon artifactId={def.id} size={22} />
                    )}
                  </div>
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 5 }}>
                      <span
                        className="gf-badge"
                        style={{
                          background: RARITY_COLORS[def.rarity].bg,
                          color: '#fff',
                        }}
                      >
                        {def.rarity}
                      </span>
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 13,
                          fontWeight: 700,
                          color: 'var(--text-primary)',
                        }}
                      >
                        {def.name}
                      </span>
                      <span className="gf-muted">
                        Lv.{owned.level} · 碎片 {owned.shards}
                      </span>
                    </div>
                    <div className="gf-muted" style={{ marginTop: 2 }}>
                      {def.title} · {formatArtifactStatSummary(def, owned.level)}
                    </div>
                  </div>
                </div>

                <div style={{ display: 'flex', gap: 6 }}>
                  <button
                    type="button"
                    className={`gf-btn gf-btn-sm ${
                      isEquipped ? 'gf-btn-ghost' : 'gf-btn-jade'
                    }`}
                    style={{ flex: 1 }}
                    data-testid={`btn-equip-artifact-${owned.artifactId}`}
                    onClick={() => {
                      guofengAudio.playClick();
                      equipArtifact(isEquipped ? null : owned.artifactId);
                      onNotify?.(
                        isEquipped
                          ? `已卸下「${def.name}」`
                          : `已佩戴镇阵法宝「${def.name}」`
                      );
                    }}
                  >
                    {isEquipped ? '卸下法宝' : '佩戴镇阵'}
                  </button>

                  <button
                    type="button"
                    className="gf-btn gf-btn-sm gf-btn-gold"
                    style={{ flex: 1 }}
                    disabled={isMaxLevel}
                    data-testid={`btn-upgrade-artifact-${owned.artifactId}`}
                    onClick={() => handleUpgradeArtifact(owned.artifactId)}
                  >
                    <UpgradeArrowIcon size={12} />
                    {isMaxLevel
                      ? '已满级'
                      : `温养 (${upgradeEssence}萃/${upgradeStones}石)`}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {/* 上古合击神技 (Combo Ultimates) */}
      <section className="gf-panel" data-testid="combo-ults-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">
            上古合击神技 ({activeCombos.length}/{COMBO_ULTS.length} 已激活)
          </h3>
        </div>

        {synergyReport.nearActivationCombos.length > 0 && (
          <div
            data-testid="near-combo-hints"
            style={{
              marginBottom: 7,
              padding: '6px 8px',
              borderRadius: 8,
              background: 'rgba(242, 169, 59, 0.1)',
              border: '1px solid rgba(242, 169, 59, 0.35)',
              display: 'flex',
              flexDirection: 'column',
              gap: 3,
              fontSize: 11,
            }}
          >
            {synergyReport.nearActivationCombos.slice(0, 2).map((hint) => {
              const missingName = hint.missingTemplateIds
                .map((id) => BEAST_MAP[id]?.name ?? id)
                .join(' / ');
              return (
                <div key={hint.combo.id} style={{ color: '#ffe19c' }}>
                  <SparkSealIcon size={11} /> 差 1 兽激活合击「{hint.combo.name}」：需上阵{' '}
                  <strong>{missingName}</strong>
                  {hint.ownedCandidateUids.length > 0 ? '（已拥有，可点下方上阵）' : ''}
                </div>
              );
            })}
          </div>
        )}

        <div className="screen-stack" style={{ gap: 6 }}>
          {[...COMBO_ULTS]
            .sort((a, b) => {
              const aAct = activeComboIdSet.has(a.id) ? 1 : 0;
              const bAct = activeComboIdSet.has(b.id) ? 1 : 0;
              return bAct - aAct;
            })
            .map((combo) => {
              const isActive = activeComboIdSet.has(combo.id);
              return (
                <div
                  key={combo.id}
                  className={`combo-ult-card ${isActive ? 'active' : ''}`}
                  data-testid={`combo-card-${combo.id}`}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 6,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 5, minWidth: 0 }}>
                      <PowerEmblemIcon size={14} active={isActive} />
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 13,
                          fontWeight: 700,
                          color: isActive
                            ? 'var(--ink-gold-bright)'
                            : 'var(--text-secondary)',
                        }}
                      >
                        {combo.name}
                      </span>
                      <span className="gf-muted">· {combo.title}</span>
                    </div>

                    <span
                      className="gf-badge"
                      style={{
                        background: isActive
                          ? 'rgba(242,169,59,0.28)'
                          : 'rgba(255,255,255,0.06)',
                        color: isActive
                          ? 'var(--ink-gold-bright)'
                          : 'var(--text-muted)',
                        flexShrink: 0,
                      }}
                    >
                      {isActive ? '已激活' : '未齐阵'}
                    </span>
                  </div>

                  {/* Linked Dual-Beast Portraits */}
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 6,
                      flexWrap: 'wrap',
                    }}
                  >
                    {combo.requiredBeastIds.map((tplId, idx) => {
                      const tpl = BEAST_MAP[tplId];
                      const hasDeployed = deployedTemplateSet.has(tplId);
                      const aiArt = tpl ? getBeastArtUrl(tpl.id) : null;
                      const thumbUrl = tpl
                        ? aiArt ?? renderBeastPortraitDataUrl(tpl, 1, 72)
                        : '';
                      return (
                        <React.Fragment key={tplId}>
                          {idx > 0 && <SparkSealIcon size={12} active={isActive} />}
                          <span
                            className="gf-badge"
                            style={{
                              background: hasDeployed
                                ? 'rgba(63,184,154,0.2)'
                                : 'rgba(14,11,9,0.85)',
                              border: `1px solid ${
                                hasDeployed
                                  ? 'rgba(63,184,154,0.55)'
                                  : 'rgba(255,240,210,0.14)'
                              }`,
                              color: hasDeployed
                                ? 'var(--ink-jade-bright)'
                                : 'var(--text-muted)',
                              padding: '2px 6px 2px 3px',
                            }}
                          >
                            {thumbUrl && (
                              <img
                                src={thumbUrl}
                                alt={tpl?.name ?? tplId}
                                style={{
                                  width: 18,
                                  height: 18,
                                  borderRadius: 4,
                                  objectFit: aiArt ? 'cover' : 'contain',
                                }}
                              />
                            )}
                            {hasDeployed && <CheckSealIcon size={10} />}
                            {tpl?.name ?? tplId}
                          </span>
                        </React.Fragment>
                      );
                    })}
                  </div>

                  <div className="gf-muted">{combo.description}</div>
                </div>
              );
            })}
        </div>
      </section>

      {/* Active Bonds & Faction Aura */}
      <section className="gf-panel" data-testid="bonds-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">
            阵营光环与上古羁绊 ({activeBonds.length} 已激活)
          </h3>
        </div>

        {synergyReport.nearActivationBonds.length > 0 && (
          <div
            data-testid="near-bond-hints"
            style={{
              marginBottom: 7,
              padding: '6px 8px',
              borderRadius: 8,
              background: 'rgba(63, 184, 154, 0.1)',
              border: '1px solid rgba(63, 184, 154, 0.36)',
              display: 'flex',
              flexDirection: 'column',
              gap: 3,
              fontSize: 11,
            }}
          >
            {synergyReport.nearActivationBonds.slice(0, 2).map((hint) => {
              const targetDesc =
                hint.kind === 'faction' && hint.missingFaction
                  ? `1 名${FACTION_LABELS[hint.missingFaction]}异兽`
                  : hint.missingTemplateIds
                      .map((id) => BEAST_MAP[id]?.name ?? id)
                      .join(' / ');
              return (
                <div key={hint.bond.id} style={{ color: 'var(--ink-jade-bright)' }}>
                  <CheckSealIcon size={11} /> 差 1 兽即可激活「{hint.bond.name}」：需{' '}
                  <strong>{targetDesc}</strong>
                  {hint.ownedCandidateUids.length > 0 ? '（背包已有可上阵）' : ''}
                </div>
              );
            })}
          </div>
        )}

        <div className="screen-stack" style={{ gap: 6 }}>
          {BONDS.map((bond) => {
            const isActive = activeBondIdSet.has(bond.id);
            const bonusParts: string[] = [];
            if (bond.bonuses.hpPct) bonusParts.push(`血+${bond.bonuses.hpPct}%`);
            if (bond.bonuses.atkPct) bonusParts.push(`攻+${bond.bonuses.atkPct}%`);
            if (bond.bonuses.defPct) bonusParts.push(`防+${bond.bonuses.defPct}%`);
            if (bond.bonuses.spdFlat) bonusParts.push(`速+${bond.bonuses.spdFlat}`);
            if (bond.bonuses.critPct) bonusParts.push(`暴+${bond.bonuses.critPct}%`);

            return (
              <div
                key={bond.id}
                className={`bond-card ${isActive ? 'active' : ''}`}
              >
                <div style={{ minWidth: 0 }}>
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: 5,
                      fontSize: 12,
                      fontWeight: 700,
                      color: isActive
                        ? 'var(--ink-jade-bright)'
                        : 'var(--text-secondary)',
                    }}
                  >
                    {isActive ? (
                      <CheckSealIcon size={13} />
                    ) : (
                      <SparkSealIcon size={12} active={false} />
                    )}
                    <span>{bond.name}</span>
                  </div>
                  <div className="gf-muted">{bond.description}</div>
                </div>

                <span
                  className="gf-badge"
                  style={{
                    background: isActive
                      ? 'rgba(63,184,154,0.22)'
                      : 'rgba(255,255,255,0.06)',
                    color: isActive
                      ? 'var(--ink-jade-bright)'
                      : 'var(--text-muted)',
                    flexShrink: 0,
                  }}
                >
                  {bonusParts.join(' ')}
                </span>
              </div>
            );
          })}
        </div>
      </section>

      {/* Faction Restraint Guide */}
      <section className="gf-panel">
        <div className="gf-panel-header" style={{ marginBottom: 4 }}>
          <h3 className="gf-section-title">
            <StanceIcon stanceId="bagua" size={14} /> 五域五行克制法则
          </h3>
        </div>
        <div
          className="gf-subtext"
          style={{
            fontSize: 11,
            display: 'flex',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: 4,
          }}
        >
          <img
            src={getFactionEmblemUrl('sihai')}
            alt="四海"
            style={{ width: 15, height: 15, borderRadius: '50%', objectFit: 'cover' }}
          />
          <strong style={{ color: '#6ce3c4' }}>四海</strong> 克
          <img
            src={getFactionEmblemUrl('bahuang')}
            alt="八荒"
            style={{ width: 15, height: 15, borderRadius: '50%', objectFit: 'cover' }}
          />
          <strong style={{ color: '#ff8a7a' }}>八荒</strong> →
          <img
            src={getFactionEmblemUrl('jiuzhou')}
            alt="九州"
            style={{ width: 15, height: 15, borderRadius: '50%', objectFit: 'cover' }}
          />
          <strong style={{ color: '#ffcb6b' }}>九州</strong> →
          <img
            src={getFactionEmblemUrl('taigu')}
            alt="太古"
            style={{ width: 15, height: 15, borderRadius: '50%', objectFit: 'cover' }}
          />
          <strong style={{ color: '#d09bff' }}>太古</strong> →
          <strong style={{ color: '#6ce3c4' }}>四海</strong>（克制增伤{' '}
          <strong style={{ color: 'var(--ink-gold-bright)' }}>+20%</strong>
          ）；
          <img
            src={getFactionEmblemUrl('hundun')}
            alt="混沌"
            style={{ width: 15, height: 15, borderRadius: '50%', objectFit: 'cover' }}
          />
          <strong style={{ color: '#f2a93b' }}>混沌</strong> 独立太虚，无克亦不被克。
        </div>
      </section>

      {/* Candidate Beast Picker */}
      <section className="gf-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">
            选择异兽上阵至 {activeSlot < 2 ? '前排' : '后排'} {activeSlot + 1}号位
          </h3>
        </div>

        <div className="beast-grid-3">
          {sortedBeasts.map((beast) => (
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
              deployed={deployedUidSet.has(beast.uid)}
              selected={slotBeasts[activeSlot]?.uid === beast.uid}
              onClick={() => handleAssignBeast(beast.uid)}
            />
          ))}
        </div>
      </section>

      {/* 国家队流派推荐 & 智能参谋弹窗 */}
      {showLineupModal && (
        <div
          className="gf-modal-backdrop"
          data-testid="lineup-guide-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setShowLineupModal(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <TrophyCupIcon size={15} />
                流派宝典 · 智能参谋
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                data-testid="btn-close-lineup-guide"
                onClick={() => setShowLineupModal(false)}
                aria-label="关闭流派推荐"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div className="gf-subtabs gf-subtabs-2">
              <button
                type="button"
                className={`gf-subtab-btn ${
                  lineupModalTab === 'lineups' ? 'active' : ''
                }`}
                data-testid="tab-lineup-presets"
                onClick={() => {
                  guofengAudio.playClick();
                  setLineupModalTab('lineups');
                }}
              >
                流派推荐
              </button>
              <button
                type="button"
                className={`gf-subtab-btn ${
                  lineupModalTab === 'advisor' ? 'active' : ''
                }`}
                data-testid="tab-lineup-advisor"
                onClick={() => {
                  guofengAudio.playClick();
                  setLineupModalTab('advisor');
                }}
              >
                智能参谋
              </button>
            </div>

            {lineupModalTab === 'advisor' ? (() => {
              const targetStage =
                CHAPTER_STAGES[
                  Math.min(
                    state.currentStageIndex,
                    Math.max(0, CHAPTER_STAGES.length - 1)
                  )
                ] ?? CHAPTER_STAGES[0];
              const readiness = simulateStageClearReadiness(state, targetStage);
              const levelMap: Record<string, number> = {};
              for (const art of state.artifacts) {
                levelMap[art.artifactId] = art.level;
              }
              const rec = recommendCounterFormation(state.beasts, targetStage, {
                codexCount: state.codexUnlocked.length,
                ownedArtifactIds: state.artifacts.map((a) => a.artifactId),
                equippedArtifactLevelMap: levelMap,
                runeData: { runes: state.runes, equippedRunes: state.equippedRunes },
                sectTech: state.sectTech,
              });
              const bottleneckLabelMap: Record<string, string> = {
                no_deployed_beasts: '未上阵异兽',
                understaffed_formation: '阵位未满编',
                missing_frontline: '缺前排承伤',
                faction_disadvantage: '阵营被克制',
                unequipped_artifact: '未配法宝',
                missing_runes: '缺符印镶嵌',
                power_gap: '战力尚有缺口',
              };
              const winPct = Math.round(readiness.winRate * 100);
              const recWinPct = Math.round(rec.estimatedWinRate * 100);
              const recStance = STANCE_MAP[rec.recommendedStanceId];
              const recArt = rec.recommendedArtifactId
                ? ARTIFACT_MAP[rec.recommendedArtifactId]
                : undefined;

              return (
                <div
                  className="screen-stack"
                  style={{ gap: 8 }}
                  data-testid="smart-advisor-panel"
                >
                  <div className="stage-card" style={{ gap: 6 }}>
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                      }}
                    >
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 13,
                          fontWeight: 700,
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        当前目标：{targetStage.chapterName} · {targetStage.name}
                      </span>
                      <span
                        className="gf-badge"
                        style={{
                          background:
                            winPct >= 67
                              ? 'rgba(63,184,154,0.22)'
                              : 'rgba(201,64,56,0.25)',
                          color: winPct >= 67 ? '#6ce3c4' : '#ff9b92',
                        }}
                      >
                        当前胜率 {winPct}%
                      </span>
                    </div>

                    <div className="gf-muted" style={{ fontSize: 11 }}>
                      当前战力 {formatPower(readiness.teamPower)} · 平均 {readiness.avgRounds} 回合 · 场均伤害 {formatPower(readiness.avgDamageDealt)}
                    </div>

                    {readiness.bottleneckTags.length > 0 && (
                      <div className="gf-pill-row">
                        {readiness.bottleneckTags.map((tag) => (
                          <span
                            key={tag}
                            className="gf-badge"
                            style={{
                              background: 'rgba(201,64,56,0.18)',
                              border: '1px solid rgba(239,92,82,0.45)',
                              color: '#ffb4ac',
                            }}
                          >
                            瓶颈：{bottleneckLabelMap[tag] ?? tag}
                          </span>
                        ))}
                      </div>
                    )}

                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 3,
                        fontSize: 11,
                        color: 'var(--text-secondary)',
                      }}
                    >
                      {readiness.suggestions.map((tip, idx) => (
                        <div key={idx}>• {tip}</div>
                      ))}
                    </div>
                  </div>

                  <div
                    className="stage-card"
                    style={{
                      gap: 6,
                      borderColor: 'rgba(63,184,154,0.48)',
                      background:
                        'linear-gradient(140deg, rgba(16, 30, 26, 0.85), rgba(14, 11, 9, 0.95))',
                    }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                      }}
                    >
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 13,
                          fontWeight: 700,
                          color: 'var(--ink-jade-bright)',
                        }}
                      >
                        参谋最优推演阵型
                      </span>
                      <span
                        className="gf-badge"
                        style={{
                          background: 'rgba(242,169,59,0.22)',
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        预计胜率 {recWinPct}%
                      </span>
                    </div>

                    <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                      {rec.formationUids.map((uid, idx) => {
                        if (!uid) return null;
                        const b = beastByUid.get(uid);
                        const tpl = b ? BEAST_MAP[b.templateId] : undefined;
                        if (!b || !tpl) return null;
                        const aiUrl = getBeastArtUrl(tpl.id);
                        const imgUrl =
                          aiUrl ?? renderBeastPortraitDataUrl(tpl, b.evolution, 72);
                        return (
                          <div
                            key={`${uid}-${idx}`}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: 4,
                              padding: '2px 6px 2px 2px',
                              borderRadius: 6,
                              background: 'rgba(12,9,8,0.88)',
                              border: '1px solid rgba(63,184,154,0.35)',
                              fontSize: 10,
                            }}
                          >
                            <img
                              src={imgUrl}
                              alt={tpl.name}
                              style={{
                                width: 20,
                                height: 20,
                                borderRadius: 4,
                                objectFit: aiUrl ? 'cover' : 'contain',
                              }}
                            />
                            <span>
                              {idx < 2 ? '前' : '后'}·{tpl.name}
                            </span>
                          </div>
                        );
                      })}
                    </div>

                    <div className="gf-pill-row">
                      {recStance && (
                        <span
                          className="gf-badge"
                          style={{ background: 'rgba(230,194,120,0.14)', color: 'var(--ink-gold)' }}
                        >
                          <img
                            src={getStanceArtUrl(rec.recommendedStanceId)}
                            alt={recStance.name}
                            style={{ width: 12, height: 12, borderRadius: '50%', objectFit: 'cover' }}
                          />
                          {recStance.name}
                        </span>
                      )}
                      {recArt && (
                        <span
                          className="gf-badge"
                          style={{ background: 'rgba(242,169,59,0.14)', color: '#ffe19c' }}
                        >
                          {recArt.name}
                        </span>
                      )}
                    </div>

                    <div
                      style={{
                        display: 'flex',
                        flexDirection: 'column',
                        gap: 2,
                        fontSize: 10.5,
                        color: 'var(--text-secondary)',
                      }}
                    >
                      {rec.reasons.map((r, idx) => (
                        <div key={idx}>• {r}</div>
                      ))}
                    </div>

                    <button
                      type="button"
                      className="gf-btn gf-btn-gold"
                      data-testid="btn-apply-advisor-formation"
                      disabled={rec.formationUids.every((id) => !id)}
                      onClick={() => {
                        const ok = applyFormationPreset(
                          rec.formationUids,
                          rec.recommendedStanceId,
                          rec.recommendedArtifactId
                        );
                        if (ok) {
                          setAdvisorBrief(rec);
                          (
                            guofengAudio as { playArtifactCast?: () => void }
                          ).playArtifactCast?.() ?? guofengAudio.playReward();
                          setShowLineupModal(false);
                          onNotify?.(
                            `已一键套用推荐阵型（预计胜率 ${recWinPct}%）！`
                          );
                        }
                      }}
                    >
                      <SparkSealIcon size={13} />
                      一键套用推荐阵型
                    </button>
                  </div>
                </div>
              );
            })() : (
              <>
                <div className="gf-muted">
                  六大经典山海配阵参考，兼顾前期开荒与终章极限羁绊：
                </div>

                <div className="screen-stack" style={{ gap: 8 }}>
              {RECOMMENDED_LINEUPS.map((lineup) => {
                const tierLabel =
                  lineup.tier === 'starter'
                    ? '前期开荒'
                    : lineup.tier === 'mid'
                      ? '中期进阶'
                      : '终极体系';
                const tierColor =
                  lineup.tier === 'starter'
                    ? '#6ce3c4'
                    : lineup.tier === 'mid'
                      ? '#d09bff'
                      : '#ffcb6b';
                const stance = STANCE_MAP[lineup.stanceId];
                const artifact = ARTIFACT_MAP[lineup.artifactId];
                const runeSet = RUNE_SET_MAP[lineup.primaryRuneSet];

                return (
                  <div
                    key={lineup.id}
                    className="stage-card"
                    style={{ gap: 6 }}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                      }}
                    >
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 13,
                          fontWeight: 700,
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        {lineup.name}
                      </span>
                      <span
                        className="gf-badge"
                        style={{
                          background: 'rgba(14,11,9,0.85)',
                          border: `1px solid ${tierColor}66`,
                          color: tierColor,
                          flexShrink: 0,
                        }}
                      >
                        {tierLabel}
                      </span>
                    </div>

                    <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>
                      {lineup.beastIds.map((id, idx) => {
                        const tpl = BEAST_MAP[id];
                        const aiUrl = tpl ? getBeastArtUrl(tpl.id) : null;
                        const imgUrl = tpl
                          ? aiUrl ?? renderBeastPortraitDataUrl(tpl, 1, 72)
                          : '';
                        return (
                          <div
                            key={`${lineup.id}-${id}-${idx}`}
                            style={{
                              display: 'flex',
                              alignItems: 'center',
                              gap: 4,
                              padding: '2px 6px 2px 2px',
                              borderRadius: 6,
                              background: 'rgba(12,9,8,0.88)',
                              border: '1px solid rgba(230,194,120,0.25)',
                              fontSize: 10,
                            }}
                          >
                            {imgUrl && (
                              <img
                                src={imgUrl}
                                alt={tpl?.name ?? id}
                                style={{
                                  width: 20,
                                  height: 20,
                                  borderRadius: 4,
                                  objectFit: aiUrl ? 'cover' : 'contain',
                                }}
                              />
                            )}
                            <span>{tpl?.name ?? id}</span>
                          </div>
                        );
                      })}
                    </div>

                    <div className="gf-pill-row">
                      {stance && (
                        <span
                          className="gf-badge"
                          style={{ background: 'rgba(230,194,120,0.12)', color: 'var(--ink-gold)' }}
                        >
                          <img
                            src={getStanceArtUrl(lineup.stanceId)}
                            alt={stance.name}
                            style={{ width: 12, height: 12, borderRadius: '50%', objectFit: 'cover' }}
                          />
                          {stance.name}
                        </span>
                      )}
                      {artifact && (
                        <span
                          className="gf-badge"
                          style={{ background: 'rgba(242,169,59,0.12)', color: '#ffe19c' }}
                        >
                          {artifact.name}
                        </span>
                      )}
                      {runeSet && (
                        <span
                          className="gf-badge"
                          style={{ background: 'rgba(63,184,154,0.12)', color: 'var(--ink-jade-bright)' }}
                        >
                          <img
                            src={getRuneSetArtUrl(lineup.primaryRuneSet)}
                            alt={runeSet.name}
                            style={{ width: 12, height: 12, borderRadius: '50%', objectFit: 'cover' }}
                          />
                          {runeSet.name}
                        </span>
                      )}
                    </div>

                    <div className="gf-muted" style={{ fontSize: 11, color: 'var(--text-secondary)' }}>
                      {lineup.highlights}
                    </div>
                    <div className="gf-muted" style={{ fontSize: 10 }}>
                      克制与变阵：{lineup.counterTips}
                    </div>
                    {(() => {
                      const codexCount = state.codexUnlocked.length;
                      const bestByTemplate = new Map<string, OwnedBeast>();
                      for (const b of state.beasts) {
                        const prev = bestByTemplate.get(b.templateId);
                        const bRunes = getBeastEquippedRunes(
                          b.uid,
                          state.runes,
                          state.equippedRunes
                        );
                        const bPower = computeBeastStats(
                          b,
                          codexCount,
                          undefined,
                          undefined,
                          undefined,
                          undefined,
                          undefined,
                          bRunes,
                          state.sectTech
                        ).power;
                        const prevPower = prev
                          ? computeBeastStats(
                              prev,
                              codexCount,
                              undefined,
                              undefined,
                              undefined,
                              undefined,
                              undefined,
                              getBeastEquippedRunes(
                                prev.uid,
                                state.runes,
                                state.equippedRunes
                              ),
                              state.sectTech
                            ).power
                          : -1;
                        if (!prev || bPower > prevPower) {
                          bestByTemplate.set(b.templateId, b);
                        }
                      }
                      const matchedUids = lineup.beastIds.map(
                        (tid) => bestByTemplate.get(tid)?.uid ?? null
                      );
                      const ownedCount = matchedUids.filter(Boolean).length;
                      const canApplyAll = ownedCount === 5;
                      return (
                        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 2 }}>
                          <button
                            type="button"
                            className={`gf-btn gf-btn-sm ${
                              canApplyAll ? 'gf-btn-gold' : 'gf-btn-ghost'
                            }`}
                            disabled={!canApplyAll}
                            data-testid={`btn-apply-lineup-${lineup.id}`}
                            onClick={() => {
                              const ok = applyFormationPreset(
                                matchedUids,
                                lineup.stanceId,
                                lineup.artifactId
                              );
                              if (ok) {
                                (
                                  guofengAudio as { playArtifactCast?: () => void }
                                ).playArtifactCast?.() ?? guofengAudio.playReward();
                                setShowLineupModal(false);
                                onNotify?.(`已套用「${lineup.name}」并同步推荐阵法与法宝！`);
                              }
                            }}
                          >
                            <SparkSealIcon size={11} />
                            {canApplyAll ? '一键套用此流派' : `已收集 ${ownedCount}/5 异兽`}
                          </button>
                        </div>
                      );
                    })()}
                  </div>
                );
              })}
            </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
