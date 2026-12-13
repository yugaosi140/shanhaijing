import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { guofengAudio } from './audio';
import { BattleCanvas } from './canvas';
import {
  BeastRoster,
  CodexModal,
  DungeonHub,
  FormationPanel,
  HomeHub,
  SummonAltar,
} from './components';
import {
  AudioOffIcon,
  AudioOnIcon,
  BeastEggIcon,
  ExpPillIcon,
  ImmortalJadeIcon,
  NavBeastsIcon,
  NavCodexIcon,
  NavDungeonIcon,
  NavFormationIcon,
  NavHomeIcon,
  NavSummonIcon,
  PowerEmblemIcon,
  SpiritStoneIcon,
  type GuofengIconProps,
} from './components/icons';
import {
  CHAPTER_STAGES,
  REALM_DIFFICULTY_META,
  getTowerStage,
  getWorldBossStage,
} from './data';
import { computeTeamPower, simulateBattle } from './engine';
import {
  getActiveRealmRelics,
  getActiveStance,
  getEquippedArtifactParam,
} from './state/gameActions';
import { GameProvider, useGameStore } from './state/gameStore';
import { getRedDotSummary } from './state/selectors';
import type {
  ActiveTab,
  BattleSnapshot,
  ChapterStage,
  OwnedBeast,
} from './types/game';

interface ActiveBattleSession {
  mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena';
  stage: ChapterStage;
  title: string;
  realmNodeId?: string;
  arenaRivalId?: string;
  artifactName?: string | null;
  relicCount?: number;
  snapshot: BattleSnapshot;
  resolved: boolean;
}

interface ToastItem {
  id: number;
  message: string;
}

const NAV_TABS: {
  id: ActiveTab;
  label: string;
  testId: string;
  Icon: React.FC<GuofengIconProps>;
}[] = [
  { id: 'home', label: '山海界', testId: 'tab-home', Icon: NavHomeIcon },
  { id: 'summon', label: '祭坛', testId: 'tab-summon', Icon: NavSummonIcon },
  { id: 'beasts', label: '异兽', testId: 'tab-beasts', Icon: NavBeastsIcon },
  { id: 'formation', label: '布阵', testId: 'tab-formation', Icon: NavFormationIcon },
  { id: 'dungeon', label: '历练', testId: 'tab-dungeon', Icon: NavDungeonIcon },
  { id: 'codex', label: '图鉴', testId: 'tab-codex', Icon: NavCodexIcon },
];

function formatCompact(num: number): string {
  if (num >= 100000000) return `${(num / 100000000).toFixed(1)}亿`;
  if (num >= 100000) return `${(num / 10000).toFixed(1)}万`;
  return num.toLocaleString('zh-CN');
}

