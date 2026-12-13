import React, { useMemo, useState } from 'react';
import {
  CheckCircle2,
  Compass,
  Crown,
  Flame,
  Heart,
  RefreshCw,
  ShieldAlert,
  Sparkles,
  Store,
  Swords,
  TowerControl,
  X,
} from 'lucide-react';
import { guofengAudio } from '../audio';
import { renderBeastPortraitDataUrl } from '../canvas';
import {
  ARENA_RIVALS,
  ARENA_SHOP_ITEMS,
  BEAST_MAP,
  CHAPTER_STAGES,
  REALM_DIFFICULTY_META,
  RELIC_MAP,
  WORLD_BOSS_TIERS,
  getArenaStageFromRival,
  getTowerStage,
  getWorldBossStage,
} from '../data';
import { useGameStore } from '../state/gameStore';
import type {
  ArenaTier,
  ChapterStage,
  SecretRealmDifficulty,
  SecretRealmNode,
} from '../types/game';
import { RARITY_COLORS, formatPower } from './BeastCard';
import type { ScreenProps } from './HomeHub';

type DungeonSubTab = 'story' | 'tower' | 'boss' | 'realm' | 'arena';

function getArenaTierByRank(rank: number): ArenaTier {
  if (rank <= 1) return '太古至尊';
  if (rank <= 20) return '洪荒';
  if (rank <= 80) return '天罡';
  if (rank <= 200) return '地煞';
  if (rank <= 350) return '灵玄';
  return '凡境';
}

const LAYER_LABELS = [
  '第一重 · 荒野初探',
  '第二重 · 秘境奇遇',
  '第三重 · 古林伏兵',
  '第四重 · 深渊秘宝',
  '第五重 · 绝巅镇守',
] as const;

const REALM_DIFFICULTIES: SecretRealmDifficulty[] = ['normal', 'hard', 'abyss'];

