import React from 'react';

const SAVE_STORAGE_KEY = 'shanhai_beasts_h5_save_v1';
const SAVE_BACKUP_KEYS = [
  'shanhai_beasts_h5_backup_1',
  'shanhai_beasts_h5_backup_2',
] as const;
const SAVE_CODE_V2_PREFIX = 'SHJ2:';

interface ErrorBoundaryState {
  hasError: boolean;
  errorMessage: string;
  copied: boolean;
  confirmPurge: boolean;
  restoreError: string;
}

interface SnapshotBackup {
  key: (typeof SAVE_BACKUP_KEYS)[number];
  raw: string;
}

function encodeUtf8Base64(str: string): string {
  const bytes = new TextEncoder().encode(str);
  let binary = '';
  for (let i = 0; i < bytes.length; i++) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary);
}

/** Computes the same 32-bit FNV-1a hex checksum as `saveManager.computeSaveChecksum`. */
function computeSaveChecksum(payload: string): string {
  const bytes = new TextEncoder().encode(payload);
  let hash = 0x811c9dc5;
  for (let i = 0; i < bytes.length; i++) {
    hash ^= bytes[i];
    hash = Math.imul(hash, 0x01000193);
  }
  return (hash >>> 0).toString(16).padStart(8, '0');
}

function encodeVersionedRescueCode(rawJson: string): string {
  const base64 = encodeUtf8Base64(rawJson);
  const checksum = computeSaveChecksum(base64);
  return `${SAVE_CODE_V2_PREFIX}${checksum}:${base64}`;
}

function isPlausibleSaveJson(raw: string): boolean {
  try {
    const trimmed = raw.trim();
    if (!trimmed.startsWith('{')) return false;
    const parsed: unknown = JSON.parse(trimmed);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return false;
    const obj = parsed as Record<string, unknown>;
    return (
      typeof obj.version === 'number' &&
      Array.isArray(obj.beasts) &&
      obj.beasts.length > 0 &&
      Array.isArray(obj.formation) &&
      obj.formation.length === 5
    );
  } catch {
    return false;
  }
}

function isValidJsonObject(raw: string): boolean {
  try {
    const trimmed = raw.trim();
    if (!trimmed.startsWith('{')) return false;
    const parsed: unknown = JSON.parse(trimmed);
    return Boolean(parsed && typeof parsed === 'object' && !Array.isArray(parsed));
  } catch {
    return false;
  }
}

function findLatestValidBackup(): SnapshotBackup | null {
  if (typeof window === 'undefined' || !window.localStorage) return null;
  for (const key of SAVE_BACKUP_KEYS) {
    try {
      const raw = window.localStorage.getItem(key);
      if (raw && isPlausibleSaveJson(raw)) {
        return { key, raw };
      }
    } catch {
      continue;
    }
  }
  return null;
}

function findSavePayload(): string | null {
  if (typeof window === 'undefined' || !window.localStorage) return null;
  try {
    const primary = window.localStorage.getItem(SAVE_STORAGE_KEY);
    if (primary && isPlausibleSaveJson(primary)) {
      return encodeVersionedRescueCode(primary);
    }

    const backup = findLatestValidBackup();
    if (backup) {
      return encodeVersionedRescueCode(backup.raw);
    }

    for (let i = 0; i < window.localStorage.length; i++) {
      const key = window.localStorage.key(i);
      if (!key) continue;
      if (key.includes('shanhai') || key.includes('save') || key.includes('beast')) {
        const val = window.localStorage.getItem(key);
        if (val && isValidJsonObject(val)) {
          return encodeVersionedRescueCode(val);
        }
      }
    }
  } catch {
    return null;
  }
  return null;
}

export class ShanhaiErrorBoundary extends React.Component<
  { children: React.ReactNode },
  ErrorBoundaryState
