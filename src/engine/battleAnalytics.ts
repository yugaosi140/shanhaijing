import type {
  BattleEvent,
  BattleSnapshot,
  BattleUnitState,
  Faction,
  Rarity,
} from '../types/game';

export interface UnitBattleMetrics {
  uid: string;
  templateId: string;
  name: string;
  side: 'ally' | 'enemy';
  rarity: Rarity;
  faction: Faction;
  damageDealt: number;
  damageTaken: number;
  healingDone: number;
  shieldGranted: number;
  kills: number;
  critsLanded: number;
  ultCasts: number;
  comboContributions: number;
  dotDamage: number;
  survived: boolean;
  hpRemainingPct: number;
  mvpScore: number;
}

export interface BattleAnalyticsReport {
  winner: 'ally' | 'enemy';
  totalRounds: number;
  totalDamageDealt: number;
  units: Record<string, UnitBattleMetrics>;
  allies: UnitBattleMetrics[];
  enemies: UnitBattleMetrics[];
  mvpAllyUid: string | null;
  mvpEnemyUid: string | null;
  totalHealing: number;
  totalShields: number;
  totalCrits: number;
  totalUlts: number;
  comboTriggers: number;
  factionAdvantageHits: number;
  turningPointRound: number;
}

export interface BattleReplayFrame {
  round: number;
  eventIndex: number;
  lastEvent: BattleEvent | null;
  allies: BattleUnitState[];
  enemies: BattleUnitState[];
  units: Record<string, BattleUnitState>;
}

function cloneUnit(u: BattleUnitState): BattleUnitState {
  return {
    ...u,
    buffs: u.buffs.map((b) => ({ ...b })),
    visual: { ...u.visual },
  };
}

