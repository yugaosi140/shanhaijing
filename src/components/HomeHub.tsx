import React, { useEffect, useMemo, useState } from 'react';
import { guofengAudio, type AudioDiagnostics, type BgmMode } from '../audio';
import { getBeastArtUrl, getSceneArtUrl } from '../assets/artManifest';
import { BRAND_ART_ASSETS } from '../assets/brandArtPack';
import { renderBeastPortraitDataUrl } from '../canvas';
import {
  ADVENTURE_EVENTS,
  BEASTS,
  BEAST_MAP,
  CHAPTER_STAGES,
  QUESTS,
  SECT_TECH_META,
} from '../data';
import {
  computeBeastStats,
  computeTeamPower,
  getActiveBonds,
  getBeastEquippedRunes,
} from '../engine';
import {
  DAILY_CHECKIN_REWARDS,
  getActiveStance,
  getEquippedArtifactParam,
  getQuestProgress,
  getTodayDateString,
} from '../state/gameActions';
import { useEscapeKey } from '../hooks/useEscapeKey';
import { useGameStore } from '../state/gameStore';
import {
  encodeVersionedSaveCode,
  getSaveDiagnostics,
} from '../state/saveManager';
import {
  getBatchRecommendations,
  getRedDotSummary,
} from '../state/selectors';
import type {
  AdventureEvent,
  BeastRole,
  BeastSkin,
  ChapterStage,
  OwnedBeast,
  SectTechState,
} from '../types/game';
import {
  EVO_STAGE_LABELS,
  FACTION_LABELS,
  RARITY_COLORS,
  formatPower,
} from './BeastCard';
import {
  AdventureIcon,
  ArenaIcon,
  AudioOffIcon,
  AudioOnIcon,
  BeastEggIcon,
  CheckInIcon,
  CheckSealIcon,
  CloseSealIcon,
  CopySealIcon,
  CrownSealIcon,
  DownloadSealIcon,
  FactionCrestIcon,
  NavCodexIcon,
  NavFormationIcon,
  NavSummonIcon,
  PowerEmblemIcon,
  RefreshSealIcon,
  RoleEmblemIcon,
  SaveJadeIcon,
  SectHallIcon,
  ShopLanternIcon,
  SparkSealIcon,
  TowerIcon,
  TrophyCupIcon,
  WorldBossIcon,
} from './icons';

export interface ScreenProps {
  onStartBattle?: (config: {
    mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena';
    stage?: ChapterStage;
    title: string;
    realmNodeId?: string;
    arenaRivalId?: string;
  }) => void;
  onNotify?: (msg: string) => void;
}

const ROLE_LABELS: Record<BeastRole, string> = {
  tank: '镇岳·坦',
  warrior: '破军·战',
  mage: '焚天·法',
  assassin: '幽影·刺',
  support: '济世·辅',
};

const BGM_MODE_LABELS: Record<BgmMode, string> = {
  home: '山海清曲',
  battle: '战鼓金戈',
  boss: '凶兽镇岳',
  summon: '祭坛灵韵',
  victory: '凯旋华章',
};

