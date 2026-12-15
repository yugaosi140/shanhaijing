export type Faction = 'sihai' | 'bahuang' | 'jiuzhou' | 'taigu' | 'hundun';

export type BeastRole = 'tank' | 'warrior' | 'mage' | 'assassin' | 'support';

export type Rarity = 'R' | 'SR' | 'SSR' | 'UR' | 'SP';

export type EvolutionStage = 0 | 1 | 2 | 3;

export type SkillEffectType =
  | 'damage'
  | 'aoe_damage'
  | 'heal'
  | 'aoe_heal'
  | 'shield'
  | 'buff_atk'
  | 'buff_def'
  | 'debuff_def'
  | 'burn'
  | 'poison'
  | 'stun'
  | 'lifesteal';

export type VfxStyle =
  | 'fire'
  | 'water'
  | 'thunder'
  | 'wind'
  | 'ink'
  | 'gold'
  | 'void'
  | 'jade';

export interface SkillEffect {
  kind: SkillEffectType;
  chance: number;
  value: number;
  duration?: number;
}

export interface SkillDef {
  id: string;
  name: string;
  description: string;
  type: 'basic' | 'ultimate' | 'passive';
  target:
    | 'enemy_front'
    | 'enemy_lowest_hp'
    | 'enemy_back'
    | 'enemy_all'
    | 'ally_lowest_hp'
    | 'ally_all'
    | 'self';
  multiplier: number;
  effects: SkillEffect[];
  vfxStyle: VfxStyle;
}

export type BeastMotif =
  | 'dragon'
  | 'fox'
  | 'whale'
  | 'bird'
  | 'tiger'
  | 'turtle'
  | 'fiend'
  | 'kirin'
  | 'giant'
  | 'serpent';

export interface BeastVisualConfig {
  primaryColor: string;
  secondaryColor: string;
  accentColor: string;
  auraColor: string;
  motif: BeastMotif;
}

export interface BeastEvolutionDef {
  stage: EvolutionStage;
  name: string;
  title: string;
  scaleBonus: number;
  statMult: number;
}

export interface BeastTemplate {
  id: string;
  name: string;
  title: string;
  faction: Faction;
  role: BeastRole;
  rarity: Rarity;
  baseStats: {
    hp: number;
    atk: number;
    def: number;
    spd: number;
    crit: number;
    critDmg: number;
  };
  growth: {
    hp: number;
    atk: number;
    def: number;
  };
  basicSkillId: string;
  ultimateSkillId: string;
  passiveSkillId: string;
  evolutions: BeastEvolutionDef[];
  loreOriginal: string;
  loreModern: string;
  visual: BeastVisualConfig;
}

export type BeastSkin = 'classic' | 'gilded' | 'ink';

export interface WorldBossTier {
  id: string;
  minDamage: number;
  label: string;
  jade: number;
  essence: number;
}

export interface OwnedBeast {
  uid: string;
  templateId: string;
  level: number;
  exp: number;
  stars: number;
  evolution: EvolutionStage;
  devourCount: number;
  devourBonusPct: number;
  locked?: boolean;
  skin?: BeastSkin;
  obtainedAt: number;
}

export interface ComputedStats {
  maxHp: number;
  atk: number;
  def: number;
  spd: number;
  crit: number;
  critDmg: number;
  power: number;
}

export type StageBackdrop = 'nanshan' | 'xishan' | 'kunlun' | 'guixu' | 'dahuang';

export interface StageEnemySpec {
  templateId: string;
  level: number;
  stars: number;
  evolution: EvolutionStage;
  slotIndex: number;
  statScale?: number;
}

export interface ChapterStage {
  id: string;
  chapterIndex: number;
  chapterName: string;
  stageIndex: number;
  name: string;
  isBoss: boolean;
  backdrop: StageBackdrop;
  enemies: StageEnemySpec[];
  rewards: {
    spiritStones: number;
    beastExp: number;
    eggs?: number;
    jade?: number;
  };
  idlePerMin: {
    spiritStones: number;
    beastExp: number;
  };
}

export interface BattleBuff {
  kind: SkillEffectType;
  value: number;
  turns: number;
}

export interface BattleUnitState {
  uid: string;
  templateId: string;
  name: string;
  side: 'ally' | 'enemy';
  slotIndex: number;
  faction: Faction;
  role: BeastRole;
  rarity: Rarity;
  evolution: EvolutionStage;
  maxHp: number;
  hp: number;
  atk: number;
  def: number;
  spd: number;
  crit: number;
  critDmg: number;
  rage: number;
  maxRage: number;
  shield: number;
  buffs: BattleBuff[];
  alive: boolean;
  skin?: BeastSkin;
  visual: BeastVisualConfig;
}