export function analyzeBattle(snapshot: BattleSnapshot): BattleAnalyticsReport {
  const units: Record<string, UnitBattleMetrics> = {};
  const liveHp: Record<string, { hp: number; maxHp: number; alive: boolean }> = {};

  const register = (u: BattleUnitState) => {
    units[u.uid] = {
      uid: u.uid,
      templateId: u.templateId,
      name: u.name,
      side: u.side,
      rarity: u.rarity,
      faction: u.faction,
      damageDealt: 0,
      damageTaken: 0,
      healingDone: 0,
      shieldGranted: 0,
      kills: 0,
      critsLanded: 0,
      ultCasts: 0,
      comboContributions: 0,
      dotDamage: 0,
      survived: u.alive,
      hpRemainingPct: u.maxHp > 0 ? Math.round((u.hp / u.maxHp) * 1000) / 10 : 0,
      mvpScore: 0,
    };
    liveHp[u.uid] = { hp: u.hp, maxHp: u.maxHp, alive: u.alive };
  };

  for (const u of snapshot.initialAllies) register(u);
  for (const u of snapshot.initialEnemies) register(u);

  const dotApplier = new Map<string, string>();
  const roundImpact = new Map<number, number>();
  const addImpact = (round: number, val: number) => {
    roundImpact.set(round, (roundImpact.get(round) ?? 0) + val);
  };

  let totalHealing = 0;
  let totalShields = 0;
  let totalCrits = 0;
  let totalUlts = 0;
  let comboTriggers = 0;
  let factionAdvantageHits = 0;
  let currentRound = 1;

  for (const ev of snapshot.events) {
    switch (ev.type) {
      case 'round_start':
        currentRound = ev.round;
        break;
      case 'action': {
        currentRound = ev.round;
        if (ev.isUltimate) {
          totalUlts += 1;
          const actor = units[ev.actorUid];
          if (actor) actor.ultCasts += 1;
          addImpact(ev.round, 40);
        }
        break;
      }
      case 'damage': {
        currentRound = ev.round;
        const src = units[ev.sourceUid];
        const tgt = units[ev.targetUid];
        if (src) {
          src.damageDealt += ev.amount;
          if (ev.isCrit) src.critsLanded += 1;
        }
        if (tgt) {
          tgt.damageTaken += ev.amount;
        }
        if (liveHp[ev.targetUid]) {
          liveHp[ev.targetUid].hp = ev.targetHpAfter;
          if (ev.targetHpAfter <= 0) liveHp[ev.targetUid].alive = false;
        }
        if (ev.isCrit) totalCrits += 1;
        if (ev.isAdvantage) factionAdvantageHits += 1;
        addImpact(ev.round, ev.amount);
        break;
      }
      case 'heal': {
        currentRound = ev.round;
        totalHealing += ev.amount;
        if (!ev.fromTeamAura) {
          const src = units[ev.sourceUid];
          if (src) src.healingDone += ev.amount;
        }
        if (liveHp[ev.targetUid]) {
          liveHp[ev.targetUid].hp = ev.targetHpAfter;
        }
        addImpact(ev.round, Math.round(ev.amount * 0.6));
        break;
      }
      case 'shield': {
        currentRound = ev.round;
        totalShields += ev.amount;
        if (!ev.fromTeamAura) {
          const src = units[ev.sourceUid];
          if (src) src.shieldGranted += ev.amount;
        }
        addImpact(ev.round, Math.round(ev.amount * 0.5));
        break;
      }
      case 'status': {
        currentRound = ev.round;
        if (ev.kind === 'burn' || ev.kind === 'poison') {
          dotApplier.set(`${ev.targetUid}:${ev.kind}`, ev.sourceUid);
        }
        break;
      }
      case 'dot_tick': {
        currentRound = ev.round;
        const tgt = units[ev.targetUid];
        if (tgt) tgt.damageTaken += ev.amount;
        const applierUid = dotApplier.get(`${ev.targetUid}:${ev.kind}`);
        if (applierUid && units[applierUid]) {
          units[applierUid].dotDamage += ev.amount;
          units[applierUid].damageDealt += ev.amount;
        }
        if (liveHp[ev.targetUid]) {
          liveHp[ev.targetUid].hp = ev.targetHpAfter;
          if (ev.targetHpAfter <= 0) liveHp[ev.targetUid].alive = false;
        }
        addImpact(ev.round, ev.amount);
        break;
      }
      case 'unit_ko': {
        currentRound = ev.round;
        const fallen = units[ev.unitUid];
        if (fallen) {
          fallen.survived = false;
          fallen.hpRemainingPct = 0;
        }
        if (liveHp[ev.unitUid]) {
          liveHp[ev.unitUid].hp = 0;
          liveHp[ev.unitUid].alive = false;
        }
        if (ev.killerUid && units[ev.killerUid]) {
          units[ev.killerUid].kills += 1;
        }
        addImpact(ev.round, 350);
        break;
      }
      case 'combo_ult': {
        const r = ev.round ?? currentRound;
        currentRound = r;
        comboTriggers += 1;
        for (const cUid of ev.casterUids) {
          if (units[cUid]) units[cUid].comboContributions += 1;
        }
        addImpact(r, 250);
        break;
      }
      case 'battle_end':
        break;
    }
  }

  for (const u of Object.values(units)) {
    const state = liveHp[u.uid];
    if (state) {
      u.survived = state.alive && state.hp > 0;
      u.hpRemainingPct =
        u.survived && state.maxHp > 0
          ? Number(((state.hp / state.maxHp) * 100).toFixed(1))
          : 0;
    }
    u.mvpScore = Math.round(
      u.damageDealt +
        u.healingDone * 0.85 +
        u.shieldGranted * 0.75 +
        u.kills * 250 +
        u.critsLanded * 40 +
        u.ultCasts * 60 +
        u.comboContributions * 100 +
        (u.survived ? 120 : 0),
    );
  }

  const allies = snapshot.initialAllies.map((u) => units[u.uid]);
  const enemies = snapshot.initialEnemies.map((u) => units[u.uid]);

  const pickMvp = (list: UnitBattleMetrics[]): string | null => {
    if (list.length === 0) return null;
    let best = list[0];
    for (let i = 1; i < list.length; i++) {
      if (list[i].mvpScore > best.mvpScore) best = list[i];
    }
    return best.uid;
  };

  let turningPointRound = 1;
  let maxImpact = -1;
  for (const [r, impact] of roundImpact.entries()) {
    if (impact > maxImpact) {
      maxImpact = impact;
      turningPointRound = r;
    }
  }

  return {
    winner: snapshot.winner,
    totalRounds: snapshot.totalRounds,
    totalDamageDealt: snapshot.totalDamageDealt,
    units,
    allies,
    enemies,
    mvpAllyUid: pickMvp(allies),
    mvpEnemyUid: pickMvp(enemies),
    totalHealing,
    totalShields,
    totalCrits,
    totalUlts,
    comboTriggers,
    factionAdvantageHits,
    turningPointRound: Math.max(
      1,
      Math.min(Math.max(1, snapshot.totalRounds), turningPointRound),
    ),
  };
}