export const DungeonHub: React.FC<ScreenProps> = ({
  onStartBattle,
  onNotify,
}) => {
  const {
    state,
    startSecretRealm,
    triggerSecretRealmNode,
    pickSecretRealmRelic,
    buyRealmMerchantOffer,
    closeRealmMerchant,
    sweepStage,
    redeemArenaShop,
  } = useGameStore();
  const [subTab, setSubTab] = useState<DungeonSubTab>('story');
  const [selectedRealmDiff, setSelectedRealmDiff] =
    useState<SecretRealmDifficulty>(
      () => state.secretRealm?.difficulty ?? 'normal'
    );

  const currentStage =
    CHAPTER_STAGES[
      Math.min(state.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
    ] ?? CHAPTER_STAGES[0];

  const [selectedChapter, setSelectedChapter] = useState<number>(
    () => currentStage?.chapterIndex ?? 1
  );

  const chapters = useMemo(() => {
    const map = new Map<number, string>();
    for (const stage of CHAPTER_STAGES) {
      if (!map.has(stage.chapterIndex)) {
        map.set(stage.chapterIndex, stage.chapterName);
      }
    }
    return Array.from(map.entries()).map(([index, name]) => ({ index, name }));
  }, []);

  const stagesInChapter = useMemo(
    () => CHAPTER_STAGES.filter((s) => s.chapterIndex === selectedChapter),
    [selectedChapter]
  );

  const clearedSet = useMemo(
    () => new Set(state.clearedStageIds),
    [state.clearedStageIds]
  );

  const towerStage = useMemo(
    () => getTowerStage(state.towerFloor),
    [state.towerFloor]
  );

  const bossStage = useMemo(() => getWorldBossStage(), []);

  const launchBattle = (
    mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
    stage: ChapterStage,
    title: string,
    realmNodeId?: string,
    arenaRivalId?: string
  ) => {
    guofengAudio.playClick();
    onStartBattle?.({ mode, stage, title, realmNodeId, arenaRivalId });
  };

  const handleTriggerRealmNode = (node: SecretRealmNode) => {
    if (!node.unlocked || node.completed) return;
    guofengAudio.playClick();
    const res = triggerSecretRealmNode(node.id);
    if (!res) {
      onNotify?.('该秘境节点暂不可进入');
      return;
    }
    if (
      (res.kind === 'battle' || res.kind === 'elite' || res.kind === 'boss') &&
      res.stage
    ) {
      launchBattle('realm', res.stage, `洪荒秘境 · ${node.title}`, node.id);
      return;
    }
    if (res.kind === 'spring') {
      guofengAudio.playReward();
      onNotify?.(res.rewardText ?? '沐浴灵泉，全军气血大增！');
    }
  };

  return (
    <div className="screen-stack" data-testid="screen-dungeon">
      {/* 5 Sub-tabs */}
      <div className="gf-subtabs gf-subtabs-5">
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'story' ? 'active' : ''}`}
          data-testid="subtab-story"
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('story');
          }}
        >
          主线
        </button>
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'tower' ? 'active' : ''}`}
          data-testid="subtab-tower"
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('tower');
          }}
        >
          镇妖塔
        </button>
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'boss' ? 'active' : ''}`}
          data-testid="subtab-boss"
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('boss');
          }}
        >
          凶兽
        </button>
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'realm' ? 'active' : ''}`}
          data-testid="subtab-realm"
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('realm');
          }}
        >
          秘境
        </button>
        <button
          type="button"
          className={`gf-subtab-btn ${subTab === 'arena' ? 'active' : ''}`}
          data-testid="subtab-arena"
          onClick={() => {
            guofengAudio.playClick();
            setSubTab('arena');
          }}
        >
          演武台
        </button>
      </div>

      {/* ① 山海主线 */}
      {subTab === 'story' && (
        <>
          <section className="gf-panel">
            <div className="gf-panel-header">
              <h2 className="gf-section-title">山海经主线征途</h2>
              <span className="gf-muted">
                已通关 {state.clearedStageIds.length}/{CHAPTER_STAGES.length}
              </span>
            </div>

            <div className="chapter-strip" style={{ marginBottom: 8 }}>
              {chapters.map((ch) => (
                <button
                  key={ch.index}
                  type="button"
                  className={`chapter-pill ${
                    selectedChapter === ch.index ? 'active' : ''
                  }`}
                  data-testid={`chapter-tab-${ch.index}`}
                  onClick={() => {
                    guofengAudio.playClick();
                    setSelectedChapter(ch.index);
                  }}
                >
                  {ch.name}
                </button>
              ))}
            </div>

            {currentStage && (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 8,
                  padding: '8px 10px',
                  borderRadius: 10,
                  background: 'rgba(230, 194, 120, 0.1)',
                  border: '1px solid var(--border-gold)',
                }}
              >
                <div style={{ minWidth: 0 }}>
                  <div style={{ fontSize: 12, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
                    当前进度：{currentStage.chapterName} · {currentStage.name}
                  </div>
                  <div className="gf-muted">
                    挂机效率：{currentStage.idlePerMin.spiritStones}灵石/分 ·{' '}
                    {currentStage.idlePerMin.beastExp}修为/分
                  </div>
                </div>
                <button
                  type="button"
                  className="gf-btn gf-btn-gold"
                  data-testid="btn-challenge-stage"
                  onClick={() =>
                    launchBattle(
                      'stage',
                      currentStage,
                      `${currentStage.chapterName} · ${currentStage.name}`
                    )
                  }
                >
                  <Swords size={14} />
                  挑战当前关
                </button>
              </div>
            )}
          </section>

          <section className="screen-stack" style={{ gap: 8 }}>
            {(() => {
              const firstClearedId = stagesInChapter.find((s) =>
                clearedSet.has(s.id)
              )?.id;
              return stagesInChapter.map((stage) => {
              const globalIdx = CHAPTER_STAGES.findIndex((s) => s.id === stage.id);
              const isCleared = clearedSet.has(stage.id);
              const isCurrent = currentStage?.id === stage.id;
              const isUnlocked = globalIdx <= state.currentStageIndex;

              return (
                <div
                  key={stage.id}
                  className={`stage-card ${stage.isBoss ? 'boss' : ''} ${
                    isCurrent ? 'current' : ''
                  }`}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 8,
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6, minWidth: 0 }}>
                      {stage.isBoss ? (
                        <Crown size={15} color="#ff8a7a" />
                      ) : isCleared ? (
                        <CheckCircle2 size={15} color="var(--ink-jade-bright)" />
                      ) : (
                        <Swords size={14} color="var(--ink-gold)" />
                      )}
                      <span
                        style={{
                          fontFamily: 'var(--font-serif)',
                          fontSize: 14,
                          fontWeight: 700,
                          color: stage.isBoss
                            ? '#ffb3ab'
                            : 'var(--text-primary)',
                        }}
                      >
                        {stage.name}
                      </span>
                    </div>

                    {stage.isBoss && (
                      <span
                        className="gf-badge"
                        style={{
                          background: 'rgba(201,64,56,0.35)',
                          color: '#ffd0cb',
                        }}
                      >
                        妖王首领
                      </span>
                    )}
                  </div>

                  {/* Enemy Chips */}
                  <div className="gf-pill-row">
                    {stage.enemies.map((enemy, idx) => {
                      const tpl = BEAST_MAP[enemy.templateId];
                      return (
                        <span
                          key={`${stage.id}-e-${idx}`}
                          className="gf-badge"
                          style={{
                            background: 'rgba(15, 12, 10, 0.85)',
                            border: '1px solid rgba(255, 240, 210, 0.14)',
                            color: 'var(--text-secondary)',
                          }}
                        >
                          {tpl?.name ?? enemy.templateId} Lv.{enemy.level}
                        </span>
                      );
                    })}
                  </div>

                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      gap: 8,
                    }}
                  >
                    <span className="gf-muted">
                      奖励：灵石+{stage.rewards.spiritStones} · 修为+{stage.rewards.beastExp}
                      {stage.rewards.eggs ? ` · 蛋+${stage.rewards.eggs}` : ''}
                      {stage.rewards.jade ? ` · 玉+${stage.rewards.jade}` : ''}
                    </span>

                    <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
                      {isCleared && (
                        <button
                          type="button"
                          className="gf-btn gf-btn-sm gf-btn-jade"
                          data-testid={
                            stage.id === firstClearedId
                              ? 'btn-sweep-stage'
                              : `btn-sweep-${stage.id}`
                          }
                          onClick={() => {
                            const res = sweepStage(stage.id);
                            if (!res) {
                              onNotify?.('该关卡尚未通关，无法扫荡');
                              return;
                            }
                            guofengAudio.playSweep();
                            onNotify?.(
                              `扫荡「${stage.name}」完成：灵石+${res.spiritStones} · 修为+${res.beastExp}`
                            );
                          }}
                        >
                          扫荡
                        </button>
                      )}

                      <button
                        type="button"
                        className={`gf-btn gf-btn-sm ${
                          stage.isBoss ? 'gf-btn-crimson' : 'gf-btn-gold'
                        }`}
                        disabled={!isUnlocked}
                        data-testid={`btn-challenge-${stage.id}`}
                        onClick={() =>
                          launchBattle(
                            'stage',
                            stage,
                            `${stage.chapterName} · ${stage.name}`
                          )
                        }
                      >
                        {!isUnlocked ? '未解锁' : isCleared ? '再战' : '挑战'}
                      </button>
                    </div>
                  </div>
                </div>
              );
            });
            })()}
          </section>
        </>
      )}

      {/* ② 昆仑镇妖塔 */}
      {subTab === 'tower' && (
        <section className="gf-panel" data-testid="tower-panel">
          <div className="gf-panel-header">
            <h2 className="gf-section-title">昆仑镇妖塔</h2>
            <span
              className="gf-badge"
              style={{
                background: 'rgba(230,194,120,0.2)',
                color: 'var(--ink-gold-bright)',
              }}
            >
              当前第 {state.towerFloor} 层
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 10,
              padding: '12px 10px',
              borderRadius: 12,
              border: '1px solid var(--border-gold)',
              background:
                'radial-gradient(circle at 50% 25%, rgba(63, 184, 154, 0.16), rgba(14, 11, 9, 0.95) 75%)',
            }}
          >
            <TowerControl size={38} color="var(--ink-jade-bright)" />
            <div
              className="guofeng-title"
              style={{ fontSize: 17, color: 'var(--ink-gold-bright)' }}
            >
              {towerStage.name}
            </div>
            <div className="gf-muted" style={{ textAlign: 'center' }}>
              每登 5 层必得仙玉与异兽蛋重赏，镇压万妖无尽攀登！
            </div>

            <div className="gf-pill-row" style={{ justifyContent: 'center' }}>
              {towerStage.enemies.map((enemy, idx) => {
                const tpl = BEAST_MAP[enemy.templateId];
                return (
                  <span
                    key={`tower-e-${idx}`}
                    className="gf-badge"
                    style={{
                      background: 'rgba(15,12,10,0.9)',
                      border: '1px solid var(--border-gold)',
                      color: 'var(--text-primary)',
                    }}
                  >
                    {tpl?.name ?? enemy.templateId} Lv.{enemy.level}
                  </span>
                );
              })}
            </div>

            <div style={{ fontSize: 12, color: 'var(--ink-jade-bright)', fontWeight: 700 }}>
              通关奖励：灵石+{towerStage.rewards.spiritStones} · 修为+{towerStage.rewards.beastExp}
              {towerStage.rewards.jade ? ` · 仙玉+${towerStage.rewards.jade}` : ''}
              {towerStage.rewards.eggs ? ` · 异兽蛋+${towerStage.rewards.eggs}` : ''}
            </div>

            <button
              type="button"
              className="gf-btn gf-btn-lg gf-btn-jade"
              data-testid="btn-challenge-tower"
              onClick={() =>
                launchBattle('tower', towerStage, `昆仑镇妖塔 第${state.towerFloor}层`)
              }
            >
              <Swords size={15} />
              登塔镇妖
            </button>
          </div>
        </section>
      )}

      {/* ③ 洪荒凶兽讨伐 */}
      {subTab === 'boss' && (
        <section className="gf-panel" data-testid="boss-panel">
          <div className="gf-panel-header">
            <h2 className="gf-section-title">洪荒凶兽讨伐</h2>
            <span
              className="gf-badge"
              style={{
                background: 'rgba(201,64,56,0.3)',
                color: '#ff9b92',
              }}
            >
              已讨伐 {state.totalBossBattles} 次
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              flexDirection: 'column',
              alignItems: 'center',
              gap: 10,
              padding: '12px 10px',
              borderRadius: 12,
              border: '1px solid rgba(239, 92, 82, 0.6)',
              background:
                'radial-gradient(circle at 50% 25%, rgba(201, 64, 56, 0.24), rgba(14, 10, 9, 0.96) 75%)',
            }}
          >
            {(() => {
              const bossSpec = bossStage.enemies[0];
              const bossTpl = bossSpec ? BEAST_MAP[bossSpec.templateId] : undefined;
              const bossPortrait = bossTpl
                ? renderBeastPortraitDataUrl(bossTpl, bossSpec.evolution, 180)
                : '';
              return (
                <>
                  {bossPortrait ? (
                    <img
                      src={bossPortrait}
                      alt={bossTpl?.name ?? '洪荒凶兽'}
                      style={{ width: 96, height: 96, objectFit: 'contain' }}
                    />
                  ) : (
                    <ShieldAlert size={40} color="#ff8a7a" />
                  )}

                  <div
                    className="guofeng-title"
                    style={{ fontSize: 17, color: '#ffb4ac' }}
                  >
                    {bossStage.name}
                  </div>

                  {bossTpl && (
                    <div className="gf-muted" style={{ marginTop: -6 }}>
                      今日轮换凶兽：{bossTpl.name} · {bossTpl.title}
                    </div>
                  )}
                </>
              );
            })()}

            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
                gap: 8,
                width: '100%',
              }}
            >
              <div className="stat-chip">
                <span className="stat-chip-k">最高单场伤害记录</span>
                <span className="stat-chip-v" style={{ color: 'var(--ink-gold-bright)' }}>
                  {state.worldBossBestDamage.toLocaleString('zh-CN')}
                </span>
              </div>
              <div className="stat-chip">
                <span className="stat-chip-k">今日讨伐次数</span>
                <span className="stat-chip-v">{state.worldBossAttemptsToday} 次</span>
              </div>
            </div>

            {/* 5 WORLD_BOSS_TIERS Milestone Pills */}
            <div style={{ width: '100%' }} data-testid="boss-tiers-grid">
              <div className="gf-muted" style={{ marginBottom: 5, fontWeight: 700, color: 'var(--ink-gold)' }}>
                伤害档位里程碑赏赐
              </div>
              <div className="boss-tier-grid">
                {WORLD_BOSS_TIERS.map((tier) => {
                  const reached = state.worldBossBestDamage >= tier.minDamage;
                  return (
                    <div
                      key={tier.id}
                      className={`boss-tier-pill ${reached ? 'reached' : ''}`}
                      data-testid={`boss-tier-${tier.id}`}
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
                            color: reached
                              ? 'var(--ink-jade-bright)'
                              : 'var(--ink-gold-bright)',
                          }}
                        >
                          {tier.label}
                        </span>
                        <span className="gf-muted" style={{ fontSize: 9 }}>
                          {reached ? '已达成' : `${tier.minDamage.toLocaleString('zh-CN')}+`}
                        </span>
                      </div>
                      <div style={{ fontSize: 10, color: 'var(--text-secondary)' }}>
                        仙玉+{tier.jade} · 灵萃+{tier.essence}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            <div className="gf-muted" style={{ textAlign: 'center' }}>
              无论胜负均按伤害结算灵石、修为丹、仙玉与异兽蛋；破纪录额外获 150 仙玉！
            </div>

            <button
              type="button"
              className="gf-btn gf-btn-lg gf-btn-crimson"
              data-testid="btn-challenge-boss"
              onClick={() =>
                launchBattle('boss', bossStage, `洪荒讨伐 · ${bossStage.name}`)
              }
            >
              <Flame size={15} />
              讨伐洪荒凶兽
            </button>
          </div>
        </section>
      )}

      {/* ④ 洪荒秘境 (Roguelike Secret Realm 2.0) */}
      {subTab === 'realm' && (
        <section className="screen-stack" data-testid="realm-panel">
          <div className="gf-panel">
            <div className="gf-panel-header">
              <div>
                <h2 className="gf-section-title">洪荒秘境探索</h2>
                <div className="gf-muted">
                  已通关 {state.secretRealm?.clearsTotal ?? 0} 次 · 灵泉气血 +
                  {state.secretRealm?.hpBonusPct ?? 0}%
                  {state.secretRealm?.difficulty
                    ? ` · ${REALM_DIFFICULTY_META[state.secretRealm.difficulty].label}`
                    : ''}
                </div>
              </div>

              <button
                type="button"
                className={`gf-btn gf-btn-sm ${
                  !state.secretRealm || state.secretRealm.completed
                    ? 'gf-btn-gold'
                    : 'gf-btn-ghost'
                }`}
                data-testid="btn-start-realm"
                onClick={() => {
                  guofengAudio.playClick();
                  startSecretRealm(selectedRealmDiff);
                  guofengAudio.playReward();
                  onNotify?.(
                    `开启「${REALM_DIFFICULTY_META[selectedRealmDiff].label}」，择路前行！`
                  );
                }}
              >
                <RefreshCw size={12} />
                {!state.secretRealm
                  ? '开启秘境'
                  : state.secretRealm.completed
                    ? '再探秘境'
                    : '重置秘境'}
              </button>
            </div>

            {/* Difficulty Selector Pills */}
            <div style={{ marginBottom: 9 }}>
              <div className="gf-subtabs gf-subtabs-3">
                {REALM_DIFFICULTIES.map((diff) => {
                  const meta = REALM_DIFFICULTY_META[diff];
                  const active = selectedRealmDiff === diff;
                  return (
                    <button
                      key={diff}
                      type="button"
                      className={`gf-subtab-btn ${active ? 'active' : ''}`}
                      data-testid={`realm-diff-${diff}`}
                      onClick={() => {
                        guofengAudio.playClick();
                        setSelectedRealmDiff(diff);
                      }}
                    >
                      {meta.label} ({meta.rewardMult}x)
                    </button>
                  );
                })}
              </div>
              <div className="gf-muted" style={{ marginTop: 4 }}>
                {REALM_DIFFICULTY_META[selectedRealmDiff].desc}
              </div>
            </div>

            {state.secretRealm ? (
              <>
                {/* Owned Relic Strip */}
                <div style={{ marginBottom: 8 }}>
                  <div className="gf-muted" style={{ marginBottom: 4 }}>
                    已携太古遗物（{state.secretRealm.relicIds.length} 件）：
                  </div>
                  {state.secretRealm.relicIds.length > 0 ? (
                    <div className="gf-pill-row">
                      {state.secretRealm.relicIds.map((id, idx) => {
                        const relic = RELIC_MAP[id];
                        if (!relic) return null;
                        return (
                          <span
                            key={`${id}-${idx}`}
                            className="gf-badge"
                            style={{
                              background: 'rgba(230, 194, 120, 0.16)',
                              border: '1px solid var(--border-gold)',
                              color: RARITY_COLORS[relic.rarity].color,
                            }}
                          >
                            ✦ {relic.name}
                          </span>
                        );
                      })}
                    </div>
                  ) : (
                    <div className="gf-muted">尚未拾取秘境遗物</div>
                  )}
                </div>

                {/* 5-Layer Node Map */}
                <div className="screen-stack" style={{ gap: 8 }}>
                  {([0, 1, 2, 3, 4] as const).map((layer) => {
                    const layerNodes = state.secretRealm!.nodes
                      .filter((n) => n.layer === layer)
                      .sort((a, b) => a.index - b.index);
                    if (layerNodes.length === 0) return null;
                    const gridClass =
                      layerNodes.length <= 1
                        ? 'realm-nodes-grid-1'
                        : layerNodes.length === 2
                          ? 'realm-nodes-grid-2'
                          : 'realm-nodes-grid-3';

                    return (
                      <div key={layer} className="realm-layer-card">
                        <div className="gf-muted" style={{ fontWeight: 700, color: 'var(--ink-gold)' }}>
                          {LAYER_LABELS[layer]}
                        </div>
                        <div className={`realm-nodes-grid ${gridClass}`}>
                          {layerNodes.map((node) => {
                            const Icon =
                              node.kind === 'boss'
                                ? Crown
                                : node.kind === 'relic'
                                  ? Sparkles
                                  : node.kind === 'spring'
                                    ? Heart
                                    : node.kind === 'merchant'
                                      ? Store
                                      : node.kind === 'elite'
                                        ? Flame
                                        : Swords;

                            return (
                              <button
                                key={node.id}
                                type="button"
                                disabled={!node.unlocked || node.completed}
                                data-testid={`realm-node-${node.id}`}
                                className={`realm-node-btn ${node.kind} ${
                                  node.unlocked ? 'unlocked' : ''
                                } ${node.completed ? 'completed' : ''}`}
                                onClick={() => handleTriggerRealmNode(node)}
                              >
                                <Icon
                                  size={16}
                                  color={
                                    node.completed
                                      ? 'var(--ink-jade-bright)'
                                      : node.kind === 'boss'
                                        ? '#ff8a7a'
                                        : node.kind === 'merchant'
                                          ? '#6ce3c4'
                                          : 'var(--ink-gold-bright)'
                                  }
                                />
                                <span
                                  style={{
                                    fontSize: 12,
                                    fontWeight: 700,
                                    color: 'var(--text-primary)',
                                  }}
                                >
                                  {node.title}
                                </span>
                                <span className="gf-muted" style={{ fontSize: 10 }}>
                                  {node.completed
                                    ? '已通关'
                                    : node.unlocked
                                      ? '可探索'
                                      : '未解锁'}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </>
            ) : (
              <div
                style={{
                  display: 'flex',
                  flexDirection: 'column',
                  alignItems: 'center',
                  gap: 8,
                  padding: '18px 10px',
                  textAlign: 'center',
                }}
              >
                <Compass size={36} color="var(--ink-gold)" />
                <div className="gf-subtext">
                  五重洪荒秘境中蕴藏太古法宝灵萃、上古遗物、云游秘商与灵泉祝福，选择难度后即可启程！
                </div>
              </div>
            )}
          </div>

          {/* Relic Draft Modal */}
          {state.secretRealm?.pendingRelicChoices &&
            state.secretRealm.pendingRelicChoices.length > 0 && (
              <div
                className="gf-modal-backdrop"
                data-testid="realm-relic-modal"
              >
                <div className="gf-modal">
                  <div className="gf-panel-header" style={{ marginBottom: 0 }}>
                    <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                      <Sparkles size={15} color="var(--ink-gold)" />
                      洪荒遗物三选一
                    </h3>
                  </div>
                  <div className="gf-muted">
                    择取一件上古遗物加持全队，本次秘境探索全程生效：
                  </div>

                  <div className="screen-stack" style={{ gap: 7 }}>
                    {state.secretRealm.pendingRelicChoices.map((relicId) => {
                      const relic = RELIC_MAP[relicId];
                      if (!relic) return null;
                      return (
                        <button
                          key={relic.id}
                          type="button"
                          className="stage-card"
                          style={{ textAlign: 'left', width: '100%' }}
                          data-testid={`btn-pick-relic-${relic.id}`}
                          onClick={() => {
                            guofengAudio.playClick();
                            pickSecretRealmRelic(relic.id);
                            guofengAudio.playReward();
                            onNotify?.(`获得秘境遗物「${relic.name}」！`);
                          }}
                        >
                          <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                            <span
                              className="gf-badge"
                              style={{
                                background: RARITY_COLORS[relic.rarity].bg,
                                color: '#fff',
                              }}
                            >
                              {relic.rarity}
                            </span>
                            <span
                              style={{
                                fontWeight: 700,
                                fontSize: 13,
                                color: 'var(--ink-gold-bright)',
                              }}
                            >
                              {relic.name}
                            </span>
                          </div>
                          <div className="gf-muted">{relic.description}</div>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            )}

          {/* 云游神秘商人 Modal */}
          {state.secretRealm?.merchantOffers &&
            state.secretRealm.merchantOffers.length > 0 && (
              <div
                className="gf-modal-backdrop"
                data-testid="realm-merchant-modal"
                onClick={() => closeRealmMerchant()}
              >
                <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
                  <div className="gf-panel-header" style={{ marginBottom: 0 }}>
                    <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                      <Store size={15} color="var(--ink-jade-bright)" />
                      云游神秘商人
                    </h3>
                    <button
                      type="button"
                      className="gf-btn gf-btn-sm gf-btn-ghost"
                      data-testid="btn-close-realm-merchant"
                      onClick={() => {
                        guofengAudio.playClick();
                        closeRealmMerchant();
                      }}
                      aria-label="离开秘商"
                    >
                      <X size={14} />
                    </button>
                  </div>

                  <div className="gf-muted">
                    秘境游商携稀世珍宝而来（当前灵石：
                    <strong style={{ color: 'var(--ink-gold-bright)' }}>
                      {state.spiritStones}
                    </strong>
                    ）：
                  </div>

                  <div className="screen-stack" style={{ gap: 7 }}>
                    {state.secretRealm.merchantOffers.map((offer) => (
                      <div
                        key={offer.id}
                        className="stage-card"
                        style={{
                          flexDirection: 'row',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                        }}
                      >
                        <div style={{ minWidth: 0 }}>
                          <div
                            style={{
                              fontSize: 13,
                              fontWeight: 700,
                              color: 'var(--ink-gold-bright)',
                            }}
                          >
                            {offer.label}
                          </div>
                          <div className="gf-muted">
                            秘境特惠：{offer.costStones} 灵石
                          </div>
                        </div>

                        <button
                          type="button"
                          className={`gf-btn gf-btn-sm ${
                            offer.bought ? 'gf-btn-ghost' : 'gf-btn-gold'
                          }`}
                          disabled={offer.bought}
                          data-testid={`btn-realm-buy-${offer.id}`}
                          onClick={() => {
                            const res = buyRealmMerchantOffer(offer.id);
                            if (!res) {
                              guofengAudio.playClick();
                              onNotify?.(
                                offer.bought
                                  ? '该秘宝已售罄'
                                  : `灵石不足（需 ${offer.costStones} 灵石）`
                              );
                              return;
                            }
                            guofengAudio.playMerchantBuy();
                            onNotify?.(res.message);
                          }}
                        >
                          {offer.bought ? '已购' : '购买'}
                        </button>
                      </div>
                    ))}
                  </div>

                  <button
                    type="button"
                    className="gf-btn gf-btn-ghost"
                    onClick={() => {
                      guofengAudio.playClick();
                      closeRealmMerchant();
                    }}
                  >
                    离开秘商，继续前行
                  </button>
                </div>
              </div>
            )}
        </section>
      )}

      {/* ⑤ 山海演武台 (Arena Ladder) */}
      {subTab === 'arena' && (
        <section className="screen-stack" data-testid="arena-panel">
          <div className="gf-panel">
            <div className="gf-panel-header">
              <div>
                <h2 className="gf-section-title">山海演武台</h2>
                <div className="gf-muted">
                  演武勋章：<strong style={{ color: '#ffe19c' }}>{state.arenaMedals}</strong> · 今日胜场 {state.arenaWinsToday}
                </div>
              </div>

              <span
                className="gf-badge"
                data-testid="arena-rank-badge"
                style={{
                  background: 'linear-gradient(135deg, rgba(242,169,59,0.28), rgba(201,64,56,0.28))',
                  border: '1px solid var(--ink-gold)',
                  color: 'var(--ink-gold-bright)',
                  padding: '4px 8px',
                  fontSize: 11,
                }}
              >
                {getArenaTierByRank(state.arenaRank)} · 第 {state.arenaRank} 名
              </span>
            </div>

            {/* 演武勋章兑换阁 */}
            <div
              style={{
                marginBottom: 9,
                padding: '8px',
                borderRadius: 10,
                background: 'rgba(14, 11, 9, 0.88)',
                border: '1px solid rgba(230, 194, 120, 0.25)',
              }}
              data-testid="arena-shop"
            >
              <div className="gf-muted" style={{ marginBottom: 6, fontWeight: 700, color: 'var(--ink-gold)' }}>
                演武勋章兑换阁（当前勋章：{state.arenaMedals}）
              </div>
              <div className="arena-shop-grid">
                {ARENA_SHOP_ITEMS.map((item) => {
                  const canAfford = state.arenaMedals >= item.costMedals;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      className={`gf-btn gf-btn-sm ${
                        canAfford ? 'gf-btn-gold' : 'gf-btn-ghost'
                      }`}
                      style={{
                        flexDirection: 'column',
                        gap: 2,
                        padding: '6px 4px',
                        whiteSpace: 'normal',
                        lineHeight: 1.25,
                      }}
                      data-testid={`btn-arena-shop-${item.id}`}
                      onClick={() => {
                        const res = redeemArenaShop(item.id);
                        if (!res) {
                          guofengAudio.playClick();
                          onNotify?.(
                            `演武勋章不足（兑换需 ${item.costMedals} 勋章）`
                          );
                          return;
                        }
                        guofengAudio.playReward();
                        onNotify?.(res.message);
                      }}
                    >
                      <span style={{ fontSize: 11 }}>{item.name}</span>
                      <span style={{ fontSize: 9.5, opacity: 0.85 }}>
                        {item.costMedals} 勋章
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>

            <div className="screen-stack" style={{ gap: 7 }}>
              {ARENA_RIVALS.map((rival) => {
                const surpassed = state.arenaRank <= rival.rankTarget;
                return (
                  <div
                    key={rival.id}
                    className={`arena-rival-card ${surpassed ? 'surpassed' : ''}`}
                    data-testid={`arena-rival-${rival.id}`}
                  >
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'space-between',
                        gap: 6,
                      }}
                    >
                      <div style={{ minWidth: 0 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
                          <span
                            className="gf-badge"
                            style={{
                              background: 'rgba(230,194,120,0.18)',
                              color: 'var(--ink-gold-bright)',
                            }}
                          >
                            #{rival.rankTarget} · {rival.tier}
                          </span>
                          <span
                            style={{
                              fontFamily: 'var(--font-serif)',
                              fontSize: 13,
                              fontWeight: 700,
                              color: 'var(--text-primary)',
                            }}
                          >
                            {rival.name}
                          </span>
                        </div>
                        <div className="gf-muted" style={{ marginTop: 2 }}>
                          {rival.title} · 推荐战力 {formatPower(rival.powerHint)}
                        </div>
                      </div>

                      <button
                        type="button"
                        className={`gf-btn gf-btn-sm ${
                          surpassed ? 'gf-btn-ghost' : 'gf-btn-crimson'
                        }`}
                        data-testid={`btn-challenge-${rival.id}`}
                        onClick={() => {
                          guofengAudio.playArenaHorn();
                          launchBattle(
                            'arena',
                            getArenaStageFromRival(rival),
                            `演武台 · ${rival.name}`,
                            undefined,
                            rival.id
                          );
                        }}
                      >
                        <Swords size={12} />
                        {surpassed ? '切磋' : '挑战'}
                      </button>
                    </div>

                    <div className="gf-pill-row">
                      {rival.enemies.map((e, idx) => (
                        <span
                          key={`${rival.id}-e-${idx}`}
                          className="gf-badge"
                          style={{
                            background: 'rgba(14,11,9,0.85)',
                            border: '1px solid rgba(255,240,210,0.12)',
                            color: 'var(--text-secondary)',
                          }}
                        >
                          {BEAST_MAP[e.templateId]?.name ?? e.templateId} Lv.{e.level}
                        </span>
                      ))}
                    </div>

                    <div className="gf-muted" style={{ fontSize: 10 }}>
                      胜赏：演武勋章+{rival.rewardMedals} · 仙玉+{rival.rewardJade}
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        </section>
      )}
    </div>
  );
};
