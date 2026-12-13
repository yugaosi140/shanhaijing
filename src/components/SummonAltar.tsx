import React, { useEffect, useRef, useState } from 'react';
import { Gem, Plus, ShieldCheck, Sparkles, X } from 'lucide-react';
import { guofengAudio } from '../audio';
import { renderBeastPortraitDataUrl } from '../canvas';
import { BEAST_MAP } from '../data';
import { useGameStore } from '../state/gameStore';
import type { OwnedBeast, Rarity } from '../types/game';
import { FACTION_LABELS, RARITY_COLORS } from './BeastCard';
import type { ScreenProps } from './HomeHub';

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
  const timerRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current !== null) {
        window.clearTimeout(timerRef.current);
      }
    };
  }, []);

  const handleSummon = (count: 1 | 10) => {
    if (isRitualShaking) return;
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
    setIsRitualShaking(true);
    setReveal(null);

    if (timerRef.current !== null) {
      window.clearTimeout(timerRef.current);
    }

    timerRef.current = window.setTimeout(() => {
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
    }, 380);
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

  return (
    <div className="screen-stack" data-testid="screen-summon">
      {/* Altar Stage */}
      <section className="altar-stage">
        <div
          style={{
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

          <button
            type="button"
            className="gf-btn gf-btn-sm gf-btn-ghost"
            data-testid="btn-buy-eggs"
            onClick={() => {
              guofengAudio.playClick();
              setBuyModalOpen(true);
            }}
          >
            <Plus size={12} />
            仙玉购蛋
          </button>
        </div>

        <div className="altar-bagua-wrapper">
          <div className="altar-ring-outer" />
          <div className="altar-ring-inner" />
          {isRitualShaking && <div className="altar-hatch-burst" />}
          <div className={`altar-egg-orb ${isRitualShaking ? 'shaking' : ''}`}>
            <span className="altar-egg-rune">
              {isRitualShaking ? '破' : '卦'}
            </span>
            <span
              style={{
                fontSize: 10,
                fontWeight: 700,
                color: '#462208',
                marginTop: 2,
              }}
            >
              {isRitualShaking ? '鸿蒙破壳' : '鸿蒙灵卵'}
            </span>
          </div>
        </div>

        {isRitualShaking && (
          <div
            className="gf-badge"
            data-testid="hatch-ceremony-banner"
            style={{
              background: 'linear-gradient(90deg, rgba(201,64,56,0.35), rgba(242,169,59,0.35))',
              border: '1px solid var(--ink-gold-bright)',
              color: 'var(--ink-gold-bright)',
              padding: '4px 12px',
              fontSize: 12,
            }}
          >
            ✦ 鸿蒙破壳 · 太古灵气激荡中 ✦
          </div>
        )}

        {/* Pity Bar */}
        <div style={{ width: '100%' }}>
          <div
            style={{
              display: 'flex',
              justifyContent: 'space-between',
              fontSize: 11,
              marginBottom: 4,
            }}
          >
            <span style={{ color: 'var(--ink-gold)' }}>
              <ShieldCheck
                size={12}
                style={{ verticalAlign: '-2px', marginRight: 3 }}
              />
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
        <div className="summon-actions-row">
          <button
            type="button"
            className="gf-btn gf-btn-lg gf-btn-ghost"
            data-testid="btn-summon-1"
            disabled={isRitualShaking}
            onClick={() => handleSummon(1)}
          >
            <Sparkles size={15} color="var(--ink-gold)" />
            单抽孵化 (1蛋)
          </button>

          <button
            type="button"
            className="gf-btn gf-btn-lg gf-btn-gold"
            data-testid="btn-summon-10"
            disabled={isRitualShaking}
            onClick={() => handleSummon(10)}
          >
            <Sparkles size={15} />
            十连天命 (10蛋)
          </button>
        </div>

        <div className="gf-muted" style={{ textAlign: 'center' }}>
          当前持有异兽蛋：<strong style={{ color: 'var(--ink-gold-bright)' }}>{state.eggs}</strong> 枚 · 累计孵化 {state.totalSummons} 次
        </div>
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
              className="summon-highlight-banner"
              data-testid="summon-ssr-highlight"
            >
              <img
                src={renderBeastPortraitDataUrl(topPull.tpl, 0, 120)}
                alt={topPull.tpl.name}
                style={{
                  width: 54,
                  height: 54,
                  borderRadius: 10,
                  background: 'rgba(12,9,8,0.85)',
                  border: '1px solid var(--ink-gold)',
                  objectFit: 'contain',
                  flexShrink: 0,
                }}
              />
              <div style={{ minWidth: 0, flex: 1 }}>
                <div
                  style={{
                    fontSize: 11,
                    fontWeight: 800,
                    color: '#ffe19c',
                    letterSpacing: '0.06em',
                  }}
                >
                  ✦ 鸿蒙破壳 · 瑞兽降世 ✦
                </div>
                <div
                  style={{
                    fontFamily: 'var(--font-serif)',
                    fontSize: 15,
                    fontWeight: 700,
                    color: '#fff6e0',
                    marginTop: 1,
                  }}
                >
                  [{topPull.tpl.rarity}] {topPull.tpl.name} · {topPull.tpl.title}
                </div>
                <div className="gf-muted">
                  本次共感召 {highRarityList.length} 只高阶圣兽降临！
                </div>
              </div>
            </div>
          )}

          <div className="summon-reveal-grid">
            {reveal.beasts.map((beast, idx) => {
              const tpl = BEAST_MAP[beast.templateId];
              if (!tpl) return null;
              const portrait = renderBeastPortraitDataUrl(tpl, 0, 120);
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
                      objectFit: 'contain',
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
                    <div className="gf-muted">
                      {FACTION_LABELS[tpl.faction]} · {tpl.title}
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
          onClick={() => setBuyModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <Gem size={15} color="#5ec2a4" />
                仙玉聚灵购蛋
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setBuyModalOpen(false)}
                aria-label="关闭购蛋弹窗"
              >
                <X size={14} />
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
                购买 1 枚异兽蛋（消耗 100 仙玉）
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-lg gf-btn-gold"
                data-testid="btn-buy-egg-10"
                onClick={() => handleBuyEggs(10)}
              >
                购买 10 枚异兽蛋（九折 900 仙玉）
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
