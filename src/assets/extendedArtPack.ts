/**
 * 扩展山海异兽与太古法宝高清立绘资源清单（512x512 PNG）。
 * 仅收录磁盘 public/assets/beasts-ext/ 与 public/assets/artifacts/ 中真实存在的非空 PNG 文件。
 */

const RAW_BASE_URL =
  (import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/';
const ASSET_BASE_URL = RAW_BASE_URL.endsWith('/')
  ? RAW_BASE_URL
  : `${RAW_BASE_URL}/`;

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

export function getExtendedBeastArtUrl(templateId: string): string | null {
  if (!Object.prototype.hasOwnProperty.call(EXTENDED_BEAST_ART_ASSETS, templateId)) {
    return null;
  }
  return EXTENDED_BEAST_ART_ASSETS[templateId] ?? null;
}

export function getArtifactArtUrl(artifactId: string): string | null {
  if (!Object.prototype.hasOwnProperty.call(ARTIFACT_ART_ASSETS, artifactId)) {
    return null;
  }
  return ARTIFACT_ART_ASSETS[artifactId] ?? null;
}
