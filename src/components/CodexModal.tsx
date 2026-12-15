import React, { useEffect, useMemo, useState } from 'react';
import { getArtifactArtUrl, getBeastArtUrl } from '../assets/artManifest';
import { getRuneSetArtUrl } from '../assets/brandArtPack';
import { guofengAudio } from '../audio';
import { renderBeastPortraitDataUrl } from '../canvas';
import {
  ARTIFACT_MAP,
  BEASTS,
  BEAST_MAP,
  COMBO_ULTS,
  QUESTS,
  ROLE_META,
  RUNE_SET_MAP,
} from '../data';
import { BEAST_BUILD_GUIDES } from '../data/metaGuide';
import { useEscapeKey } from '../hooks/useEscapeKey';
import { useGameStore } from '../state/gameStore';
import { analyzeCollectionGap } from '../strategy';
import type {
  BeastTemplate,
  EvolutionStage,
  Faction,
  GameState,
  QuestMetric,
} from '../types/game';
import {
  EVO_STAGE_LABELS,
  FACTION_LABELS,
  RARITY_COLORS,
} from './BeastCard';
import type { ScreenProps } from './HomeHub';
import {
  CheckInIcon,
  CheckSealIcon,
  CloseSealIcon,
  FactionCrestIcon,
  NavBeastsIcon,
  NavCodexIcon,
  NavSummonIcon,
  PowerEmblemIcon,
  QuestScrollIcon,
  RoleEmblemIcon,
  TrophyCupIcon,
} from './icons';

type CodexSubTab = 'codex' | 'quests';

const FACTION_FILTERS: ('ALL' | Faction)[] = [
  'ALL',
  'sihai',
  'bahuang',
  'jiuzhou',
  'taigu',
  'hundun',
];

function computeQuestProgress(state: GameState, metric: QuestMetric): number {
  switch (metric) {
    case 'summons':
      return state.totalSummons;
    case 'devours':
      return state.totalDevours;
    case 'battles_won':
      return state.totalBattlesWon;
    case 'tower_floor':
      return state.towerFloor;
    case 'codex_count':
      return state.codexUnlocked.length;
    case 'max_level':
      return state.beasts.reduce((max, b) => Math.max(max, b.level), 0);
    case 'boss_battles':
      return state.totalBossBattles;
    default:
      return 0;
  }
}

const CODEX_PREVIEW_LABELS: Record<EvolutionStage, string> = {
  0: EVO_STAGE_LABELS[0],
  1: EVO_STAGE_LABELS[1],
  2: EVO_STAGE_LABELS[2],
  3: EVO_STAGE_LABELS[3],
};

