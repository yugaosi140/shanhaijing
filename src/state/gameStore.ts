import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { STANCE_MAP } from '../data';
import { guofengAudio } from '../audio';
import type {
  ActiveTab,
  AudioSettings,
  BattleSnapshot,
  BeastSkin,
  ChapterStage,
  EvolutionStage,
  FormationPresetId,
  FormationStanceId,
  GameState,
  OwnedBeast,
  OwnedRune,
  RuneSlot,
  SecretRealmDifficulty,
  SecretRealmNodeKind,
  SectTechState,
} from '../types/game';
import {
  batchDevourLowRarityAction,
  batchSalvageRunesAction,
  loadFormationPresetAction,
  quickUpgradeFormationAction,
  saveFormationPresetAction,
  setBeastSkinAction,
} from './batchActions';
import {
  SAVE_BACKUP_KEYS,
  recoverLatestBackup,
  saveRollingBackup,
} from './saveManager';
import {
  SAVE_STORAGE_KEY,
  applyDailyResetIfNeeded,
  autoBestFormationAction,
  autoEquipRunesAction,
  buyEggsAction,
  buyRealmMerchantOfferAction,
  claimAdventureChoiceAction,
  claimAllQuestsAction,
  claimDailyCheckInAction,
  claimFastIdleAction,
  claimIdleRewardsAction,
  claimQuestAction,
  closeRealmMerchantAction,
  computePendingIdleRewards,
  createInitialState,
  cycleBeastSkinAction,
  devourBeastsAction,
  enhanceRuneAction,
  equipArtifactAction,
  equipRuneAction,
  exportSaveCodeAction,
  forgeArtifactAction,
  forgeRuneAction,
  importSaveCodeAction,
  levelUpBeastAction,
  pickSecretRealmRelicAction,
  praySectAction,
  rebirthBeastAction,
  redeemArenaShopAction,
  resolveBattleResultAction,
  sanitizeLoadedState,
  setFormationSlotAction,
  setFormationStanceAction,
  setLeaderBeastAction,
  starUpBeastAction,
  startSecretRealmAction,
  summonBeastsAction,
  sweepStageAction,
  toggleLockBeastAction,
  triggerSecretRealmNodeAction,
  unequipRuneAction,
  updateAudioSettingsAction,
  upgradeArtifactAction,
  upgradeSectTechAction,
  type BattleResolutionReward,
  type PendingIdleRewards,
} from './gameActions';

