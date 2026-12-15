import React, { useEffect, useMemo, useRef, useState } from 'react';
import { guofengAudio } from '../audio';
import {
  getBeastArtUrl,
  getItemArtUrl,
  getSceneArtUrl,
} from '../assets/artManifest';
import { renderBeastPortraitDataUrl } from '../canvas';
import { BEAST_MAP } from '../data';
import { getSummonRateBreakdown } from '../engine';
import { useEscapeKey } from '../hooks/useEscapeKey';
import { useGameStore } from '../state/gameStore';
import type { OwnedBeast, Rarity } from '../types/game';
import { FACTION_LABELS, RARITY_COLORS } from './BeastCard';
import type { ScreenProps } from './HomeHub';
import {
  BeastEggIcon,
  CloseSealIcon,
  FactionCrestIcon,
  ImmortalJadeIcon,
  PlusSealIcon,
  RoleEmblemIcon,
  ShieldAuraIcon,
  SparkSealIcon,
} from './icons';

interface SummonRevealState {
  beasts: OwnedBeast[];
  newTemplateIds: string[];
  isPityTriggered: boolean;
}

const RARITY_ORDER: Record<Rarity, number> = {
  R: 1,
  SR: 2,
  SSR: 3,
  UR: 4,
  SP: 5,
};

