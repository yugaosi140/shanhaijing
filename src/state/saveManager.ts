import { BEAST_MAP } from '../data';
import type { GameState } from '../types/game';
import { sanitizeLoadedState } from './gameActions';

export const SAVE_BACKUP_KEYS = [
  'shanhai_beasts_h5_backup_1',
  'shanhai_beasts_h5_backup_2',
] as const;

export const SAVE_CODE_V2_PREFIX = 'SHJ2:';

export interface SaveDiagnostics {
  version: number;
  beastCount: number;
  runeCount: number;
  artifactCount: number;
  presetCount: number;
  recentBattleCount: number;
  lastDailyResetDate: string | null;
  estimatedByteSize: number;
  checksum: string;
  hasBackup1: boolean;
  hasBackup2: boolean;
}

function encodeUtf8Base64(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) {
    bin += String.fromCharCode(bytes[i]);
  }
  return btoa(bin);
}

function decodeUtf8Base64(b64: string): string {
  const bin = atob(b64.trim());
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return new TextDecoder().decode(bytes);
}

function isValidSaveShape(raw: unknown): raw is Partial<GameState> {
  if (!raw || typeof raw !== 'object') return false;
  const parsed = raw as Partial<GameState>;
  if (typeof parsed.version !== 'number') return false;
  if (!Array.isArray(parsed.beasts) || parsed.beasts.length === 0) return false;
  if (!Array.isArray(parsed.formation) || parsed.formation.length !== 5) {
    return false;
  }
  return parsed.beasts.some(
    (b) =>
      b &&
      typeof b.uid === 'string' &&
      typeof b.templateId === 'string' &&
      Boolean(BEAST_MAP[b.templateId])
  );
}

function getSafeStorage(): Storage | null {
  try {
    if (typeof window === 'undefined' || !window.localStorage) return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

/** Computes a deterministic 32-bit FNV-1a hex checksum over a UTF-8 string payload. */
export function computeSaveChecksum(payload: string): string {
  const bytes = new TextEncoder().encode(payload);
  let hash = 0x811c9dc5;
  for (let i = 0; i < bytes.length; i++) {
    hash ^= bytes[i];
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

/** Encodes a GameState into a checksum-protected v2 save code (`SHJ2:<checksum>:<base64>`). */
export function encodeVersionedSaveCode(state: GameState): string {
  const base64 = encodeUtf8Base64(JSON.stringify(state));
  const checksum = computeSaveChecksum(base64);
  return `${SAVE_CODE_V2_PREFIX}${checksum}:${base64}`;
}

/** Decodes both v1 bare Base64 codes and v2 checksummed save codes, rejecting tampered/truncated inputs. */
export function decodeSaveCodeSafe(code: string): GameState | null {
  if (typeof code !== 'string') return null;
  const trimmed = code.trim();
  if (!trimmed) return null;

  try {
    let base64Payload = trimmed;
    if (trimmed.startsWith(SAVE_CODE_V2_PREFIX)) {
      const rest = trimmed.slice(SAVE_CODE_V2_PREFIX.length);
      const colonIdx = rest.indexOf(':');
      if (colonIdx <= 0) return null;
      const checksum = rest.slice(0, colonIdx).toLowerCase();
      base64Payload = rest.slice(colonIdx + 1).trim();
      if (!base64Payload || !/^[0-9a-f]{8}$/.test(checksum)) return null;
      if (computeSaveChecksum(base64Payload) !== checksum) return null;
    }

    const json = decodeUtf8Base64(base64Payload);
    const parsed: unknown = JSON.parse(json);
    if (!isValidSaveShape(parsed)) return null;
    return sanitizeLoadedState(parsed);
  } catch {
    return null;
  }
}

/** Rotates localStorage backups (`backup_1` -> `backup_2`) and persists the given state to `backup_1`. */
export function saveRollingBackup(state: GameState): boolean {
  const storage = getSafeStorage();
  if (!storage) return false;
  try {
    const serialized = JSON.stringify(state);
    const prevLatest = storage.getItem(SAVE_BACKUP_KEYS[0]);
    if (prevLatest && prevLatest !== serialized) {
      storage.setItem(SAVE_BACKUP_KEYS[1], prevLatest);
    }
    storage.setItem(SAVE_BACKUP_KEYS[0], serialized);
    return true;
  } catch {
    return false;
  }
}

/** Recovers and sanitizes the newest valid rolling backup from localStorage (returns null in Node or if absent). */
export function recoverLatestBackup(): GameState | null {
  const storage = getSafeStorage();
  if (!storage) return null;

  for (const key of SAVE_BACKUP_KEYS) {
    try {
      const raw = storage.getItem(key);
      if (!raw) continue;
      const parsed: unknown = JSON.parse(raw);
      if (!isValidSaveShape(parsed)) continue;
      return sanitizeLoadedState(parsed);
    } catch {
      continue;
    }
  }
  return null;
}

/** Returns diagnostic metadata and backup status for the current save state. */
export function getSaveDiagnostics(state: GameState): SaveDiagnostics {
  const json = JSON.stringify(state);
  const storage = getSafeStorage();
  let hasBackup1 = false;
  let hasBackup2 = false;
  if (storage) {
    try {
      hasBackup1 = Boolean(storage.getItem(SAVE_BACKUP_KEYS[0]));
      hasBackup2 = Boolean(storage.getItem(SAVE_BACKUP_KEYS[1]));
    } catch {
      // Ignore storage access errors
    }
  }

  return {
    version: state.version,
    beastCount: state.beasts.length,
    runeCount: state.runes.length,
    artifactCount: state.artifacts.length,
    presetCount: state.formationPresets?.length ?? 0,
    recentBattleCount: state.recentBattles?.length ?? 0,
    lastDailyResetDate: state.lastDailyResetDate ?? null,
    estimatedByteSize: new TextEncoder().encode(json).length,
    checksum: computeSaveChecksum(json),
    hasBackup1,
    hasBackup2,
  };
}
