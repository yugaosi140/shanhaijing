/**
 * 扩展山海异兽、太古法宝、秘境遗物与四象符印槽位高清立绘资源清单（512x512 PNG）。
 * 仅收录磁盘 public/assets/{beasts-ext,artifacts,relics,rune-slots}/ 中真实存在的非空 PNG 文件。
 */

const RAW_BASE_URL =
  (import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/';
const ASSET_BASE_URL = RAW_BASE_URL.endsWith('/')
  ? RAW_BASE_URL
  : `${RAW_BASE_URL}/`;

function lookupAssetUrl(
  assets: Partial<Record<string, string>>,
  key: string,
): string | null {
  if (!Object.prototype.hasOwnProperty.call(assets, key)) {
    return null;
  }
  return assets[key] ?? null;
}

export const EXTENDED_BEAST_ART_ASSETS: Partial<Record<string, string>> = {
  bifang: `${ASSET_BASE_URL}assets/beasts-ext/bifang.png`,
  jingwei: `${ASSET_BASE_URL}assets/beasts-ext/jingwei.png`,
  chongmingniao: `${ASSET_BASE_URL}assets/beasts-ext/chongmingniao.png`,
  luwu: `${ASSET_BASE_URL}assets/beasts-ext/luwu.png`,
  fuzhu: `${ASSET_BASE_URL}assets/beasts-ext/fuzhu.png`,
  yingzhao: `${ASSET_BASE_URL}assets/beasts-ext/yingzhao.png`,
  qinyuan: `${ASSET_BASE_URL}assets/beasts-ext/qinyuan.png`,
  xuanming: `${ASSET_BASE_URL}assets/beasts-ext/xuanming.png`,
  jumang: `${ASSET_BASE_URL}assets/beasts-ext/jumang.png`,
  rushou: `${ASSET_BASE_URL}assets/beasts-ext/rushou.png`,
  xiangliu: `${ASSET_BASE_URL}assets/beasts-ext/xiangliu.png`,
  qiongqi: `${ASSET_BASE_URL}assets/beasts-ext/qiongqi.png`,
  taowu: `${ASSET_BASE_URL}assets/beasts-ext/taowu.png`,
};

export const ARTIFACT_ART_ASSETS: Partial<Record<string, string>> = {
  donghuangzhong: `${ASSET_BASE_URL}assets/artifacts/donghuangzhong.png`,
  xuanyuanjian: `${ASSET_BASE_URL}assets/artifacts/xuanyuanjian.png`,
  lianyaohu: `${ASSET_BASE_URL}assets/artifacts/lianyaohu.png`,
  nuwashi: `${ASSET_BASE_URL}assets/artifacts/nuwashi.png`,
  pangufu: `${ASSET_BASE_URL}assets/artifacts/pangufu.png`,
  fuxiqin: `${ASSET_BASE_URL}assets/artifacts/fuxiqin.png`,
  shennongding: `${ASSET_BASE_URL}assets/artifacts/shennongding.png`,
  kunlunjing: `${ASSET_BASE_URL}assets/artifacts/kunlunjing.png`,
};

export const RELIC_ART_ASSETS: Partial<Record<string, string>> = {
  relic_qingqiu_orb: `${ASSET_BASE_URL}assets/relics/relic_qingqiu_orb.png`,
  relic_beiming_scale: `${ASSET_BASE_URL}assets/relics/relic_beiming_scale.png`,
  relic_zhulong_ember: `${ASSET_BASE_URL}assets/relics/relic_zhulong_ember.png`,
  relic_xuanwu_shell: `${ASSET_BASE_URL}assets/relics/relic_xuanwu_shell.png`,
  relic_dijiang_bell: `${ASSET_BASE_URL}assets/relics/relic_dijiang_bell.png`,
  relic_jingwei_stone: `${ASSET_BASE_URL}assets/relics/relic_jingwei_stone.png`,
  relic_baihu_fang: `${ASSET_BASE_URL}assets/relics/relic_baihu_fang.png`,
  relic_baize_page: `${ASSET_BASE_URL}assets/relics/relic_baize_page.png`,
  relic_yinglong_horn: `${ASSET_BASE_URL}assets/relics/relic_yinglong_horn.png`,
  relic_qilin_jade: `${ASSET_BASE_URL}assets/relics/relic_qilin_jade.png`,
  relic_hundun_seed: `${ASSET_BASE_URL}assets/relics/relic_hundun_seed.png`,
  relic_xingtian_seal: `${ASSET_BASE_URL}assets/relics/relic_xingtian_seal.png`,
};

export const RUNE_SLOT_ART_ASSETS: Partial<Record<string, string>> = {
  jiao: `${ASSET_BASE_URL}assets/rune-slots/jiao.png`,
  zhao: `${ASSET_BASE_URL}assets/rune-slots/zhao.png`,
  yu: `${ASSET_BASE_URL}assets/rune-slots/yu.png`,
  jia: `${ASSET_BASE_URL}assets/rune-slots/jia.png`,
};

export function getExtendedBeastArtUrl(templateId: string): string | null {
  return lookupAssetUrl(EXTENDED_BEAST_ART_ASSETS, templateId);
}

export function getArtifactArtUrl(artifactId: string): string | null {
  return lookupAssetUrl(ARTIFACT_ART_ASSETS, artifactId);
}

export function getRelicArtUrl(relicId: string): string | null {
  return lookupAssetUrl(RELIC_ART_ASSETS, relicId);
}

export function getRuneSlotArtUrl(slot: string): string | null {
  return lookupAssetUrl(RUNE_SLOT_ART_ASSETS, slot);
}
