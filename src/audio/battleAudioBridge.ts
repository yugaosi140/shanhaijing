import type { BattleEvent } from '../types/game';
import { guofengAudio } from './guofengAudio';

export interface BattleAudioBridgeOptions {
  allyUids?: Set<string>;
  isBoss?: boolean;
  speedMult?: number;
}

const lastBridgeTimes = new Map<string, number>();

function resolveSidePan(uid: string | undefined, allyUids?: Set<string>): number {
  if (!uid || !allyUids || allyUids.size === 0) return 0;
  return allyUids.has(uid) ? -0.32 : 0.32;
}

function shouldThrottleAtSpeed(
  key: string,
  speedMult: number | undefined,
  baseCooldownMs: number,
): boolean {
  if (!speedMult || !Number.isFinite(speedMult) || speedMult <= 1.5) {
    return false;
  }
  const scaledCooldown = Math.min(150, Math.round(baseCooldownMs * (speedMult / 2)));
  if (scaledCooldown <= 0) return false;

  const now = Date.now();
  const prev = lastBridgeTimes.get(key);
  if (prev !== undefined && now - prev < scaledCooldown) {
    return true;
  }
  lastBridgeTimes.set(key, now);
  return false;
}

export function playAudioForBattleEvent(
  event: BattleEvent,
  opts?: BattleAudioBridgeOptions,
): void {
  try {
    const allyUids = opts?.allyUids;
    const speedMult = opts?.speedMult;

    switch (event.type) {
      case 'round_start': {
        const tension: 0 | 1 | 2 = event.round >= 7 ? 2 : event.round >= 4 ? 1 : 0;
        guofengAudio.setBattleTension(tension);
        if (event.round === 1 && opts?.isBoss) {
          guofengAudio.playBossRoar();
        }
        break;
      }
      case 'action': {
        const pan = resolveSidePan(event.actorUid, allyUids);
        if (
          !event.isUltimate &&
          shouldThrottleAtSpeed('bridge_action', speedMult, 55)
        ) {
          return;
        }
        guofengAudio.playSkill(event.vfxStyle, event.isUltimate, pan);
        break;
      }
      case 'damage': {
        if (shouldThrottleAtSpeed('bridge_damage', speedMult, 48)) {
          return;
        }
        const pan = resolveSidePan(event.targetUid, allyUids);
        guofengAudio.playHit(event.isCrit, pan);
        break;
      }
      case 'heal': {
        if (shouldThrottleAtSpeed('bridge_heal', speedMult, 65)) {
          return;
        }
        const pan = resolveSidePan(event.targetUid, allyUids);
        guofengAudio.playHeal(pan);
        break;
      }
      case 'shield': {
        if (shouldThrottleAtSpeed('bridge_shield', speedMult, 65)) {
          return;
        }
        const pan = resolveSidePan(event.targetUid, allyUids);
        guofengAudio.playShield(pan);
        break;
      }
      case 'status': {
        if (shouldThrottleAtSpeed('bridge_status', speedMult, 65)) {
          return;
        }
        const pan = resolveSidePan(event.targetUid, allyUids);
        if (event.kind === 'buff_atk' || event.kind === 'buff_def') {
          guofengAudio.playBuff();
        } else if (event.kind === 'shield') {
          guofengAudio.playShield(pan);
        } else if (event.kind === 'heal' || event.kind === 'aoe_heal') {
          guofengAudio.playHeal(pan);
        } else {
          guofengAudio.playDebuff();
        }
        break;
      }
      case 'dot_tick': {
        if (shouldThrottleAtSpeed('bridge_dot', speedMult, 70)) {
          return;
        }
        guofengAudio.playDotTick();
        break;
      }
      case 'unit_ko': {
        const pan = resolveSidePan(event.unitUid, allyUids);
        guofengAudio.playKoImpact(pan);
        break;
      }
      case 'combo_ult': {
        guofengAudio.playComboUltimate();
        break;
      }
      case 'battle_end': {
        guofengAudio.setBattleTension(0);
        if (event.winner === 'ally') {
          guofengAudio.playVictory();
        } else {
          guofengAudio.playDefeat();
        }
        break;
      }
    }
  } catch {
    // Safe no-op in headless/restricted environments
  }
}