export interface GameStoreContextValue {
  state: GameState;
  setActiveTab: (tab: ActiveTab) => void;
  getPendingIdleRewards: () => PendingIdleRewards;
  claimIdleRewards: () => PendingIdleRewards;
  summonBeasts: (count: 1 | 10) => {
    beasts: OwnedBeast[];
    newTemplateIds: string[];
    isPityTriggered: boolean;
  } | null;
  buyEggs: (count: number) => boolean;
  levelUpBeast: (uid: string, levels?: number) => boolean;
  starUpBeast: (uid: string) => boolean;
  devourBeasts: (
    targetUid: string,
    fodderUids: string[]
  ) => {
    evolved: boolean;
    newEvolution: EvolutionStage;
    expGained: number;
    bonusGainedPct: number;
  } | null;
  rebirthBeast: (uid: string) => { spiritStones: number; beastExp: number } | null;
  toggleLockBeast: (uid: string) => void;
  setFormationSlot: (slotIndex: number, uid: string | null) => void;
  autoBestFormation: () => void;
  applyFormationPreset: (
    formationUids: (string | null)[],
    stanceId?: FormationStanceId,
    artifactId?: string | null
  ) => boolean;
  resolveBattleResult: (
    mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
    snapshot: BattleSnapshot,
    stage?: ChapterStage,
    contextId?: string
  ) => BattleResolutionReward;
  claimQuest: (questId: string) => boolean;
  claimAdventureChoice: (
    eventId: string,
    choiceIndex: number
  ) => {
    spiritStones?: number;
    jade?: number;
    eggs?: number;
    beastExp?: number;
    summonedBeast?: OwnedBeast;
  } | null;
  equipArtifact: (artifactId: string | null) => void;
  upgradeArtifact: (artifactId: string) => boolean;
  forgeArtifact: () => { artifactId: string; isNew: boolean } | null;
  startSecretRealm: (difficulty?: SecretRealmDifficulty) => void;
  triggerSecretRealmNode: (nodeId: string) => {
    kind: SecretRealmNodeKind;
    stage?: ChapterStage;
    relicChoices?: string[];
    rewardText?: string;
  } | null;
  pickSecretRealmRelic: (relicId: string) => void;
  buyRealmMerchantOffer: (offerId: string) => { message: string } | null;
  closeRealmMerchant: () => void;
  claimDailyCheckIn: () => { day: number; rewardText: string } | null;
  exportSaveCode: () => string;
  importSaveCode: (code: string) => boolean;
  setFormationStance: (stanceId: FormationStanceId) => void;
  setLeaderBeast: (uid: string) => void;
  cycleBeastSkin: (uid: string) => BeastSkin | null;
  claimAllQuests: () => { count: number; rewardText: string };
  sweepStage: (stageId: string) => { spiritStones: number; beastExp: number } | null;
  claimFastIdle: () => { spiritStones: number; beastExp: number; costJade: number } | null;
  equipRune: (beastUid: string, runeUid: string) => void;
  unequipRune: (beastUid: string, slot: RuneSlot) => void;
  enhanceRune: (runeUid: string) => boolean;
  autoEquipRunes: (beastUid: string) => number;
  forgeRune: () => OwnedRune | null;
  praySect: () => { contribution: number; spiritStones: number; jade: number } | null;
  upgradeSectTech: (key: keyof SectTechState) => boolean;
  redeemArenaShop: (item: 'egg' | 'essence' | 'rune') => { message: string } | null;
  updateAudioSettings: (patch: Partial<AudioSettings>) => void;
  resetSave: () => void;
  batchSalvageRunes: (maxRarity: 'R' | 'SR') => {
    salvagedCount: number;
    spiritStones: number;
    artifactEssence: number;
  };
  quickUpgradeFormation: (maxSteps?: number) => {
    upgradedSteps: number;
    spentStones: number;
    spentExp: number;
    lowestDeployedLevel: number | null;
  };
  batchDevourLowRarity: (
    targetUid: string,
    maxFodderRarity?: 'R' | 'SR',
    limit?: number
  ) => {
    evolved: boolean;
    newEvolution: EvolutionStage;
    expGained: number;
    bonusGainedPct: number;
    consumedCount: number;
  } | null;
  setBeastSkin: (uid: string, skin: BeastSkin) => boolean;
  saveFormationPreset: (presetId: FormationPresetId, name?: string) => void;
  loadFormationPreset: (presetId: FormationPresetId) => boolean;
  createSaveBackup: () => boolean;
  recoverLatestSaveBackup: () => boolean;
  focusedBeastUid: string | null;
  openBeastInRoster: (uid: string) => void;
  clearFocusedBeast: () => void;
  requestedCodexSubTab: 'codex' | 'quests' | null;
  openCodexSubTab: (subTab: 'codex' | 'quests') => void;
  clearRequestedCodexSubTab: () => void;
}

const GameStoreContext = createContext<GameStoreContextValue | null>(null);