export type BattleEvent =
  | {
      type: 'round_start';
      round: number;
    }
  | {
      type: 'action';
      round: number;
      actorUid: string;
      skillId: string;
      skillName: string;
      isUltimate: boolean;
      vfxStyle: VfxStyle;
      targetUids: string[];
    }
  | {
      type: 'damage';
      round: number;
      sourceUid: string;
      targetUid: string;
      amount: number;
      isCrit: boolean;
      isAdvantage: boolean;
      shieldAbsorbed?: number;
      targetHpAfter: number;
      targetShieldAfter: number;
      targetMaxHp: number;
    }
  | {
      type: 'heal';
      round: number;
      sourceUid: string;
      targetUid: string;
      amount: number;
      targetHpAfter: number;
      targetMaxHp: number;
      fromTeamAura?: boolean;
    }
  | {
      type: 'shield';
      round: number;
      sourceUid: string;
      targetUid: string;
      amount: number;
      targetShieldAfter: number;
      fromTeamAura?: boolean;
    }
  | {
      type: 'status';
      round: number;
      sourceUid: string;
      targetUid: string;
      kind: SkillEffectType;
      value: number;
      turns: number;
    }
  | {
      type: 'dot_tick';
      round: number;
      targetUid: string;
      kind: 'burn' | 'poison';
      amount: number;
      targetHpAfter: number;
      targetMaxHp: number;
    }
  | {
      type: 'unit_ko';
      round: number;
      unitUid: string;
      killerUid?: string;
    }
  | {
      type: 'combo_ult';
      round?: number;
      side: 'ally' | 'enemy';
      comboId: string;
      comboName: string;
      casterUids: string[];
      casterNames: string[];
      vfxStyle: VfxStyle;
      targetUids: string[];
    }
  | {
      type: 'battle_end';
      round: number;
      winner: 'ally' | 'enemy';
      totalDamageDealt: number;
    };

export interface ComboUltDef {
  id: string;
  name: string;
  title: string;
  requiredBeastIds: string[];
  description: string;
  vfxStyle: VfxStyle;
  multiplier: number;
  bonusHealPct?: number;
  bonusShieldPct?: number;
  bonusEffect?: SkillEffectType;
}

export interface BattleSnapshot {
  initialAllies: BattleUnitState[];
  initialEnemies: BattleUnitState[];
  events: BattleEvent[];
  winner: 'ally' | 'enemy';
  totalRounds: number;
  totalDamageDealt: number;
  backdrop: ChapterStage['backdrop'];
  activeCombos?: string[];
}

export interface BondDef {
  id: string;
  name: string;
  description: string;
  type: 'faction' | 'synergy';
  requiredFaction?: Faction;
  requiredCount?: number;
  requiredTemplateIds?: string[];
  bonuses: {
    hpPct?: number;
    atkPct?: number;
    defPct?: number;
    spdFlat?: number;
    critPct?: number;
  };
}

export type QuestMetric =
  | 'summons'
  | 'devours'
  | 'battles_won'
  | 'tower_floor'
  | 'codex_count'
  | 'max_level'
  | 'boss_battles';

export interface QuestDef {
  id: string;
  title: string;
  description: string;
  category: 'daily' | 'achievement';
  metric: QuestMetric;
  target: number;
  rewards: {
    spiritStones?: number;
    jade?: number;
    eggs?: number;
    beastExp?: number;
  };
}

export interface AdventureChoice {
  label: string;
  description: string;
  rewards: {
    spiritStones?: number;
    jade?: number;
    eggs?: number;
    beastExp?: number;
  };
  guaranteedRarity?: Rarity;
}

export interface AdventureEvent {
  id: string;
  title: string;
  description: string;
  backdrop: StageBackdrop;
  choices: AdventureChoice[];
}

export type ActiveTab =
  | 'home'
  | 'summon'
  | 'beasts'
  | 'formation'
  | 'dungeon'
  | 'codex';

export interface AudioSettings {
  bgmEnabled: boolean;
  sfxEnabled: boolean;
  volume: number;
}

export type ArtifactEffectKind =
  | 'team_shield_start'
  | 'team_rage_start'
  | 'execute_dmg'
  | 'burn_amp'
  | 'heal_amp'
  | 'lifesteal_aura'
  | 'crit_amp'
  | 'reflect_shield';

export interface ArtifactDef {
  id: string;
  name: string;
  title: string;
  rarity: Rarity;
  description: string;
  passiveKind: ArtifactEffectKind;
  baseStatBonus: {
    hpPct?: number;
    atkPct?: number;
    defPct?: number;
    spdFlat?: number;
    critPct?: number;
  };
  effectBaseValue: number;
  effectPerLevel: number;
  visualColor: string;
}

export interface OwnedArtifact {
  artifactId: string;
  level: number;
  shards: number;
}

export interface RelicDef {
  id: string;
  name: string;
  rarity: Rarity;
  description: string;
  bonus: {
    hpPct?: number;
    atkPct?: number;
    defPct?: number;
    critPct?: number;
    critDmgPct?: number;
    startRage?: number;
    roundHealPct?: number;
  };
}

export type SecretRealmDifficulty = 'normal' | 'hard' | 'abyss';

