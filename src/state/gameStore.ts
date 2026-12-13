import React, {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from 'react';
import { guofengAudio } from '../audio';
import type {
  ActiveTab,
  AudioSettings,
  BattleSnapshot,
  BeastSkin,
  ChapterStage,
  EvolutionStage,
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
  SAVE_STORAGE_KEY,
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
}

const GameStoreContext = createContext<GameStoreContextValue | null>(null);

function loadPersistedState(): GameState {
  if (typeof window === 'undefined' || !window.localStorage) {
    return createInitialState();
  }
  try {
    const raw = window.localStorage.getItem(SAVE_STORAGE_KEY);
    if (!raw) return createInitialState();
    return sanitizeLoadedState(JSON.parse(raw));
  } catch {
    return createInitialState();
  }
}

export const GameProvider: React.FC<{ children: React.ReactNode }> = ({
  children,
}) => {
  const [state, setState] = useState<GameState>(loadPersistedState);
  const stateRef = useRef<GameState>(state);
  stateRef.current = state;

  useEffect(() => {
    guofengAudio.setSettings(state.audio);
  }, [state.audio]);

  useEffect(() => {
    if (typeof window === 'undefined' || !window.localStorage) return;
    try {
      window.localStorage.setItem(SAVE_STORAGE_KEY, JSON.stringify(state));
    } catch {
      // Ignore storage quota errors
    }
  }, [state]);

  const setActiveTab = useCallback((tab: ActiveTab) => {
    setState((prev) => ({ ...prev, activeTab: tab }));
  }, []);

  const getPendingIdleRewards = useCallback(() => {
    return computePendingIdleRewards(stateRef.current);
  }, []);

  const claimIdleRewards = useCallback(() => {
    const { nextState, claimed } = claimIdleRewardsAction(stateRef.current);
    stateRef.current = nextState;
    setState(nextState);
    return claimed;
  }, []);

  const summonBeasts = useCallback((count: 1 | 10) => {
    const outcome = summonBeastsAction(stateRef.current, count);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      beasts: outcome.beasts,
      newTemplateIds: outcome.newTemplateIds,
      isPityTriggered: outcome.isPityTriggered,
    };
  }, []);

  const buyEggs = useCallback((count: number) => {
    const nextState = buyEggsAction(stateRef.current, count);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const levelUpBeast = useCallback((uid: string, levels = 1) => {
    const nextState = levelUpBeastAction(stateRef.current, uid, levels);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const starUpBeast = useCallback((uid: string) => {
    const nextState = starUpBeastAction(stateRef.current, uid);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const devourBeasts = useCallback((targetUid: string, fodderUids: string[]) => {
    const outcome = devourBeastsAction(stateRef.current, targetUid, fodderUids);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      evolved: outcome.evolved,
      newEvolution: outcome.newEvolution,
      expGained: outcome.expGained,
      bonusGainedPct: outcome.bonusGainedPct,
    };
  }, []);

  const rebirthBeast = useCallback((uid: string) => {
    const outcome = rebirthBeastAction(stateRef.current, uid);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      spiritStones: outcome.spiritStones,
      beastExp: outcome.beastExp,
    };
  }, []);

  const toggleLockBeast = useCallback((uid: string) => {
    setState((prev) => toggleLockBeastAction(prev, uid));
  }, []);

  const setFormationSlot = useCallback(
    (slotIndex: number, uid: string | null) => {
      setState((prev) => setFormationSlotAction(prev, slotIndex, uid));
    },
    []
  );

  const autoBestFormation = useCallback(() => {
    setState((prev) => autoBestFormationAction(prev));
  }, []);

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
      stateRef.current = nextState;
      setState(nextState);
      return reward;
    },
    []
  );

  const claimQuest = useCallback((questId: string) => {
    const nextState = claimQuestAction(stateRef.current, questId);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const claimAdventureChoice = useCallback(
    (eventId: string, choiceIndex: number) => {
      const outcome = claimAdventureChoiceAction(
        stateRef.current,
        eventId,
        choiceIndex
      );
      if (!outcome) return null;
      stateRef.current = outcome.nextState;
      setState(outcome.nextState);
      return outcome.rewards;
    },
    []
  );

  const equipArtifact = useCallback((artifactId: string | null) => {
    setState((prev) => equipArtifactAction(prev, artifactId));
  }, []);

  const upgradeArtifact = useCallback((artifactId: string) => {
    const nextState = upgradeArtifactAction(stateRef.current, artifactId);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const forgeArtifact = useCallback(() => {
    const outcome = forgeArtifactAction(stateRef.current);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      artifactId: outcome.artifactId,
      isNew: outcome.isNew,
    };
  }, []);

  const startSecretRealm = useCallback(
    (difficulty: SecretRealmDifficulty = 'normal') => {
      setState((prev) => startSecretRealmAction(prev, difficulty));
    },
    []
  );

  const triggerSecretRealmNode = useCallback((nodeId: string) => {
    const outcome = triggerSecretRealmNodeAction(stateRef.current, nodeId);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return outcome.result;
  }, []);

  const pickSecretRealmRelic = useCallback((relicId: string) => {
    const nextState = pickSecretRealmRelicAction(stateRef.current, relicId);
    if (!nextState) return;
    stateRef.current = nextState;
    setState(nextState);
  }, []);

  const buyRealmMerchantOffer = useCallback((offerId: string) => {
    const outcome = buyRealmMerchantOfferAction(stateRef.current, offerId);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return { message: outcome.message };
  }, []);

  const closeRealmMerchant = useCallback(() => {
    setState((prev) => closeRealmMerchantAction(prev));
  }, []);

  const claimDailyCheckIn = useCallback(() => {
    const outcome = claimDailyCheckInAction(stateRef.current);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      day: outcome.day,
      rewardText: outcome.rewardText,
    };
  }, []);

  const exportSaveCode = useCallback(() => {
    return exportSaveCodeAction(stateRef.current);
  }, []);

  const importSaveCode = useCallback((code: string) => {
    const imported = importSaveCodeAction(code);
    if (!imported) return false;
    stateRef.current = imported;
    setState(imported);
    return true;
  }, []);

  const setFormationStance = useCallback((stanceId: FormationStanceId) => {
    setState((prev) => setFormationStanceAction(prev, stanceId));
  }, []);

  const setLeaderBeast = useCallback((uid: string) => {
    setState((prev) => setLeaderBeastAction(prev, uid));
  }, []);

  const cycleBeastSkin = useCallback((uid: string) => {
    const outcome = cycleBeastSkinAction(stateRef.current, uid);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return outcome.nextSkin;
  }, []);

  const claimAllQuests = useCallback(() => {
    const outcome = claimAllQuestsAction(stateRef.current);
    if (outcome.count > 0) {
      stateRef.current = outcome.nextState;
      setState(outcome.nextState);
    }
    return {
      count: outcome.count,
      rewardText: outcome.rewardText,
    };
  }, []);

  const sweepStage = useCallback((stageId: string) => {
    const outcome = sweepStageAction(stateRef.current, stageId);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      spiritStones: outcome.spiritStones,
      beastExp: outcome.beastExp,
    };
  }, []);

  const claimFastIdle = useCallback(() => {
    const outcome = claimFastIdleAction(stateRef.current);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      spiritStones: outcome.spiritStones,
      beastExp: outcome.beastExp,
      costJade: outcome.costJade,
    };
  }, []);

  const equipRune = useCallback((beastUid: string, runeUid: string) => {
    setState((prev) => equipRuneAction(prev, beastUid, runeUid));
  }, []);

  const unequipRune = useCallback((beastUid: string, slot: RuneSlot) => {
    setState((prev) => unequipRuneAction(prev, beastUid, slot));
  }, []);

  const enhanceRune = useCallback((runeUid: string) => {
    const nextState = enhanceRuneAction(stateRef.current, runeUid);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const autoEquipRunes = useCallback((beastUid: string) => {
    const outcome = autoEquipRunesAction(stateRef.current, beastUid);
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return outcome.equippedCount;
  }, []);

  const forgeRune = useCallback(() => {
    const outcome = forgeRuneAction(stateRef.current);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return outcome.rune;
  }, []);

  const praySect = useCallback(() => {
    const outcome = praySectAction(stateRef.current);
    if (!outcome) return null;
    stateRef.current = outcome.nextState;
    setState(outcome.nextState);
    return {
      contribution: outcome.contribution,
      spiritStones: outcome.spiritStones,
      jade: outcome.jade,
    };
  }, []);

  const upgradeSectTech = useCallback((key: keyof SectTechState) => {
    const nextState = upgradeSectTechAction(stateRef.current, key);
    if (!nextState) return false;
    stateRef.current = nextState;
    setState(nextState);
    return true;
  }, []);

  const redeemArenaShop = useCallback(
    (item: 'egg' | 'essence' | 'rune') => {
      const outcome = redeemArenaShopAction(stateRef.current, item);
      if (!outcome) return null;
      stateRef.current = outcome.nextState;
      setState(outcome.nextState);
      return { message: outcome.message };
    },
    []
  );

  const updateAudioSettings = useCallback((patch: Partial<AudioSettings>) => {
    setState((prev) => updateAudioSettingsAction(prev, patch));
  }, []);

  const resetSave = useCallback(() => {
    const fresh = createInitialState();
    stateRef.current = fresh;
    setState(fresh);
    if (typeof window !== 'undefined' && window.localStorage) {
      try {
        window.localStorage.setItem(SAVE_STORAGE_KEY, JSON.stringify(fresh));
      } catch {
        // Ignore
      }
    }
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