function loadPersistedState(): GameState {
  if (typeof window === 'undefined') {
    return createInitialState();
  }
  try {
    const storage = window.localStorage;
    if (!storage) return createInitialState();
    const raw = storage.getItem(SAVE_STORAGE_KEY);
    if (!raw) return createInitialState();
    const parsed: unknown = JSON.parse(raw);
    if (
      !parsed ||
      typeof parsed !== 'object' ||
      !Array.isArray((parsed as Partial<GameState>).beasts) ||
      (parsed as Partial<GameState>).beasts!.length === 0
    ) {
      return recoverLatestBackup() ?? createInitialState();
    }
    return sanitizeLoadedState(parsed);
  } catch {
    return recoverLatestBackup() ?? createInitialState();
  }
}

export const GameProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [state, setState] = useState<GameState>(loadPersistedState);
  const stateRef = useRef<GameState>(state);
  stateRef.current = state;
  const lastAutoBackupAtRef = useRef<number>(0);
  const [focusedBeastUid, setFocusedBeastUid] = useState<string | null>(null);
  const [requestedCodexSubTab, setRequestedCodexSubTab] = useState<
    'codex' | 'quests' | null
  >(null);

  const maybeAutoBackup = useCallback((snapshot: GameState) => {
    const now = Date.now();
    let hasBackup1 = false;
    try {
      if (typeof window !== 'undefined' && window.localStorage) {
        hasBackup1 = Boolean(window.localStorage.getItem(SAVE_BACKUP_KEYS[0]));
      }
    } catch {
      return;
    }
    if (!hasBackup1 || now - lastAutoBackupAtRef.current >= 30000) {
      if (saveRollingBackup(snapshot)) {
        lastAutoBackupAtRef.current = now;
      }
    }
  }, []);

  useEffect(() => {
    guofengAudio.setSettings(state.audio);
  }, [state.audio]);

  useEffect(() => {
    if (typeof window === 'undefined') return;
    try {
      const storage = window.localStorage;
      if (!storage) return;
      storage.setItem(SAVE_STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore storage quota or SecurityError in strict privacy modes / sandboxed iframes
    }
  }, [state]);

  const applyMutation = useCallback(
    (updater: (prev: GameState) => GameState): GameState => {
      const next = updater(stateRef.current);
      if (next !== stateRef.current) {
        stateRef.current = next;
        setState(next);
      }
      return next;
    },
    []
  );

  useEffect(() => {
    const checkDailyReset = () => {
      applyMutation((prev) => applyDailyResetIfNeeded(prev));
    };
    checkDailyReset();

    if (typeof window === 'undefined') return;
    const handleVisibilityChange = () => {
      if (
        typeof document === 'undefined' ||
        document.visibilityState === 'visible'
      ) {
        checkDailyReset();
      }
    };

    window.addEventListener('focus', checkDailyReset);
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', handleVisibilityChange);
    }
    const midnightTimer = window.setInterval(checkDailyReset, 60_000);
    return () => {
      window.clearInterval(midnightTimer);
      window.removeEventListener('focus', checkDailyReset);
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', handleVisibilityChange);
      }
    };
  }, [applyMutation]);

  const setActiveTab = useCallback(
    (tab: ActiveTab) => {
      applyMutation((prev) => ({ ...prev, activeTab: tab }));
    },
    [applyMutation]
  );

  const getPendingIdleRewards = useCallback(() => {
    return computePendingIdleRewards(stateRef.current);
  }, []);

  const claimIdleRewards = useCallback(() => {
    const { nextState, claimed } = claimIdleRewardsAction(stateRef.current);
    applyMutation(() => nextState);
    return claimed;
  }, [applyMutation]);

  const summonBeasts = useCallback(
    (count: 1 | 10) => {
      const outcome = summonBeastsAction(stateRef.current, count);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      maybeAutoBackup(outcome.nextState);
      return {
        beasts: outcome.beasts,
        newTemplateIds: outcome.newTemplateIds,
        isPityTriggered: outcome.isPityTriggered,
      };
    },
    [applyMutation, maybeAutoBackup]
  );

  const buyEggs = useCallback(
    (count: number) => {
      const nextState = buyEggsAction(stateRef.current, count);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const levelUpBeast = useCallback(
    (uid: string, levels = 1) => {
      const nextState = levelUpBeastAction(stateRef.current, uid, levels);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const starUpBeast = useCallback(
    (uid: string) => {
      const nextState = starUpBeastAction(stateRef.current, uid);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const devourBeasts = useCallback(
    (targetUid: string, fodderUids: string[]) => {
      const outcome = devourBeastsAction(
        stateRef.current,
        targetUid,
        fodderUids
      );
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return {
        evolved: outcome.evolved,
        newEvolution: outcome.newEvolution,
        expGained: outcome.expGained,
        bonusGainedPct: outcome.bonusGainedPct,
      };
    },
    [applyMutation]
  );

  const rebirthBeast = useCallback(
    (uid: string) => {
      const outcome = rebirthBeastAction(stateRef.current, uid);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return {
        spiritStones: outcome.spiritStones,
        beastExp: outcome.beastExp,
      };
    },
    [applyMutation]
  );

  const toggleLockBeast = useCallback(
    (uid: string) => {
      applyMutation((prev) => toggleLockBeastAction(prev, uid));
    },
    [applyMutation]
  );

  const setFormationSlot = useCallback(
    (slotIndex: number, uid: string | null) => {
      applyMutation((prev) => setFormationSlotAction(prev, slotIndex, uid));
    },
    [applyMutation]
  );

  const autoBestFormation = useCallback(() => {
    applyMutation((prev) => autoBestFormationAction(prev));
  }, [applyMutation]);

  const applyFormationPreset = useCallback(
    (
      formationUids: (string | null)[],
      stanceId?: FormationStanceId,
      artifactId?: string | null
    ): boolean => {
      let applied = false;
      applyMutation((prev) => {
        const validSet = new Set(prev.beasts.map((b) => b.uid));
        const seen = new Set<string>();
        const nextFormation: (string | null)[] = [null, null, null, null, null];
        for (let i = 0; i < 5; i++) {
          const candidate = formationUids[i] ?? null;
          if (candidate && validSet.has(candidate) && !seen.has(candidate)) {
            nextFormation[i] = candidate;
            seen.add(candidate);
          }
        }
        if (seen.size === 0) return prev;
        applied = true;

        const nextStance =
          stanceId && STANCE_MAP[stanceId] ? stanceId : prev.stanceId;
        const ownsArtifact =
          artifactId && prev.artifacts.some((a) => a.artifactId === artifactId);
        const nextArtifact = ownsArtifact ? artifactId : prev.equippedArtifactId;

        return {
          ...prev,
          formation: nextFormation,
          stanceId: nextStance,
          equippedArtifactId: nextArtifact,
        };
      });
      return applied;
    },
    [applyMutation]
  );

  const resolveBattleResult = useCallback(
    (
      mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena',
      snapshot: BattleSnapshot,
      stage?: ChapterStage,
      contextId?: string
    ) => {
      const { nextState, reward } = resolveBattleResultAction(
        stateRef.current,
        mode,
        snapshot,
        stage,
        contextId
      );
      applyMutation(() => nextState);
      maybeAutoBackup(nextState);
      return reward;
    },
    [applyMutation, maybeAutoBackup]
  );

  const claimQuest = useCallback(
    (questId: string) => {
      const nextState = claimQuestAction(stateRef.current, questId);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const claimAdventureChoice = useCallback(
    (eventId: string, choiceIndex: number) => {
      const outcome = claimAdventureChoiceAction(
        stateRef.current,
        eventId,
        choiceIndex
      );
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return outcome.rewards;
    },
    [applyMutation]
  );

  const equipArtifact = useCallback(
    (artifactId: string | null) => {
      applyMutation((prev) => equipArtifactAction(prev, artifactId));
    },
    [applyMutation]
  );

  const upgradeArtifact = useCallback(
    (artifactId: string) => {
      const nextState = upgradeArtifactAction(stateRef.current, artifactId);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const forgeArtifact = useCallback(() => {
    const outcome = forgeArtifactAction(stateRef.current);
    if (!outcome) return null;
    applyMutation(() => outcome.nextState);
    maybeAutoBackup(outcome.nextState);
    return {
      artifactId: outcome.artifactId,
      isNew: outcome.isNew,
    };
  }, [applyMutation, maybeAutoBackup]);

  const startSecretRealm = useCallback(
    (difficulty: SecretRealmDifficulty = 'normal') => {
      applyMutation((prev) => startSecretRealmAction(prev, difficulty));
    },
    [applyMutation]
  );

  const triggerSecretRealmNode = useCallback(
    (nodeId: string) => {
      const outcome = triggerSecretRealmNodeAction(stateRef.current, nodeId);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return outcome.result;
    },
    [applyMutation]
  );

  const pickSecretRealmRelic = useCallback(
    (relicId: string) => {
      const nextState = pickSecretRealmRelicAction(stateRef.current, relicId);
      if (!nextState) return;
      applyMutation(() => nextState);
    },
    [applyMutation]
  );

  const buyRealmMerchantOffer = useCallback(
    (offerId: string) => {
      const outcome = buyRealmMerchantOfferAction(stateRef.current, offerId);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return { message: outcome.message };
    },
    [applyMutation]
  );

  const closeRealmMerchant = useCallback(() => {
    applyMutation((prev) => closeRealmMerchantAction(prev));
  }, [applyMutation]);

  const claimDailyCheckIn = useCallback(() => {
    const outcome = claimDailyCheckInAction(stateRef.current);
    if (!outcome) return null;
    applyMutation(() => outcome.nextState);
    maybeAutoBackup(outcome.nextState);
    return {
      day: outcome.day,
      rewardText: outcome.rewardText,
    };
  }, [applyMutation, maybeAutoBackup]);

  const exportSaveCode = useCallback(() => {
    return exportSaveCodeAction(stateRef.current);
  }, []);

  const importSaveCode = useCallback(
    (code: string) => {
      const imported = importSaveCodeAction(code);
      if (!imported) return false;
      saveRollingBackup(stateRef.current);
      applyMutation(() => imported);
      return true;
    },
    [applyMutation]
  );

  const setFormationStance = useCallback(
    (stanceId: FormationStanceId) => {
      applyMutation((prev) => setFormationStanceAction(prev, stanceId));
    },
    [applyMutation]
  );

  const setLeaderBeast = useCallback(
    (uid: string) => {
      applyMutation((prev) => setLeaderBeastAction(prev, uid));
    },
    [applyMutation]
  );

  const cycleBeastSkin = useCallback(
    (uid: string) => {
      const outcome = cycleBeastSkinAction(stateRef.current, uid);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return outcome.nextSkin;
    },
    [applyMutation]
  );

  const claimAllQuests = useCallback(() => {
    const outcome = claimAllQuestsAction(stateRef.current);
    if (outcome.count > 0) {
      applyMutation(() => outcome.nextState);
    }
    return {
      count: outcome.count,
      rewardText: outcome.rewardText,
    };
  }, [applyMutation]);

  const sweepStage = useCallback(
    (stageId: string) => {
      const outcome = sweepStageAction(stateRef.current, stageId);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return {
        spiritStones: outcome.spiritStones,
        beastExp: outcome.beastExp,
      };
    },
    [applyMutation]
  );

  const claimFastIdle = useCallback(() => {
    const outcome = claimFastIdleAction(stateRef.current);
    if (!outcome) return null;
    applyMutation(() => outcome.nextState);
    return {
      spiritStones: outcome.spiritStones,
      beastExp: outcome.beastExp,
      costJade: outcome.costJade,
    };
  }, [applyMutation]);

  const equipRune = useCallback(
    (beastUid: string, runeUid: string) => {
      applyMutation((prev) => equipRuneAction(prev, beastUid, runeUid));
    },
    [applyMutation]
  );

  const unequipRune = useCallback(
    (beastUid: string, slot: RuneSlot) => {
      applyMutation((prev) => unequipRuneAction(prev, beastUid, slot));
    },
    [applyMutation]
  );

  const enhanceRune = useCallback(
    (runeUid: string) => {
      const nextState = enhanceRuneAction(stateRef.current, runeUid);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const autoEquipRunes = useCallback(
    (beastUid: string) => {
      const outcome = autoEquipRunesAction(stateRef.current, beastUid);
      applyMutation(() => outcome.nextState);
      return outcome.equippedCount;
    },
    [applyMutation]
  );

  const forgeRune = useCallback(() => {
    const outcome = forgeRuneAction(stateRef.current);
    if (!outcome) return null;
    applyMutation(() => outcome.nextState);
    return outcome.rune;
  }, [applyMutation]);

  const praySect = useCallback(() => {
    const outcome = praySectAction(stateRef.current);
    if (!outcome) return null;
    applyMutation(() => outcome.nextState);
    return {
      contribution: outcome.contribution,
      spiritStones: outcome.spiritStones,
      jade: outcome.jade,
    };
  }, [applyMutation]);

  const upgradeSectTech = useCallback(
    (key: keyof SectTechState) => {
      const nextState = upgradeSectTechAction(stateRef.current, key);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const redeemArenaShop = useCallback(
    (item: 'egg' | 'essence' | 'rune') => {
      const outcome = redeemArenaShopAction(stateRef.current, item);
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return { message: outcome.message };
    },
    [applyMutation]
  );

  const updateAudioSettings = useCallback(
    (patch: Partial<AudioSettings>) => {
      applyMutation((prev) => updateAudioSettingsAction(prev, patch));
    },
    [applyMutation]
  );

  const resetSave = useCallback(() => {
    saveRollingBackup(stateRef.current);
    const fresh = createInitialState();
    applyMutation(() => fresh);
    if (typeof window === 'undefined') return;
    try {
      const storage = window.localStorage;
      if (!storage) return;
      storage.setItem(SAVE_STORAGE_KEY, JSON.stringify(fresh));
    } catch {
      // Ignore storage quota or SecurityError in strict privacy modes / sandboxed iframes
    }
  }, [applyMutation]);

  const batchSalvageRunes = useCallback(
    (maxRarity: 'R' | 'SR') => {
      const outcome = batchSalvageRunesAction(stateRef.current, maxRarity);
      if (outcome.salvagedCount > 0) {
        applyMutation(() => outcome.nextState);
      }
      return {
        salvagedCount: outcome.salvagedCount,
        spiritStones: outcome.spiritStones,
        artifactEssence: outcome.artifactEssence,
      };
    },
    [applyMutation]
  );

  const quickUpgradeFormation = useCallback(
    (maxSteps = 20) => {
      const outcome = quickUpgradeFormationAction(stateRef.current, maxSteps);
      if (outcome.upgradedSteps > 0) {
        applyMutation(() => outcome.nextState);
      }
      return {
        upgradedSteps: outcome.upgradedSteps,
        spentStones: outcome.spentStones,
        spentExp: outcome.spentExp,
        lowestDeployedLevel: outcome.lowestDeployedLevel,
      };
    },
    [applyMutation]
  );

  const batchDevourLowRarity = useCallback(
    (
      targetUid: string,
      maxFodderRarity: 'R' | 'SR' = 'R',
      limit = 6
    ) => {
      const outcome = batchDevourLowRarityAction(
        stateRef.current,
        targetUid,
        maxFodderRarity,
        limit
      );
      if (!outcome) return null;
      applyMutation(() => outcome.nextState);
      return {
        evolved: outcome.evolved,
        newEvolution: outcome.newEvolution,
        expGained: outcome.expGained,
        bonusGainedPct: outcome.bonusGainedPct,
        consumedCount: outcome.consumedCount,
      };
    },
    [applyMutation]
  );

  const setBeastSkin = useCallback(
    (uid: string, skin: BeastSkin) => {
      const nextState = setBeastSkinAction(stateRef.current, uid, skin);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const saveFormationPreset = useCallback(
    (presetId: FormationPresetId, name?: string) => {
      applyMutation((prev) => saveFormationPresetAction(prev, presetId, name));
    },
    [applyMutation]
  );

  const loadFormationPreset = useCallback(
    (presetId: FormationPresetId) => {
      const nextState = loadFormationPresetAction(stateRef.current, presetId);
      if (!nextState) return false;
      applyMutation(() => nextState);
      return true;
    },
    [applyMutation]
  );

  const createSaveBackup = useCallback(() => {
    const ok = saveRollingBackup(stateRef.current);
    if (ok) {
      lastAutoBackupAtRef.current = Date.now();
    }
    return ok;
  }, []);

  const recoverLatestSaveBackup = useCallback(() => {
    const recovered = recoverLatestBackup();
    if (!recovered) return false;
    applyMutation((prev) => ({ ...recovered, activeTab: prev.activeTab }));
    return true;
  }, [applyMutation]);

  const openBeastInRoster = useCallback(
    (uid: string) => {
      setFocusedBeastUid(uid);
      applyMutation((prev) => ({ ...prev, activeTab: 'beasts' }));
    },
    [applyMutation]
  );

  const clearFocusedBeast = useCallback(() => {
    setFocusedBeastUid(null);
  }, []);

  const openCodexSubTab = useCallback(
    (subTab: 'codex' | 'quests') => {
      setRequestedCodexSubTab(subTab);
      applyMutation((prev) => ({ ...prev, activeTab: 'codex' }));
    },
    [applyMutation]
  );

  const clearRequestedCodexSubTab = useCallback(() => {
    setRequestedCodexSubTab(null);
  }, []);

  return React.createElement(
    GameStoreContext.Provider,
    {
      value: {
        state,
        setActiveTab,
        getPendingIdleRewards,
        claimIdleRewards,
        summonBeasts,
        buyEggs,
        levelUpBeast,
        starUpBeast,
        devourBeasts,
        rebirthBeast,
        toggleLockBeast,
        setFormationSlot,
        autoBestFormation,
        applyFormationPreset,
        resolveBattleResult,
        claimQuest,
        claimAdventureChoice,
        equipArtifact,
        upgradeArtifact,
        forgeArtifact,
        startSecretRealm,
        triggerSecretRealmNode,
        pickSecretRealmRelic,
        buyRealmMerchantOffer,
        closeRealmMerchant,
        claimDailyCheckIn,
        exportSaveCode,
        importSaveCode,
        setFormationStance,
        setLeaderBeast,
        cycleBeastSkin,
        claimAllQuests,
        sweepStage,
        claimFastIdle,
        equipRune,
        unequipRune,
        enhanceRune,
        autoEquipRunes,
        forgeRune,
        praySect,
        upgradeSectTech,
        redeemArenaShop,
        updateAudioSettings,
        resetSave,
        batchSalvageRunes,
        quickUpgradeFormation,
        batchDevourLowRarity,
        setBeastSkin,
        saveFormationPreset,
        loadFormationPreset,
        createSaveBackup,
        recoverLatestSaveBackup,
        focusedBeastUid,
        openBeastInRoster,
        clearFocusedBeast,
        requestedCodexSubTab,
        openCodexSubTab,
        clearRequestedCodexSubTab,
      },
    },
    children
  );
};

export function useGameStore(): GameStoreContextValue {
  const ctx = useContext(GameStoreContext);
  if (!ctx) {
    throw new Error('useGameStore must be used within GameProvider');
  }
  return ctx;
}