export type SecretRealmNodeKind =
  | 'battle'
  | 'elite'
  | 'relic'
  | 'spring'
  | 'merchant'
  | 'boss';

export interface SecretRealmNode {
  id: string;
  layer: 0 | 1 | 2 | 3 | 4;
  index: number;
  kind: SecretRealmNodeKind;
  title: string;
  completed: boolean;
  unlocked: boolean;
}

export interface RealmMerchantOffer {
  id: string;
  label: string;
  costStones: number;
  kind: 'egg' | 'essence' | 'rune';
  bought: boolean;
}

export interface SecretRealmRun {
  seed: number;
  currentLayer: number;
  nodes: SecretRealmNode[];
  relicIds: string[];
  pendingRelicChoices: string[] | null;
  hpBonusPct: number;
  completed: boolean;
  clearsTotal: number;
  difficulty?: SecretRealmDifficulty;
  merchantOffers?: RealmMerchantOffer[] | null;
}

export type FormationStanceId = 'bagua' | 'fengshi' | 'heyi' | 'jiugong';

export interface FormationStanceDef {
  id: FormationStanceId;
  name: string;
  subtitle: string;
  description: string;
  frontBonus: {
    hpPct?: number;
    atkPct?: number;
    defPct?: number;
  };
  backBonus: {
    hpPct?: number;
    atkPct?: number;
    defPct?: number;
  };
  teamBonus: {
    spdFlat?: number;
    critPct?: number;
    startRage?: number;
    healAmpPct?: number;
  };
}

export type RuneSlot = 'jiao' | 'zhao' | 'yu' | 'jia';

export type RuneSetId = 'pojun' | 'xuanming' | 'jifeng' | 'niepan';

export interface OwnedRune {
  uid: string;
  slot: RuneSlot;
  setId: RuneSetId;
  rarity: Rarity;
  level: number;
  mainStat: {
    hp?: number;
    atk?: number;
    def?: number;
    spd?: number;
    crit?: number;
  };
  obtainedAt: number;
}

export interface RuneSetDef {
  id: RuneSetId;
  name: string;
  title: string;
  color: string;
  bonus2Desc: string;
  bonus4Desc: string;
  bonus2: {
    atkPct?: number;
    hpPct?: number;
    defPct?: number;
    spdFlat?: number;
    critPct?: number;
  };
  bonus4Kind: 'crit_dmg_amp' | 'round1_shield' | 'start_rage_spd' | 'round_regen';
}

export type ArenaTier = '凡境' | '灵玄' | '地煞' | '天罡' | '洪荒' | '太古至尊';

export interface ArenaRival {
  id: string;
  name: string;
  title: string;
  tier: ArenaTier;
  rankTarget: number;
  powerHint: number;
  backdrop: ChapterStage['backdrop'];
  enemies: ChapterStage['enemies'];
  rewardMedals: number;
  rewardJade: number;
}

export interface SectTechState {
  atkLv: number;
  hpLv: number;
  idleLv: number;
  critLv: number;
}

export type FormationPresetId = 'main' | 'arena' | 'boss';

export interface FormationPreset {
  id: FormationPresetId;
  name: string;
  formation: (string | null)[];
  stanceId: FormationStanceId;
  artifactId: string | null;
  updatedAt: number;
}

export interface BattleHistoryEntry {
  id: string;
  mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena';
  stageName: string;
  won: boolean;
  totalRounds: number;
  totalDamageDealt: number;
  timestamp: number;
  mvpTemplateId?: string;
}

export interface GameState {
  version: number;
  activeTab: ActiveTab;
  spiritStones: number;
  jade: number;
  eggs: number;
  beastExpPool: number;
  beasts: OwnedBeast[];
  formation: (string | null)[];
  codexUnlocked: string[];
  currentStageIndex: number;
  clearedStageIds: string[];
  towerFloor: number;
  worldBossBestDamage: number;
  worldBossAttemptsToday: number;
  totalWorldBossBattles?: number;
  pityCounter: number;
  totalSummons: number;
  totalDevours: number;
  totalBattlesWon: number;
  totalBossBattles: number;
  claimedQuestIds: string[];
  completedAdventureIds: string[];
  lastIdleClaimAt: number;
  audio: AudioSettings;
  createdAt: number;
  artifactEssence: number;
  artifacts: OwnedArtifact[];
  equippedArtifactId: string | null;
  secretRealm: SecretRealmRun | null;
  checkInDaysClaimed: number;
  lastCheckInDate: string | null;
  stanceId: FormationStanceId;
  fastIdleUsesToday: number;
  runes: OwnedRune[];
  equippedRunes: Record<string, Partial<Record<RuneSlot, string>>>;
  arenaRank: number;
  arenaMedals: number;
  arenaWinsToday: number;
  sectLevel: number;
  sectContribution: number;
  sectPrayedDate: string | null;
  sectTech: SectTechState;
  lastDailyResetDate?: string | null;
  formationPresets?: FormationPreset[];
  recentBattles?: BattleHistoryEntry[];
}
