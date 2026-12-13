import type { Faction, FormationStanceId, RuneSetId } from '../types/game';

function resolveAssetUrl(relativePath: string): string {
  const base = (import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/';
  return `${base}${relativePath.replace(/^\/+/, '')}`;
}

export const BRAND_ART_ASSETS = {
  appIcon192: resolveAssetUrl('icons/app-icon-192.png'),
  appIcon512: resolveAssetUrl('icons/app-icon-512.png'),
  splashCover: resolveAssetUrl('assets/promo/splash-cover.png'),
} as const;

export const FACTION_EMBLEM_ASSETS: Record<Faction, string> = {
  sihai: resolveAssetUrl('assets/emblems/faction-sihai.png'),
  bahuang: resolveAssetUrl('assets/emblems/faction-bahuang.png'),
  jiuzhou: resolveAssetUrl('assets/emblems/faction-jiuzhou.png'),
  taigu: resolveAssetUrl('assets/emblems/faction-taigu.png'),
  hundun: resolveAssetUrl('assets/emblems/faction-hundun.png'),
};

export const STANCE_ART_ASSETS: Record<FormationStanceId, string> = {
  bagua: resolveAssetUrl('assets/stances/stance-bagua.png'),
  fengshi: resolveAssetUrl('assets/stances/stance-fengshi.png'),
  heyi: resolveAssetUrl('assets/stances/stance-heyi.png'),
  jiugong: resolveAssetUrl('assets/stances/stance-jiugong.png'),
};

export const RUNE_SET_ART_ASSETS: Record<RuneSetId, string> = {
  pojun: resolveAssetUrl('assets/runes/rune-pojun.png'),
  xuanming: resolveAssetUrl('assets/runes/rune-xuanming.png'),
  jifeng: resolveAssetUrl('assets/runes/rune-jifeng.png'),
  niepan: resolveAssetUrl('assets/runes/rune-niepan.png'),
};

export function getFactionEmblemUrl(faction: Faction): string {
  return FACTION_EMBLEM_ASSETS[faction];
}

export function getStanceArtUrl(stanceId: FormationStanceId): string {
  return STANCE_ART_ASSETS[stanceId];
}

export function getRuneSetArtUrl(setId: RuneSetId): string {
  return RUNE_SET_ART_ASSETS[setId];
}
