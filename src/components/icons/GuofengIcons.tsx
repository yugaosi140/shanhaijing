import React, { useId } from 'react';
import type {
  BeastRole,
  Faction,
  FormationStanceId,
  RuneSetId,
  RuneSlot,
} from '../../types/game';

export interface GuofengIconProps {
  size?: number;
  className?: string;
  active?: boolean;
  color?: string;
}

const INK_STROKE = '#1a110b';

function useSvgUid(prefix = 'gf'): string {
  const raw = useId();
  return `${prefix}-${raw.replace(/:/g, '')}`;
}

function mixHighlight(color: string | undefined, fallback: string): string {
  return color ?? fallback;
}

function GoldGrad({ id, tint }: { id: string; tint?: string }) {
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor={tint ?? '#fff3c4'} />
      <stop offset="32%" stopColor={tint ?? '#ffe19c'} />
      <stop offset="72%" stopColor="#d89b38" />
      <stop offset="100%" stopColor="#945d18" />
    </linearGradient>
  );
}

function BronzeGrad({ id, active, tint }: { id: string; active?: boolean; tint?: string }) {
  if (active) {
    return <GoldGrad id={id} tint={tint} />;
  }
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor={tint ?? '#cfb88e'} />
      <stop offset="35%" stopColor={tint ?? '#b59e78'} />
      <stop offset="75%" stopColor="#7a623f" />
      <stop offset="100%" stopColor="#4f3c21" />
    </linearGradient>
  );
}

function JadeGrad({ id, tint }: { id: string; tint?: string }) {
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor="#c4fff0" />
      <stop offset="35%" stopColor={tint ?? '#6ce3c4'} />
      <stop offset="75%" stopColor="#2ca17f" />
      <stop offset="100%" stopColor="#165e49" />
    </linearGradient>
  );
}

function CrimsonGrad({ id, tint }: { id: string; tint?: string }) {
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor="#ffb3a7" />
      <stop offset="35%" stopColor={tint ?? '#ff7a68'} />
      <stop offset="75%" stopColor="#cc3329" />
      <stop offset="100%" stopColor="#7d1610" />
    </linearGradient>
  );
}

function AzureGrad({ id, tint }: { id: string; tint?: string }) {
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor="#caf3ff" />
      <stop offset="38%" stopColor={tint ?? '#5cd2f5'} />
      <stop offset="78%" stopColor="#2679b5" />
      <stop offset="100%" stopColor="#13426e" />
    </linearGradient>
  );
}

function VioletGrad({ id, tint }: { id: string; tint?: string }) {
  return (
    <linearGradient id={id} x1="15%" y1="5%" x2="85%" y2="95%">
      <stop offset="0%" stopColor="#eed4ff" />
      <stop offset="38%" stopColor={tint ?? '#b876ff'} />
      <stop offset="78%" stopColor="#7b38c9" />
      <stop offset="100%" stopColor="#45197a" />
    </linearGradient>
  );
}

function SvgShell({
  size = 20,
  className,
  children,
}: {
  size?: number;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden="true"
    >
      {children}
    </svg>
  );
}

/* ============================================================================
 * 1. 货币与资源（6 个）
 * ============================================================================ */

export const SpiritStoneIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('stone');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <AzureGrad id={`${uid}-az`} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
        <GoldGrad id={`${uid}-gd`} />
        <radialGradient id={`${uid}-core`} cx="50%" cy="42%" r="45%">
          <stop offset="0%" stopColor="#ffffff" stopOpacity="0.95" />
          <stop offset="55%" stopColor="#7ae7ff" stopOpacity="0.7" />
          <stop offset="100%" stopColor="#1f7ca8" stopOpacity="0" />
        </radialGradient>
      </defs>
      {/* Aura */}
      {active && <circle cx="16" cy="15" r="11" fill={`url(#${uid}-core)`} opacity="0.55" />}
      {/* Main hexagonal crystal */}
      <polygon
        points="16,3 24.5,9.5 23,22 16,28.5 9,22 7.5,9.5"
        fill={`url(#${uid}-az)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      {/* Left/Right bevel facets */}
      <polygon points="16,3 12,10.5 12,20.5 16,28.5 9,22 7.5,9.5" fill={`url(#${uid}-jd)`} opacity="0.6" />
      <polygon points="16,3 20,10.5 20,20.5 16,28.5 23,22 24.5,9.5" fill="#0e3c5c" opacity="0.35" />
      {/* Center luminous facet */}
      <polygon
        points="16,6.8 20,11.5 18.8,20.2 16,24.2 13.2,20.2 12,11.5"
        fill={`url(#${uid}-core)`}
        stroke="#dcfaff"
        strokeOpacity="0.75"
        strokeWidth="0.8"
      />
      {/* Golden base collar */}
      <path
        d="M8.5 21.5L16 25.2L23.5 21.5L21 25.5L16 29L11 25.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.1"
        strokeLinejoin="round"
      />
      <circle cx="25.5" cy="7" r="1.2" fill="#ffe19c" />
      <circle cx="6.2" cy="18.5" r="0.9" fill="#9cf4ff" />
    </SvgShell>
  );
};