export function generateBattleHighlights(snapshot: BattleSnapshot): string[] {
  const report = analyzeBattle(snapshot);
  const highlights: string[] = [];

  const outcomeLabel =
    report.winner === 'ally'
      ? `历战 ${report.totalRounds} 回合旗开得胜，累计打出 ${report.totalDamageDealt.toLocaleString()} 点战损。`
      : `鏖战 ${report.totalRounds} 回合惜败敌阵，我方累计造成 ${report.totalDamageDealt.toLocaleString()} 点伤害。`;
  highlights.push(outcomeLabel);

  if (report.mvpAllyUid && report.units[report.mvpAllyUid]) {
    const mvp = report.units[report.mvpAllyUid];
    const parts: string[] = [];
    if (mvp.damageDealt > 0 || (mvp.healingDone === 0 && mvp.shieldGranted === 0)) {
      parts.push(`输出 ${mvp.damageDealt.toLocaleString()}`);
    }
    if (mvp.healingDone > 0) parts.push(`治疗 ${mvp.healingDone.toLocaleString()}`);
    if (mvp.shieldGranted > 0) parts.push(`护盾 ${mvp.shieldGranted.toLocaleString()}`);
    if (mvp.kills > 0) parts.push(`斩获 ${mvp.kills} 击杀`);
    highlights.push(`本战柱石「${mvp.name}」表现冠绝全军（${parts.join('、')}）。`);
  }

  if (report.comboTriggers > 0) {
    highlights.push(
      `太古合击共鸣 ${report.comboTriggers} 次，引动天地灵威重创敌阵。`,
    );
  } else if (report.totalUlts > 0) {
    highlights.push(
      `双方共倾泻 ${report.totalUlts} 次怒气绝技，触发 ${report.totalCrits} 次会心暴击。`,
    );
  }

  highlights.push(
    `战局转折点落于第 ${report.turningPointRound} 回合，攻防节奏在此刻彻底定鼎。`,
  );

  if (report.totalHealing > 0 || report.totalShields > 0) {
    highlights.push(
      `全场共构筑 ${report.totalShields.toLocaleString()} 点玄盾并维系 ${report.totalHealing.toLocaleString()} 点气血续航。`,
    );
  } else if (report.factionAdvantageHits > 0) {
    highlights.push(
      `五行相克生效 ${report.factionAdvantageHits} 次，阵营克制精准打击敌方要害。`,
    );
  }

  return highlights.slice(0, 6);
}

export function computeBattleStateAtEvent(
  snapshot: BattleSnapshot,
  eventIndex: number,
): BattleReplayFrame {
  const safeIndex = Number.isFinite(eventIndex)
    ? Math.max(0, Math.min(snapshot.events.length, Math.floor(eventIndex)))
    : 0;

  const allies = snapshot.initialAllies.map(cloneUnit);
  const enemies = snapshot.initialEnemies.map(cloneUnit);
  const units: Record<string, BattleUnitState> = {};
  for (const u of allies) units[u.uid] = u;
  for (const u of enemies) units[u.uid] = u;

  let round = 1;

  for (let i = 0; i < safeIndex; i++) {
    const ev = snapshot.events[i];
    switch (ev.type) {
      case 'round_start': {
        round = ev.round;
        if (ev.round > 1) {
          for (const u of Object.values(units)) {
            if (!u.alive || u.buffs.length === 0) continue;
            u.buffs = u.buffs
              .map((b) => ({ ...b, turns: b.turns - 1 }))
              .filter((b) => b.turns > 0);
          }
        }
        break;
      }
      case 'action': {
        round = ev.round;
        const actor = units[ev.actorUid];
        if (actor && actor.alive) {
          actor.rage = ev.isUltimate
            ? 0
            : Math.min(actor.maxRage, actor.rage + 35);
        }
        break;
      }
      case 'damage': {
        round = ev.round;
        const target = units[ev.targetUid];
        if (target) {
          target.hp = Math.max(0, Math.min(target.maxHp, ev.targetHpAfter));
          target.shield = Math.max(
            0,
            Math.min(Math.round(target.maxHp * 1.5), ev.targetShieldAfter),
          );
          if (target.hp > 0) {
            target.rage = Math.min(target.maxRage, target.rage + 20);
          } else {
            target.alive = false;
          }
        }
        break;
      }
      case 'heal': {
        round = ev.round;
        const target = units[ev.targetUid];
        if (target) {
          target.hp = Math.max(0, Math.min(target.maxHp, ev.targetHpAfter));
        }
        break;
      }
      case 'shield': {
        round = ev.round;
        const target = units[ev.targetUid];
        if (target) {
          target.shield = Math.max(
            0,
            Math.min(Math.round(target.maxHp * 1.5), ev.targetShieldAfter),
          );
        }
        break;
      }
      case 'status': {
        round = ev.round;
        const target = units[ev.targetUid];
        if (target && target.alive) {
          const existing = target.buffs.find((b) => b.kind === ev.kind);
          if (existing) {
            existing.value = Math.max(existing.value, ev.value);
            existing.turns = Math.max(existing.turns, ev.turns);
          } else {
            target.buffs.push({ kind: ev.kind, value: ev.value, turns: ev.turns });
          }
        }
        break;
      }
      case 'dot_tick': {
        round = ev.round;
        const target = units[ev.targetUid];
        if (target) {
          target.hp = Math.max(0, Math.min(target.maxHp, ev.targetHpAfter));
          if (target.hp <= 0) target.alive = false;
        }
        break;
      }
      case 'unit_ko': {
        round = ev.round;
        const unit = units[ev.unitUid];
        if (unit) {
          unit.hp = 0;
          unit.alive = false;
        }
        break;
      }
      case 'combo_ult': {
        if (ev.round !== undefined) round = ev.round;
        break;
      }
      case 'battle_end': {
        round = ev.round;
        break;
      }
    }
  }

  return {
    round,
    eventIndex: safeIndex,
    lastEvent: safeIndex > 0 ? snapshot.events[safeIndex - 1] : null,
    allies,
    enemies,
    units,
  };
}