export const HomeHub: React.FC<ScreenProps> = ({
  onStartBattle,
  onNotify,
}) => {
  const {
    state,
    setActiveTab,
    getPendingIdleRewards,
    claimIdleRewards,
    claimAdventureChoice,
    claimDailyCheckIn,
    exportSaveCode,
    importSaveCode,
    createSaveBackup,
    recoverLatestSaveBackup,
    openBeastInRoster,
    openCodexSubTab,
    claimFastIdle,
    praySect,
    upgradeSectTech,
    updateAudioSettings,
  } = useGameStore();

  const [pendingIdle, setPendingIdle] = useState(() =>
    getPendingIdleRewards()
  );
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [guideDismissed, setGuideDismissed] = useState(false);
  const [adventureModalOpen, setAdventureModalOpen] = useState(false);
  const [checkInModalOpen, setCheckInModalOpen] = useState(false);
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [sectModalOpen, setSectModalOpen] = useState(false);
  const [scrollModalOpen, setScrollModalOpen] = useState(false);
  const [historyModalOpen, setHistoryModalOpen] = useState(false);
  const [saveCodeInput, setSaveCodeInput] = useState('');
  const [backupRefreshTick, setBackupRefreshTick] = useState(0);
  const [leaderArtFailed, setLeaderArtFailed] = useState(false);
  const [audioDrawerOpen, setAudioDrawerOpen] = useState(false);
  const [audioDiag, setAudioDiag] = useState<AudioDiagnostics>(() =>
    guofengAudio.getAudioDiagnostics()
  );

  const anyHomeModalOpen =
    adventureModalOpen ||
    checkInModalOpen ||
    saveModalOpen ||
    sectModalOpen ||
    scrollModalOpen ||
    historyModalOpen;
  useEscapeKey(anyHomeModalOpen, () => {
    setAdventureModalOpen(false);
    setCheckInModalOpen(false);
    setSaveModalOpen(false);
    setSectModalOpen(false);
    setScrollModalOpen(false);
    setHistoryModalOpen(false);
  });

  useEffect(() => {
    setAudioDiag(guofengAudio.getAudioDiagnostics());
    const unsub = guofengAudio.subscribe(() => {
      setAudioDiag(guofengAudio.getAudioDiagnostics());
    });
    return unsub;
  }, [state.audio, saveModalOpen, audioDrawerOpen]);

  useEffect(() => {
    setNowMs(Date.now());
    setPendingIdle(getPendingIdleRewards());
    const timer = window.setInterval(() => {
      setNowMs(Date.now());
      setPendingIdle(getPendingIdleRewards());
    }, 1000);
    return () => window.clearInterval(timer);
  }, [
    getPendingIdleRewards,
    state.lastIdleClaimAt,
    state.currentStageIndex,
    state.sectTech.idleLv,
  ]);

  const elapsedSecondsTotal = Math.max(
    0,
    Math.floor((nowMs - state.lastIdleClaimAt) / 1000)
  );
  const idleMinutesDisplay = Math.min(720, Math.floor(elapsedSecondsTotal / 60));
  const idleSecondsDisplay =
    idleMinutesDisplay >= 720 ? 0 : elapsedSecondsTotal % 60;

  const starterSteps = useMemo(
    () => [
      {
        id: 'summon',
        label: '1. 祭坛孵蛋',
        done: state.totalSummons > 0,
        tab: 'summon' as const,
      },
      {
        id: 'devour',
        label: '2. 吞噬进化',
        done: state.totalDevours > 0,
        tab: 'beasts' as const,
      },
      {
        id: 'battle',
        label: '3. 出征破关',
        done: state.totalBattlesWon > 0,
        tab: 'dungeon' as const,
      },
    ],
    [state.totalSummons, state.totalDevours, state.totalBattlesWon]
  );
  const starterDoneCount = starterSteps.filter((s) => s.done).length;

  const deployedEntries = useMemo(() => {
    const map = new Map(state.beasts.map((b) => [b.uid, b]));
    const list: { beast: OwnedBeast; slotIndex: number }[] = [];
    state.formation.forEach((uid, slotIndex) => {
      if (!uid) return;
      const found = map.get(uid);
      if (found) list.push({ beast: found, slotIndex });
    });
    if (list.length === 0 && state.beasts.length > 0) {
      list.push({ beast: state.beasts[0], slotIndex: 0 });
    }
    return list;
  }, [state.beasts, state.formation]);

  const deployedBeasts = useMemo(
    () => deployedEntries.map((entry) => entry.beast),
    [deployedEntries]
  );

  const allySlotIndices = useMemo(
    () => deployedEntries.map((entry) => entry.slotIndex),
    [deployedEntries]
  );

  const equippedArtifact = useMemo(
    () => getEquippedArtifactParam(state),
    [state]
  );

  const activeStance = useMemo(() => getActiveStance(state), [state]);

  const activeBonds = useMemo(
    () => getActiveBonds(deployedBeasts),
    [deployedBeasts]
  );

  const leaderBeast = useMemo(() => {
    const slot0Uid = state.formation[0];
    if (slot0Uid) {
      const slot0Beast = state.beasts.find((b) => b.uid === slot0Uid);
      if (slot0Beast) return slot0Beast;
    }
    const pool = deployedBeasts.length > 0 ? deployedBeasts : state.beasts;
    if (pool.length === 0) return null;
    let best = pool[0];
    let bestPow = computeBeastStats(best, state.codexUnlocked.length).power;
    for (let i = 1; i < pool.length; i++) {
      const p = computeBeastStats(pool[i], state.codexUnlocked.length).power;
      if (p > bestPow) {
        best = pool[i];
        bestPow = p;
      }
    }
    return best;
  }, [state.formation, deployedBeasts, state.beasts, state.codexUnlocked.length]);

  const leaderTemplate = leaderBeast
    ? BEAST_MAP[leaderBeast.templateId]
    : undefined;

  useEffect(() => {
    setLeaderArtFailed(false);
  }, [leaderTemplate?.id]);

  const leaderSlotIndex = useMemo(() => {
    if (!leaderBeast) return -1;
    const found = deployedEntries.find((e) => e.beast.uid === leaderBeast.uid);
    return found ? found.slotIndex : -1;
  }, [deployedEntries, leaderBeast]);

  const leaderStats = useMemo(() => {
    if (!leaderBeast) return null;
    const inForm = leaderSlotIndex >= 0;
    return computeBeastStats(
      leaderBeast,
      state.codexUnlocked.length,
      inForm ? activeBonds : undefined,
      equippedArtifact,
      undefined,
      inForm ? activeStance : undefined,
      inForm ? leaderSlotIndex : undefined,
      getBeastEquippedRunes(leaderBeast.uid, state.runes, state.equippedRunes),
      state.sectTech
    );
  }, [
    leaderBeast,
    leaderSlotIndex,
    activeBonds,
    equippedArtifact,
    activeStance,
    state.codexUnlocked.length,
    state.runes,
    state.equippedRunes,
    state.sectTech,
  ]);

  const leaderSkin: BeastSkin = leaderBeast?.skin ?? 'classic';
  const leaderAiUrl =
    leaderTemplate && !leaderArtFailed
      ? getBeastArtUrl(leaderTemplate.id)
      : null;

  const leaderFallbackPortrait = useMemo(() => {
    if (!leaderTemplate || !leaderBeast || leaderAiUrl) return '';
    return renderBeastPortraitDataUrl(
      leaderTemplate,
      leaderBeast.evolution,
      200,
      leaderSkin
    );
  }, [leaderTemplate, leaderBeast, leaderAiUrl, leaderSkin]);

  const leaderPortrait = leaderAiUrl ?? leaderFallbackPortrait;
  const isLeaderAiArt = Boolean(leaderAiUrl);

  const teamPower = useMemo(
    () =>
      computeTeamPower(
        deployedBeasts,
        state.codexUnlocked.length,
        equippedArtifact,
        undefined,
        activeStance,
        { runes: state.runes, equippedRunes: state.equippedRunes },
        state.sectTech,
        allySlotIndices
      ),
    [
      deployedBeasts,
      state.codexUnlocked.length,
      equippedArtifact,
      activeStance,
      state.runes,
      state.equippedRunes,
      state.sectTech,
      allySlotIndices,
    ]
  );

  const questSummary = useMemo(() => {
    const claimedSet = new Set(state.claimedQuestIds);
    let claimable = 0;
    for (const q of QUESTS) {
      if (!claimedSet.has(q.id) && getQuestProgress(state, q.metric) >= q.target) {
        claimable += 1;
      }
    }
    return {
      claimed: state.claimedQuestIds.length,
      total: QUESTS.length,
      claimable,
    };
  }, [state]);

  const currentStage =
    CHAPTER_STAGES[
      Math.min(state.currentStageIndex, Math.max(0, CHAPTER_STAGES.length - 1))
    ] ?? CHAPTER_STAGES[0];

  const availableAdventure: AdventureEvent | null = useMemo(() => {
    const doneSet = new Set(state.completedAdventureIds);
    return ADVENTURE_EVENTS.find((ev) => !doneSet.has(ev.id)) ?? null;
  }, [state.completedAdventureIds]);

  const handleClaimIdle = () => {
    guofengAudio.playClick();
    const claimed = claimIdleRewards();
    setPendingIdle(getPendingIdleRewards());
    if (claimed.minutes <= 0 && claimed.spiritStones <= 0) {
      onNotify?.('灵脉刚刚汇聚，请稍后再来收取挂机灵气');
      return;
    }
    guofengAudio.playReward();
    onNotify?.(
      `收取挂机收益：灵石+${claimed.spiritStones} · 修为丹+${claimed.beastExp}`
    );
  };

  const handleFastIdle = () => {
    guofengAudio.playClick();
    const res = claimFastIdle();
    if (!res) {
      onNotify?.('仙玉不足（灵脉加速需 50 仙玉）');
      return;
    }
    guofengAudio.playReward();
    onNotify?.(
      `灵脉加速 (+2小时) 成功：灵石+${res.spiritStones} · 修为+${res.beastExp}${
        res.costJade > 0 ? `（消耗${res.costJade}仙玉）` : '（今日首免）'
      }`
    );
  };

  const handleQuickChallenge = () => {
    if (!currentStage) return;
    guofengAudio.playClick();
    onStartBattle?.({
      mode: 'stage',
      stage: currentStage,
      title: `${currentStage.chapterName} · ${currentStage.name}`,
    });
  };

  const handleAdventureChoice = (eventId: string, choiceIndex: number) => {
    guofengAudio.playClick();
    const reward = claimAdventureChoice(eventId, choiceIndex);
    if (!reward) {
      onNotify?.('该奇遇已完成');
      return;
    }
    guofengAudio.playReward();
    const parts: string[] = [];
    if (reward.spiritStones) parts.push(`灵石+${reward.spiritStones}`);
    if (reward.jade) parts.push(`仙玉+${reward.jade}`);
    if (reward.eggs) parts.push(`异兽蛋+${reward.eggs}`);
    if (reward.beastExp) parts.push(`修为+${reward.beastExp}`);
    if (reward.summonedBeast) {
      const tpl = BEAST_MAP[reward.summonedBeast.templateId];
      parts.push(`结缘异兽「${tpl?.name ?? '神兽'}」`);
    }
    onNotify?.(
      parts.length > 0 ? `奇遇收获：${parts.join(' · ')}` : '大荒奇遇已完成'
    );
    setAdventureModalOpen(false);
  };

  const todayStr = getTodayDateString(nowMs);
  const canClaimCheckInToday =
    state.checkInDaysClaimed < 7 && state.lastCheckInDate !== todayStr;
  const allChaptersCleared =
    state.clearedStageIds.length >= CHAPTER_STAGES.length;

  const handleClaimCheckIn = () => {
    guofengAudio.playClick();
    const res = claimDailyCheckIn();
    if (!res) {
      onNotify?.(
        state.checkInDaysClaimed >= 7
          ? '七日仙缘豪礼已全部领取完毕'
          : '今日已完成仙缘签到，明日再来'
      );
      return;
    }
    guofengAudio.playCheckIn();
    onNotify?.(res.rewardText);
  };

  const handleOpenSaveModal = () => {
    guofengAudio.playClick();
    setSaveCodeInput(exportSaveCode());
    setSaveModalOpen(true);
  };

  const handleCopySave = async () => {
    guofengAudio.playClick();
    const code = exportSaveCode();
    setSaveCodeInput(code);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(code);
      }
      guofengAudio.playReward();
      onNotify?.('存档码已生成并复制到剪贴板！');
    } catch {
      onNotify?.('存档码已生成，可手动全选复制');
    }
  };

  const handleExportV2Save = async () => {
    guofengAudio.playClick();
    const v2Code = encodeVersionedSaveCode(state);
    setSaveCodeInput(v2Code);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(v2Code);
      }
      guofengAudio.playReward();
      onNotify?.('已生成 SHJ2 校验存档码并尝试复制到剪贴板！');
    } catch {
      guofengAudio.playReward();
      onNotify?.('已生成 SHJ2 校验存档码，可全选复制保存');
    }
  };

  const handleCreateBackup = () => {
    const ok = createSaveBackup();
    if (!ok) {
      guofengAudio.playClick();
      onNotify?.('本地快照写入失败，请检查浏览器存储权限');
      return;
    }
    setBackupRefreshTick((v) => v + 1);
    guofengAudio.playReward();
    onNotify?.('已创建本地滚动快照备份！');
  };

  const handleRecoverBackup = () => {
    const ok = recoverLatestSaveBackup();
    if (!ok) {
      guofengAudio.playClick();
      onNotify?.('当前暂无可用的本地滚动备份');
      return;
    }
    setSaveCodeInput(exportSaveCode());
    setBackupRefreshTick((v) => v + 1);
    guofengAudio.playReward();
    onNotify?.('已成功从本地最近滚动备份恢复存档！');
  };

  const handleImportSave = () => {
    guofengAudio.playClick();
    const trimmed = saveCodeInput.trim();
    if (!trimmed) {
      onNotify?.('请先粘贴有效的山海存档码');
      return;
    }
    const ok = importSaveCode(trimmed);
    if (!ok) {
      onNotify?.('存档码格式无效或已损坏');
      return;
    }
    guofengAudio.playReward();
    onNotify?.('存档导入成功，欢迎重返山海大荒！');
    setSaveModalOpen(false);
  };

  const handleToggleBgm = () => {
    const nextBgm = !state.audio.bgmEnabled;
    guofengAudio.unlock();
    guofengAudio.setSettings({ bgmEnabled: nextBgm });
    updateAudioSettings({ bgmEnabled: nextBgm });
    if (nextBgm) {
      guofengAudio.startBgm('home');
    } else {
      guofengAudio.stopBgm();
    }
    guofengAudio.playClick();
    setAudioDiag(guofengAudio.getAudioDiagnostics());
  };

  const handleToggleSfx = () => {
    const nextSfx = !state.audio.sfxEnabled;
    guofengAudio.unlock();
    guofengAudio.setSettings({ sfxEnabled: nextSfx });
    updateAudioSettings({ sfxEnabled: nextSfx });
    if (nextSfx) {
      guofengAudio.playClick();
    }
    setAudioDiag(guofengAudio.getAudioDiagnostics());
  };

  const handleChangeAudioVolume = (pct: number) => {
    const normalized = Math.max(0, Math.min(1, pct / 100));
    guofengAudio.unlock();
    guofengAudio.setSettings({ volume: normalized });
    updateAudioSettings({ volume: normalized });
    setAudioDiag(guofengAudio.getAudioDiagnostics());
  };

  const audioTrackStatus = !state.audio.bgmEnabled
    ? '琴箫已静音'
    : audioDiag.currentBgmMode
      ? BGM_MODE_LABELS[audioDiag.currentBgmMode]
      : audioDiag.pendingBgmMode
        ? '待触屏唤醒'
        : '静默待机';

  const audioReverbStatus = audioDiag.reverbReady ? '玉磬混响开启' : '干声直通';
  const audioEngineStatus =
    audioDiag.unlocked && audioDiag.contextState === 'running'
      ? '声场已激活'
      : audioDiag.unlocked
        ? '待恢复'
        : '待唤醒';

  const renderAudioMixerCard = () => (
    <div className="save-diagnostics-card" data-testid="audio-mixer-card">
      <div className="save-diagnostics-head">
        <span style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
          {state.audio.bgmEnabled || state.audio.sfxEnabled ? (
            <AudioOnIcon size={13} active />
          ) : (
            <AudioOffIcon size={13} />
          )}
          国风音律调音台
        </span>
        <span className="gf-muted">音量 {Math.round(state.audio.volume * 100)}%</span>
      </div>

      <div className="save-diagnostics-grid" data-testid="audio-diagnostics-status">
        <span>音轨：{audioTrackStatus}</span>
        <span>混响：{audioReverbStatus}</span>
        <span>声场：{audioEngineStatus}</span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 6 }}>
        <button
          type="button"
          className={`gf-btn gf-btn-sm ${state.audio.bgmEnabled ? 'gf-btn-jade' : 'gf-btn-ghost'}`}
          data-testid="btn-toggle-bgm"
          onClick={handleToggleBgm}
        >
          背景琴箫：{state.audio.bgmEnabled ? '开启' : '关闭'}
        </button>

        <button
          type="button"
          className={`gf-btn gf-btn-sm ${state.audio.sfxEnabled ? 'gf-btn-gold' : 'gf-btn-ghost'}`}
          data-testid="btn-toggle-sfx"
          onClick={handleToggleSfx}
        >
          战斗音效：{state.audio.sfxEnabled ? '开启' : '关闭'}
        </button>
      </div>

      <label className="audio-slider-row">
        <span className="gf-muted" style={{ flexShrink: 0 }}>
          音量调节
        </span>
        <input
          type="range"
          min={0}
          max={100}
          value={Math.round(state.audio.volume * 100)}
          aria-label="音量调节"
          data-testid="input-audio-volume"
          onChange={(e) => handleChangeAudioVolume(Number(e.target.value))}
        />
      </label>
    </div>
  );

  const leaderEvo = leaderBeast && leaderTemplate
    ? leaderTemplate.evolutions.find((e) => e.stage === leaderBeast.evolution) ??
      leaderTemplate.evolutions[0]
    : undefined;

  const homeSceneUrl = getSceneArtUrl('home');
  const redDots = useMemo(() => getRedDotSummary(state, nowMs), [state, nowMs]);
  const batchRec = useMemo(() => getBatchRecommendations(state), [state]);
  const saveDiag = useMemo(
    () => (saveModalOpen ? getSaveDiagnostics(state) : null),
    [saveModalOpen, state, backupRefreshTick]
  );

  const hasUnrunedDeployed = useMemo(() => {
    if (state.runes.length === 0) return false;
    const equippedUidSet = new Set<string>();
    for (const slots of Object.values(state.equippedRunes)) {
      if (!slots) continue;
      for (const rUid of Object.values(slots)) {
        if (typeof rUid === 'string' && rUid.length > 0) {
          equippedUidSet.add(rUid);
        }
      }
    }
    const freeSlots = new Set<'jiao' | 'zhao' | 'yu' | 'jia'>();
    for (const rune of state.runes) {
      if (!equippedUidSet.has(rune.uid)) {
        freeSlots.add(rune.slot);
      }
    }
    if (freeSlots.size === 0) return false;
    const allSlots: ('jiao' | 'zhao' | 'yu' | 'jia')[] = ['jiao', 'zhao', 'yu', 'jia'];
    return deployedBeasts.some((b) => {
      const slots = state.equippedRunes[b.uid];
      return allSlots.some((slot) => !slots?.[slot] && freeSlots.has(slot));
    });
  }, [deployedBeasts, state.equippedRunes, state.runes]);

  const stewardAction = useMemo(() => {
    if (pendingIdle.minutes >= 480) {
      return {
        label: `灵脉宝箱将满 (${idleMinutesDisplay}/720分)`,
        cta: '一键收取',
        onClick: () => {
          handleClaimIdle();
        },
      };
    }
    if (hasUnrunedDeployed) {
      return {
        label: '出战异兽尚有空符印位，建议先一键穿戴符印',
        cta: '去配印',
        onClick: () => {
          guofengAudio.playTabSwitch();
          setActiveTab('beasts');
        },
      };
    }
    if (batchRec.salvageableRRunesCount > 0 || batchRec.salvageableSRRunesCount > 0) {
      const count = batchRec.salvageableSRRunesCount;
      return {
        label: `有 ${count} 枚闲置符印可一键熔炼换灵石`,
        cta: '去熔炼',
        onClick: () => {
          guofengAudio.playTabSwitch();
          setActiveTab('beasts');
        },
      };
    }
    if (batchRec.canQuickUpgradeFormation) {
      return {
        label: `出战阵容可一键均衡升 ${batchRec.quickUpgradeAffordableSteps} 级`,
        cta: '去升级',
        onClick: () => {
          guofengAudio.playTabSwitch();
          setActiveTab('formation');
        },
      };
    }
    return null;
  }, [
    pendingIdle.minutes,
    idleMinutesDisplay,
    hasUnrunedDeployed,
    batchRec.salvageableRRunesCount,
    batchRec.salvageableSRRunesCount,
    batchRec.canQuickUpgradeFormation,
    batchRec.quickUpgradeAffordableSteps,
    setActiveTab,
  ]);

  return (
    <div className="screen-stack" data-testid="screen-home">
      {/* Showcase Leader Hero — 云海仙山全景画卷 & 镇殿主将立绘展示台 */}
      <section className="home-hero">
        {homeSceneUrl && (
          <div
            className="home-hero-scenic-bg"
            style={{ backgroundImage: `url(${homeSceneUrl})` }}
          />
        )}
        <div className="home-hero-scenic-mask" />
        <div className="home-hero-bagua" />
        <div className="home-hero-topbar">
          <span
            className="gf-badge"
            style={{
              background: 'rgba(18, 13, 10, 0.72)',
              border: '1px solid rgba(230, 194, 120, 0.42)',
              color: 'var(--ink-gold-bright)',
            }}
          >
            <CrownSealIcon size={11} />
            镇殿主将台
          </span>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5, flexShrink: 0 }}>
            <button
              type="button"
              className="home-scroll-btn"
              data-testid="btn-battle-history"
              onClick={() => {
                guofengAudio.playClick();
                setHistoryModalOpen(true);
              }}
            >
              <TrophyCupIcon size={12} />
              战绩名录
            </button>
            <button
              type="button"
              className="home-scroll-btn"
              data-testid="btn-shanhai-scroll"
              onClick={() => {
                guofengAudio.playClick();
                setScrollModalOpen(true);
              }}
            >
              <NavCodexIcon size={12} active />
              山海卷轴
            </button>
          </div>
        </div>
        <div className="home-hero-grid">
          <button
            type="button"
            className={`home-leader-stage ${
              leaderBeast ? `evo-aura-${leaderBeast.evolution} evo-stage-${leaderBeast.evolution}` : ''
            }`}
            data-testid="btn-leader-portrait"
            onClick={() => {
              guofengAudio.playClick();
              if (leaderBeast) openBeastInRoster(leaderBeast.uid);
              else setActiveTab('beasts');
            }}
            title="前往异兽录培养主将"
          >
            <div className="home-leader-disc" />
            {leaderPortrait ? (
              <img
                src={leaderPortrait}
                alt={leaderEvo?.name ?? leaderTemplate?.name ?? '镇山神兽'}
                className={`home-leader-img ${
                  isLeaderAiArt ? `is-ai-art skin-${leaderSkin}` : ''
                }`}
                onError={() => {
                  if (leaderAiUrl && !leaderArtFailed) {
                    setLeaderArtFailed(true);
                  }
                }}
              />
            ) : (
              <SparkSealIcon size={40} />
            )}
          </button>

          <div className="home-leader-info">
            <div style={{ display: 'flex', alignItems: 'center', gap: 5, flexWrap: 'wrap' }}>
              {leaderTemplate && (
                <span
                  className="gf-badge"
                  style={{
                    background: RARITY_COLORS[leaderTemplate.rarity].bg,
                    color: '#fff',
                  }}
                >
                  {leaderTemplate.rarity}
                </span>
              )}
              {leaderTemplate && (
                <span
                  className="gf-badge"
                  style={{
                    background: 'rgba(230, 194, 120, 0.18)',
                    color: 'var(--ink-gold-bright)',
                    border: '1px solid var(--border-gold)',
                  }}
                >
                  <FactionCrestIcon faction={leaderTemplate.faction} size={11} />
                  {FACTION_LABELS[leaderTemplate.faction]} ·{' '}
                  <RoleEmblemIcon role={leaderTemplate.role} size={11} />
                  {ROLE_LABELS[leaderTemplate.role]}
                </span>
              )}
              {leaderBeast && (
                <span
                  className="gf-badge"
                  style={{
                    background: 'rgba(242, 169, 59, 0.22)',
                    color: '#ffd788',
                    border: '1px solid rgba(242, 169, 59, 0.48)',
                  }}
                >
                  <SparkSealIcon size={10} />
                  {EVO_STAGE_LABELS[leaderBeast.evolution]}
                </span>
              )}
              <span
                className="gf-badge"
                style={{
                  background: 'rgba(63, 184, 154, 0.2)',
                  color: '#6ce3c4',
                  border: '1px solid rgba(63, 184, 154, 0.48)',
                }}
              >
                羁绊 ×{activeBonds.length}
              </span>
            </div>

            <h2
              className="guofeng-title"
              style={{ fontSize: 17, color: 'var(--ink-gold-bright)' }}
            >
              {leaderEvo?.name ?? leaderTemplate?.name ?? '山海守护兽'}
            </h2>
            <div className="gf-muted" style={{ color: 'var(--text-secondary)' }}>
              {leaderEvo?.title ?? leaderTemplate?.title ?? '太古灵脉镇守'} ·{' '}
              {leaderBeast ? `Lv.${leaderBeast.level} (${EVO_STAGE_LABELS[leaderBeast.evolution]})` : ''}
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 6,
                marginTop: 2,
              }}
            >
              <span
                style={{
                  display: 'inline-flex',
                  alignItems: 'center',
                  gap: 4,
                  fontSize: 12,
                  fontWeight: 700,
                  color: '#ffe19c',
                }}
              >
                <PowerEmblemIcon size={13} />
                主将战力 {leaderStats ? formatPower(leaderStats.power) : 0}
              </span>
              <div style={{ display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-ghost"
                  onClick={() => {
                    guofengAudio.playClick();
                    setActiveTab('formation');
                  }}
                  title="前往阵法更换主将"
                >
                  <RefreshSealIcon size={11} />
                  换将
                </button>
                <button
                  type="button"
                  className="gf-btn gf-btn-sm gf-btn-gold"
                  onClick={() => {
                    guofengAudio.playClick();
                    if (leaderBeast) openBeastInRoster(leaderBeast.uid);
                    else setActiveTab('beasts');
                  }}
                >
                  培养
                </button>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* 今日仙缘进度摘要 */}
      <section className="home-destiny-strip" data-testid="home-destiny-strip">
        <button
          type="button"
          className="home-destiny-cell"
          style={{ position: 'relative' }}
          onClick={() => {
            guofengAudio.playClick();
            openCodexSubTab('quests');
          }}
        >
          <span className="gf-muted" style={{ fontSize: 10 }}>今日仙缘</span>
          <span style={{ fontSize: 12, fontWeight: 700, color: questSummary.claimable > 0 ? '#ffe19c' : 'var(--text-primary)' }}>
            {questSummary.claimed}/{questSummary.total}
            {questSummary.claimable > 0 ? ` · 可领${questSummary.claimable}` : ''}
          </span>
          {redDots.claimableQuestsCount > 0 && <span className="btn-red-dot" />}
        </button>

        <button
          type="button"
          className="home-destiny-cell"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('dungeon');
          }}
        >
          <span className="gf-muted" style={{ fontSize: 10 }}>山海征途</span>
          <span style={{ fontSize: 12, fontWeight: 700, color: '#6ce3c4' }}>
            {state.clearedStageIds.length}/{CHAPTER_STAGES.length} 关
          </span>
        </button>

        <button
          type="button"
          className="home-destiny-cell"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('formation');
          }}
        >
          <span className="gf-muted" style={{ fontSize: 10 }}>激活羁绊</span>
          <span style={{ fontSize: 12, fontWeight: 700, color: '#d09bff' }}>
            {activeBonds.length} 重共鸣
          </span>
        </button>
      </section>

      {/* 七日仙缘签到 & 山海仙盟 & 存档码 */}
      <section
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
          gap: 6,
        }}
      >
        <button
          type="button"
          className={`gf-btn gf-btn-sm ${canClaimCheckInToday ? 'gf-btn-gold' : 'gf-btn-ghost'}`}
          data-testid="btn-daily-checkin"
          onClick={() => {
            guofengAudio.playClick();
            setCheckInModalOpen(true);
          }}
        >
          <CheckInIcon size={14} active={canClaimCheckInToday} />
          签到 ({state.checkInDaysClaimed}/7)
          {redDots.canCheckIn && <span className="btn-red-dot" />}
        </button>

        <button
          type="button"
          className={`gf-btn gf-btn-sm ${state.sectPrayedDate !== todayStr ? 'gf-btn-jade' : 'gf-btn-ghost'}`}
          data-testid="btn-sect-modal"
          onClick={() => {
            guofengAudio.playClick();
            setSectModalOpen(true);
          }}
        >
          <SectHallIcon size={14} active={state.sectPrayedDate !== todayStr} />
          山海仙盟
          {redDots.canSectPray && <span className="btn-red-dot" />}
        </button>

        <button
          type="button"
          className="gf-btn gf-btn-sm gf-btn-ghost"
          data-testid="btn-save-modal"
          onClick={handleOpenSaveModal}
        >
          <SaveJadeIcon size={14} />
          存档码
        </button>
      </section>

      {/* 山海灵枢管家轻提示条 */}
      {stewardAction && (
        <section className="smart-steward-strip" data-testid="smart-steward-strip">
          <div className="smart-steward-text">
            <SparkSealIcon size={13} />
            <span>灵枢管家：{stewardAction.label}</span>
          </div>
          <button
            type="button"
            className="gf-btn gf-btn-sm gf-btn-gold"
            data-testid="btn-steward-action"
            onClick={stewardAction.onClick}
          >
            {stewardAction.cta}
          </button>
        </section>
      )}

      {/* Live Idle Rewards Chest */}
      <section className="home-idle-box">
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, minWidth: 0 }}>
          <div
            style={{
              width: 40,
              height: 40,
              borderRadius: 10,
              background: 'linear-gradient(135deg, rgba(243,205,122,0.28), rgba(201,64,56,0.28))',
              border: '1px solid var(--ink-gold)',
              display: 'grid',
              placeItems: 'center',
              flexShrink: 0,
              animation: pendingIdle.minutes > 0 ? 'shanhaiPulse 2.4s infinite' : undefined,
            }}
          >
            <ShopLanternIcon size={22} />
          </div>
          <div style={{ minWidth: 0 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
              山海灵脉挂机宝箱
            </div>
            <div className="gf-muted">
              已累积 {idleMinutesDisplay} 分 {idleSecondsDisplay} 秒 · 灵石+{pendingIdle.spiritStones} · 修为+{pendingIdle.beastExp}
            </div>
            <div style={{ fontSize: 10, color: 'var(--ink-jade-bright)' }}>
              {(() => {
                const idleMult = 1 + (state.sectTech?.idleLv ?? 0) * 0.08;
                const stonesPerMin = Math.round(
                  (currentStage?.idlePerMin.spiritStones ?? 20) * idleMult
                );
                const expPerMin = Math.round(
                  (currentStage?.idlePerMin.beastExp ?? 15) * idleMult
                );
                return (
                  <>
                    产出速率：{stonesPerMin}灵石/分 · {expPerMin}修为/分
                    {(state.sectTech?.idleLv ?? 0) > 0
                      ? `（仙盟+${(state.sectTech?.idleLv ?? 0) * 8}%）`
                      : ''}
                  </>
                );
              })()}
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 5, flexShrink: 0 }}>
          <button
            type="button"
            className="gf-btn gf-btn-gold"
            data-testid="btn-claim-idle"
            onClick={handleClaimIdle}
          >
            领取收益
            {redDots.canClaimIdle && <span className="btn-red-dot" />}
          </button>
          <button
            type="button"
            className="gf-btn gf-btn-sm gf-btn-jade"
            data-testid="btn-fast-idle"
            onClick={handleFastIdle}
          >
            <SparkSealIcon size={12} />
            灵脉加速 ({redDots.canFreeFastIdle ? '免费' : '50玉'})
            {redDots.canFreeFastIdle && <span className="btn-red-dot" />}
          </button>
        </div>
      </section>

      {/* Quick Current Stage / Boss Challenge */}
      {!guideDismissed && starterDoneCount < starterSteps.length && (
        <section className="gf-panel" data-testid="starter-guide">
          <div className="gf-panel-header" style={{ marginBottom: 6 }}>
            <h3 className="gf-section-title">
              山海初入指引 ({starterDoneCount}/3)
            </h3>
            <button
              type="button"
              className="gf-btn gf-btn-sm gf-btn-ghost"
              aria-label="关闭初入指引"
              data-testid="btn-dismiss-guide"
              onClick={() => {
                guofengAudio.playClick();
                setGuideDismissed(true);
              }}
            >
              <CloseSealIcon size={12} />
            </button>
          </div>
          <div className="starter-guide-steps">
            {starterSteps.map((step) => (
              <button
                key={step.id}
                type="button"
                className={`starter-guide-step ${step.done ? 'done' : ''}`}
                onClick={() => {
                  guofengAudio.playClick();
                  setActiveTab(step.tab);
                }}
              >
                <span
                  style={{
                    fontSize: 11,
                    fontWeight: 700,
                    color: step.done
                      ? 'var(--ink-jade-bright)'
                      : 'var(--ink-gold-bright)',
                  }}
                >
                  {step.label}
                </span>
                <span
                  className="gf-muted"
                  style={{
                    fontSize: 10,
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: 3,
                  }}
                >
                  {step.done ? (
                    <>
                      <CheckSealIcon size={11} /> 已达成
                    </>
                  ) : (
                    '前往完成'
                  )}
                </span>
              </button>
            ))}
          </div>
        </section>
      )}

      {currentStage && (
        <section className="gf-panel">
          <div className="gf-panel-header">
            <h3 className="gf-section-title">
              当前征程 · {currentStage.chapterName}
            </h3>
            <span
              className="gf-badge"
              style={{
                background: allChaptersCleared
                  ? 'rgba(63, 184, 154, 0.25)'
                  : currentStage.isBoss
                    ? 'rgba(201, 64, 56, 0.3)'
                    : 'rgba(230, 194, 120, 0.16)',
                color: allChaptersCleared
                  ? 'var(--ink-jade-bright)'
                  : currentStage.isBoss
                    ? '#ff9b92'
                    : 'var(--ink-gold-bright)',
                border: '1px solid var(--border-gold)',
              }}
            >
              {allChaptersCleared
                ? '全章已通关'
                : currentStage.isBoss
                  ? '章节首领'
                  : `第${currentStage.stageIndex}关`}
            </span>
          </div>

          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 14, fontWeight: 700, color: 'var(--text-primary)' }}>
                {currentStage.name}
              </div>
              <div className="gf-muted" style={{ marginTop: 2 }}>
                敌阵 {currentStage.enemies.length} 兽 · 奖励 灵石+{currentStage.rewards.spiritStones} · 修为+{currentStage.rewards.beastExp}
                {currentStage.rewards.eggs ? ` · 蛋+${currentStage.rewards.eggs}` : ''}
              </div>
            </div>

            <button
              type="button"
              className="gf-btn gf-btn-crimson"
              data-testid="btn-quick-challenge"
              onClick={handleQuickChallenge}
            >
              <ArenaIcon size={15} />
              {allChaptersCleared ? '重战' : '出战'}
            </button>
          </div>
        </section>
      )}

      {/* 大荒奇遇 Event Banner */}
      <section className="gf-panel">
        <div className="gf-panel-header">
          <h3 className="gf-section-title">大荒奇遇</h3>
          <span className="gf-muted">
            已完成 {state.completedAdventureIds.length}/{ADVENTURE_EVENTS.length}
          </span>
        </div>
        {availableAdventure ? (
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              gap: 10,
            }}
          >
            <div style={{ minWidth: 0 }}>
              <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--ink-jade-bright)' }}>
                {availableAdventure.title}
              </div>
              <div
                className="gf-muted"
                style={{
                  overflow: 'hidden',
                  textOverflow: 'ellipsis',
                  whiteSpace: 'nowrap',
                }}
              >
                {availableAdventure.description}
              </div>
            </div>
            <button
              type="button"
              className="gf-btn gf-btn-jade"
              data-testid="btn-open-adventure"
              onClick={() => {
                guofengAudio.playClick();
                setAdventureModalOpen(true);
              }}
            >
              <AdventureIcon size={15} />
              前往抉择
            </button>
          </div>
        ) : (
          <div className="gf-muted">
            今日大荒十方奇遇皆已历遍，异兽录中可重温山海异闻。
          </div>
        )}
      </section>

      {/* Quick Summary Cards */}
      <section className="home-quick-grid">
        <button
          type="button"
          className="home-quick-card"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('summon');
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: 'var(--ink-gold-bright)', fontWeight: 700, fontSize: 13 }}>
            <NavSummonIcon size={16} active />
            <span>太古祭坛孵蛋</span>
          </div>
          <div className="gf-muted">
            余蛋 {state.eggs} 枚 · 保底 {state.pityCounter}/50
          </div>
        </button>

        <button
          type="button"
          className="home-quick-card"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('formation');
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#6ce3c4', fontWeight: 700, fontSize: 13 }}>
            <NavFormationIcon size={16} active />
            <span>五兽阵法</span>
          </div>
          <div className="gf-muted">
            出战 {deployedBeasts.length}/5 · 战力 {formatPower(teamPower)}
          </div>
        </button>

        <button
          type="button"
          className="home-quick-card"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('dungeon');
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#ff8a7a', fontWeight: 700, fontSize: 13 }}>
            <TowerIcon size={16} />
            <span>昆仑镇妖塔</span>
          </div>
          <div className="gf-muted">
            当前第 {state.towerFloor} 层 · 凶兽可讨伐
          </div>
        </button>

        <button
          type="button"
          className="home-quick-card"
          onClick={() => {
            guofengAudio.playClick();
            setActiveTab('codex');
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, color: '#d09bff', fontWeight: 700, fontSize: 13 }}>
            <NavCodexIcon size={16} active />
            <span>山海经图鉴</span>
          </div>
          <div className="gf-muted">
            已收录 {state.codexUnlocked.length}/{BEASTS.length} · 全队+{state.codexUnlocked.length}%
          </div>
        </button>
      </section>

      {/* 主殿底部国风音律调音台快捷区（折叠收纳，不占主屏滚动高度） */}
      <section
        className="gf-panel"
        style={{ padding: '8px 10px', gap: 8 }}
        data-testid="home-audio-quick-bar"
      >
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: 8,
            minWidth: 0,
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: 6,
              minWidth: 0,
              overflow: 'hidden',
            }}
          >
            {state.audio.bgmEnabled || state.audio.sfxEnabled ? (
              <AudioOnIcon size={14} active />
            ) : (
              <AudioOffIcon size={14} />
            )}
            <span
              style={{
                fontSize: 12,
                fontWeight: 700,
                color: 'var(--ink-gold-bright)',
                flexShrink: 0,
              }}
            >
              国风音律
            </span>
            <span
              className="gf-muted"
              style={{
                fontSize: 11,
                whiteSpace: 'nowrap',
                overflow: 'hidden',
                textOverflow: 'ellipsis',
              }}
            >
              琴箫{state.audio.bgmEnabled ? '开' : '关'} · 音效{state.audio.sfxEnabled ? '开' : '关'} ·{' '}
              {Math.round(state.audio.volume * 100)}%
            </span>
          </div>

          <button
            type="button"
            className={`gf-btn gf-btn-sm ${audioDrawerOpen ? 'gf-btn-gold' : 'gf-btn-ghost'}`}
            style={{ flexShrink: 0 }}
            data-testid="btn-toggle-audio-drawer"
            onClick={() => {
              guofengAudio.unlock();
              guofengAudio.playClick();
              setAudioDrawerOpen((prev) => !prev);
            }}
          >
            {audioDrawerOpen ? '收起调音' : '调音台'}
          </button>
        </div>

        {audioDrawerOpen && !saveModalOpen && renderAudioMixerCard()}
      </section>

      {/* Adventure Interactive Modal */}
      {adventureModalOpen && availableAdventure && (
        <div
          className="gf-modal-backdrop"
          data-testid="adventure-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setAdventureModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <CrownSealIcon size={16} />
                {availableAdventure.title}
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setAdventureModalOpen(false)}
                aria-label="关闭奇遇弹窗"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <p className="gf-subtext" style={{ margin: 0 }}>
              {availableAdventure.description}
            </p>

            <div className="screen-stack" style={{ gap: 8 }}>
              {availableAdventure.choices.map((choice, idx) => {
                const rewardTags: string[] = [];
                if (choice.rewards.spiritStones)
                  rewardTags.push(`灵石+${choice.rewards.spiritStones}`);
                if (choice.rewards.jade)
                  rewardTags.push(`仙玉+${choice.rewards.jade}`);
                if (choice.rewards.eggs)
                  rewardTags.push(`异兽蛋+${choice.rewards.eggs}`);
                if (choice.rewards.beastExp)
                  rewardTags.push(`修为+${choice.rewards.beastExp}`);
                if (choice.guaranteedRarity)
                  rewardTags.push(`必得 ${choice.guaranteedRarity} 异兽`);

                return (
                  <button
                    key={choice.label}
                    type="button"
                    className="stage-card"
                    style={{ textAlign: 'left', width: '100%' }}
                    data-testid={`adventure-choice-${idx}`}
                    onClick={() =>
                      handleAdventureChoice(availableAdventure.id, idx)
                    }
                  >
                    <div
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        gap: 6,
                      }}
                    >
                      <span
                        style={{
                          fontWeight: 700,
                          fontSize: 13,
                          color: 'var(--ink-gold-bright)',
                        }}
                      >
                        {choice.label}
                      </span>
                      <WorldBossIcon size={14} />
                    </div>
                    <div className="gf-muted">{choice.description}</div>
                    <div
                      style={{
                        fontSize: 11,
                        fontWeight: 700,
                        color: 'var(--ink-jade-bright)',
                      }}
                    >
                      {rewardTags.join(' · ')}
                    </div>
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      )}

      {/* 七日仙缘签到 Modal */}
      {checkInModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="checkin-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setCheckInModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <CheckInIcon size={16} />
                七日仙缘签到礼
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setCheckInModalOpen(false)}
                aria-label="关闭签到弹窗"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div className="gf-muted">
              每日登录即可领取仙缘好礼，累计签到 7 日解锁鸿蒙厚礼！（已签{' '}
              <strong style={{ color: 'var(--ink-gold-bright)' }}>
                {state.checkInDaysClaimed}/7
              </strong>{' '}
              日）
            </div>

            <div className="checkin-grid">
              {DAILY_CHECKIN_REWARDS.map((item) => {
                const claimed = item.day <= state.checkInDaysClaimed;
                const isNext =
                  canClaimCheckInToday &&
                  item.day === state.checkInDaysClaimed + 1;
                return (
                  <div
                    key={item.day}
                    className={`checkin-day-card ${
                      item.day === 7 ? 'day-7' : ''
                    } ${claimed ? 'claimed' : ''} ${
                      isNext ? 'next-claimable' : ''
                    }`}
                  >
                    <div>
                      <div
                        style={{
                          fontSize: 12,
                          fontWeight: 700,
                          color: claimed
                            ? 'var(--ink-jade-bright)'
                            : 'var(--ink-gold-bright)',
                        }}
                      >
                        第 {item.day} 日
                      </div>
                      <div className="gf-muted" style={{ fontSize: 10 }}>
                        {item.label}
                      </div>
                    </div>
                    {claimed && <CheckSealIcon size={15} />}
                  </div>
                );
              })}
            </div>

            <button
              type="button"
              className="gf-btn gf-btn-lg gf-btn-gold"
              disabled={!canClaimCheckInToday}
              data-testid="btn-claim-checkin"
              onClick={handleClaimCheckIn}
            >
              <BeastEggIcon size={16} />
              {state.checkInDaysClaimed >= 7
                ? '七日豪礼已全领'
                : canClaimCheckInToday
                  ? `领取第 ${state.checkInDaysClaimed + 1} 日签到礼`
                  : '今日已签到'}
            </button>
          </div>
        </div>
      )}

      {/* 存档码导出/导入 Modal */}
      {saveModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="save-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setSaveModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <SaveJadeIcon size={16} />
                山海存档码（导出 / 导入）
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setSaveModalOpen(false)}
                aria-label="关闭存档弹窗"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div className="gf-muted">
              支持标准 Base64 码及带校验防篡改的 <strong style={{ color: 'var(--ink-gold-bright)' }}>SHJ2</strong> 存档码导入与备份恢复。
            </div>

            {saveDiag && (
              <div className="save-diagnostics-card" data-testid="save-diagnostics">
                <div className="save-diagnostics-head">
                  <span>存档体检 · v{saveDiag.version}</span>
                  <span style={{ color: saveDiag.hasBackup1 || saveDiag.hasBackup2 ? '#6ce3c4' : 'var(--ink-gold)' }}>
                    {saveDiag.hasBackup1 && saveDiag.hasBackup2
                      ? '健康 · 双重本地备份'
                      : saveDiag.hasBackup1 || saveDiag.hasBackup2
                        ? '健康 · 已有本地备份'
                        : '健康 · 尚无本地备份'}
                  </span>
                </div>
                <div className="save-diagnostics-grid">
                  <span>体积 {(saveDiag.estimatedByteSize / 1024).toFixed(1)} KB</span>
                  <span>异兽 {saveDiag.beastCount}</span>
                  <span>符印 {saveDiag.runeCount}</span>
                  <span>预设 {saveDiag.presetCount}</span>
                  <span>战报 {saveDiag.recentBattleCount}</span>
                  <span>校验 {saveDiag.checksum}</span>
                </div>
              </div>
            )}

            <textarea
              className="gf-textarea"
              data-testid="save-code-textarea"
              value={saveCodeInput}
              onChange={(e) => setSaveCodeInput(e.target.value)}
              placeholder="在此查看导出存档码，或粘贴存档码..."
            />

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, minmax(0, 1fr))', gap: 8 }}>
              <button
                type="button"
                className="gf-btn gf-btn-gold"
                data-testid="btn-copy-save"
                onClick={handleCopySave}
              >
                <CopySealIcon size={14} />
                生成并复制
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-jade"
                data-testid="btn-import-save"
                onClick={handleImportSave}
              >
                <DownloadSealIcon size={14} />
                导入存档
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                data-testid="btn-export-v2-save"
                onClick={handleExportV2Save}
              >
                <CopySealIcon size={13} />
                导出校验存档 (SHJ2)
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                data-testid="btn-create-backup"
                onClick={handleCreateBackup}
              >
                <SaveJadeIcon size={13} />
                创建本地快照
              </button>

              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                style={{ gridColumn: 'span 2' }}
                data-testid="btn-recover-backup"
                onClick={handleRecoverBackup}
              >
                <RefreshSealIcon size={13} />
                恢复本地最近备份
              </button>
            </div>

            {/* 国风音律调音台 */}
            <div data-testid="audio-settings-panel">
              {renderAudioMixerCard()}
            </div>
          </div>
        </div>
      )}

      {/* 战绩名录 Modal */}
      {historyModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="battle-history-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setHistoryModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <TrophyCupIcon size={16} />
                山海战绩名录
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setHistoryModalOpen(false)}
                aria-label="关闭战绩名录"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            {(!state.recentBattles || state.recentBattles.length === 0) ? (
              <div className="gf-muted" style={{ textAlign: 'center', padding: '16px 6px' }}>
                尚无出征战报记录，前往山海历练立下赫赫战功吧！
              </div>
            ) : (
              <div className="screen-stack" style={{ gap: 6 }}>
                {state.recentBattles.map((entry) => {
                  const mvpTpl = entry.mvpTemplateId
                    ? BEAST_MAP[entry.mvpTemplateId]
                    : undefined;
                  const mvpArt = mvpTpl ? getBeastArtUrl(mvpTpl.id) : null;
                  const modeText =
                    entry.mode === 'arena'
                      ? '演武'
                      : entry.mode === 'boss'
                        ? '凶兽'
                        : entry.mode === 'tower'
                          ? '镇妖塔'
                          : entry.mode === 'realm'
                            ? '秘境'
                            : '主线';
                  return (
                    <div key={entry.id} className="battle-history-row">
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0, flex: 1 }}>
                        <span
                          className="gf-badge"
                          style={{
                            background: entry.won
                              ? 'rgba(63, 184, 154, 0.25)'
                              : 'rgba(201, 64, 56, 0.28)',
                            border: `1px solid ${
                              entry.won
                                ? 'rgba(108, 227, 196, 0.55)'
                                : 'rgba(239, 92, 82, 0.55)'
                            }`,
                            color: entry.won ? '#6ce3c4' : '#ff9b92',
                            flexShrink: 0,
                          }}
                        >
                          {entry.won ? '胜' : '败'}
                        </span>
                        {mvpArt && (
                          <img
                            src={mvpArt}
                            alt={mvpTpl?.name ?? 'MVP'}
                            className="relic-art-thumb"
                            style={{ objectPosition: 'center 20%' }}
                          />
                        )}
                        <div style={{ minWidth: 0, flex: 1 }}>
                          <div
                            style={{
                              fontSize: 12,
                              fontWeight: 700,
                              color: 'var(--text-primary)',
                              whiteSpace: 'nowrap',
                              overflow: 'hidden',
                              textOverflow: 'ellipsis',
                            }}
                          >
                            [{modeText}] {entry.stageName}
                          </div>
                          <div className="gf-muted" style={{ fontSize: 10 }}>
                            {entry.totalRounds} 回合 · 总伤 {formatPower(entry.totalDamageDealt)}
                            {mvpTpl ? ` · MVP ${mvpTpl.name}` : ''}
                          </div>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* 山海卷轴鉴赏 Modal */}
      {scrollModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="shanhai-scroll-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setScrollModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <NavCodexIcon size={16} active />
                太古山海画卷
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setScrollModalOpen(false)}
                aria-label="关闭山海卷轴"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div className="splash-cover-frame">
              <img src={BRAND_ART_ASSETS.splashCover} alt="山海经异兽录画卷" />
            </div>

            <div className="codex-scroll-quote">
              「天地未分，鸿蒙初判；四海八荒之外，九州昆仑之巅，神兽啸傲苍穹，草木皆蕴灵性。执太古神器，布五灵奇阵，遍览《山海》三十二尊灵。」
            </div>

            <div className="gf-muted" style={{ textAlign: 'center' }}>
              已收录图鉴 {state.codexUnlocked.length}/{BEASTS.length} · 全队战力 +{state.codexUnlocked.length}%
            </div>
          </div>
        </div>
      )}

      {/* 山海仙盟大殿 Modal */}
      {sectModalOpen && (
        <div
          className="gf-modal-backdrop"
          data-testid="sect-modal"
          role="dialog"
          aria-modal="true"
          onClick={() => setSectModalOpen(false)}
        >
          <div className="gf-modal" onClick={(e) => e.stopPropagation()}>
            <div className="gf-panel-header" style={{ marginBottom: 0 }}>
              <h3 className="gf-section-title" style={{ fontSize: 16 }}>
                <SectHallIcon size={16} />
                山海仙盟 · 宗门秘术
              </h3>
              <button
                type="button"
                className="gf-btn gf-btn-sm gf-btn-ghost"
                onClick={() => setSectModalOpen(false)}
                aria-label="关闭仙盟弹窗"
              >
                <CloseSealIcon size={14} />
              </button>
            </div>

            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                padding: '8px 10px',
                borderRadius: 10,
                background: 'rgba(20, 16, 13, 0.92)',
                border: '1px solid var(--border-gold)',
              }}
            >
              <div>
                <div style={{ fontSize: 13, fontWeight: 700, color: 'var(--ink-gold-bright)' }}>
                  仙盟等级 Lv.{state.sectLevel}
                </div>
                <div className="gf-muted">
                  仙盟贡献：<strong style={{ color: '#6ce3c4' }}>{state.sectContribution}</strong>
                </div>
              </div>

              <button
                type="button"
                className={`gf-btn gf-btn-sm ${
                  state.sectPrayedDate !== todayStr ? 'gf-btn-gold' : 'gf-btn-ghost'
                }`}
                disabled={state.sectPrayedDate === todayStr}
                data-testid="btn-sect-pray"
                onClick={() => {
                  const res = praySect();
                  if (!res) {
                    guofengAudio.playClick();
                    onNotify?.('今日已在仙盟祭坛祈福');
                    return;
                  }
                  guofengAudio.playSectPray();
                  onNotify?.(
                    `仙盟祈福成功：贡献+${res.contribution} · 灵石+${res.spiritStones} · 仙玉+${res.jade}`
                  );
                }}
              >
                {state.sectPrayedDate === todayStr ? '今日已祈福' : '每日祈福'}
              </button>
            </div>

            <div className="sect-tech-grid">
              {SECT_TECH_META.map((meta) => {
                const lv = state.sectTech[meta.key as keyof SectTechState];
                const isMax = lv >= 15;
                const contribCost = 80 + lv * 40;
                const stoneCost = 300 + lv * 200;

                return (
                  <div key={meta.key} className="sect-tech-card">
                    <div>
                      <div
                        style={{
                          display: 'flex',
                          alignItems: 'center',
                          justifyContent: 'space-between',
                          gap: 4,
                        }}
                      >
                        <span
                          style={{
                            fontFamily: 'var(--font-serif)',
                            fontSize: 13,
                            fontWeight: 700,
                            color: 'var(--ink-gold-bright)',
                          }}
                        >
                          {meta.name}
                        </span>
                        <span className="gf-muted">Lv.{lv}/15</span>
                      </div>
                      <div style={{ fontSize: 10, color: '#6ce3c4', marginTop: 2 }}>
                        {meta.perLevelText}
                      </div>
                      <div className="gf-muted" style={{ fontSize: 10, marginTop: 2 }}>
                        {meta.desc}
                      </div>
                    </div>

                    <button
                      type="button"
                      className="gf-btn gf-btn-sm gf-btn-jade"
                      disabled={isMax}
                      data-testid={`btn-sect-tech-${meta.key}`}
                      onClick={() => {
                        const ok = upgradeSectTech(meta.key);
                        if (!ok) {
                          guofengAudio.playClick();
                          onNotify?.(
                            `资源不足（需 ${contribCost} 贡献 + ${stoneCost} 灵石）`
                          );
                          return;
                        }
                        guofengAudio.playReward();
                        onNotify?.(`「${meta.name}」研习提升至 Lv.${lv + 1}！`);
                      }}
                    >
                      {isMax ? '已满级' : `研习 (${contribCost}贡/${stoneCost}石)`}
                    </button>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