export const ImmortalJadeIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('jade');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      {/* Silk suspension cord */}
      <path
        d="M16 2.5V6.5"
        stroke={`url(#${uid}-cr)`}
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <circle cx="16" cy="5.8" r="2.2" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
      {/* Jade Bi-Disc */}
      <circle
        cx="16"
        cy="17"
        r="10.5"
        fill={`url(#${uid}-jd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      {/* Carved cloud rim */}
      <circle
        cx="16"
        cy="17"
        r="8.2"
        stroke="#c9fff1"
        strokeOpacity={active ? 0.68 : 0.35}
        strokeWidth="0.9"
        strokeDasharray="3.2 2"
      />
      {/* Center aperture with golden bevel */}
      <circle
        cx="16"
        cy="17"
        r="3.8"
        fill="#120d0a"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.5"
      />
      {/* Specular gleam */}
      <path
        d="M9.5 12.2A7.8 7.8 0 0 1 18.2 9.2"
        stroke="#e6fff8"
        strokeOpacity="0.85"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
      {/* Bottom crimson tassel */}
      <path
        d="M14.2 27.2L13 30.2M16 27.5V30.5M17.8 27.2L19 30.2"
        stroke={`url(#${uid}-cr)`}
        strokeWidth="1.3"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const BeastEggIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('egg');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
        <radialGradient id={`${uid}-shell`} cx="38%" cy="30%" r="70%">
          <stop offset="0%" stopColor="#fff2cf" />
          <stop offset="35%" stopColor="#d9b16e" />
          <stop offset="75%" stopColor="#854b2c" />
          <stop offset="100%" stopColor="#3a1c14" />
        </radialGradient>
      </defs>
      {/* Golden nest base */}
      <path
        d="M6.5 23.5C8 27.5 11.8 29 16 29C20.2 29 24 27.5 25.5 23.5C22.5 25.2 19.3 25.8 16 25.8C12.7 25.8 9.5 25.2 6.5 23.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      {/* Mythic egg body */}
      <path
        d="M16 3.5C11.2 3.5 7.5 11 7.5 18C7.5 23.2 11 26.2 16 26.2C21 26.2 24.5 23.2 24.5 18C24.5 11 20.8 3.5 16 3.5Z"
        fill={`url(#${uid}-shell)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      {/* Glowing dragon-scale runes */}
      <path
        d="M11 13.5L13.5 16L11.5 19.5M21 13L18.5 16L20.5 19.5"
        stroke={active ? '#ffe19c' : '#b59e78'}
        strokeWidth="1.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      {/* Center glowing core gem */}
      <polygon
        points="16,11.5 18.6,15.8 16,20.2 13.4,15.8"
        fill={`url(#${uid}-cr)`}
        stroke="#ffe19c"
        strokeWidth="0.9"
      />
      <path
        d="M12.2 7.5C13 6 14.3 5.2 15.6 5.1"
        stroke="#fff8e0"
        strokeOpacity="0.85"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const ExpPillIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('pill');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
        <radialGradient id={`${uid}-orb`} cx="35%" cy="32%" r="68%">
          <stop offset="0%" stopColor="#fffbe0" />
          <stop offset="30%" stopColor={color ?? '#ffe19c'} />
          <stop offset="72%" stopColor="#d17b24" />
          <stop offset="100%" stopColor="#7a3210" />
        </radialGradient>
      </defs>
      {/* Swirling qi rings */}
      <path
        d="M6 19.5C4.2 14.5 7 8 13 6.2M26 12.5C27.8 17.5 25 24 19 25.8"
        stroke={`url(#${uid}-jd)`}
        strokeWidth="1.5"
        strokeLinecap="round"
        opacity={active ? 0.95 : 0.6}
      />
      {/* Elixir pill sphere */}
      <circle
        cx="16"
        cy="16"
        r="8.8"
        fill={`url(#${uid}-orb)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      {/* Inner seal halo */}
      <circle
        cx="16"
        cy="16"
        r="5.6"
        stroke="#fff3c4"
        strokeOpacity="0.65"
        strokeWidth="0.85"
        strokeDasharray="2.5 1.8"
      />
      {/* Qi swirl glyph */}
      <path
        d="M16 11.8C18.2 11.8 19.5 13.3 19.5 15.2C19.5 17.5 16 18.2 16 20.2M13.2 15.5C13.2 13.8 14.5 12.5 16 12.5"
        stroke="#7a2c0c"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
      <circle cx="12.8" cy="11.8" r="1.4" fill="#ffffff" opacity="0.8" />
      <circle cx="25.5" cy="8.5" r="1.1" fill={`url(#${uid}-gd)`} />
    </SvgShell>
  );
};

export const ArenaMedalIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('medal');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
        <BronzeGrad id={`${uid}-br`} active={active} />
      </defs>
      {/* Top crimson ribbon */}
      <path
        d="M10 3H22L20 9.5H12L10 3Z"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      {/* Crossed halberd tips behind */}
      <path
        d="M6.5 9L25.5 27.5M25.5 9L6.5 27.5"
        stroke={`url(#${uid}-br)`}
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      {/* Octagonal war medallion */}
      <polygon
        points="16,7.5 22.8,10.3 25.5,17 22.8,23.8 16,26.5 9.2,23.8 6.5,17 9.2,10.3"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <circle
        cx="16"
        cy="17"
        r="6.2"
        fill="#3a2010"
        stroke="#ffe8aa"
        strokeOpacity="0.7"
        strokeWidth="0.9"
      />
      {/* Beast fang emblem */}
      <path
        d="M16 12.2L19.5 17L16 21.8L12.5 17Z"
        fill={`url(#${uid}-cr)`}
        stroke="#ffe19c"
        strokeWidth="0.85"
      />
    </SvgShell>
  );
};

export const SectContribIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('sect');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      {/* Hanging loop */}
      <circle cx="16" cy="4.5" r="2" stroke={`url(#${uid}-gd)`} strokeWidth="1.4" />
      {/* Notched sect command plaque */}
      <path
        d="M9.5 7.5L13 6H19L22.5 7.5L23.5 10.5V22L20 26.5H12L8.5 22V10.5L9.5 7.5Z"
        fill={`url(#${uid}-jd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      {/* Gilded frame */}
      <path
        d="M11 9.2L13.5 8H18.5L21 9.2V21.2L18.8 24.4H13.2L11 21.2V9.2Z"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.15"
        strokeLinejoin="round"
      />
      {/* Engraved seal script lines */}
      <path
        d="M16 11.2V21.2M13 13.8H19M13.5 17.8H18.5"
        stroke={active ? '#fff3c4' : '#b59e78'}
        strokeWidth="1.3"
        strokeLinecap="round"
      />
      {/* Gold tassel */}
      <path
        d="M14.5 26.8L13.8 30M16 26.8V30.3M17.5 26.8L18.2 30"
        stroke={`url(#${uid}-cr)`}
        strokeWidth="1.2"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

/* ============================================================================
 * 2. 底部 6 导航（支持 active 鎏金点亮与未激活青铜古纹双态）
 * ============================================================================ */

export const NavHomeIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navhome');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <CrimsonGrad id={`${uid}-roof`} />
        <GoldGrad id={`${uid}-glow`} />
      </defs>
      {active && <circle cx="16" cy="17" r="11" fill="#ffe19c" opacity="0.14" />}
      {/* Cloud base */}
      <path
        d="M4.5 25.5C6.5 23.8 9.2 24 11 25.5H21C22.8 24 25.5 23.8 27.5 25.5"
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      {/* Upper upturned pagoda roof */}
      <path
        d="M4 14.5C9.5 12.2 13 8.5 16 5C19 8.5 22.5 12.2 28 14.5C25.8 15.2 23.5 15.3 21.5 15H10.5C8.5 15.3 6.2 15.2 4 14.5Z"
        fill={active ? `url(#${uid}-roof)` : `url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      {/* Roof ridge pearl */}
      <circle cx="16" cy="4.8" r="1.7" fill={`url(#${uid}-main)`} stroke={INK_STROKE} strokeWidth="1" />
      {/* Pavilion body & pillars */}
      <rect
        x="8.5"
        y="15"
        width="15"
        height="9.5"
        rx="1"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.25"
      />
      {/* Glowing sanctuary doorway */}
      <path
        d="M13.3 24.5V18.8C13.3 17.3 14.5 16.3 16 16.3C17.5 16.3 18.7 17.3 18.7 18.8V24.5Z"
        fill={active ? `url(#${uid}-glow)` : '#2a1f16'}
        stroke={INK_STROKE}
        strokeWidth="1.1"
      />
      <path d="M10.8 17.5V22.5M21.2 17.5V22.5" stroke={INK_STROKE} strokeWidth="1.1" strokeLinecap="round" />
    </SvgShell>
  );
};

export const NavSummonIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navsum');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
      </defs>
      {active && <circle cx="16" cy="16" r="12" fill="#6ce3c4" opacity="0.14" />}
      {/* Outer summoning ring */}
      <circle
        cx="16"
        cy="16"
        r="11.5"
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.6"
      />
      <circle
        cx="16"
        cy="16"
        r="8.8"
        stroke={`url(#${uid}-main)`}
        strokeOpacity={active ? 0.85 : 0.45}
        strokeWidth="0.9"
        strokeDasharray="2.5 2"
      />
      {/* Interlocking ritual hexagram */}
      <polygon
        points="16,5.5 25,21 7,21"
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.25"
        strokeLinejoin="round"
        fill="none"
      />
      <polygon
        points="16,26.5 25,11 7,11"
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.25"
        strokeLinejoin="round"
        fill="none"
      />
      {/* Central spirit core */}
      <polygon
        points="16,11.2 19.6,16 16,20.8 12.4,16"
        fill={active ? `url(#${uid}-jd)` : `url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.1"
      />
      <circle cx="16" cy="16" r="1.4" fill={active ? '#ffffff' : '#dfd0b2'} />
    </SvgShell>
  );
};

export const NavBeastsIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navbeast');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      {active && <circle cx="16" cy="16" r="11" fill="#ffe19c" opacity="0.13" />}
      {/* Sweeping dragon horns */}
      <path
        d="M11 10.5C8.5 7 7.5 4.5 9.5 3.2C11.2 5.2 12.8 7.5 13.8 9.2M21 10.5C23.5 7 24.5 4.5 22.5 3.2C20.8 5.2 19.2 7.5 18.2 9.2"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      {/* Regal dragon/qilin crest head */}
      <path
        d="M7 13L10.5 9.5L16 8L21.5 9.5L25 13L23.5 19.5L19.5 24.5L16 28L12.5 24.5L8.5 19.5Z"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      {/* Cheek whiskers / mane ridges */}
      <path
        d="M7.5 15.5L4.5 17.5M24.5 15.5L27.5 17.5M12 20.5L16 22.8L20 20.5"
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinecap="round"
      />
      {/* Fierce eyes */}
      <path
        d="M10.5 15L14 16.5L11.2 17.5Z"
        fill={active ? `url(#${uid}-cr)` : '#2b1e15'}
      />
      <path
        d="M21.5 15L18 16.5L20.8 17.5Z"
        fill={active ? `url(#${uid}-cr)` : '#2b1e15'}
      />
      {/* Forehead pearl */}
      <polygon
        points="16,10.5 17.8,13 16,15.5 14.2,13"
        fill={active ? '#fff3c4' : '#594429'}
        stroke={INK_STROKE}
        strokeWidth="0.9"
      />
    </SvgShell>
  );
};

export const NavFormationIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navform');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <AzureGrad id={`${uid}-az`} />
      </defs>
      {/* Bagua octagon frame */}
      <polygon
        points="16,3.5 24.8,7.2 28.5,16 24.8,24.8 16,28.5 7.2,24.8 3.5,16 7.2,7.2"
        fill="none"
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      {/* Inner compass circle */}
      <circle
        cx="16"
        cy="16"
        r="7.8"
        fill={active ? 'rgba(230,194,120,0.12)' : 'none'}
        stroke={`url(#${uid}-main)`}
        strokeWidth="1.2"
      />
      {/* Formation grid lines */}
      <path
        d="M16 5.5V26.5M5.5 16H26.5"
        stroke={`url(#${uid}-main)`}
        strokeOpacity="0.65"
        strokeWidth="1"
      />
      {/* 4 directional nodes */}
      <circle cx="16" cy="8.2" r="1.6" fill={`url(#${uid}-main)`} />
      <circle cx="16" cy="23.8" r="1.6" fill={`url(#${uid}-main)`} />
      <circle cx="8.2" cy="16" r="1.6" fill={`url(#${uid}-main)`} />
      <circle cx="23.8" cy="16" r="1.6" fill={`url(#${uid}-main)`} />
      {/* Center command diamond */}
      <polygon
        points="16,11.5 20.5,16 16,20.5 11.5,16"
        fill={active ? `url(#${uid}-az)` : `url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.1"
      />
    </SvgShell>
  );
};

export const NavDungeonIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navdung');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      {/* Crossed ancient war blades */}
      <path
        d="M7 25L23.5 6.5L26 5.5L24.5 8.5L9.5 26.5Z"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      <path
        d="M25 25L8.5 6.5L6 5.5L7.5 8.5L22.5 26.5Z"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        strokeLinejoin="round"
      />
      {/* Guards */}
      <path
        d="M6.5 21.5L10.5 25.5M25.5 21.5L21.5 25.5"
        stroke={`url(#${uid}-main)`}
        strokeWidth="2"
        strokeLinecap="round"
      />
      {/* Central war seal crest */}
      <polygon
        points="16,10.5 20.5,16 16,21.5 11.5,16"
        fill={active ? `url(#${uid}-cr)` : `url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
      />
      <circle cx="16" cy="16" r="1.5" fill={active ? '#ffe19c' : '#2b1e14'} />
    </SvgShell>
  );
};

export const NavCodexIcon: React.FC<GuofengIconProps> = ({
  size = 24,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('navcodex');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-main`} active={active} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
      </defs>
      {/* Scroll body */}
      <rect
        x="6.5"
        y="6"
        width="19"
        height="20"
        rx="2"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      {/* Top & bottom scroll rollers */}
      <rect
        x="4"
        y="4.5"
        width="24"
        height="3.5"
        rx="1.75"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
      />
      <rect
        x="4"
        y="24"
        width="24"
        height="3.5"
        rx="1.75"
        fill={`url(#${uid}-main)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
      />
      {/* Inner parchment panel */}
      <rect
        x="9.5"
        y="10"
        width="13"
        height="12"
        rx="1"
        fill={active ? '#2b1c12' : '#241b14'}
        stroke={INK_STROKE}
        strokeWidth="0.9"
      />
      {/* Mountain & Sun engraving inside codex */}
      <circle cx="19" cy="13" r="1.5" fill={active ? '#ffe19c' : '#8a7350'} />
      <path
        d="M10.5 20.5L14.2 14.8L17 18.2L19 16L21.5 20.5Z"
        fill={active ? `url(#${uid}-jd)` : '#6e583a'}
      />
    </SvgShell>
  );
};

/* ============================================================================
 * 3. 阵营与定位组合组件
 * ============================================================================ */

export interface FactionCrestIconProps extends GuofengIconProps {
  faction: Faction;
}

export const FactionCrestIcon: React.FC<FactionCrestIconProps> = ({
  faction,
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`fac-${faction}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <AzureGrad id={`${uid}-az`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <VioletGrad id={`${uid}-vi`} tint={color} />
      </defs>

      {faction === 'sihai' && (
        /* 四海：浪涛神螺 */
        <g opacity={active ? 1 : 0.72}>
          <path
            d="M4.5 23.5C7 20 10.5 20 13 22.5C15.5 24.8 18.8 24.5 21.5 22C23.8 20 26.2 20.5 27.5 23"
            stroke={`url(#${uid}-az)`}
            strokeWidth="2"
            strokeLinecap="round"
          />
          <path
            d="M16 4C21.5 4.8 25 9.2 24.2 14.5C23.5 18.8 19.5 21.5 15.8 21.5C11.5 21.5 8 18.5 8 14.2C8 9.2 11.5 4.5 16 4Z"
            fill={`url(#${uid}-az)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
          />
          <path
            d="M16 8.5C18.8 8.5 20.5 10.8 20 13.5C19.5 16 17 17.5 14.8 17C12.8 16.5 11.8 14.5 12.5 12.5C13.2 10.8 15 10.2 16.4 11.2"
            stroke="#e0fbff"
            strokeWidth="1.25"
            strokeLinecap="round"
          />
          <circle cx="15.8" cy="13.5" r="1.4" fill="#ffe19c" />
        </g>
      )}

      {faction === 'bahuang' && (
        /* 八荒：虎首战矛 */
        <g opacity={active ? 1 : 0.72}>
          {/* Battle spear shaft & tip */}
          <path
            d="M16 2.5L19 9L16 12L13 9Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.2"
          />
          <path d="M16 11V29" stroke={`url(#${uid}-gd)`} strokeWidth="2.2" strokeLinecap="round" />
          {/* Fierce tiger head shield */}
          <path
            d="M7 11.5L10.5 9L16 11L21.5 9L25 11.5L23.2 19.5L16 24.5L8.8 19.5Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Stripes & fangs */}
          <path
            d="M11 14L14 15.8M21 14L18 15.8M13 20.5L14.5 18L16 20L17.5 18L19 20.5"
            stroke="#ffe19c"
            strokeWidth="1.15"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </g>
      )}

      {faction === 'jiuzhou' && (
        /* 九州：九州金鼎 */
        <g opacity={active ? 1 : 0.72}>
          {/* Rising golden flame */}
          <path
            d="M16 3C18 5.8 18.8 7.8 16 10.2C13.2 7.8 14 5.8 16 3Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="0.9"
          />
          {/* Cauldron ears */}
          <path
            d="M7.5 11.5C6.2 9.5 7.5 7.5 9.8 8.5M24.5 11.5C25.8 9.5 24.5 7.5 22.2 8.5"
            stroke={`url(#${uid}-gd)`}
            strokeWidth="1.8"
            strokeLinecap="round"
          />
          {/* Ding body */}
          <path
            d="M7.5 11.5H24.5L23 20C22.4 22.5 19.5 24 16 24C12.5 24 9.6 22.5 9 20Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Three legs */}
          <path
            d="M10.5 23L9 28.5M16 24V29M21.5 23L23 28.5"
            stroke={`url(#${uid}-gd)`}
            strokeWidth="2.2"
            strokeLinecap="round"
          />
          <path d="M10.5 15.5H21.5M12 18.5H20" stroke="#7a4710" strokeWidth="1.1" strokeLinecap="round" />
        </g>
      )}

      {faction === 'taigu' && (
        /* 太古：太古太阳神鸟 */
        <g opacity={active ? 1 : 0.72}>
          <circle cx="16" cy="16" r="10.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.2" strokeDasharray="3 2" />
          <circle cx="16" cy="16" r="6" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.1" />
          {/* Spread Golden Crow wings */}
          <path
            d="M16 7.5L18.2 12L27.5 10.5L22.5 16L26.5 21.5L18.5 19.5L16 25.5L13.5 19.5L5.5 21.5L9.5 16L4.5 10.5L13.8 12Z"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.2"
            strokeLinejoin="round"
          />
          <circle cx="16" cy="16" r="2.3" fill="#fff3c4" />
        </g>
      )}

      {faction === 'hundun' && (
        /* 混沌：鸿蒙太极漩涡 */
        <g opacity={active ? 1 : 0.72}>
          <circle cx="16" cy="16" r="11.2" fill="#211036" stroke={`url(#${uid}-vi)`} strokeWidth="1.6" />
          <path
            d="M16 5C22 5 26.5 9.8 26.5 16C26.5 19.5 24 22 20.5 22C17.2 22 15.5 19 16 16C16.5 13 14.8 10 11.5 10C8 10 5.5 12.5 5.5 16C5.5 22 10 27 16 27"
            fill={`url(#${uid}-vi)`}
            stroke={INK_STROKE}
            strokeWidth="1.1"
          />
          <circle cx="16" cy="10.5" r="2" fill="#ffe19c" />
          <circle cx="16" cy="21.5" r="2" fill="#1a0d2e" stroke="#e4bfff" strokeWidth="0.9" />
          <path d="M4.5 8.5L7 6M25 26L27.5 23.5" stroke="#e8c8ff" strokeWidth="1.2" strokeLinecap="round" />
        </g>
      )}
    </SvgShell>
  );
};

export interface RoleEmblemIconProps extends GuofengIconProps {
  role: BeastRole;
}

export const RoleEmblemIcon: React.FC<RoleEmblemIconProps> = ({
  role,
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`role-${role}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <AzureGrad id={`${uid}-az`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <VioletGrad id={`${uid}-vi`} tint={color} />
        <JadeGrad id={`${uid}-jd`} tint={color} />
      </defs>

      {role === 'tank' && (
        /* 玄武重盾 */
        <g opacity={active ? 1 : 0.72}>
          <path
            d="M6.5 6.5L16 3.5L25.5 6.5V15.5C25.5 22 21.5 26.5 16 29C10.5 26.5 6.5 22 6.5 15.5Z"
            fill={`url(#${uid}-az)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <path
            d="M9.5 8.8L16 6.8L22.5 8.8V15.2C22.5 19.8 19.6 23.2 16 25.2C12.4 23.2 9.5 19.8 9.5 15.2Z"
            fill="none"
            stroke={`url(#${uid}-gd)`}
            strokeWidth="1.2"
          />
          {/* Xuanwu tortoise ridge */}
          <polygon points="16,10.5 19.5,14.5 16,20.5 12.5,14.5" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
        </g>
      )}

      {role === 'warrior' && (
        /* 破军双刃/战戟 */
        <g opacity={active ? 1 : 0.72}>
          <path
            d="M5.5 25.5L21 8.5L26 5L23.5 10.5L8 27Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.25"
            strokeLinejoin="round"
          />
          <path
            d="M26.5 25.5L11 8.5L6 5L8.5 10.5L24 27Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.25"
            strokeLinejoin="round"
          />
          <path d="M5.5 21.5L9.5 25.5M26.5 21.5L22.5 25.5" stroke={`url(#${uid}-gd)`} strokeWidth="2" strokeLinecap="round" />
        </g>
      )}

      {role === 'mage' && (
        /* 焚天火印/法杖 */
        <g opacity={active ? 1 : 0.72}>
          <path
            d="M16 3C19.5 7 22 10 21 14C22.5 12.8 23.5 11.2 23.5 11.2C25 15 24 21 19 23.5H13C8 21 7 15 8.5 11.2C9.5 12.5 10.5 13.5 11 14C10 10 12.5 7 16 3Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
          <circle cx="16" cy="17.5" r="3.4" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
          <path d="M16 23.5V29M11.5 26.5H20.5" stroke={`url(#${uid}-gd)`} strokeWidth="2" strokeLinecap="round" />
        </g>
      )}

      {role === 'assassin' && (
        /* 幽影玄匕 */
        <g opacity={active ? 1 : 0.72}>
          <path
            d="M24.5 4.5C21 11 16.5 16.5 10.5 21.5L7.5 25.5L11.5 22.5C16.5 18 22 13 24.5 4.5Z"
            fill={`url(#${uid}-vi)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
          <path
            d="M7.5 6.5C12.5 9.5 17 14 21.5 20.5L24.5 24.5L20 21.5C15 17 10.5 12.5 7.5 6.5Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.2"
            strokeLinejoin="round"
          />
          <circle cx="16" cy="16" r="2.2" fill="#ffe19c" stroke={INK_STROKE} strokeWidth="1" />
        </g>
      )}

      {role === 'support' && (
        /* 灵草玉瓶 */
        <g opacity={active ? 1 : 0.72}>
          {/* Sprouting spirit herb */}
          <path
            d="M16 11V4.5M16 8.5C13 6.5 10.5 7 10 9.5C12.5 10 14.5 9.5 16 8.5ZM16 7.5C19 5.5 21.5 6 22 8.5C19.5 9 17.5 8.5 16 7.5Z"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.1"
            strokeLinejoin="round"
          />
          {/* Jade nectar gourd vase */}
          <path
            d="M13 11.5H19L18 14.5C21.5 16.2 23 19.5 22 23C21 26.5 18.8 28 16 28C13.2 28 11 26.5 10 23C9 19.5 10.5 16.2 14 14.5Z"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <path d="M13 19.5H19M16 16.5V22.5" stroke="#ffffff" strokeWidth="1.5" strokeLinecap="round" />
        </g>
      )}
    </SvgShell>
  );
};

/* ============================================================================
 * 4. 8 大太古法宝专属图标组件 ArtifactIcon
 * ============================================================================ */

export interface ArtifactIconProps extends GuofengIconProps {
  artifactId: string;
}

export const ArtifactIcon: React.FC<ArtifactIconProps> = ({
  artifactId,
  size = 24,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`art-${artifactId}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <AzureGrad id={`${uid}-az`} tint={color} />
        <VioletGrad id={`${uid}-vi`} tint={color} />
      </defs>

      {artifactId === 'donghuangzhong' && (
        /* 东皇钟 */
        <g opacity={active ? 1 : 0.7}>
          {/* Dragon loop crown */}
          <path d="M12 6.5C12 4 20 4 20 6.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.2" strokeLinecap="round" />
          {/* Bell body */}
          <path
            d="M11 7.5H21L23.5 19.5L26 23.5H6L8.5 19.5Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Sun-moon rings */}
          <path d="M10.5 13H21.5M9.5 18H22.5" stroke="#7d4a11" strokeWidth="1.15" />
          <circle cx="16" cy="15.5" r="2" fill={`url(#${uid}-cr)`} stroke="#fff3c4" strokeWidth="0.7" />
          {/* Clapper & soundwaves */}
          <circle cx="16" cy="25.5" r="2" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
          <path
            d="M4 16C3 19.5 3.8 23.5 5.8 25.5M28 16C29 19.5 28.2 23.5 26.2 25.5"
            stroke="#ffe19c"
            strokeWidth="1.2"
            strokeLinecap="round"
          />
        </g>
      )}

      {artifactId === 'xuanyuanjian' && (
        /* 轩辕剑 */
        <g opacity={active ? 1 : 0.7}>
          {/* Celestial blade */}
          <path
            d="M16 2.5L19.2 7.5L18.5 20.5H13.5L12.8 7.5Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
          <path d="M16 5.5V19" stroke="#fff9df" strokeWidth="1.1" strokeLinecap="round" />
          {/* Dragon-wing crossguard */}
          <path
            d="M7.5 18.5L12 20.5H20L24.5 18.5L21.5 22.5H10.5Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.2"
            strokeLinejoin="round"
          />
          {/* Hilt & pommel */}
          <rect x="14.6" y="22.5" width="2.8" height="4.5" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
          <circle cx="16" cy="28.3" r="1.8" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
        </g>
      )}

      {artifactId === 'lianyaohu' && (
        /* 炼妖壶 */
        <g opacity={active ? 1 : 0.7}>
          {/* Demon wisp */}
          <path
            d="M16 3C18.5 4.5 19 7 16 8.5"
            stroke={`url(#${uid}-vi)`}
            strokeWidth="1.5"
            strokeLinecap="round"
          />
          {/* Gourd upper bulb & lower bulb */}
          <path
            d="M13 8.5H19L18 11.5C20.5 12.5 21 15 19.2 17C23.5 18.5 24.5 23.5 22 26.8C20 28.5 18 29 16 29C14 29 12 28.5 10 26.8C7.5 23.5 8.5 18.5 12.8 17C11 15 11.5 12.5 14 11.5Z"
            fill={`url(#${uid}-vi)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Golden waist seal band */}
          <rect x="11.5" y="16" width="9" height="2.4" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="0.9" />
          <circle cx="16" cy="23" r="2.2" fill="#ffe19c" opacity="0.85" />
        </g>
      )}

      {artifactId === 'nuwashi' && (
        /* 女娲五彩石 */
        <g opacity={active ? 1 : 0.7}>
          <circle cx="16" cy="16" r="11" stroke={`url(#${uid}-gd)`} strokeWidth="1.1" strokeDasharray="2.8 2" />
          {/* Five-colored celestial gem */}
          <polygon
            points="16,4.5 25,11 22.5,23.5 16,27.5 9.5,23.5 7,11"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <polygon points="16,4.5 25,11 16,15" fill={`url(#${uid}-cr)`} opacity="0.85" />
          <polygon points="16,4.5 7,11 16,15" fill={`url(#${uid}-gd)`} opacity="0.85" />
          <polygon points="7,11 9.5,23.5 16,15" fill={`url(#${uid}-az)`} opacity="0.85" />
          <polygon points="25,11 22.5,23.5 16,15" fill={`url(#${uid}-vi)`} opacity="0.8" />
          <polygon points="16,10.5 19.5,15.5 16,20.5 12.5,15.5" fill="#fff7dc" opacity="0.85" />
        </g>
      )}

      {artifactId === 'pangufu' && (
        /* 盘古开天斧 */
        <g opacity={active ? 1 : 0.7}>
          {/* Haft */}
          <path d="M16 4V29" stroke={`url(#${uid}-gd)`} strokeWidth="2.6" strokeLinecap="round" />
          {/* Twin colossal axe blades */}
          <path
            d="M14.5 7.5C9.5 6 5.5 8.5 4.5 14C5.5 19.5 9.5 22 14.5 20.5Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <path
            d="M17.5 7.5C22.5 6 26.5 8.5 27.5 14C26.5 19.5 22.5 22 17.5 20.5Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Rune cracks & edge gleam */}
          <path d="M7.5 11.5L11 14L8 16.5M24.5 11.5L21 14L24 16.5" stroke="#ffe19c" strokeWidth="1.15" strokeLinecap="round" />
          <circle cx="16" cy="14" r="2.5" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
        </g>
      )}

      {artifactId === 'fuxiqin' && (
        /* 伏羲古琴 */
        <g opacity={active ? 1 : 0.7}>
          {/* Guqin body diagonal */}
          <path
            d="M22.5 4.5C25 4.5 27 6.5 26.5 9L11.5 26.5C9.5 28 6.5 27 5.5 24.5C4.5 22.5 5.5 20 7 18.5L20 5.5C20.8 4.8 21.6 4.5 22.5 4.5Z"
            fill={`url(#${uid}-az)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Strings */}
          <path
            d="M21 7.5L8.5 21.5M23 9.2L10.5 23.2"
            stroke="#ffe19c"
            strokeWidth="0.95"
            strokeLinecap="round"
          />
          {/* Harmonic soundwaves */}
          <path
            d="M7 9.5C8.5 7.5 11 6.5 13 6.5M19 25.5C21.5 25 24 23.5 25.5 21.5"
            stroke={`url(#${uid}-gd)`}
            strokeWidth="1.35"
            strokeLinecap="round"
          />
        </g>
      )}

      {artifactId === 'shennongding' && (
        /* 神农三足鼎 */
        <g opacity={active ? 1 : 0.7}>
          {/* Herbal emerald steam */}
          <path
            d="M13 8.5C12.5 6 14.5 4.8 14.2 3M19 8.5C19.5 6 17.5 4.8 17.8 3"
            stroke={`url(#${uid}-jd)`}
            strokeWidth="1.4"
            strokeLinecap="round"
          />
          {/* Upright ears */}
          <path d="M8.5 11.5V8.5C8.5 7.5 10.5 7.5 10.5 9V11.5M21.5 11.5V9C21.5 7.5 23.5 7.5 23.5 8.5V11.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.6" strokeLinecap="round" />
          {/* Cauldron vessel */}
          <path
            d="M7.5 11.5H24.5L23.5 19.5C22.8 22.2 19.8 23.8 16 23.8C12.2 23.8 9.2 22.2 8.5 19.5Z"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <circle cx="16" cy="17.5" r="2.2" fill={`url(#${uid}-jd)`} stroke="#ffe19c" strokeWidth="0.8" />
          <path d="M11 23L9.5 28.5M16 23.8V28.8M21 23L22.5 28.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.1" strokeLinecap="round" />
        </g>
      )}

      {artifactId === 'kunlunjing' && (
        /* 昆仑宝镜 */
        <g opacity={active ? 1 : 0.7}>
          {/* Octagonal bronze mirror bezel */}
          <polygon
            points="16,3.5 24,7 27.5,15 24,23 16,26.5 8,23 4.5,15 8,7"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          {/* Time-ripple mirror surface */}
          <circle cx="16" cy="15" r="7.5" fill={`url(#${uid}-az)`} stroke={INK_STROKE} strokeWidth="1.1" />
          <path
            d="M16 10.5A4.5 4.5 0 1 1 11.8 16.5"
            stroke="#ffffff"
            strokeWidth="1.2"
            strokeLinecap="round"
          />
          <circle cx="16" cy="15" r="1.6" fill="#ffe19c" />
          {/* Handle / stand */}
          <path d="M16 26.5V30M12 29.5H20" stroke={`url(#${uid}-gd)`} strokeWidth="1.8" strokeLinecap="round" />
        </g>
      )}

      {/* Fallback for unknown artifactId */}
      {artifactId !== 'donghuangzhong' &&
        artifactId !== 'xuanyuanjian' &&
        artifactId !== 'lianyaohu' &&
        artifactId !== 'nuwashi' &&
        artifactId !== 'pangufu' &&
        artifactId !== 'fuxiqin' &&
        artifactId !== 'shennongding' &&
        artifactId !== 'kunlunjing' && (
          <polygon
            points="16,4 26,16 16,28 6,16"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
          />
        )}
    </SvgShell>
  );
};

/* ============================================================================
 * 5. 阵法与符文
 * ============================================================================ */

export interface StanceIconProps extends GuofengIconProps {
  stanceId: FormationStanceId;
}

export const StanceIcon: React.FC<StanceIconProps> = ({
  stanceId,
  size = 22,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`stance-${stanceId}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <AzureGrad id={`${uid}-az`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <JadeGrad id={`${uid}-jd`} tint={color} />
      </defs>

      {stanceId === 'bagua' && (
        <g opacity={active ? 1 : 0.72}>
          <polygon
            points="16,3.5 24.8,7.2 28.5,16 24.8,24.8 16,28.5 7.2,24.8 3.5,16 7.2,7.2"
            fill="none"
            stroke={`url(#${uid}-az)`}
            strokeWidth="1.6"
          />
          <path
            d="M10 9.5L16 7.5L22 9.5V16C22 20.5 19.2 23.2 16 24.8C12.8 23.2 10 20.5 10 16Z"
            fill={`url(#${uid}-az)`}
            stroke={INK_STROKE}
            strokeWidth="1.25"
          />
          <circle cx="16" cy="15.5" r="2.2" fill={`url(#${uid}-gd)`} />
        </g>
      )}

      {stanceId === 'fengshi' && (
        <g opacity={active ? 1 : 0.72}>
          {/* Sharp arrowhead wedge */}
          <polygon
            points="16,3.5 26.5,24.5 16,20.5 5.5,24.5"
            fill={`url(#${uid}-cr)`}
            stroke={INK_STROKE}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <path d="M16 7V27.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.8" strokeLinecap="round" />
          <circle cx="16" cy="13.5" r="2" fill="#ffe19c" />
        </g>
      )}

      {stanceId === 'heyi' && (
        <g opacity={active ? 1 : 0.72}>
          {/* Crane wings spread */}
          <path
            d="M3.5 10.5C8.5 10.5 12.5 13.5 16 18.5C19.5 13.5 23.5 10.5 28.5 10.5L24 19.5L16 25.5L8 19.5Z"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
          <path d="M6.5 14L12.5 17.5M25.5 14L19.5 17.5" stroke="#fff3c4" strokeWidth="1.15" strokeLinecap="round" />
          <circle cx="16" cy="11" r="2.3" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
        </g>
      )}

      {stanceId === 'jiugong' && (
        <g opacity={active ? 1 : 0.72}>
          {/* Nine-palace star grid */}
          <path
            d="M6.5 6.5H25.5V25.5H6.5Z M16 6.5V25.5 M6.5 16H25.5"
            stroke={`url(#${uid}-gd)`}
            strokeWidth="1.35"
            strokeLinejoin="round"
          />
          <circle cx="6.5" cy="6.5" r="2" fill={`url(#${uid}-gd)`} />
          <circle cx="25.5" cy="6.5" r="2" fill={`url(#${uid}-gd)`} />
          <circle cx="6.5" cy="25.5" r="2" fill={`url(#${uid}-gd)`} />
          <circle cx="25.5" cy="25.5" r="2" fill={`url(#${uid}-gd)`} />
          <polygon
            points="16,11.5 20.5,16 16,20.5 11.5,16"
            fill={`url(#${uid}-jd)`}
            stroke={INK_STROKE}
            strokeWidth="1.1"
          />
        </g>
      )}
    </SvgShell>
  );
};

export interface RuneSetIconProps extends GuofengIconProps {
  setId: RuneSetId;
}

export const RuneSetIcon: React.FC<RuneSetIconProps> = ({
  setId,
  size = 22,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`rset-${setId}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <AzureGrad id={`${uid}-az`} tint={color} />
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>

      {/* Shared carved seal stone perimeter */}
      <polygon
        points="16,3 27,9.5 27,22.5 16,29 5,22.5 5,9.5"
        fill="#1e1712"
        stroke={
          setId === 'pojun'
            ? `url(#${uid}-cr)`
            : setId === 'xuanming'
              ? `url(#${uid}-az)`
              : setId === 'jifeng'
                ? `url(#${uid}-jd)`
                : `url(#${uid}-gd)`
        }
        strokeWidth="1.5"
        opacity={active ? 1 : 0.72}
      />

      {setId === 'pojun' && (
        /* 破军赤印 */
        <path
          d="M16 6.5L19.5 14L24.5 13L18.5 18.5L21 25L16 20.5L11 25L13.5 18.5L7.5 13L12.5 14Z"
          fill={`url(#${uid}-cr)`}
          stroke={INK_STROKE}
          strokeWidth="1.1"
          strokeLinejoin="round"
        />
      )}

      {setId === 'xuanming' && (
        /* 玄冥镇印 */
        <g>
          <polygon
            points="16,7.5 23,12 21,21.5 16,24.5 11,21.5 9,12"
            fill={`url(#${uid}-az)`}
            stroke={INK_STROKE}
            strokeWidth="1.1"
          />
          <path d="M16 10.5V21.5M12 15.5H20" stroke="#e4fbff" strokeWidth="1.4" strokeLinecap="round" />
        </g>
      )}

      {setId === 'jifeng' && (
        /* 疾风翎印 */
        <path
          d="M22.5 7.5C15 8.5 10.5 13 8.5 22.5C14.5 21 18.5 17 22.5 7.5ZM10.5 23.5L20 13"
          fill={`url(#${uid}-jd)`}
          stroke="#e8fff7"
          strokeWidth="1.2"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      )}

      {setId === 'niepan' && (
        /* 涅槃灵印 */
        <g>
          <path
            d="M16 7C19.5 11 21.5 14.5 19.5 19C18 21.5 16 23 16 23C16 23 14 21.5 12.5 19C10.5 14.5 12.5 11 16 7Z"
            fill={`url(#${uid}-gd)`}
            stroke={INK_STROKE}
            strokeWidth="1.1"
          />
          <path d="M9.5 20.5C12 22.5 14 23.5 16 23.5C18 23.5 20 22.5 22.5 20.5" stroke="#ffe19c" strokeWidth="1.3" strokeLinecap="round" />
        </g>
      )}
    </SvgShell>
  );
};

export interface RuneSlotIconProps extends GuofengIconProps {
  slot: RuneSlot;
}

export const RuneSlotIcon: React.FC<RuneSlotIconProps> = ({
  slot,
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid(`rslot-${slot}`);
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-br`} active={active} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>

      {slot === 'jiao' && (
        /* 角印：龙角锋刃 */
        <path
          d="M9 26C10.5 17.5 14.5 11 23 5.5C21.5 13.5 18 19.5 12.5 26Z"
          fill={`url(#${uid}-br)`}
          stroke={INK_STROKE}
          strokeWidth="1.3"
          strokeLinejoin="round"
        />
      )}

      {slot === 'zhao' && (
        /* 爪印：三道裂爪 */
        <path
          d="M7 9.5C11 14 12.5 19.5 11 26M15.5 6.5C17.5 12.5 18 19 16 26.5M24 9.5C23.5 15.5 22 21 19.5 25.5"
          stroke={active ? `url(#${uid}-cr)` : `url(#${uid}-br)`}
          strokeWidth="2.3"
          strokeLinecap="round"
        />
      )}

      {slot === 'yu' && (
        /* 羽印：神鸟灵羽 */
        <g>
          <path
            d="M24 5.5C16.5 7 10.5 13.5 8 24.5C14.5 23 21.5 16.5 24 5.5Z"
            fill={`url(#${uid}-br)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
            strokeLinejoin="round"
          />
          <path d="M7.5 26L21.5 9.5" stroke="#fff2cf" strokeWidth="1.2" strokeLinecap="round" />
        </g>
      )}

      {slot === 'jia' && (
        /* 甲印：玄甲鳞盾 */
        <g>
          <path
            d="M7.5 7.5L16 4.5L24.5 7.5V16.5C24.5 22 20.5 26 16 28C11.5 26 7.5 22 7.5 16.5Z"
            fill={`url(#${uid}-br)`}
            stroke={INK_STROKE}
            strokeWidth="1.3"
          />
          <path d="M10.5 13.5L16 17.5L21.5 13.5M10.5 18.5L16 22.5L21.5 18.5" stroke={INK_STROKE} strokeWidth="1.15" strokeLinecap="round" />
        </g>
      )}
    </SvgShell>
  );
};

/* ============================================================================
 * 6. 系统与功能图标（36 个）
 * ============================================================================ */

export const PowerEmblemIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('pwr');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M16 3C19.5 7 24.5 9.5 23.5 17C23 22 19.8 27 16 28.5C12.2 27 9 22 8.5 17C7.5 9.5 12.5 7 16 3Z"
        fill={active ? `url(#${uid}-cr)` : `url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path
        d="M17.5 8L12.5 16.5H16.5L14.5 24L20.5 14.5H16.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1"
        strokeLinejoin="round"
      />
    </SvgShell>
  );
};

export const AudioOnIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('audon');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-gd`} active={active} tint={color} />
      </defs>
      <path
        d="M5 13H9.5L15.5 7.5V24.5L9.5 19H5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path
        d="M19.5 11.5C21.5 13.5 21.5 18.5 19.5 20.5M23 8.5C26.5 12.5 26.5 19.5 23 23.5"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.7"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const AudioOffIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = false,
  color,
}) => {
  const uid = useSvgUid('audoff');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-br`} active={active} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M5 13H9.5L15.5 7.5V24.5L9.5 19H5Z"
        fill={`url(#${uid}-br)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path
        d="M20 12L26 20M26 12L20 20"
        stroke={`url(#${uid}-cr)`}
        strokeWidth="2"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const CheckInIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('checkin');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <rect
        x="5.5"
        y="6.5"
        width="21"
        height="20.5"
        rx="2.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
      />
      <path d="M10.5 4.5V8.5M21.5 4.5V8.5M5.5 11.5H26.5" stroke={INK_STROKE} strokeWidth="1.4" strokeLinecap="round" />
      <rect x="8.5" y="13.5" width="15" height="10.5" rx="1.5" fill="#2b1b12" opacity={active ? 1 : 0.7} />
      <path
        d="M12 18.8L15 21.5L20.5 15.5"
        stroke={`url(#${uid}-cr)`}
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </SvgShell>
  );
};

export const SectHallIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('secthall');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M3.5 14L16 5L28.5 14H24.5L16 8.5L7.5 14Z"
        fill={active ? `url(#${uid}-cr)` : `url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <path d="M8 14V25.5M12.5 14V25.5M19.5 14V25.5M24 14V25.5" stroke={`url(#${uid}-gd)`} strokeWidth="2" strokeLinecap="round" />
      <rect x="5" y="25" width="22" height="3" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.1" />
      <circle cx="16" cy="18.5" r="2" fill={`url(#${uid}-gd)`} />
    </SvgShell>
  );
};

export const SaveJadeIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('savejade');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <path
        d="M6.5 5H22.5L26.5 9V25.5C26.5 26.6 25.6 27.5 24.5 27.5H7.5C6.4 27.5 5.5 26.6 5.5 25.5V6C5.5 5.4 5.9 5 6.5 5Z"
        fill={`url(#${uid}-jd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <rect x="10" y="5" width="10" height="6.5" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
      <rect
        x="9.5"
        y="15.5"
        width="13"
        height="9"
        rx="1.2"
        fill="#152b23"
        stroke={active ? '#ffe19c' : '#8a7350'}
        strokeWidth="1"
      />
      <path d="M12.5 19H19.5M12.5 21.8H17.5" stroke="#6ce3c4" strokeWidth="1.2" strokeLinecap="round" />
    </SvgShell>
  );
};

export const AdventureIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('adv');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <JadeGrad id={`${uid}-jd`} />
      </defs>
      <circle cx="16" cy="16" r="11.5" fill="#211811" stroke={`url(#${uid}-gd)`} strokeWidth="1.6" />
      <polygon
        points="21,11 17.5,17.5 11,21 14.5,14.5"
        fill={active ? `url(#${uid}-jd)` : `url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.1"
        strokeLinejoin="round"
      />
      <circle cx="16" cy="16" r="1.4" fill="#ffe19c" />
    </SvgShell>
  );
};

export const TowerIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('tower');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <AzureGrad id={`${uid}-az`} />
      </defs>
      {/* Spire */}
      <path d="M16 3V6.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.8" strokeLinecap="round" />
      {/* Tier 1 roof */}
      <path d="M10 10.5L16 6.5L22 10.5Z" fill={active ? `url(#${uid}-az)` : `url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.15" />
      {/* Tier 2 roof */}
      <path d="M7.5 17L16 12.5L24.5 17Z" fill={active ? `url(#${uid}-az)` : `url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.15" />
      {/* Tier 3 roof */}
      <path d="M5.5 23.5L16 18.5L26.5 23.5Z" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.2" />
      {/* Pagoda core */}
      <rect x="11.5" y="10.5" width="9" height="17" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.1" opacity="0.9" />
      <rect x="8.5" y="26.5" width="15" height="2.5" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
    </SvgShell>
  );
};

export const WorldBossIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('wboss');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      {/* Curved demon horns */}
      <path
        d="M9.5 11.5C6.5 9 5.5 5.5 8 3.5C9 6.5 10.5 8 12.5 9.5M22.5 11.5C25.5 9 26.5 5.5 24 3.5C23 6.5 21.5 8 19.5 9.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
      />
      {/* Skull mask */}
      <path
        d="M8.5 12L16 9L23.5 12L22.5 21L18.5 26.5H13.5L9.5 21Z"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      {/* Glowing eyes & fangs */}
      <polygon points="11,15.5 14.5,17 11.5,18.2" fill={active ? '#ffe19c' : '#2a1812'} />
      <polygon points="21,15.5 17.5,17 20.5,18.2" fill={active ? '#ffe19c' : '#2a1812'} />
      <path d="M13.5 23V26M16 23V26M18.5 23V26" stroke={INK_STROKE} strokeWidth="1.15" strokeLinecap="round" />
    </SvgShell>
  );
};

export const SecretRealmIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('realm');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <VioletGrad id={`${uid}-vi`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      {/* Stone gate archway */}
      <path
        d="M6.5 27V14C6.5 8.5 10.8 4.5 16 4.5C21.2 4.5 25.5 8.5 25.5 14V27H21.5V14.5C21.5 11.2 19 8.8 16 8.8C13 8.8 10.5 11.2 10.5 14.5V27Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      {/* Swirling portal */}
      <ellipse cx="16" cy="18" rx="4.5" ry="7.2" fill={`url(#${uid}-vi)`} opacity={active ? 0.95 : 0.6} />
      <path
        d="M16 13.5C17.8 13.5 18.5 15.5 17.2 17.5C15.8 19.5 14.2 21 16 22.5"
        stroke="#fff3ff"
        strokeWidth="1.2"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const ArenaIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('arena');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <polygon
        points="16,4 25.5,8.5 27.5,18 21,26.5 11,26.5 4.5,18 6.5,8.5"
        fill="#241913"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.4"
      />
      <path d="M9.5 22.5L22.5 9.5M22.5 22.5L9.5 9.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.1" strokeLinecap="round" />
      <polygon
        points="16,11.5 19.5,16 16,20.5 12.5,16"
        fill={active ? `url(#${uid}-cr)` : `url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1"
      />
    </SvgShell>
  );
};

export const QuestScrollIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('quest');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M8.5 5.5H23.5C25 5.5 26 6.8 26 8.2V23.5C26 25.2 24.5 26.5 22.8 26.5H8.5C6.8 26.5 5.5 25.2 5.5 23.5V8.5C5.5 6.8 6.8 5.5 8.5 5.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <rect x="8.5" y="9" width="15" height="14" rx="1" fill="#2b1e14" />
      <path d="M11 12.5H21M11 16H19M11 19.5H16.5" stroke="#ffe19c" strokeWidth="1.3" strokeLinecap="round" opacity={active ? 1 : 0.65} />
      {/* Wax seal */}
      <circle cx="21" cy="21" r="2.6" fill={`url(#${uid}-cr)`} stroke={INK_STROKE} strokeWidth="1" />
    </SvgShell>
  );
};

export const ShopLanternIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('shop');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <path d="M16 3V6M16 24.5V29M13.5 25.5L12.5 28.5M18.5 25.5L19.5 28.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.4" strokeLinecap="round" />
      <rect x="11.5" y="5.8" width="9" height="2.4" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
      <ellipse
        cx="16"
        cy="15.8"
        rx="8.5"
        ry="7.8"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <ellipse cx="16" cy="15.8" rx="4.2" ry="7.4" stroke={`url(#${uid}-gd)`} strokeWidth="1" opacity={active ? 0.9 : 0.5} />
      <rect x="11.5" y="23" width="9" height="2.4" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1" />
    </SvgShell>
  );
};

export const LockSealIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('lock');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-gd`} active={active} tint={color} />
      </defs>
      <path
        d="M11 13.5V10C11 7.2 13.2 5 16 5C18.8 5 21 7.2 21 10V13.5"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="2.3"
        strokeLinecap="round"
      />
      <rect
        x="7"
        y="13.5"
        width="18"
        height="13.5"
        rx="2.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <circle cx="16" cy="19" r="2" fill={INK_STROKE} />
      <path d="M16 20.5V23.5" stroke={INK_STROKE} strokeWidth="1.8" strokeLinecap="round" />
    </SvgShell>
  );
};

export const UnlockSealIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('unlock');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
      </defs>
      <path
        d="M11 13.5V9.5C11 6.7 13.2 4.5 16 4.5C18.5 4.5 20.4 6.2 20.9 8.5"
        stroke={`url(#${uid}-jd)`}
        strokeWidth="2.3"
        strokeLinecap="round"
        opacity={active ? 1 : 0.72}
      />
      <rect
        x="7"
        y="13.5"
        width="18"
        height="13.5"
        rx="2.5"
        fill={`url(#${uid}-jd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <circle cx="16" cy="19" r="2" fill={INK_STROKE} />
      <path d="M16 20.5V23.5" stroke={INK_STROKE} strokeWidth="1.8" strokeLinecap="round" />
    </SvgShell>
  );
};

export const RebirthLotusIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('lotus');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <path
        d="M16 6C19 10.5 19.5 15.5 16 21C12.5 15.5 13 10.5 16 6Z"
        fill={`url(#${uid}-jd)`}
        stroke={INK_STROKE}
        strokeWidth="1.25"
      />
      <path
        d="M7.5 12C11.5 13 14 16 15 21C10.5 20 7.5 16.8 7.5 12ZM24.5 12C20.5 13 18 16 17 21C21.5 20 24.5 16.8 24.5 12Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.2"
        opacity={active ? 1 : 0.7}
      />
      <path d="M6.5 23.5C10 26 22 26 25.5 23.5" stroke={`url(#${uid}-gd)`} strokeWidth="1.8" strokeLinecap="round" />
    </SvgShell>
  );
};

export const SkinMirrorIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('skin');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <VioletGrad id={`${uid}-vi`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <circle cx="16" cy="13.5" r="8.5" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.3" />
      <circle cx="16" cy="13.5" r="5.8" fill={`url(#${uid}-vi)`} stroke={INK_STROKE} strokeWidth="1" opacity={active ? 1 : 0.72} />
      <path d="M13.5 10.5L15 12M16 22V29" stroke={`url(#${uid}-gd)`} strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="13.5" cy="11" r="1.2" fill="#ffffff" />
    </SvgShell>
  );
};

export const DevourCauldronIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('devour');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      {/* Inflowing spirit orbs */}
      <circle cx="11" cy="6" r="1.5" fill="#ffe19c" opacity={active ? 1 : 0.5} />
      <circle cx="21" cy="6" r="1.5" fill="#6ce3c4" opacity={active ? 1 : 0.5} />
      <path d="M16 4V9" stroke="#ffe19c" strokeWidth="1.5" strokeLinecap="round" />
      <path
        d="M7 11.5H25L23.2 21C22.4 23.5 19.5 25 16 25C12.5 25 9.6 23.5 8.8 21Z"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path d="M11 24.5L9.5 28.5M21 24.5L22.5 28.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.1" strokeLinecap="round" />
      <path d="M12 16.5H20" stroke="#ffe19c" strokeWidth="1.3" strokeLinecap="round" />
    </SvgShell>
  );
};

export const StarJadeIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('star');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-st`} active={active} tint={color} />
      </defs>
      <polygon
        points="16,3.5 19.8,11.2 28.3,12.4 22.1,18.4 23.6,26.8 16,22.8 8.4,26.8 9.9,18.4 3.7,12.4 12.2,11.2"
        fill={`url(#${uid}-st)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
      />
      <polygon points="16,8 18,13 23,13.8 19.5,17.2 20.3,22 16,19.8" fill="#ffffff" opacity="0.22" />
    </SvgShell>
  );
};

export const UpgradeArrowIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('up');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <path
        d="M16 4.5L25.5 14H20V26.5H12V14H6.5Z"
        fill={active ? `url(#${uid}-jd)` : `url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <path d="M16 9.5V22.5" stroke="#ffffff" strokeOpacity="0.65" strokeWidth="1.3" strokeLinecap="round" />
    </SvgShell>
  );
};

export const CrownSealIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('crown');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M4.5 10.5L10.5 16L16 6.5L21.5 16L27.5 10.5L24.5 24.5H7.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
      />
      <rect x="7.5" y="23.5" width="17" height="3.2" rx="1" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.1" />
      <circle cx="16" cy="18" r="2.2" fill={active ? `url(#${uid}-cr)` : '#5c4829'} stroke="#fff3c4" strokeWidth="0.7" />
    </SvgShell>
  );
};

export const ShieldAuraIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('shield');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <AzureGrad id={`${uid}-az`} tint={color} />
        <GoldGrad id={`${uid}-gd`} />
      </defs>
      <path
        d="M6.5 6.5L16 3.5L25.5 6.5V15.5C25.5 21.8 21.5 26.2 16 28.5C10.5 26.2 6.5 21.8 6.5 15.5Z"
        fill={`url(#${uid}-az)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <path
        d="M16 7.5V24M10.5 14H21.5"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.8"
        strokeLinecap="round"
        opacity={active ? 1 : 0.65}
      />
    </SvgShell>
  );
};

export const SparkSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('spark');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <path
        d="M16 3.5L19.2 12.8L28.5 16L19.2 19.2L16 28.5L12.8 19.2L3.5 16L12.8 12.8Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.25"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.7}
      />
      <circle cx="24.5" cy="7.5" r="1.5" fill="#ffe19c" />
      <circle cx="7.5" cy="24.5" r="1.2" fill="#6ce3c4" />
    </SvgShell>
  );
};

export const PlusSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('plus');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <circle cx="16" cy="16" r="11" fill="#1e1712" stroke={`url(#${uid}-gd)`} strokeWidth="1.5" opacity={active ? 1 : 0.72} />
      <path d="M16 9.5V22.5M9.5 16H22.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.4" strokeLinecap="round" />
    </SvgShell>
  );
};

export const CloseSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('close');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <BronzeGrad id={`${uid}-br`} active={active} tint={color} />
      </defs>
      <polygon
        points="16,4 24.5,7.5 28,16 24.5,24.5 16,28 7.5,24.5 4,16 7.5,7.5"
        fill="#1e1712"
        stroke={`url(#${uid}-br)`}
        strokeWidth="1.4"
      />
      <path d="M11 11L21 21M21 11L11 21" stroke={`url(#${uid}-br)`} strokeWidth="2.3" strokeLinecap="round" />
    </SvgShell>
  );
};

export const CheckSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('check');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
      </defs>
      <circle cx="16" cy="16" r="11" fill={`url(#${uid}-jd)`} stroke={INK_STROKE} strokeWidth="1.35" opacity={active ? 1 : 0.72} />
      <path
        d="M10.5 16.5L14.2 20.2L22 12"
        stroke="#fffbe8"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </SvgShell>
  );
};

export const RefreshSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('refresh');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <path
        d="M24.5 12A9.5 9.5 0 0 0 7.5 11.5M7.5 20A9.5 9.5 0 0 0 24.5 20.5"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="2.2"
        strokeLinecap="round"
        opacity={active ? 1 : 0.72}
      />
      <polygon points="26,6.5 26,13.5 19,13.5" fill={`url(#${uid}-gd)`} />
      <polygon points="6,25.5 6,18.5 13,18.5" fill={`url(#${uid}-gd)`} />
    </SvgShell>
  );
};

export const TrashSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('trash');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
      </defs>
      <path d="M6.5 9.5H25.5M12.5 9.5V6.5H19.5V9.5" stroke={`url(#${uid}-cr)`} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      <path
        d="M8.5 10.5H23.5L22 25.5C21.8 26.6 20.9 27.5 19.8 27.5H12.2C11.1 27.5 10.2 26.6 10 25.5Z"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        opacity={active ? 1 : 0.72}
      />
      <path d="M13.5 14.5V23M18.5 14.5V23" stroke="#ffe4df" strokeWidth="1.5" strokeLinecap="round" />
    </SvgShell>
  );
};

export const CopySealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('copy');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <rect
        x="10.5"
        y="4.5"
        width="15"
        height="18"
        rx="2"
        fill="#241a13"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.4"
        opacity={active ? 1 : 0.72}
      />
      <rect
        x="6.5"
        y="9.5"
        width="15"
        height="18"
        rx="2"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
      />
      <path d="M10 15H18M10 19H18M10 23H15" stroke={INK_STROKE} strokeWidth="1.4" strokeLinecap="round" />
    </SvgShell>
  );
};

export const DownloadSealIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('dl');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <JadeGrad id={`${uid}-jd`} tint={color} />
      </defs>
      <path
        d="M16 5V19.5M10.5 14.5L16 20.5L21.5 14.5"
        stroke={`url(#${uid}-jd)`}
        strokeWidth="2.3"
        strokeLinecap="round"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.72}
      />
      <path
        d="M5.5 21V25C5.5 26.2 6.4 27 7.5 27H24.5C25.6 27 26.5 26.2 26.5 25V21"
        stroke={`url(#${uid}-jd)`}
        strokeWidth="2.1"
        strokeLinecap="round"
      />
    </SvgShell>
  );
};