export const CodexModal: React.FC<ScreenProps> = ({ onNotify }) => {
  const {
    state,
    claimQuest,
    claimAllQuests,
    setActiveTab,
    openBeastInRoster,
    requestedCodexSubTab,
    clearRequestedCodexSubTab,
  } = useGameStore();
  const [subTab, setSubTab] = useState<CodexSubTab>(
    () => requestedCodexSubTab ?? 'codex'
  );

  useEffect(() => {
    if (requestedCodexSubTab) {
      setSubTab(requestedCodexSubTab);
      clearRequestedCodexSubTab();
    }
  }, [requestedCodexSubTab, clearRequestedCodexSubTab]);
  const [factionFilter, setFactionFilter] = useState<'ALL' | Faction>('ALL');
  const [ownedFilter, setOwnedFilter] = useState<'ALL' | 'owned' | 'locked'>('ALL');
  const [searchQuery, setSearchQuery] = useState('');
  const [inspectBeast, setInspectBeast] = useState<BeastTemplate | null>(null);
  const [previewStage, setPreviewStage] = useState<EvolutionStage>(0);

  useEscapeKey(Boolean(inspectBeast), () => setInspectBeast(null));

  const unlockedSet = useMemo(
    () => new Set(state.codexUnlocked),
    [state.codexUnlocked]
  );

  const claimedQuestSet = useMemo(
    () => new Set(state.claimedQuestIds),
    [state.claimedQuestIds]
  );

  const claimableQuestCount = useMemo(
    () =>
      QUESTS.filter(
        (q) =>
          !claimedQuestSet.has(q.id) &&
          computeQuestProgress(state, q.metric) >= q.target
      ).length,
    [claimedQuestSet, state]
  );

  const filteredBeasts = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return BEASTS.filter((b) => {
      if (factionFilter !== 'ALL' && b.faction !== factionFilter) return false;
      const isOwned = unlockedSet.has(b.id);
      if (ownedFilter === 'owned' && !isOwned) return false;
      if (ownedFilter === 'locked' && isOwned) return false;
      if (q) {
        const hay = `${b.name} ${b.title} ${b.loreOriginal} ${b.loreModern}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [factionFilter, ownedFilter, searchQuery, unlockedSet]);

  const codexCount = state.codexUnlocked.length;
  const codexPct =
    BEASTS.length > 0 ? Math.round((codexCount / BEASTS.length) * 100) : 0;

  const collectionGap = useMemo(
    () => analyzeCollectionGap(state.beasts),
    [state.beasts]
  );

  const handleClaimQuest = (questId: string, title: string) => {
    guofengAudio.playClick();
    const ok = claimQuest(questId);
    if (!ok) {
      onNotify?.('尚未达到领取条件或已领取');
      return;
    }
    guofengAudio.playReward();
    onNotify?.(`领取仙缘奖励「${title}」成功！`);
  };

  const renderQuestSection = (
    title: string,
    category: 'daily' | 'achievement'
  ) => {
    const list = QUESTS.filter((q) => q.category === category);
    return (
      <section className="gf-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">{title}</h3>
          <span className="gf-muted">
            {list.filter((q) => claimedQuestSet.has(q.id)).length}/{list.length}
          </span>
        </div>

        <div className="screen-stack" style={{ gap: 7 }}>
          {list.map((q) => {
            const progress = computeQuestProgress(state, q.metric);
            const isDone = progress >= q.target;
            const isClaimed = claimedQuestSet.has(q.id);
            const pct = Math.min(100, Math.round((progress / q.target) * 100));

            const rewardParts: string[] = [];
            if (q.rewards.spiritStones)
              rewardParts.push(`灵石+${q.rewards.spiritStones}`);
            if (q.rewards.jade) rewardParts.push(`仙玉+${q.rewards.jade}`);
            if (q.rewards.eggs) rewardParts.push(`异兽蛋+${q.rewards.eggs}`);
            if (q.rewards.beastExp)
              rewardParts.push(`修为+${q.rewards.beastExp}`);

            return (
              <div key={q.id} className="stage-card">
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'space-between',
                    gap: 8,
                  }}
                >
                  <div style={{ minWidth: 0 }}>
                    <div
                      style={{
                        fontSize: 13,
                        fontWeight: 700,
                        color: 'var(--text-primary)',
                      }}
                    >
                      {q.title}
                    </div>
                    <div className="gf-muted">{q.description}</div>
                  </div>

                  {isClaimed ? (
                    <span
                      className="gf-badge"
                      style={{
                        background: 'rgba(63,184,154,0.2)',
                        color: 'var(--ink-jade-bright)',
                        flexShrink: 0,
                      }}
                    >
                      <CheckSealIcon size={11} />
                      已领
                    </span>
                  ) : (
                    <button
                      type="button"
                      className={`gf-btn gf-btn-sm ${
                        isDone ? 'gf-btn-gold' : 'gf-btn-ghost'
                      }`}
                      disabled={!isDone}
                      data-testid={`btn-claim-quest-${q.id}`}
                      onClick={() => handleClaimQuest(q.id, q.title)}
                    >
                      <CheckInIcon size={12} />
                      {isDone ? '领取' : '未完成'}
                    </button>
                  )}
                </div>

                <div className="gf-progress-track">
                  <div
                    className="gf-progress-fill"
                    style={{ width: `${pct}%` }}
                  />
                </div>

                <div
                  style={{
                    display: 'flex',
                    justifyContent: 'space-between',
                    fontSize: 10,
                  }}
                >
                  <span style={{ color: 'var(--ink-jade-bright)' }}>
                    {rewardParts.join(' · ')}
                  </span>
                  <span className="gf-muted">
                    {Math.min(progress, q.target)} / {q.target}
                  </span>
                </div>
              </div>
            );
          })}
        </div>
      </section>
    );
  };

  return (
    <div className="screen-stack" data-testid="screen-codex">
      {/* 2 Sub-tabs */}
      <div className="gf-subtabs gf-subtabs-2">
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'codex' ? 'active' : ''}`}
          data-testid="subtab-codex"
          style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 5 }}
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('codex');
          }}
        >
          <NavCodexIcon size={14} active={subTab === 'codex'} />
          <span>山海经图鉴卷轴</span>
        </button>
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'quests' ? 'active' : ''}`}
          data-testid="subtab-quests"
          style={{ display: 'inline-flex', alignItems: 'center', justifyContent: 'center', gap: 5 }}
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('quests');
          }}
        >
          <TrophyCupIcon size={14} active={subTab === 'quests'} />
          <span>仙缘任务与成就</span>
        </button>
      </div>

      {/* ① 山海经图鉴卷轴 */}
      {subTab === 'codex' && (
        <>
          <section className="gf-panel">
            <div className="gf-panel-header">
              <h2 className="gf-section-title">山海经异兽图鉴</h2>
              <span style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
                {codexCount}/{BEASTS.length} ({codexPct}%)
              </span>
            </div>

            <div className="gf-progress-track" style={{ marginBottom: 6 }}>
              <div
                className="gf-progress-fill"
                style={{ width: `${codexPct}%` }}
              />
            </div>

            <div className="gf-muted" style={{ marginBottom: 8 }}>
              图鉴全局共鸣：每收录 1 种异兽全队属性{' '}
              <strong style={{ color: 'var(--ink-jade-bright)' }}>+1%</strong>
              （当前生效：+{codexCount}%）
            </div>

            {(collectionGap.nearCompleteBonds.length > 0 ||
              collectionGap.nearCompleteCombos.length > 0) && (
              <div
                data-testid="codex-near-resonance"
                style={{
                  marginBottom: 8,
                  padding: '6px 9px',
                  borderRadius: 9,
                  background: 'rgba(242, 169, 59, 0.09)',
                  border: '1px solid rgba(242, 169, 59, 0.34)',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: 4,
                  fontSize: 11,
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
                  <div style={{ color: 'var(--ink-gold-bright)', fontWeight: 700 }}>
                    即将共鸣（差 1 兽即可激活）
                  </div>
                  <button
                    type="button"
                    className="gf-btn gf-btn-sm gf-btn-gold"
                    data-testid="btn-codex-gap-goto-summon"
                    style={{ padding: '2px 8px', fontSize: 10.5, flexShrink: 0 }}
                    onClick={() => {
                      guofengAudio.playClick();
                      setActiveTab('summon');
                    }}
                  >
                    <NavSummonIcon size={11} active />
                    <span>前往孵化</span>
                  </button>
                </div>
                <div className="gf-pill-row">
                  {collectionGap.nearCompleteCombos.slice(0, 3).map((c) => {
                    const missingName = c.missingTemplateIds
                      .map((id) => BEAST_MAP[id]?.name ?? id)
                      .join('/');
                    return (
                      <span
                        key={`gap-c-${c.comboId}`}
                        className="gf-badge"
                        style={{
                          background: 'rgba(242,169,59,0.16)',
                          border: '1px solid rgba(242,169,59,0.42)',
                          color: '#ffe19c',
                        }}
                      >
                        <PowerEmblemIcon size={10} />
                        合击·{c.name}（缺 {missingName}）
                      </span>
                    );
                  })}
                  {collectionGap.nearCompleteBonds.slice(0, 3).map((b) => {
                    const missingName = b.missingTemplateIds
                      .map((id) => BEAST_MAP[id]?.name ?? id)
                      .join('/');
                    return (
                      <span
                        key={`gap-b-${b.bondId}`}
                        className="gf-badge"
                        style={{
                          background: 'rgba(63,184,154,0.14)',
                          border: '1px solid rgba(63,184,154,0.38)',
                          color: 'var(--ink-jade-bright)',
                        }}
                      >
                        羁绊·{b.name}（缺 {missingName}）
                      </span>
                    );
                  })}
                </div>
              </div>
            )}

            <div style={{ marginBottom: 7 }}>
              <input
                type="search"
                className="gf-search-input"
                data-testid="codex-search"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="搜索异兽名称或典故..."
              />
            </div>

            <div
              className="gf-pill-row"
              style={{ marginBottom: 6 }}
              data-testid="codex-filter-owned"
            >
              {(
                [
                  { key: 'ALL', label: '全部' },
                  { key: 'owned', label: '已收录' },
                  { key: 'locked', label: '未收录' },
                ] as const
              ).map((opt) => (
                <button
                  key={opt.key}
                  type="button"
                  className={`gf-pill ${ownedFilter === opt.key ? 'active' : ''}`}
                  data-testid={`codex-owned-${opt.key}`}
                  onClick={() => {
                    guofengAudio.playClick();
                    setOwnedFilter(opt.key);
                  }}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="gf-pill-row">
              {FACTION_FILTERS.map((f) => (
                <button
                  key={f}
                  type="button"
                  className={`gf-pill ${factionFilter === f ? 'active' : ''}`}
                  style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}
                  onClick={() => {
                    guofengAudio.playClick();
                    setFactionFilter(f);
                  }}
                >
                  {f !== 'ALL' && <FactionCrestIcon faction={f} size={12} />}
                  {f === 'ALL' ? '全图鉴' : FACTION_LABELS[f]}
                </button>
              ))}
            </div>
          </section>

          <section className="beast-grid-3" data-testid="codex-grid">
            {filteredBeasts.map((tpl) => {
              const unlocked = unlockedSet.has(tpl.id);
              const aiArt = getBeastArtUrl(tpl.id);
              const portrait = aiArt ?? renderBeastPortraitDataUrl(tpl, 0, 140);
              const rarityStyle = RARITY_COLORS[tpl.rarity];

              return (
                <button
                  key={tpl.id}
                  type="button"
                  className={`beast-card rarity-${tpl.rarity}`}
                  style={{ opacity: unlocked ? 1 : 0.65 }}
                  data-testid={`codex-card-${tpl.id}`}
                  onClick={() => {
                    guofengAudio.playClick();
                    setPreviewStage(0);
                    setInspectBeast(tpl);
                  }}
                >
                  <div className="beast-card-media">
                    <img
                      src={portrait}
                      alt={tpl.name}
                      loading="lazy"
                      decoding="async"
                      className="beast-card-img"
                      style={{
                        objectFit: aiArt ? 'cover' : 'contain',
                        filter: unlocked
                          ? 'none'
                          : 'grayscale(0.85) brightness(0.65)',
                      }}
                    />
                    <span
                      className="beast-card-rarity-seal"
                      style={{ background: rarityStyle.bg }}
                    >
                      {tpl.rarity}
                    </span>
                    <span
                      className="beast-card-faction-badge"
                      style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}
                    >
                      <FactionCrestIcon faction={tpl.faction} size={10} />
                      {FACTION_LABELS[tpl.faction]}
                    </span>
                    {!unlocked && (
                      <span className="beast-card-evo-pill">未收录</span>
                    )}
                  </div>
                  <div className="beast-card-body">
                    <div className="beast-card-name-row">
                      <span className="beast-card-name">{tpl.name}</span>
                    </div>
                    <div className="gf-muted" style={{ fontSize: 10 }}>
                      {tpl.title}
                    </div>
                  </div>
                </button>
              );
            })}
          </section>
        </>
      )}

      {/* ② 仙缘任务与成就 */}
      {subTab === 'quests' && (
        <div className="screen-stack" data-testid="quests-panel">
          {claimableQuestCount > 0 && (
            <section
              className="gf-panel"
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                padding: '9px 11px',
                background:
                  'linear-gradient(135deg, rgba(52, 36, 19, 0.94), rgba(22, 16, 13, 0.96))',
                borderColor: 'var(--ink-gold-bright)',
              }}
            >
              <span
                style={{
                  fontSize: 12,
                  fontWeight: 700,
                  color: 'var(--ink-gold-bright)',
                }}
              >
                当前有 {claimableQuestCount} 项仙缘奖励可领取
              </span>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-gold"
                data-testid="btn-claim-all-quests"
                onClick={() => {
                  const res = claimAllQuests();
                  if (res.count <= 0) {
                    onNotify?.('暂无可领取的仙缘奖励');
                    return;
                  }
                  guofengAudio.playReward();
                  guofengAudio.playQuestClaimAll();
                  onNotify?.(res.rewardText);
                }}
              >
                <CheckInIcon size={13} />
                一键领取全部 ({claimableQuestCount})
              </button>
            </section>
          )}
          {renderQuestSection('每日仙缘修行', 'daily')}
          {renderQuestSection('洪荒大道成就', 'achievement')}
        </div>
      )}

      {/* Codex Lore & 4-Stage Evolution Modal */}
      {inspectBeast && (
        <div
          className="gf-modal-backdrop"
          data-testid="codex-detail-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setInspectBeast(null)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <QuestScrollIcon size={16} />
                <h3
                  className="guofeng-title"
                  style={{ fontSize: 17, color: 'var(--ink-gold-bright)' }}
                >
                  {inspectBeast.name} · {inspectBeast.title}
                </h3>
              </div>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setInspectBeast(null)}
                aria-label="关闭图鉴详情"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
              <span
                className="gf-badge"
                style={{
                  background: RARITY_COLORS[inspectBeast.rarity].bg,
                  color: '#fff',
                }}
              >
                {inspectBeast.rarity}
              </span>
              <span
                className="gf-badge"
                style={{
                  background: 'rgba(230,194,120,0.16)',
                  color: 'var(--ink-gold-bright)',
                }}
              >
                <FactionCrestIcon faction={inspectBeast.faction} size={11} />
                {FACTION_LABELS[inspectBeast.faction]}
              </span>
              <span
                className="gf-badge"
                style={{
                  background: 'rgba(230,194,120,0.12)',
                  color: 'var(--text-secondary)',
                }}
              >
                <RoleEmblemIcon role={inspectBeast.role} size={11} />
                {ROLE_META[inspectBeast.role]?.name ?? inspectBeast.role}
              </span>
              <span
                className="gf-badge"
                style={{
                  background: unlockedSet.has(inspectBeast.id)
                    ? 'rgba(63,184,154,0.22)'
                    : 'rgba(255,255,255,0.08)',
                  color: unlockedSet.has(inspectBeast.id)
                    ? 'var(--ink-jade-bright)'
                    : 'var(--text-muted)',
                }}
              >
                {unlockedSet.has(inspectBeast.id) ? '已收录' : '未收录'}
              </span>
            </div>

            {(() => {
              const relatedCombos = COMBO_ULTS.filter((c) =>
                c.requiredBeastIds.includes(inspectBeast.id)
              );
              if (relatedCombos.length === 0) return null;
              return (
                <div
                  className="gf-pill-row"
                  data-testid="codex-combo-badges"
                >
                  {relatedCombos.map((combo) => {
                    const partners = combo.requiredBeastIds
                      .filter((id) => id !== inspectBeast.id)
                      .map((id) => BEAST_MAP[id]?.name ?? id);
                    return (
                      <span
                        key={combo.id}
                        className="gf-badge"
                        style={{
                          background: 'rgba(242,169,59,0.2)',
                          border: '1px solid rgba(242,169,59,0.55)',
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        <PowerEmblemIcon size={11} />
                        合击伙伴：{partners.join(' / ')}（{combo.name}）
                      </span>
                    );
                  })}
                </div>
              );
            })()}

            {/* 进化形态预览 Interactive 4-stage Showcase */}
            {(() => {
              const activeEvo =
                inspectBeast.evolutions.find((e) => e.stage === previewStage) ??
                inspectBeast.evolutions[0];
              const aiArt = getBeastArtUrl(inspectBeast.id);
              const showcaseUrl =
                aiArt ??
                renderBeastPortraitDataUrl(inspectBeast, previewStage, 160);
              const stageBorder =
                previewStage >= 3
                  ? '#ffcf6e'
                  : previewStage === 2
                    ? 'rgba(242,169,59,0.75)'
                    : previewStage === 1
                      ? 'rgba(108,227,196,0.65)'
                      : 'rgba(230,194,120,0.3)';
              return (
                <div className="codex-evo-showcase" data-testid="codex-evo-showcase">
                  <div
                    className="gf-subtabs gf-subtabs-4"
                    style={{ width: '100%' }}
                  >
                    {([0, 1, 2, 3] as EvolutionStage[]).map((stageNum) => (
                      <button
                        key={stageNum}
                        type="button"
                        className={`gf-subtab-btn ${
                          previewStage === stageNum ? 'active' : ''
                        }`}
                        style={{ fontSize: 11, padding: '5px 3px' }}
                        data-testid={`codex-evo-tab-${stageNum}`}
                        onClick={() => {
                          guofengAudio.playClick();
                          setPreviewStage(stageNum);
                        }}
                      >
                        {CODEX_PREVIEW_LABELS[stageNum]}
                      </button>
                    ))}
                  </div>

                  <div
                    className={`evo-stage-${previewStage}`}
                    style={{
                      width: 126,
                      height: 126,
                      borderRadius: 14,
                      border: `1.5px solid ${stageBorder}`,
                      background:
                        'radial-gradient(circle at 50% 50%, rgba(242,169,59,0.2), rgba(11,9,8,0.95))',
                      boxShadow:
                        previewStage >= 2
                          ? `0 0 ${12 + previewStage * 6}px rgba(242,169,59,0.42)`
                          : undefined,
                      overflow: 'hidden',
                      display: 'grid',
                      placeItems: 'center',
                    }}
                  >
                    <img
                      src={showcaseUrl}
                      alt={activeEvo?.name ?? inspectBeast.name}
                      style={{
                        width: aiArt ? '100%' : 114,
                        height: aiArt ? '100%' : 114,
                        objectFit: aiArt ? 'cover' : 'contain',
                        transform: aiArt
                          ? `scale(${0.95 + previewStage * 0.03})`
                          : undefined,
                        transition: 'transform 0.22s ease, filter 0.22s ease',
                        filter:
                          previewStage === 3
                            ? 'drop-shadow(0 0 12px rgba(242,169,59,0.55))'
                            : undefined,
                      }}
                    />
                  </div>
                  <div>
                    <div
                      style={{
                        fontFamily: 'var(--font-serif)',
                        fontSize: 14,
                        fontWeight: 700,
                        color: 'var(--ink-gold-bright)',
                      }}
                    >
                      {activeEvo?.name ?? inspectBeast.name} · {activeEvo?.title}
                    </div>
                    <div className="gf-muted">
                      形态倍率 ×{(activeEvo?.statMult ?? 1).toFixed(2)}
                    </div>
                  </div>
                </div>
              );
            })()}

            <div>
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  color: 'var(--ink-gold)',
                  marginBottom: 4,
                  display: 'flex',
                  alignItems: 'center',
                  gap: 4,
                }}
              >
                <QuestScrollIcon size={12} />
                <span>《山海经》古籍原文</span>
              </div>
              <blockquote
                className="codex-scroll-quote"
                style={{
                  margin: 0,
                  padding: '8px 10px',
                  borderLeft: '2.5px solid var(--ink-gold)',
                  borderRadius: '0 8px 8px 0',
                  background: 'rgba(18, 13, 10, 0.85)',
                  fontFamily: 'var(--font-serif)',
                  letterSpacing: '0.03em',
                }}
              >
                {inspectBeast.loreOriginal}
              </blockquote>
            </div>

            <div>
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  color: 'var(--ink-gold)',
                  marginBottom: 4,
                }}
              >
                白话异闻志
              </div>
              <p className="gf-subtext" style={{ margin: 0 }}>
                {inspectBeast.loreModern}
              </p>
            </div>

            {(() => {
              const guide = BEAST_BUILD_GUIDES[inspectBeast.id];
              if (!guide) return null;
              const runeSet = RUNE_SET_MAP[guide.recommendedRuneSet];
              const artifact = ARTIFACT_MAP[guide.recommendedArtifactId];
              const runeArtUrl = getRuneSetArtUrl(guide.recommendedRuneSet);
              const artifactArtUrl = getArtifactArtUrl(guide.recommendedArtifactId);
              const partnerNames = guide.keyPartners
                .map((id) => BEAST_MAP[id]?.name ?? id)
                .join(' · ');

              return (
                <div
                  data-testid="codex-build-guide"
                  style={{
                    borderRadius: 10,
                    border: '1px solid rgba(230, 194, 120, 0.34)',
                    background:
                      'linear-gradient(140deg, rgba(30, 23, 18, 0.92), rgba(13, 10, 9, 0.96))',
                    padding: '8px 10px',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: 5,
                  }}
                >
                  <div
                    style={{
                      fontSize: 11,
                      fontWeight: 700,
                      color: 'var(--ink-gold-bright)',
                    }}
                  >
                    太古养成指引
                  </div>
                  <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, fontSize: 11 }}>
                    <span
                      className="gf-badge"
                      style={{
                        background: 'rgba(63,184,154,0.16)',
                        border: '1px solid rgba(63,184,154,0.42)',
                        color: 'var(--ink-jade-bright)',
                      }}
                    >
                      站位：{guide.preferredRow === 'front' ? '前排承伤位' : '后排核心位'}
                    </span>
                    {runeSet && (
                      <span
                        className="gf-badge"
                        style={{
                          background: 'rgba(230,194,120,0.14)',
                          border: '1px solid rgba(230,194,120,0.38)',
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        <img
                          src={runeArtUrl}
                          alt={runeSet.name}
                          style={{ width: 13, height: 13, borderRadius: '50%', objectFit: 'cover' }}
                        />
                        符印：{runeSet.name}
                      </span>
                    )}
                    {artifact && (
                      <span
                        className="gf-badge"
                        style={{
                          background: 'rgba(242,169,59,0.14)',
                          border: '1px solid rgba(242,169,59,0.4)',
                          color: '#ffe19c',
                        }}
                      >
                        {artifactArtUrl && (
                          <img
                            src={artifactArtUrl}
                            alt={artifact.name}
                            style={{ width: 13, height: 13, borderRadius: '50%', objectFit: 'cover' }}
                          />
                        )}
                        法宝：{artifact.name}
                      </span>
                    )}
                  </div>
                  <div className="gf-muted" style={{ fontSize: 11 }}>
                    核心搭档：<strong style={{ color: 'var(--text-primary)' }}>{partnerNames}</strong>
                  </div>
                  <div className="gf-subtext" style={{ fontSize: 11, margin: 0 }}>
                    {guide.roleSummary}
                  </div>
                </div>
              );
            })()}

            <div>
              <div
                style={{
                  fontSize: 11,
                  fontWeight: 700,
                  color: 'var(--ink-gold)',
                  marginBottom: 5,
                }}
              >
                四阶太古进化名录
              </div>
              <div className="evo-timeline">
                {inspectBeast.evolutions.map((evo) => {
                  const evoAiArt = getBeastArtUrl(inspectBeast.id);
                  const evoPortrait =
                    evoAiArt ??
                    renderBeastPortraitDataUrl(inspectBeast, evo.stage, 96);
                  const stageBorderColor =
                    evo.stage === 3
                      ? '#ff8a7a'
                      : evo.stage === 2
                        ? '#f2a93b'
                        : evo.stage === 1
                          ? '#6ce3c4'
                          : 'rgba(230,194,120,0.28)';
                  return (
                    <div
                      key={evo.stage}
                      className={`evo-step-box evo-stage-${evo.stage}`}
                      style={{ borderColor: stageBorderColor }}
                    >
                      <div
                        style={{
                          width: 44,
                          height: 44,
                          borderRadius: 8,
                          border: `1.5px solid ${stageBorderColor}`,
                          boxShadow:
                            evo.stage >= 2
                              ? `0 0 ${6 + evo.stage * 3}px ${stageBorderColor}55`
                              : undefined,
                          background: 'rgba(10,8,7,0.9)',
                          overflow: 'hidden',
                          display: 'grid',
                          placeItems: 'center',
                          flexShrink: 0,
                        }}
                      >
                        <img
                          src={evoPortrait}
                          alt={evo.name}
                          style={{
                            width: evoAiArt ? '100%' : 40,
                            height: evoAiArt ? '100%' : 40,
                            objectFit: evoAiArt ? 'cover' : 'contain',
                            transform: evoAiArt
                              ? `scale(${0.96 + evo.stage * 0.03})`
                              : undefined,
                            filter:
                              evo.stage === 3
                                ? 'brightness(1.08) drop-shadow(0 0 6px rgba(242,169,59,0.5))'
                                : undefined,
                          }}
                        />
                      </div>
                      <div style={{ minWidth: 0 }}>
                        <div
                          style={{
                            fontSize: 11,
                            fontWeight: 700,
                            color: 'var(--ink-gold-bright)',
                          }}
                        >
                          {EVO_STAGE_LABELS[evo.stage]} · {evo.name}
                        </div>
                        <div className="gf-muted" style={{ fontSize: 10 }}>
                          {evo.title}
                        </div>
                        <div style={{ fontSize: 10, color: '#6ce3c4' }}>
                          属性倍率 ×{evo.statMult.toFixed(2)}
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {(() => {
              const ownedMatches = state.beasts
                .filter((b) => b.templateId === inspectBeast.id)
                .sort((a, b) => {
                  if (b.level !== a.level) return b.level - a.level;
                  if (b.stars !== a.stars) return b.stars - a.stars;
                  return b.evolution - a.evolution;
                });
              const bestOwned = ownedMatches[0];
              const isOwnedInBag = Boolean(bestOwned);
              return (
                <div
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: 8,
                    paddingTop: 4,
                    borderTop: '1px solid rgba(230, 194, 120, 0.18)',
                  }}
                >
                  {isOwnedInBag && bestOwned ? (
                    <button
                      type="button"
                      className="gf-btn gf-btn-jade"
                      style={{ flex: 1 }}
                      data-testid="btn-codex-goto-beast"
                      onClick={() => {
                        guofengAudio.playClick();
                        setInspectBeast(null);
                        openBeastInRoster(bestOwned.uid);
                      }}
                    >
                      <NavBeastsIcon size={14} active />
                      <span>前往培养此兽</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      className="gf-btn gf-btn-gold"
                      style={{ flex: 1 }}
                      data-testid="btn-codex-goto-summon"
                      onClick={() => {
                        guofengAudio.playClick();
                        setInspectBeast(null);
                        setActiveTab('summon');
                      }}
                    >
                      <NavSummonIcon size={14} active />
                      <span>前往祭坛孵化</span>
                    </button>
                  )}
                </div>
              );
            })()}
          </div>
        </div>
      )}
    </div>
  );
};