> {
  constructor(props: { children: React.ReactNode }) {
    super(props);
    this.state = {
      hasError: false,
      errorMessage: '',
      copied: false,
      confirmPurge: false,
      restoreError: '',
    };
  }

  static getDerivedStateFromError(error: unknown): Partial<ErrorBoundaryState> {
    const msg =
      error instanceof Error
        ? error.message
        : typeof error === 'string'
          ? error
          : '未知天机波动异常';
    return {
      hasError: true,
      errorMessage: msg.slice(0, 240),
    };
  }

  private handleCopyRescueCode = async () => {
    const code = findSavePayload();
    if (!code) return;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(code);
        this.setState({ copied: true });
      }
    } catch {
      // Fallback ignored if clipboard permission denied
    }
  };

  private handleRestoreSnapshot = () => {
    const snapshot = findLatestValidBackup();
    if (!snapshot || typeof window === 'undefined' || !window.localStorage) {
      this.setState({ restoreError: '未找到可恢复的本地快照' });
      return;
    }
    try {
      window.localStorage.setItem(SAVE_STORAGE_KEY, snapshot.raw);
      window.location.reload();
    } catch {
      this.setState({ restoreError: '写回本地存档失败，请先复制 SHJ2 救援码' });
    }
  };

  private handleReload = () => {
    if (typeof window !== 'undefined') {
      window.location.reload();
    }
  };

  private handlePurgeAndReload = () => {
    if (!this.state.confirmPurge) {
      this.setState({ confirmPurge: true });
      return;
    }
    try {
      if (typeof window !== 'undefined') {
        window.localStorage.clear();
        window.location.reload();
      }
    } catch {
      // Ignore storage clear errors
    }
  };

  render(): React.ReactNode {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const rescueCode = findSavePayload();
    const latestBackup = findLatestValidBackup();

    return (
      <div
        style={{
          minHeight: '100vh',
          background: 'radial-gradient(circle at top, #1f1914 0%, #0b0908 75%)',
          color: '#f5ebd6',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          padding: 20,
          fontFamily: '"Noto Serif SC", "PingFang SC", "Microsoft YaHei", serif',
        }}
      >
        <div
          style={{
            width: '100%',
            maxWidth: 400,
            border: '1px solid rgba(212, 168, 83, 0.45)',
            borderRadius: 14,
            background: 'rgba(18, 15, 13, 0.96)',
            padding: '24px 20px',
            boxShadow: '0 16px 40px rgba(0, 0, 0, 0.65)',
          }}
        >
          <div style={{ fontSize: 18, fontWeight: 700, color: '#f3c669', marginBottom: 8 }}>
            天机紊乱 · 灵脉重续
          </div>
          <p style={{ fontSize: 13, lineHeight: 1.65, color: '#d7cab3', margin: '0 0 12px' }}>
            界面推演出现短暂异常，您的山海界本地存档已安全留存。请刷新重试，或先复制下方带校验的 SHJ2 存档救援码。
          </p>
          {this.state.errorMessage && (
            <div
              style={{
                fontSize: 12,
                color: '#e5988b',
                background: 'rgba(130, 35, 30, 0.2)',
                border: '1px solid rgba(201, 74, 56, 0.35)',
                borderRadius: 8,
                padding: '8px 10px',
                marginBottom: 14,
                wordBreak: 'break-word',
              }}
            >
              {this.state.errorMessage}
            </div>
          )}

          {rescueCode && (
            <div style={{ marginBottom: 14 }}>
              <div
                style={{
                  fontSize: 11,
                  color: '#d4a853',
                  marginBottom: 6,
                  display: 'flex',
                  justifyContent: 'space-between',
                }}
              >
                <span>SHJ2 防篡改校验救援码</span>
                <span style={{ color: '#6ce3c4' }}>兼容存档导入</span>
              </div>
              <textarea
                readOnly
                data-testid="error-rescue-code"
                value={rescueCode}
                rows={3}
                style={{
                  width: '100%',
                  boxSizing: 'border-box',
                  fontSize: 11,
                  background: '#0b0908',
                  color: '#c9b99c',
                  border: '1px solid rgba(212, 168, 83, 0.3)',
                  borderRadius: 8,
                  padding: 8,
                  marginBottom: 8,
                }}
              />
              <button
                type="button"
                data-testid="btn-error-copy-rescue"
                onClick={() => void this.handleCopyRescueCode()}
                style={{
                  width: '100%',
                  padding: '9px 12px',
                  borderRadius: 8,
                  border: '1px solid rgba(212, 168, 83, 0.5)',
                  background: 'rgba(212, 168, 83, 0.16)',
                  color: '#f5d287',
                  fontSize: 13,
                  fontWeight: 600,
                  cursor: 'pointer',
                }}
              >
                {this.state.copied ? '已复制 SHJ2 存档救援码' : '一键复制 SHJ2 存档救援码'}
              </button>
            </div>
          )}

          {latestBackup && (
            <div style={{ marginBottom: 12 }}>
              <button
                type="button"
                data-testid="btn-error-restore-snapshot"
                onClick={this.handleRestoreSnapshot}
                style={{
                  width: '100%',
                  padding: '10px 12px',
                  borderRadius: 8,
                  border: '1px solid rgba(63, 184, 154, 0.55)',
                  background: 'rgba(63, 184, 154, 0.16)',
                  color: '#7ef0d2',
                  fontSize: 13,
                  fontWeight: 700,
                  cursor: 'pointer',
                }}
              >
                从最近快照恢复（{latestBackup.key === SAVE_BACKUP_KEYS[0] ? '主快照' : '次快照'}）
              </button>
              {this.state.restoreError && (
                <div style={{ fontSize: 11, color: '#e5988b', marginTop: 4 }}>
                  {this.state.restoreError}
                </div>
              )}
            </div>
          )}

          <div style={{ display: 'flex', gap: 10 }}>
            <button
              type="button"
              onClick={this.handleReload}
              style={{
                flex: 1,
                padding: '10px 12px',
                borderRadius: 8,
                border: 'none',
                background: 'linear-gradient(135deg, #d4a853, #a67725)',
                color: '#1a1209',
                fontSize: 13,
                fontWeight: 700,
                cursor: 'pointer',
              }}
            >
              重新载入游戏
            </button>
            <button
              type="button"
              onClick={this.handlePurgeAndReload}
              style={{
                flex: 1,
                padding: '10px 12px',
                borderRadius: 8,
                border: '1px solid rgba(201, 74, 56, 0.45)',
                background: this.state.confirmPurge
                  ? 'rgba(201, 74, 56, 0.3)'
                  : 'rgba(201, 74, 56, 0.12)',
                color: '#f2b8b0',
                fontSize: 13,
                fontWeight: 600,
                cursor: 'pointer',
              }}
            >
              {this.state.confirmPurge ? '再次点击确认重置' : '重置本地缓存'}
            </button>
          </div>
        </div>
      </div>
    );
  }
}