export const BattlePlayIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('bplay');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <polygon
        points="8.5,5.5 25.5,16 8.5,26.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.75}
      />
    </SvgShell>
  );
};

export const BattlePauseIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('bpause');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <rect
        x="8"
        y="6.5"
        width="5.5"
        height="19"
        rx="1.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        opacity={active ? 1 : 0.75}
      />
      <rect
        x="18.5"
        y="6.5"
        width="5.5"
        height="19"
        rx="1.5"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        opacity={active ? 1 : 0.75}
      />
    </SvgShell>
  );
};

export const BattleSpeedIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('bspeed');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <polygon
        points="4.5,7 15.5,16 4.5,25"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.25"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.72}
      />
      <polygon
        points="16,7 27.5,16 16,25"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.25"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.72}
      />
    </SvgShell>
  );
};

export const BattleSkipIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('bskip');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
      </defs>
      <polygon
        points="6,7 19.5,16 6,25"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.3"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.75}
      />
      <rect x="21.5" y="7" width="4" height="18" rx="1.2" fill={`url(#${uid}-gd)`} stroke={INK_STROKE} strokeWidth="1.2" />
    </SvgShell>
  );
};

export const TrophyCupIcon: React.FC<GuofengIconProps> = ({
  size = 20,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('trophy');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <GoldGrad id={`${uid}-gd`} tint={color} />
        <CrimsonGrad id={`${uid}-cr`} />
      </defs>
      <path
        d="M9.5 6.5H22.5V13.5C22.5 17.5 19.8 20.5 16 20.5C12.2 20.5 9.5 17.5 9.5 13.5Z"
        fill={`url(#${uid}-gd)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
      />
      <path
        d="M9.5 8.5H6C5.2 12 6.8 14.5 9.5 14.5M22.5 8.5H26C26.8 12 25.2 14.5 22.5 14.5"
        stroke={`url(#${uid}-gd)`}
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path d="M16 20.5V25.5M10.5 26.5H21.5" stroke={`url(#${uid}-gd)`} strokeWidth="2.2" strokeLinecap="round" />
      <circle cx="16" cy="12" r="2.2" fill={active ? `url(#${uid}-cr)` : '#5c4829'} />
    </SvgShell>
  );
};

export const HeartVitalIcon: React.FC<GuofengIconProps> = ({
  size = 18,
  className,
  active = true,
  color,
}) => {
  const uid = useSvgUid('heart');
  return (
    <SvgShell size={size} className={className}>
      <defs>
        <CrimsonGrad id={`${uid}-cr`} tint={color} />
      </defs>
      <path
        d="M16 26.8C16 26.8 5.5 20 5.5 12C5.5 8.5 8.2 6 11.4 6C13.5 6 15.2 7.2 16 8.8C16.8 7.2 18.5 6 20.6 6C23.8 6 26.5 8.5 26.5 12C26.5 20 16 26.8 16 26.8Z"
        fill={`url(#${uid}-cr)`}
        stroke={INK_STROKE}
        strokeWidth="1.35"
        strokeLinejoin="round"
        opacity={active ? 1 : 0.72}
      />
      <path d="M9.5 11.2C9.8 9.6 11 8.8 12.4 8.8" stroke={mixHighlight(color, '#ffd9d2')} strokeWidth="1.3" strokeLinecap="round" />
    </SvgShell>
  );
};
