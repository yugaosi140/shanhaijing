/**
 * 《山海经》全量场景、灵卵道具、异兽立绘与太古法宝静态资产清单。
 * 仅登记磁盘 public/assets/ 中真实存在且非空的文件，避免 404。
 */

const RAW_BASE_URL =
  (import.meta as { env?: { BASE_URL?: string } }).env?.BASE_URL ?? '/';
const ASSET_BASE_URL = RAW_BASE_URL.endsWith('/')
  ? RAW_BASE_URL
  : `${RAW_BASE_URL}/`;

function resolveAssetUrl(relPath: string): string {
  if (!relPath) {
    return '';
  }
  const normalized = relPath.startsWith('/') ? relPath.slice(1) : relPath;
  return `${ASSET_BASE_URL}${normalized}`;
}

export type SceneArtKey =
  | 'home'
  | 'altar'
  | 'nanshan'
  | 'xishan'
  | 'kunlun'
  | 'guixu'
  | 'dahuang';

export const SCENE_ART_ASSETS: Record<SceneArtKey, string> = {
  home: 'assets/scenes/home-shanhai.jpg',
  altar: 'assets/scenes/altar-bagua.jpg',
  nanshan: 'assets/scenes/battle-nanshan.jpg',
  xishan: 'assets/scenes/battle-xishan.jpg',
  kunlun: 'assets/scenes/battle-kunlun.jpg',
  guixu: 'assets/scenes/battle-guixu.jpg',
  dahuang: 'assets/scenes/battle-dahuang.jpg',
};

export const ITEM_ART_ASSETS = {
  primordialEgg: 'assets/items/primordial-egg.jpg',
} as const;

export type ItemArtKey = keyof typeof ITEM_ART_ASSETS;

export const BEAST_ART_ASSETS: Partial<Record<string, string>> = {
  // 20 张主系列旗舰异兽高清原画（512x512 JPG）
  kunpeng: 'assets/beasts/kunpeng.jpg',
  xuanwu: 'assets/beasts/xuanwu.jpg',
  baihu: 'assets/beasts/baihu.jpg',
  jingwei: 'assets/beasts/jingwei.jpg',
  qinglong: 'assets/beasts/qinglong.jpg',
  zhuque: 'assets/beasts/zhuque.jpg',
  jiuweihu: 'assets/beasts/jiuweihu.jpg',
  yinglong: 'assets/beasts/yinglong.jpg',
  zhulong: 'assets/beasts/zhulong.jpg',
  hundun: 'assets/beasts/hundun.jpg',
  donghuangtaiyi: 'assets/beasts/donghuangtaiyi.jpg',
  nuwa: 'assets/beasts/nuwa.jpg',
  taotie: 'assets/beasts/taotie.jpg',
  qilin: 'assets/beasts/qilin.jpg',
  baize: 'assets/beasts/baize.jpg',
  xingtian: 'assets/beasts/xingtian.jpg',
  dijiang: 'assets/beasts/dijiang.jpg',
  zhurong: 'assets/beasts/zhurong.jpg',
  gonggong: 'assets/beasts/gonggong.jpg',
  houtu: 'assets/beasts/houtu.jpg',
  // 12 张扩展山海异兽立绘（512x512 PNG）
  bifang: 'assets/beasts-ext/bifang.png',
  chongmingniao: 'assets/beasts-ext/chongmingniao.png',
  fuzhu: 'assets/beasts-ext/fuzhu.png',
  jumang: 'assets/beasts-ext/jumang.png',
  luwu: 'assets/beasts-ext/luwu.png',
  qinyuan: 'assets/beasts-ext/qinyuan.png',
  qiongqi: 'assets/beasts-ext/qiongqi.png',
  rushou: 'assets/beasts-ext/rushou.png',
  taowu: 'assets/beasts-ext/taowu.png',
  xiangliu: 'assets/beasts-ext/xiangliu.png',
  xuanming: 'assets/beasts-ext/xuanming.png',
  yingzhao: 'assets/beasts-ext/yingzhao.png',
};

export const ARTIFACT_ART_ASSETS: Partial<Record<string, string>> = {
  donghuangzhong: 'assets/artifacts/donghuangzhong.png',
  xuanyuanjian: 'assets/artifacts/xuanyuanjian.png',
  lianyaohu: 'assets/artifacts/lianyaohu.png',
  nuwashi: 'assets/artifacts/nuwashi.png',
  pangufu: 'assets/artifacts/pangufu.png',
  fuxiqin: 'assets/artifacts/fuxiqin.png',
  shennongding: 'assets/artifacts/shennongding.png',
  kunlunjing: 'assets/artifacts/kunlunjing.png',
};

export function getBeastArtUrl(templateId: string): string | null {
  if (!Object.prototype.hasOwnProperty.call(BEAST_ART_ASSETS, templateId)) {
    return null;
  }
  const relPath = BEAST_ART_ASSETS[templateId];
  return relPath ? resolveAssetUrl(relPath) : null;
}

export function getSceneArtUrl(key: SceneArtKey): string {
  if (!Object.prototype.hasOwnProperty.call(SCENE_ART_ASSETS, key)) {
    return '';
  }
  return resolveAssetUrl(SCENE_ART_ASSETS[key]);
}

export function getItemArtUrl(key: ItemArtKey): string {
  if (!Object.prototype.hasOwnProperty.call(ITEM_ART_ASSETS, key)) {
    return '';
  }
  return resolveAssetUrl(ITEM_ART_ASSETS[key]);
}

export function getArtifactArtUrl(artifactId: string): string | null {
  if (!Object.prototype.hasOwnProperty.call(ARTIFACT_ART_ASSETS, artifactId)) {
    return null;
  }
  const relPath = ARTIFACT_ART_ASSETS[artifactId];
  return relPath ? resolveAssetUrl(relPath) : null;
}

export {
  RELIC_ART_ASSETS,
  RUNE_SLOT_ART_ASSETS,
  getRelicArtUrl,
  getRuneSlotArtUrl,
} from './extendedArtPack';

export {
  BRAND_ART_ASSETS,
  FACTION_EMBLEM_ASSETS,
  STANCE_ART_ASSETS,
  RUNE_SET_ART_ASSETS,
  getFactionEmblemUrl,
  getStanceArtUrl,
  getRuneSetArtUrl,
} from './brandArtPack';