const GameShell: React.FC = () => {
  const {
    state,
    setActiveTab,
    resolveBattleResult,
    updateAudioSettings,
  } = useGameStore();

  const [activeBattle, setActiveBattle] = useState<ActiveBattleSession | null>(
    null
  );
  const activeBattleRef = useRef<ActiveBattleSession | null>(null);
  activeBattleRef.current = activeBattle;
  const pendingBattleToastRef = useRef<string | null>(null);
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastSeqRef = useRef(1);
  const audioUnlockedRef = useRef(false);

  const notify = useCallback((message: string) => {
    if (activeBattleRef.current) return;
    const id = toastSeqRef.current++;
    setToasts((prev) => [...prev.slice(-1), { id, message }]);
    window.setTimeout(() => {
      setToasts((prev) => prev.filter((item) => item.id !== id));
    }, 2200);
  }, []);

  const ensureAudioUnlocked = useCallback(() => {
    if (audioUnlockedRef.current) return;
    audioUnlockedRef.current = true;
    guofengAudio.unlock();
    if (state.audio.bgmEnabled) {
      guofengAudio.startBgm('home');
    }
  }, [state.audio.bgmEnabled]);

  useEffect(() => {
    const onFirstGesture = () => {
      ensureAudioUnlocked();
    };
    window.addEventListener('pointerdown', onFirstGesture, { once: true });
    return () => {
      window.removeEventListener('pointerdown', onFirstGesture);
    };
  }, [ensureAudioUnlocked]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.altKey || e.metaKey) return;
      if (activeBattleRef.current) return;
      const target = e.target as HTMLElement | null;
      if (target) {
        const tag = target.tagName;
        if (
          tag === 'INPUT' ||
          tag === 'TEXTAREA' ||
          tag === 'SELECT' ||
          target.isContentEditable
        ) {
          return;
        }
      }
      if (e.key >= '1' && e.key <= '6') {
        const idx = Number(e.key) - 1;
        const tab = NAV_TABS[idx];
        if (tab) {
          ensureAudioUnlocked();
          (guofengAudio as { playTabSwitch?: () => void }).playTabSwitch?.() ??
            guofengAudio.playClick();
          setActiveTab(tab.id);
        }
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [ensureAudioUnlocked, setActiveTab]);

  const deployedEntries = useMemo(() => {
    const beastByUid = new Map(state.beasts.map((b) => [b.uid, b]));
    const entries: { beast: OwnedBeast; slotIndex: number }[] = [];
    state.formation.forEach((uid, slotIndex) => {
      if (!uid) return;
      const found = beastByUid.get(uid);
      if (found) entries.push({ beast: found, slotIndex });
    });
    if (entries.length === 0 && state.beasts.length > 0) {
      entries.push({ beast: state.beasts[0], slotIndex: 0 });
    }
    return entries;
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

  const runeData = useMemo(
    () => ({ runes: state.runes, equippedRunes: state.equippedRunes }),
    [state.runes, state.equippedRunes]
  );

  const teamPower = useMemo(
    () =>
      computeTeamPower(
        deployedBeasts,
        state.codexUnlocked.length,
        equippedArtifact,
        undefined,
        activeStance,
        runeData,
        state.sectTech,
        allySlotIndices
      ),
    [
      deployedBeasts,
      state.codexUnlocked.length,
      equippedArtifact,
      activeStance,
      runeData,
      state.sectTech,
      allySlotIndices,
    ]
  );

  const handleStartBattle = useCallback(
    (config: {
      mode: 'stage' | 'tower' | 'boss' | 'realm' | 'arena';
      stage?: ChapterStage;
      title: string;
      realmNodeId?: string;
      arenaRivalId?: string;
    }) => {
      ensureAudioUnlocked();
      if (deployedBeasts.length === 0) {
        notify('请先在布阵中上阵至少一只异兽！');
        return;
      }

      const stage =
        config.stage ??
        (config.mode === 'tower'
          ? getTowerStage(state.towerFloor)
          : config.mode === 'boss'
            ? getWorldBossStage()
            : CHAPTER_STAGES[state.currentStageIndex] ?? CHAPTER_STAGES[0]);

      const realmRelics =
        config.mode === 'realm' ? getActiveRealmRelics(state) : undefined;

      const snapshot = simulateBattle(
        deployedBeasts,
        stage,
        state.codexUnlocked.length,
        undefined,
        {
          equippedArtifact,
          realmRelics,
          realmHpBonusPct:
            config.mode === 'realm' ? state.secretRealm?.hpBonusPct ?? 0 : 0,
          stance: activeStance,
          runeData,
          sectTech: state.sectTech,
          allySlotIndices,
        }
      );

      guofengAudio.playClick();
      if (state.audio.bgmEnabled) {
        guofengAudio.startBgm(
          config.mode === 'boss' || stage.isBoss ? 'boss' : 'battle'
        );
      }

      setToasts([]);
      pendingBattleToastRef.current = null;
      setActiveBattle({
        mode: config.mode,
        stage,
        title: config.title,
        realmNodeId: config.realmNodeId,
        arenaRivalId: config.arenaRivalId,
        artifactName: equippedArtifact?.def.name ?? null,
        relicCount:
          config.mode === 'realm'
            ? state.secretRealm?.relicIds.length ?? 0
            : 0,
        snapshot,
        resolved: false,
      });
    },
    [
      activeStance,
      allySlotIndices,
      deployedBeasts,
      ensureAudioUnlocked,
      equippedArtifact,
      notify,
      runeData,
      state,
    ]
  );

  const handleBattleComplete = useCallback(
    (snapshot: BattleSnapshot) => {
      setActiveBattle((prev) => {
        if (!prev || prev.resolved) return prev;
        const reward = resolveBattleResult(
          prev.mode,
          snapshot,
          prev.stage,
          prev.mode === 'arena' ? prev.arenaRivalId : prev.realmNodeId
        );
        const parts: string[] = [];
        if (reward.spiritStones > 0) parts.push(`灵石+${reward.spiritStones}`);
        if (reward.beastExp > 0) parts.push(`修为+${reward.beastExp}`);
        if (reward.artifactEssence) parts.push(`灵萃+${reward.artifactEssence}`);
        if (reward.arenaMedals) parts.push(`演武勋章+${reward.arenaMedals}`);
        if (reward.jade) parts.push(`仙玉+${reward.jade}`);
        if (reward.eggs) parts.push(`异兽蛋+${reward.eggs}`);
        if (reward.droppedRune) parts.push(`符印+1`);

        if (snapshot.winner === 'ally') {
          pendingBattleToastRef.current =
            parts.length > 0
              ? `凯旋而归！获得 ${parts.join(' · ')}`
              : '凯旋而归！';
        } else if (prev.mode === 'boss') {
          pendingBattleToastRef.current = `造成 ${snapshot.totalDamageDealt.toLocaleString('zh-CN')} 伤害，获得 ${parts.join(' · ')}`;
        } else {
          pendingBattleToastRef.current = '惜败退阵，提升异兽战力后再战！';
        }
        return { ...prev, resolved: true };
      });
    },
    [resolveBattleResult]
  );

  const handleCloseBattle = useCallback(() => {
    activeBattleRef.current = null;
    setActiveBattle(null);
    if (state.audio.bgmEnabled) {
      guofengAudio.startBgm('home');
    }
    if (pendingBattleToastRef.current) {
      const msg = pendingBattleToastRef.current;
      pendingBattleToastRef.current = null;
      notify(msg);
    }
  }, [notify, state.audio.bgmEnabled]);

  const handleToggleAudio = useCallback(() => {
    ensureAudioUnlocked();
    const nextEnabled = !(state.audio.bgmEnabled || state.audio.sfxEnabled);
    updateAudioSettings({
      bgmEnabled: nextEnabled,
      sfxEnabled: nextEnabled,
    });
    if (nextEnabled) {
      guofengAudio.startBgm(activeBattle ? 'battle' : 'home');
      notify('国风音律已开启');
    } else {
      guofengAudio.stopBgm();
      notify('已静音');
    }
  }, [
    activeBattle,
    ensureAudioUnlocked,
    notify,
    state.audio.bgmEnabled,
    state.audio.sfxEnabled,
    updateAudioSettings,
  ]);

  const audioOn = state.audio.bgmEnabled || state.audio.sfxEnabled;
  const redDots = useMemo(() => getRedDotSummary(state), [state]);

  useEffect(() => {
    if (!audioUnlockedRef.current || activeBattle || !state.audio.bgmEnabled) {
      return;
    }
    guofengAudio.startBgm(state.activeTab === 'summon' ? 'summon' : 'home');
  }, [activeBattle, state.activeTab, state.audio.bgmEnabled]);

  const renderActiveScreen = () => {
    const props = {
      onStartBattle: handleStartBattle,
      onNotify: notify,
    };
    switch (state.activeTab) {
      case 'home':
        return <HomeHub {...props} />;
      case 'summon':
        return <SummonAltar {...props} />;
      case 'beasts':
        return <BeastRoster {...props} />;
      case 'formation':
        return <FormationPanel {...props} />;
      case 'dungeon':
        return <DungeonHub {...props} />;
      case 'codex':
        return <CodexModal {...props} />;
      default:
        return <HomeHub {...props} />;
    }
  };

  return (
    <div className="app-viewport">
      <div className="mobile-frame">
        <header className="top-hud">
          <div className="top-hud-title-row">
            <div className="brand-seal">
              <span className="brand-seal-badge">山海</span>
              <span className="brand-title-text">山海经</span>
            </div>
            <div className="top-hud-actions">
              <div className="power-pill" title="出战总战力">
                <PowerEmblemIcon size={13} />
                <span>战力 {formatCompact(teamPower)}</span>
              </div>
              <button
                type="button"
                className="audio-toggle-btn"
                onClick={handleToggleAudio}
                aria-label={audioOn ? '关闭音效' : '开启音效'}
                data-testid="btn-toggle-audio"
              >
                {audioOn ? <AudioOnIcon size={15} active /> : <AudioOffIcon size={15} />}
              </button>
            </div>
          </div>

          <div className="resource-strip">
            <div className="resource-chip">
              <span className="resource-chip-icon">
                <SpiritStoneIcon size={16} />
              </span>
              <div className="resource-chip-meta">
                <span className="resource-chip-label">灵石</span>
                <span className="resource-chip-val" data-testid="res-stones">
                  {formatCompact(state.spiritStones)}
                </span>
              </div>
            </div>

            <div className="resource-chip">
              <span className="resource-chip-icon">
                <ImmortalJadeIcon size={16} />
              </span>
              <div className="resource-chip-meta">
                <span className="resource-chip-label">仙玉</span>
                <span className="resource-chip-val" data-testid="res-jade">
                  {formatCompact(state.jade)}
                </span>
              </div>
            </div>

            <div className="resource-chip">
              <span className="resource-chip-icon">
                <BeastEggIcon size={16} />
              </span>
              <div className="resource-chip-meta">
                <span className="resource-chip-label">异兽蛋</span>
                <span className="resource-chip-val" data-testid="res-eggs">
                  {formatCompact(state.eggs)}
                </span>
              </div>
            </div>

            <div className="resource-chip">
              <span className="resource-chip-icon">
                <ExpPillIcon size={16} />
              </span>
              <div className="resource-chip-meta">
                <span className="resource-chip-label">修为丹</span>
                <span className="resource-chip-val" data-testid="res-exp">
                  {formatCompact(state.beastExpPool)}
                </span>
              </div>
            </div>
          </div>
        </header>

        <main className="main-stage">
          <div key={state.activeTab} className="tab-panel-enter">
            {renderActiveScreen()}
          </div>
        </main>

        <nav className="bottom-nav" aria-label="主导航">
          {NAV_TABS.map(({ id, label, testId, Icon }) => {
            const active = state.activeTab === id;
            const dotCount =
              id === 'codex' && redDots.claimableQuestsCount > 0
                ? redDots.claimableQuestsCount
                : id === 'beasts' && redDots.starUpReadyBeastCount > 0
                  ? redDots.starUpReadyBeastCount
                  : 0;
            return (
              <button
                key={id}
                type="button"
                className={`bottom-nav-item ${active ? 'active' : ''}`}
                data-testid={testId}
                onClick={() => {
                  ensureAudioUnlocked();
                  (guofengAudio as { playTabSwitch?: () => void }).playTabSwitch?.() ??
                    guofengAudio.playClick();
                  setActiveTab(id);
                }}
              >
                <span className="bottom-nav-icon-wrap">
                  <Icon size={20} active={active} />
                  {redDots.tabs[id] && (
                    <span
                      className={`nav-red-dot ${dotCount > 0 ? 'numbered' : ''}`}
                      aria-label="可操作提示"
                    >
                      {dotCount > 0 ? (dotCount > 9 ? '9+' : dotCount) : ''}
                    </span>
                  )}
                </span>
                <span>{label}</span>
              </button>
            );
          })}
        </nav>

        {!activeBattle && toasts.length > 0 && (
          <div className="toast-stack" aria-live="polite">
            {toasts.slice(-2).map((toast) => (
              <div key={toast.id} className="toast-pill">
                {toast.message}
              </div>
            ))}
          </div>
        )}

        {activeBattle && (
          <div className="battle-overlay" data-testid="battle-overlay">
            <BattleCanvas
              snapshot={activeBattle.snapshot}
              title={activeBattle.title}
              artifactName={activeBattle.artifactName}
              relicCount={activeBattle.relicCount}
              sectTechBonusCount={
                state.sectTech.atkLv +
                state.sectTech.hpLv +
                state.sectTech.idleLv +
                state.sectTech.critLv
              }
              modeLabel={
                activeBattle.mode === 'arena'
                  ? '演武斗法'
                  : activeBattle.mode === 'realm'
                    ? (REALM_DIFFICULTY_META[
                        state.secretRealm?.difficulty ?? 'normal'
                      ]?.label ?? '洪荒秘境')
                    : activeBattle.mode === 'tower'
                      ? '镇妖试炼'
                      : activeBattle.mode === 'boss'
                        ? '凶兽讨伐'
                        : undefined
              }
              onComplete={handleBattleComplete}
              onClose={handleCloseBattle}
            />
          </div>
        )}
      </div>
    </div>
  );
};

export const App: React.FC = () => {
  return (
    <GameProvider>
      <GameShell />
    </GameProvider>
  );
};

export default App;
