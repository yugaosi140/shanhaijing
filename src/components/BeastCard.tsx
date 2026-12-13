import React, { useMemo } from 'react';
import { Lock, Shield, Sparkles } from 'lucide-react';
import { renderBeastPortraitDataUrl } from '../canvas';
import { BEAST_MAP } from '../data';
import { computeBeastStats } from '../engine';
import type {
  BeastSkin,
  BeastTemplate,
  Faction,
  OwnedBeast,
  OwnedRune,
  Rarity,
  SectTechState,
} from '../types/game';

export const RARITY_COLORS: Record<Rarity, { color: string; bg: string }> = {
  R: { color: '#9bb2c7', bg: 'linear-gradient(135deg, #4b5d6e, #2d3842)' },
  SR: { color: '#6ce3c4', bg: 'linear-gradient(135deg, #27806a, #174c3f)' },
  SSR: { color: '#d09bff', bg: 'linear-gradient(135deg, #7f43b8, #4b2275)' },
  UR: { color: '#ffcb6b', bg: 'linear-gradient(135deg, #c97d19, #7d4506)' },
  SP: { color: '#ff8a7a', bg: 'linear-gradient(135deg, #d1342a, #7d1510)' },
};

export const FACTION_LABELS: Record<Faction, string> = {
  sihai: '四海',
  bahuang: '八荒',
  jiuzhou: '九州',
  taigu: '太古',
  hundun: '混沌',
};

export const EVO_STAGE_LABELS = ['初生', '灵化', '觉醒', '真身'] as const;

export const SKIN_LABELS: Record<BeastSkin, string> = {
  classic: '原初',
  gilded: '鎏金',
  ink: '水墨',
};

export interface BeastCardProps {
  beast: OwnedBeast;
  codexCount: number;
  equippedRunes?: OwnedRune[];
  sectTech?: SectTechState | null;
  template?: BeastTemplate;
  selected?: boolean;
  fodderSelected?: boolean;
  deployed?: boolean;
  compact?: boolean;
  onClick?: () => void;
  testId?: string;
}

export function formatPower(num: number): string {
  if (num >= 100000000) return `${(num / 100000000).toFixed(1)}亿`;
  if (num >= 10000) return `${(num / 10000).toFixed(1)}万`;
  return num.toLocaleString('zh-CN');
}

export const BeastCard: React.FC<BeastCardProps> = ({
  beast,
  codexCount,
  equippedRunes,
  sectTech,
  template: templateProp,
  selected = false,
  fodderSelected = false,
  deployed = false,
  compact = false,
  onClick,
  testId,
}) => {
  const template = templateProp ?? BEAST_MAP[beast.templateId];

  const stats = useMemo(
    () =>
      computeBeastStats(
        beast,
        codexCount,
        undefined,
        undefined,
        undefined,
        undefined,
        undefined,
        equippedRunes,
        sectTech
      ),
    [beast, codexCount, equippedRunes, sectTech]
  );

  const portraitUrl = useMemo(() => {
    if (!template) return '';
    return renderBeastPortraitDataUrl(
      template,
      beast.evolution,
      160,
      beast.skin ?? 'classic'
    );
  }, [template, beast.evolution, beast.skin]);

  if (!template) return null;

  const evoDef =
    template.evolutions.find((e) => e.stage === beast.evolution) ??
    template.evolutions[0];
  const rarityStyle = RARITY_COLORS[template.rarity];
  const starDisplay =
    beast.stars <= 5
      ? '★'.repeat(beast.stars)
      : `✦${beast.stars}星`;

  return (
    <button
      type="button"
      className={`beast-card rarity-${template.rarity} ${selected ? 'selected' : ''} ${
        fodderSelected ? 'fodder-selected' : ''
      }`}
      onClick={onClick}
      data-testid={testId}
    >
      <div className="beast-card-media">
        {portraitUrl ? (
          <img
            src={portraitUrl}
            alt={evoDef?.name ?? template.name}
            className="beast-card-img"
            loading="lazy"
          />
        ) : (
          <Sparkles size={28} color={rarityStyle.color} />
        )}

        <span
          className="beast-card-rarity-seal"
          style={{ background: rarityStyle.bg }}
        >
          {template.rarity}
        </span>

        <span className="beast-card-faction-badge">
          {FACTION_LABELS[template.faction]}
        </span>

        <span className="beast-card-evo-pill">
          {EVO_STAGE_LABELS[beast.evolution] ?? '初生'}
          {beast.skin && beast.skin !== 'classic'
            ? `·${SKIN_LABELS[beast.skin]}`
            : ''}
        </span>

        {beast.locked && (
          <span className="beast-card-lock-badge" title="已锁定">
            <Lock size={9} />
          </span>
        )}
      </div>

      <div className="beast-card-body">
        <div className="beast-card-name-row">
          <span className="beast-card-name">
            {evoDef?.name ?? template.name}
          </span>
          <span className="beast-card-lv">Lv.{beast.level}</span>
        </div>

        <div className="beast-card-stars" aria-label={`${beast.stars}星`}>
          <span>{starDisplay}</span>
          {deployed && <span className="beast-card-deployed-tag">上阵</span>}
        </div>

        {!compact && (
          <div className="beast-card-power">
            <span style={{ display: 'inline-flex', alignItems: 'center', gap: 2 }}>
              <Shield size={9} color="var(--ink-gold)" />
              {formatPower(stats.power)}
            </span>
            {beast.devourCount > 0 && (
              <span style={{ color: '#ff8a7a', fontSize: 9 }}>
                +{beast.devourBonusPct}%
              </span>
            )}
          </div>
        )}
      </div>
    </button>
  );
};