export const SummonAltar: React.FC<ScreenProps> = ({ onNotify }) => {
  const { state, summonBeasts, buyEggs, setActiveTab } = useGameStore();
  const [isRitualShaking, setIsRitualShaking] = useState(false);
  const [reveal, setReveal] = useState<SummonRevealState | null>(null);
  const [buyModalOpen, setBuyModalOpen] = useState(false);
  const [ratesOpen, setRatesOpen] = useState(false);
  const [eggImgFailed, setEggImgFailed] = useState(false);
  const timerRef = useRef<number | null>(null);
  const shakingRef = useRef(false);

  useEscapeKey(buyModalOpen, () => setBuyModalOpen(false));

  useEffect(() => {
    return () => {
      shakingRef.current = false;
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleSummon = (count: 1 | 10) => {
    if (shakingRef.current || isRitualShaking) return;
    if (state.eggs < count) {
      guofengAudio.playClick();
      setBuyModalOpen(true);
      onNotify?.(`异兽蛋不足（需 ${count} 枚），可用仙玉购蛋`);
      return;
    }

    const outcome = summonBeasts(count);
    if (!outcome) {
      onNotify?.('孵化失败，请检查异兽蛋数量');
      return;
    }

    guofengAudio.playEggShake();
    shakingRef.current = true;
    setIsRitualShaking(true);
    setReveal(null);

    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }

    timerRef.current = window.setTimeout(() => {
      shakingRef.current = false;
      setIsRitualShaking(false);
      setReveal(outcome);

      let topRarity: Rarity = 'R';
      for (const b of outcome.beasts) {
        const tpl = BEAST_MAP[b.templateId];
        if (tpl && RARITY_ORDER[tpl.rarity] > RARITY_ORDER[topRarity]) {
          topRarity = tpl.rarity;
        }
      }
      guofengAudio.playSummonReveal(topRarity);

      if (outcome.isPityTriggered) {
        onNotify?.('太古天命降临！保底触发神兽出世！');
      } else {
        onNotify?.(
          count === 10
            ? `十连孵化完成，最高品质 ${topRarity}！`
            : `孵化成功，获得 ${BEAST_MAP[outcome.beasts[0]?.templateId]?.name ?? '异兽'}！`
        );
      }
    }, 680);
  };

  const handleBuyEggs = (count: number) => {
    guofengAudio.playClick();
    const unitPrice = count >= 10 ? 90 : 100;
    const cost = count * unitPrice;
    if (state.jade < cost) {
      onNotify?.(`仙玉不足（需 ${cost} 仙玉）`);
      return;
    }
    const ok = buyEggs(count);
    if (ok) {
      guofengAudio.playReward();
      onNotify?.(`购入 ${count} 枚太古异兽蛋`);
      setBuyModalOpen(false);
    }
  };

  const pityPct = Math.min(100, Math.round((state.pityCounter / 50) * 100));
  const rateBreakdown = useMemo(
    () => getSummonRateBreakdown(state.pityCounter),
    [state.pityCounter]
  );
  const altarSceneUrl = getSceneArtUrl('altar');
  const eggArtUrl = !eggImgFailed ? getItemArtUrl('primordialEgg') : '';

  return (
    <div className="screen-stack" data-testid="screen-summon">
      {/* Altar Stage */}
      <section className="altar-stage">
        {altarSceneUrl && (
          <div
            className="altar-scenic-bg"
            style={{ backgroundImage: `url(${altarSceneUrl})` }}
          />
        )}
        <div className="altar-scenic-mask" />

        <div
          style={{
            position: 'relative',
            zIndex: 1,
            width: '100%',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
          }}
        >
          <div>
            <h2
              className="guofeng-title"
              style={{ fontSize: 16, color: 'var(--ink-gold-bright)' }}
            >
              太古八卦祭坛
            </h2>
            <div className="gf-muted">十连必出 SR+ · 50 抽保底 UR / SP 神兽</div>
          </div>

          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, flexShrink: 0 }}>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-ghost"
              data-testid="btn-toggle-rates"
              onClick={() => {
                guofengAudio.playTabSwitch();
                setRatesOpen((v) => !v);
              }}
            >
              概率公示
            </button>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-ghost"
              data-testid="btn-buy-eggs"
              onClick={() => {
                guofengAudio.playClick();
                setBuyModalOpen(true);
              }}
            >
              <PlusSealIcon size={13} />
              仙玉购蛋
            </button>
          </div>
        </div>

        <div className="altar-bagua-wrapper">
          <div className="altar-ring-outer" />
          <div className="altar-ring-mid" />
          <div className="altar-ring-inner" />
          {isRitualShaking && <div className="altar-light-pillar" />}
          {isRitualShaking && <div className="altar-hatch-burst" />}
          <div className={`altar-egg-orb ${isRitualShaking ? 'shaking' : ''}`}>
            {eggArtUrl ? (
              <img
                src={eggArtUrl}
                alt="鸿蒙灵卵"
                className="altar-egg-art"
                onError={() => setEggImgFailed(true)}
              />
            ) : (
              <span className="altar-egg-rune">
                {isRitualShaking ? '破' : '卦'}
              </span>
            )}
            {isRitualShaking && <div className="altar-egg-cracks" />}
            <span className="altar-egg-label-chip">
              {isRitualShaking ? '鸿蒙破壳' : '鸿蒙灵卵'}
            </span>
          </div>
        </div>

        {isRitualShaking && (
          <div
            className="gf-badge"
            data-testid="hatch-ceremony-banner"
            style={{
              position: 'relative',
              zIndex: 1,
              background: 'linear-gradient(90deg, rgba(201,64,56,0.42), rgba(242,169,59,0.42))',
              border: '1px solid var(--ink-gold-bright)',
              color: 'var(--ink-gold-bright)',
              padding: '4px 12px',
              fontSize: 12,
            }}
          >
            <SparkSealIcon size={12} />
            鸿蒙破壳 · 太古灵气激荡中
            <SparkSealIcon size={12} />
          </div>
        )}

        {/* Pity Bar */}
        <div style={{ width: '100%', position: 'relative', zIndex: 1 }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontSize: 11,
              marginBottom: 4,
            }}
          >
            <span
              style={{
                color: 'var(--ink-gold)',
                display: 'inline-flex',
                alignItems: 'center',
                gap: 4,
              }}
            >
              <ShieldAuraIcon size={13} />
              神兽天命保底
            </span>
            <span style={{ fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
              {state.pityCounter} / 50
            </span>
          </div>
          <div className="gf-progress-track">
            <div
              className="gf-progress-fill"
              style={{ width: `${pityPct}%` }}
            />
          </div>
        </div>

        {/* Summon Buttons */}
        <div className="summon-actions-row" style={{ position: 'relative', zIndex: 1 }}>
          <button
            type="button"
            className="gf-btn gf-btn-lg gf-btn-ghost"
            data-testid="btn-summon-1"
            disabled={isRitualShaking}
            onClick={() => handleSummon(1)}
          >
            <BeastEggIcon size={16} />
            单抽孵化 (1蛋)
          </button>

          <button
            type="button"
            className="gf-btn gf-btn-lg gf-btn-gold"
            data-testid="btn-summon-10"
            disabled={isRitualShaking}
            onClick={() => handleSummon(10)}
          >
            <SparkSealIcon size={16} />
            十连天命 (10蛋)
          </button>
        </div>

        <div className="gf-muted" style={{ textAlign: 'center', position: 'relative', zIndex: 1 }}>
          当前持有异兽蛋：<strong style={{ color: 'var(--ink-gold-bright)' }}>{state.eggs}</strong> 枚 · 累计孵化 {state.totalSummons} 次
        </div>

        {ratesOpen && (
          <div className="summon-rates-panel" data-testid="summon-rates-panel">
            <div className="summon-rates-head">
              <span>太古契约概率公示</span>
              <span style={{ color: rateBreakdown.isPityReady ? '#ff9b92' : 'var(--ink-jade-bright)' }}>
                {rateBreakdown.isPityReady
                  ? '下抽必出 UR / SP 天命神兽！'
                  : `距 50 抽保底还剩 ${rateBreakdown.pullsRemaining} 抽`}
              </span>
            </div>
            <div className="summon-rates-grid">
              {[...rateBreakdown.entries].reverse().map((entry) => (
                <div key={entry.rarity} className="summon-rate-cell">
                  <span
                    className="gf-badge"
                    style={{
                      background: RARITY_COLORS[entry.rarity].bg,
                      color: '#fff',
                      justifyContent: 'center',
                    }}
                  >
                    {entry.rarity}
                  </span>
                  <span className="summon-rate-pct">{entry.percentage}%</span>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>

      {/* Reveal Grid */}
      {reveal && (() => {
        const highRarityList = reveal.beasts
          .map((b) => ({ beast: b, tpl: BEAST_MAP[b.templateId] }))
          .filter(
            (item) =>
              item.tpl &&
              (item.tpl.rarity === 'SSR' ||
                item.tpl.rarity === 'UR' ||
                item.tpl.rarity === 'SP')
          )
          .sort(
            (a, b) =>
              RARITY_ORDER[b.tpl!.rarity] - RARITY_ORDER[a.tpl!.rarity]
          );
        const topPull = highRarityList[0];
        const topAiUrl = topPull?.tpl ? getBeastArtUrl(topPull.tpl.id) : null;

        return (
        <section className="gf-panel" data-testid="summon-results">
          <div className="gf-panel-header">
            <h3 className="gf-section-title">
              孵化显圣 ({reveal.beasts.length} 兽)
            </h3>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-jade"
              onClick={() => {
                guofengAudio.playClick();
                setActiveTab('beasts');
              }}
            >
              前往培养
            </button>
          </div>

          {topPull && topPull.tpl && (
            <div
              className={`summon-highlight-banner rarity-${topPull.tpl.rarity}`}
              data-testid="summon-ssr-highlight"
            >
              <img
                src={topAiUrl ?? renderBeastPortraitDataUrl(topPull.tpl, 0, 140)}
                alt={topPull.tpl.name}
                className="evo-stage-3"
                style={{
                  width: 66,
                  height: 66,
                  borderRadius: 12,
                  background: 'rgba(12,9,8,0.9)',
                  border: '1.5px solid var(--ink-gold-bright)',
                  objectFit: topAiUrl ? 'cover' : 'contain',
                  objectPosition: 'center 22%',
                  flexShrink: 0,
                }}
              />
              <div style={{ minWidth: 0, flex: 1 }}>
                <div
                  style={{
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 4,
                    fontSize: 11,
                    fontWeight: 800,
                    color: '#ffe19c',
                    letterSpacing: '0.06em',
                  }}
                >
                  <SparkSealIcon size={11} />
                  鸿蒙破壳 · 瑞兽降世
                  <SparkSealIcon size={11} />
                </div>
                <div
                  style={{
                    fontFamily: 'var(--font-serif)',
                    fontSize: 15,
                    fontWeight: 700,
                    color: '#fff6e0',
                    marginTop: 2,
                    display: 'flex',
                    alignItems: 'center',
                    gap: 4,
                    flexWrap: 'wrap',
                  }}
                >
                  <span>[{topPull.tpl.rarity}] {topPull.tpl.name}</span>
                  <FactionCrestIcon faction={topPull.tpl.faction} size={13} />
                  <RoleEmblemIcon role={topPull.tpl.role} size={13} />
                </div>
                <div className="gf-muted" style={{ color: 'var(--text-secondary)' }}>
                  {topPull.tpl.title} · 本次感召 {highRarityList.length} 只高阶圣兽！
                </div>
              </div>
            </div>
          )}

          <div className="summon-reveal-grid">
            {reveal.beasts.map((beast, idx) => {
              const tpl = BEAST_MAP[beast.templateId];
              if (!tpl) return null;
              const aiUrl = getBeastArtUrl(tpl.id);
              const portrait = aiUrl ?? renderBeastPortraitDataUrl(tpl, 0, 120);
              const isNew = reveal.newTemplateIds.includes(beast.templateId);
              const rarityStyle = RARITY_COLORS[tpl.rarity];

              return (
                <div
                  key={beast.uid}
                  className={`summon-reveal-card rarity-${tpl.rarity}`}
                  style={{ animationDelay: `${idx * 35}ms` }}
                >
                  <img
                    src={portrait}
                    alt={tpl.name}
                    style={{
                      width: 48,
                      height: 48,
                      borderRadius: 8,
                      background: 'rgba(10,8,7,0.9)',
                      objectFit: aiUrl ? 'cover' : 'contain',
                      objectPosition: 'center 22%',
                      flexShrink: 0,
                    }}
                  />
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div
                      style={{
                        display: 'flex',
                        alignItems: 'center',
                        gap: 4,
                        flexWrap: 'wrap',
                      }}
                    >
                      <span
                        className="gf-badge"
                        style={{
                          background: rarityStyle.bg,
                          color: '#fff',
                        }}
                      >
                        {tpl.rarity}
                      </span>
                      {isNew && (
                        <span
                          className="gf-badge"
                          style={{
                            background: 'rgba(201,64,56,0.9)',
                            color: '#fff',
                          }}
                        >
                          新图鉴
                        </span>
                      )}
                    </div>
                    <div
                      style={{
                        fontFamily: 'var(--font-serif)',
                        fontWeight: 700,
                        fontSize: 13,
                        color: 'var(--text-primary)',
                        marginTop: 2,
                        whiteSpace: 'nowrap',
                        overflow: 'hidden',
                        textOverflow: 'ellipsis',
                      }}
                    >
                      {tpl.name}
                    </div>
                    <div
                      className="gf-muted"
                      style={{ display: 'flex', alignItems: 'center', gap: 3 }}
                    >
                      <FactionCrestIcon faction={tpl.faction} size={10} />
                      <span>
                        {FACTION_LABELS[tpl.faction]} · {tpl.title}
                      </span>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>
        );
      })()}

      {/* Buy Eggs Modal */}
      {buyModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="buy-eggs-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setBuyModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <ImmortalJadeIcon size={16} />
                仙玉聚灵购蛋
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setBuyModalOpen(false)}
                aria-label="关闭购蛋弹窗"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div className="gf-subtext">
              当前持有仙玉：<strong style={{ color: '#6ce3c4' }}>{state.jade}</strong> · 异兽蛋：<strong style={{ color: 'var(--ink-gold-bright)' }}>{state.eggs}</strong>
            </div>

            <div className="screen-stack" style={{ gap: 8 }}>
              <button
                type="button"
                className="gf-btn gf-btn-lg gf-btn-ghost"
                data-testid="btn-buy-egg-1"
                onClick={() => handleBuyEggs(1)}
              >
                <BeastEggIcon size={16} />
                购买 1 枚异兽蛋（消耗 100 仙玉）
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-lg gf-btn-gold"
                data-testid="btn-buy-egg-10"
                onClick={() => handleBuyEggs(10)}
              >
                <BeastEggIcon size={16} />
                购买 10 枚异兽蛋（九折 900 仙玉）
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
