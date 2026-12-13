import { useCallback, useEffect, useState } from 'react';
import type { AudioSettings, BattleEvent } from '../types/game';
import {
  playAudioForBattleEvent,
  type BattleAudioBridgeOptions,
} from './battleAudioBridge';
import {
  guofengAudio,
  type AudioDiagnostics,
  type BgmMode,
} from './guofengAudio';

export function useAudio(externalSettings?: Partial<AudioSettings>) {
  const [settings, setLocalSettings] = useState<AudioSettings>(() =>
    guofengAudio.getSettings(),
  );

  useEffect(() => {
    return guofengAudio.subscribe((next) => {
      setLocalSettings(next);
    });
  }, []);

  const extBgm = externalSettings?.bgmEnabled;
  const extSfx = externalSettings?.sfxEnabled;
  const extVol = externalSettings?.volume;

  useEffect(() => {
    if (extBgm === undefined && extSfx === undefined && extVol === undefined) {
      return;
    }
    guofengAudio.setSettings({
      ...(extBgm !== undefined ? { bgmEnabled: extBgm } : {}),
      ...(extSfx !== undefined ? { sfxEnabled: extSfx } : {}),
      ...(extVol !== undefined ? { volume: extVol } : {}),
    });
  }, [extBgm, extSfx, extVol]);

  const setSettings = useCallback((next: Partial<AudioSettings>) => {
    guofengAudio.setSettings(next);
  }, []);

  const toggleBgm = useCallback(() => {
    const cur = guofengAudio.getSettings();
    guofengAudio.unlock();
    guofengAudio.setSettings({ bgmEnabled: !cur.bgmEnabled });
  }, []);

  const toggleSfx = useCallback(() => {
    const cur = guofengAudio.getSettings();
    guofengAudio.unlock();
    guofengAudio.setSettings({ sfxEnabled: !cur.sfxEnabled });
  }, []);

  const setVolume = useCallback((volume: number) => {
    guofengAudio.setSettings({ volume });
  }, []);

  const unlock = useCallback(() => {
    return guofengAudio.unlock();
  }, []);

  const startBgm = useCallback((mode: BgmMode) => {
    guofengAudio.startBgm(mode);
  }, []);

  const stopBgm = useCallback(() => {
    guofengAudio.stopBgm();
  }, []);

  const setBattleTension = useCallback((level: 0 | 1 | 2) => {
    guofengAudio.setBattleTension(level);
  }, []);

  const getAudioDiagnostics = useCallback((): AudioDiagnostics => {
    return guofengAudio.getAudioDiagnostics();
  }, []);

  const playClick = useCallback(() => {
    guofengAudio.playClick();
  }, []);

  const playTabSwitch = useCallback(() => {
    guofengAudio.playTabSwitch();
  }, []);

  const playArtifactCast = useCallback(() => {
    guofengAudio.playArtifactCast();
  }, []);

  const playStarUp = useCallback(() => {
    guofengAudio.playStarUp();
  }, []);

  const playRebirth = useCallback(() => {
    guofengAudio.playRebirth();
  }, []);

  const playShield = useCallback((pan?: number) => {
    guofengAudio.playShield(pan);
  }, []);

  const playHeal = useCallback((pan?: number) => {
    guofengAudio.playHeal(pan);
  }, []);

  const playBuff = useCallback(() => {
    guofengAudio.playBuff();
  }, []);

  const playDebuff = useCallback(() => {
    guofengAudio.playDebuff();
  }, []);

  const playDotTick = useCallback(() => {
    guofengAudio.playDotTick();
  }, []);

  const playBossRoar = useCallback(() => {
    guofengAudio.playBossRoar();
  }, []);

  const playRuneSalvage = useCallback(() => {
    guofengAudio.playRuneSalvage();
  }, []);

  const playPresetSwitch = useCallback(() => {
    guofengAudio.playPresetSwitch();
  }, []);

  const playComboChargeReady = useCallback(() => {
    guofengAudio.playComboChargeReady();
  }, []);

  const playBattleEvent = useCallback(
    (event: BattleEvent, opts?: BattleAudioBridgeOptions) => {
      playAudioForBattleEvent(event, opts);
    },
    [],
  );

  return {
    settings,
    setSettings,
    toggleBgm,
    toggleSfx,
    setVolume,
    unlock,
    startBgm,
    stopBgm,
    setBattleTension,
    getAudioDiagnostics,
    playClick,
    playTabSwitch,
    playArtifactCast,
    playStarUp,
    playRebirth,
    playShield,
    playHeal,
    playBuff,
    playDebuff,
    playDotTick,
    playBossRoar,
    playRuneSalvage,
    playPresetSwitch,
    playComboChargeReady,
    playBattleEvent,
    playAudioForBattleEvent,
    audio: guofengAudio,
  };
}
