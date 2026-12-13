import type {
  ChapterStage,
  EvolutionStage,
  StageBackdrop,
  StageEnemySpec,
  WorldBossTier,
} from '../types/game';

interface ChapterConfig {
  chapterIndex: number;
  chapterName: string;
  backdrop: StageBackdrop;
  stages: {
    name: string;
    isBoss: boolean;
    enemies: { templateId: string; slotIndex: number; statScale?: number }[];
  }[];
}

const CHAPTER_CONFIGS: ChapterConfig[] = [
  {
    chapterIndex: 1,
    chapterName: '南山经',
    backdrop: 'nanshan',
    stages: [
      {
        name: '1-1 招摇初遇',
        isBoss: false,
        enemies: [
          { templateId: 'fuzhu', slotIndex: 0, statScale: 0.6 },
          { templateId: 'jingwei', slotIndex: 2, statScale: 0.6 },
        ],
      },
      {
        name: '1-2 猿翼青丘',
        isBoss: false,
        enemies: [
          { templateId: 'fuzhu', slotIndex: 0, statScale: 0.72 },
          { templateId: 'yingzhao', slotIndex: 1, statScale: 0.72 },
          { templateId: 'jingwei', slotIndex: 3, statScale: 0.72 },
        ],
      },
      {
        name: '1-3 丹穴火羽',
        isBoss: false,
        enemies: [
          { templateId: 'yingzhao', slotIndex: 0, statScale: 0.8 },
          { templateId: 'bifang', slotIndex: 2, statScale: 0.8 },
          { templateId: 'qinyuan', slotIndex: 4, statScale: 0.8 },
        ],
      },
      {
        name: '1-4 苍梧灵泽',
        isBoss: false,
        enemies: [
          { templateId: 'fuzhu', slotIndex: 0, statScale: 0.88 },
          { templateId: 'yingzhao', slotIndex: 1, statScale: 0.88 },
          { templateId: 'chongmingniao', slotIndex: 2, statScale: 0.88 },
          { templateId: 'qinyuan', slotIndex: 4, statScale: 0.88 },
        ],
      },
      {
        name: '1-5 青丘九尾试炼',
        isBoss: true,
        enemies: [
          { templateId: 'luwu', slotIndex: 0, statScale: 0.95 },
          { templateId: 'fuzhu', slotIndex: 1, statScale: 0.95 },
          { templateId: 'jiuweihu', slotIndex: 2, statScale: 1.15 },
          { templateId: 'bifang', slotIndex: 3, statScale: 0.95 },
          { templateId: 'jingwei', slotIndex: 4, statScale: 0.95 },
        ],
      },
    ],
  },
  {
    chapterIndex: 2,
    chapterName: '西山经',
    backdrop: 'xishan',
    stages: [
      {
        name: '2-1 华山险隘',
        isBoss: false,
        enemies: [
          { templateId: 'luwu', slotIndex: 0, statScale: 0.95 },
          { templateId: 'yingzhao', slotIndex: 1, statScale: 0.95 },
          { templateId: 'qinyuan', slotIndex: 2, statScale: 0.95 },
          { templateId: 'bifang', slotIndex: 4, statScale: 0.95 },
        ],
      },
      {
        name: '2-2 槐江帝圃',
        isBoss: false,
        enemies: [
          { templateId: 'luwu', slotIndex: 0, statScale: 1.0 },
          { templateId: 'yingzhao', slotIndex: 1, statScale: 1.0 },
          { templateId: 'chongmingniao', slotIndex: 2, statScale: 1.0 },
          { templateId: 'qinyuan', slotIndex: 3, statScale: 1.0 },
          { templateId: 'jingwei', slotIndex: 4, statScale: 1.0 },
        ],
      },
      {
        name: '2-3 章莪怪火',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.02 },
          { templateId: 'luwu', slotIndex: 1, statScale: 1.0 },
          { templateId: 'bifang', slotIndex: 2, statScale: 1.05 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 1.02 },
          { templateId: 'chongmingniao', slotIndex: 4, statScale: 1.0 },
        ],
      },
      {
        name: '2-4 邽山恶风',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.06 },
          { templateId: 'yingzhao', slotIndex: 1, statScale: 1.04 },
          { templateId: 'qiongqi', slotIndex: 2, statScale: 1.08 },
          { templateId: 'qinyuan', slotIndex: 3, statScale: 1.04 },
          { templateId: 'jingwei', slotIndex: 4, statScale: 1.04 },
        ],
      },
      {
        name: '2-5 西荒白虎啸',
        isBoss: true,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.12 },
          { templateId: 'luwu', slotIndex: 1, statScale: 1.1 },
          { templateId: 'baihu', slotIndex: 2, statScale: 1.25 },
          { templateId: 'qiongqi', slotIndex: 3, statScale: 1.12 },
          { templateId: 'chongmingniao', slotIndex: 4, statScale: 1.1 },
        ],
      },
    ],
  },
  {
    chapterIndex: 3,
    chapterName: '昆仑丘',
    backdrop: 'kunlun',
    stages: [
      {
        name: '3-1 下都门户',
        isBoss: false,
        enemies: [
          { templateId: 'luwu', slotIndex: 0, statScale: 1.12 },
          { templateId: 'qilin', slotIndex: 1, statScale: 1.1 },
          { templateId: 'bifang', slotIndex: 2, statScale: 1.1 },
          { templateId: 'qinyuan', slotIndex: 3, statScale: 1.1 },
          { templateId: 'chongmingniao', slotIndex: 4, statScale: 1.1 },
        ],
      },
      {
        name: '3-2 天山歌舞',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 1.14 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 1.14 },
          { templateId: 'dijiang', slotIndex: 2, statScale: 1.18 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 1.14 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.12 },
        ],
      },
      {
        name: '3-3 玄圃仙阵',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.16 },
          { templateId: 'qilin', slotIndex: 1, statScale: 1.16 },
          { templateId: 'jiuweihu', slotIndex: 2, statScale: 1.18 },
          { templateId: 'baihu', slotIndex: 3, statScale: 1.16 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.16 },
        ],
      },
      {
        name: '3-4 瑶池雷鸣',
        isBoss: false,
        enemies: [
          { templateId: 'xingtian', slotIndex: 0, statScale: 1.2 },
          { templateId: 'luwu', slotIndex: 1, statScale: 1.18 },
          { templateId: 'qinglong', slotIndex: 2, statScale: 1.2 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 1.2 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 1.2 },
        ],
      },
      {
        name: '3-5 四象圣兽镇昆仑',
        isBoss: true,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.28 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 1.3 },
          { templateId: 'zhuque', slotIndex: 2, statScale: 1.32 },
          { templateId: 'baihu', slotIndex: 3, statScale: 1.32 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.28 },
        ],
      },
    ],
  },
  {
    chapterIndex: 4,
    chapterName: '归墟海',
    backdrop: 'guixu',
    stages: [
      {
        name: '4-1 北海寒潮',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.28 },
          { templateId: 'fuzhu', slotIndex: 1, statScale: 1.26 },
          { templateId: 'xiangliu', slotIndex: 2, statScale: 1.3 },
          { templateId: 'qinyuan', slotIndex: 3, statScale: 1.26 },
          { templateId: 'jingwei', slotIndex: 4, statScale: 1.26 },
        ],
      },
      {
        name: '4-2 九首泽国',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.32 },
          { templateId: 'xuanwu', slotIndex: 1, statScale: 1.32 },
          { templateId: 'xiangliu', slotIndex: 2, statScale: 1.36 },
          { templateId: 'jiuweihu', slotIndex: 3, statScale: 1.32 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.3 },
        ],
      },
      {
        name: '4-3 幽渊龙吟',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 1.35 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 1.36 },
          { templateId: 'yinglong', slotIndex: 2, statScale: 1.4 },
          { templateId: 'xiangliu', slotIndex: 3, statScale: 1.35 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 1.34 },
        ],
      },
      {
        name: '4-4 沧溟巨影',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.38 },
          { templateId: 'taotie', slotIndex: 1, statScale: 1.4 },
          { templateId: 'kunpeng', slotIndex: 2, statScale: 1.42 },
          { templateId: 'qiongqi', slotIndex: 3, statScale: 1.38 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.38 },
        ],
      },
      {
        name: '4-5 吞天鲲鹏降归墟',
        isBoss: true,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.45 },
          { templateId: 'xiangliu', slotIndex: 1, statScale: 1.45 },
          { templateId: 'kunpeng', slotIndex: 2, statScale: 1.6 },
          { templateId: 'yinglong', slotIndex: 3, statScale: 1.48 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 1.45 },
        ],
      },
    ],
  },
  {
    chapterIndex: 5,
    chapterName: '大荒经',
    backdrop: 'dahuang',
    stages: [
      {
        name: '5-1 常羊战魂',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.48 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 1.52 },
          { templateId: 'baihu', slotIndex: 2, statScale: 1.5 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 1.5 },
          { templateId: 'chongmingniao', slotIndex: 4, statScale: 1.48 },
        ],
      },
      {
        name: '5-2 四凶齐聚',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.54 },
          { templateId: 'taotie', slotIndex: 1, statScale: 1.56 },
          { templateId: 'qiongqi', slotIndex: 2, statScale: 1.54 },
          { templateId: 'hundun', slotIndex: 3, statScale: 1.58 },
          { templateId: 'xiangliu', slotIndex: 4, statScale: 1.54 },
        ],
      },
      {
        name: '5-3 钟山极昼',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 1.6 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 1.62 },
          { templateId: 'zhulong', slotIndex: 2, statScale: 1.66 },
          { templateId: 'jiuweihu', slotIndex: 3, statScale: 1.6 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.58 },
        ],
      },
      {
        name: '5-4 洪荒诸神',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.66 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 1.68 },
          { templateId: 'kunpeng', slotIndex: 2, statScale: 1.72 },
          { templateId: 'zhulong', slotIndex: 3, statScale: 1.72 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 1.66 },
        ],
      },
      {
        name: '5-5 混沌归元终章',
        isBoss: true,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 1.75 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 1.8 },
          { templateId: 'hundun', slotIndex: 2, statScale: 1.9 },
          { templateId: 'zhulong', slotIndex: 3, statScale: 1.85 },
          { templateId: 'taotie', slotIndex: 4, statScale: 1.8 },
        ],
      },
    ],
  },
  {
    chapterIndex: 6,
    chapterName: '海内南经',
    backdrop: 'nanshan',
    stages: [
      {
        name: '6-1 衡山星火',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 1.82 },
          { templateId: 'luwu', slotIndex: 1, statScale: 1.8 },
          { templateId: 'zhurong', slotIndex: 2, statScale: 1.88 },
          { templateId: 'bifang', slotIndex: 3, statScale: 1.82 },
          { templateId: 'chongmingniao', slotIndex: 4, statScale: 1.8 },
        ],
      },
      {
        name: '6-2 赤水炎脉',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 1.88 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 1.88 },
          { templateId: 'zhuque', slotIndex: 2, statScale: 1.9 },
          { templateId: 'zhurong', slotIndex: 3, statScale: 1.92 },
          { templateId: 'jumang', slotIndex: 4, statScale: 1.88 },
        ],
      },
      {
        name: '6-3 苍梧九疑',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 1.94 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 1.95 },
          { templateId: 'jiuweihu', slotIndex: 2, statScale: 1.96 },
          { templateId: 'rushou', slotIndex: 3, statScale: 1.94 },
          { templateId: 'baize', slotIndex: 4, statScale: 1.92 },
        ],
      },
      {
        name: '6-4 丹穴火阵',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.0 },
          { templateId: 'taotie', slotIndex: 1, statScale: 2.0 },
          { templateId: 'zhurong', slotIndex: 2, statScale: 2.04 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 2.0 },
          { templateId: 'jumang', slotIndex: 4, statScale: 1.98 },
        ],
      },
      {
        name: '6-5 赤帝祝融降临',
        isBoss: true,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.1 },
          { templateId: 'qilin', slotIndex: 1, statScale: 2.08 },
          { templateId: 'zhurong', slotIndex: 2, statScale: 2.22 },
          { templateId: 'zhuque', slotIndex: 3, statScale: 2.1 },
          { templateId: 'baize', slotIndex: 4, statScale: 2.08 },
        ],
      },
    ],
  },
  {
    chapterIndex: 7,
    chapterName: '大荒东经',
    backdrop: 'guixu',
    stages: [
      {
        name: '7-1 汤谷扶桑',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 2.12 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 2.14 },
          { templateId: 'jumang', slotIndex: 2, statScale: 2.16 },
          { templateId: 'chongmingniao', slotIndex: 3, statScale: 2.12 },
          { templateId: 'bifang', slotIndex: 4, statScale: 2.12 },
        ],
      },
      {
        name: '7-2 凶犁土丘',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 2.18 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 2.22 },
          { templateId: 'xiangliu', slotIndex: 2, statScale: 2.2 },
          { templateId: 'xuanming', slotIndex: 3, statScale: 2.2 },
          { templateId: 'jingwei', slotIndex: 4, statScale: 2.18 },
        ],
      },
      {
        name: '7-3 东海流波',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 2.26 },
          { templateId: 'gonggong', slotIndex: 1, statScale: 2.3 },
          { templateId: 'kunpeng', slotIndex: 2, statScale: 2.3 },
          { templateId: 'xuanming', slotIndex: 3, statScale: 2.26 },
          { templateId: 'jumang', slotIndex: 4, statScale: 2.24 },
        ],
      },
      {
        name: '7-4 青帝木德',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.34 },
          { templateId: 'qinglong', slotIndex: 1, statScale: 2.34 },
          { templateId: 'donghuangtaiyi', slotIndex: 2, statScale: 2.4 },
          { templateId: 'jumang', slotIndex: 3, statScale: 2.34 },
          { templateId: 'baize', slotIndex: 4, statScale: 2.32 },
        ],
      },
      {
        name: '7-5 东皇日耀大荒',
        isBoss: true,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 2.45 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 2.48 },
          { templateId: 'donghuangtaiyi', slotIndex: 2, statScale: 2.6 },
          { templateId: 'zhurong', slotIndex: 3, statScale: 2.48 },
          { templateId: 'jumang', slotIndex: 4, statScale: 2.45 },
        ],
      },
    ],
  },
  {
    chapterIndex: 8,
    chapterName: '大荒西经',
    backdrop: 'xishan',
    stages: [
      {
        name: '8-1 泑山红霞',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 2.48 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 2.5 },
          { templateId: 'rushou', slotIndex: 2, statScale: 2.54 },
          { templateId: 'baihu', slotIndex: 3, statScale: 2.5 },
          { templateId: 'qiongqi', slotIndex: 4, statScale: 2.48 },
        ],
      },
      {
        name: '8-2 栗广之野',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.56 },
          { templateId: 'taotie', slotIndex: 1, statScale: 2.58 },
          { templateId: 'nuwa', slotIndex: 2, statScale: 2.62 },
          { templateId: 'jiuweihu', slotIndex: 3, statScale: 2.56 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 2.56 },
        ],
      },
      {
        name: '8-3 西荒金戈',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 2.64 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 2.66 },
          { templateId: 'rushou', slotIndex: 2, statScale: 2.68 },
          { templateId: 'baihu', slotIndex: 3, statScale: 2.66 },
          { templateId: 'baize', slotIndex: 4, statScale: 2.64 },
        ],
      },
      {
        name: '8-4 昆仑西极',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.74 },
          { templateId: 'luwu', slotIndex: 1, statScale: 2.72 },
          { templateId: 'hundun', slotIndex: 2, statScale: 2.78 },
          { templateId: 'rushou', slotIndex: 3, statScale: 2.74 },
          { templateId: 'nuwa', slotIndex: 4, statScale: 2.76 },
        ],
      },
      {
        name: '8-5 女娲造化试炼',
        isBoss: true,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 2.86 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 2.88 },
          { templateId: 'nuwa', slotIndex: 2, statScale: 2.98 },
          { templateId: 'rushou', slotIndex: 3, statScale: 2.88 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 2.86 },
        ],
      },
    ],
  },
  {
    chapterIndex: 9,
    chapterName: '海内北经',
    backdrop: 'kunlun',
    stages: [
      {
        name: '9-1 北冥冰川',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 2.9 },
          { templateId: 'gonggong', slotIndex: 1, statScale: 2.94 },
          { templateId: 'xuanming', slotIndex: 2, statScale: 2.96 },
          { templateId: 'xiangliu', slotIndex: 3, statScale: 2.92 },
          { templateId: 'fuzhu', slotIndex: 4, statScale: 2.9 },
        ],
      },
      {
        name: '9-2 幽都寒狱',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 3.0 },
          { templateId: 'taowu', slotIndex: 1, statScale: 3.0 },
          { templateId: 'xuanming', slotIndex: 2, statScale: 3.04 },
          { templateId: 'kunpeng', slotIndex: 3, statScale: 3.06 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 3.0 },
        ],
      },
      {
        name: '9-3 钟山玄夜',
        isBoss: false,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 3.1 },
          { templateId: 'gonggong', slotIndex: 1, statScale: 3.12 },
          { templateId: 'zhulong', slotIndex: 2, statScale: 3.18 },
          { templateId: 'xuanming', slotIndex: 3, statScale: 3.12 },
          { templateId: 'nuwa', slotIndex: 4, statScale: 3.14 },
        ],
      },
      {
        name: '9-4 五行祖巫阵',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 3.22 },
          { templateId: 'gonggong', slotIndex: 1, statScale: 3.24 },
          { templateId: 'zhurong', slotIndex: 2, statScale: 3.24 },
          { templateId: 'rushou', slotIndex: 3, statScale: 3.22 },
          { templateId: 'jumang', slotIndex: 4, statScale: 3.22 },
        ],
      },
      {
        name: '9-5 水祖共工翻溟',
        isBoss: true,
        enemies: [
          { templateId: 'xuanwu', slotIndex: 0, statScale: 3.35 },
          { templateId: 'gonggong', slotIndex: 1, statScale: 3.45 },
          { templateId: 'kunpeng', slotIndex: 2, statScale: 3.45 },
          { templateId: 'xuanming', slotIndex: 3, statScale: 3.35 },
          { templateId: 'xiangliu', slotIndex: 4, statScale: 3.35 },
        ],
      },
    ],
  },
  {
    chapterIndex: 10,
    chapterName: '不周天柱',
    backdrop: 'dahuang',
    stages: [
      {
        name: '10-1 断柱裂穹',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 3.48 },
          { templateId: 'xingtian', slotIndex: 1, statScale: 3.5 },
          { templateId: 'gonggong', slotIndex: 2, statScale: 3.52 },
          { templateId: 'zhurong', slotIndex: 3, statScale: 3.52 },
          { templateId: 'baize', slotIndex: 4, statScale: 3.48 },
        ],
      },
      {
        name: '10-2 太古诸皇',
        isBoss: false,
        enemies: [
          { templateId: 'qilin', slotIndex: 0, statScale: 3.6 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 3.64 },
          { templateId: 'donghuangtaiyi', slotIndex: 2, statScale: 3.68 },
          { templateId: 'zhulong', slotIndex: 3, statScale: 3.68 },
          { templateId: 'nuwa', slotIndex: 4, statScale: 3.64 },
        ],
      },
      {
        name: '10-3 混沌重演',
        isBoss: false,
        enemies: [
          { templateId: 'taowu', slotIndex: 0, statScale: 3.74 },
          { templateId: 'taotie', slotIndex: 1, statScale: 3.76 },
          { templateId: 'hundun', slotIndex: 2, statScale: 3.82 },
          { templateId: 'kunpeng', slotIndex: 3, statScale: 3.8 },
          { templateId: 'dijiang', slotIndex: 4, statScale: 3.76 },
        ],
      },
      {
        name: '10-4 天地至极',
        isBoss: false,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 3.88 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 3.92 },
          { templateId: 'donghuangtaiyi', slotIndex: 2, statScale: 3.96 },
          { templateId: 'zhulong', slotIndex: 3, statScale: 3.96 },
          { templateId: 'nuwa', slotIndex: 4, statScale: 3.92 },
        ],
      },
      {
        name: '10-5 不周山巅·鸿蒙终战',
        isBoss: true,
        enemies: [
          { templateId: 'houtu', slotIndex: 0, statScale: 4.05 },
          { templateId: 'yinglong', slotIndex: 1, statScale: 4.12 },
          { templateId: 'donghuangtaiyi', slotIndex: 2, statScale: 4.25 },
          { templateId: 'hundun', slotIndex: 3, statScale: 4.18 },
          { templateId: 'nuwa', slotIndex: 4, statScale: 4.12 },
        ],
      },
    ],
  },
];

function computeStageEnemyParams(globalIdx: number): {
  level: number;
  stars: number;
  evolution: EvolutionStage;
} {
  const level = Math.max(1, Math.round(1 + globalIdx * 2.1));
  const stars = Math.min(5, 1 + Math.floor(globalIdx / 10));
  const evolution = Math.min(3, Math.floor(globalIdx / 12)) as EvolutionStage;
  return { level, stars, evolution };
}

export const CHAPTER_STAGES: ChapterStage[] = CHAPTER_CONFIGS.flatMap((chap) =>
  chap.stages.map((st, idx) => {
    const globalIdx = (chap.chapterIndex - 1) * 5 + idx;
    const { level, stars, evolution } = computeStageEnemyParams(globalIdx);
    const enemies: StageEnemySpec[] = st.enemies.map((e) => ({
      templateId: e.templateId,
      level: st.isBoss ? level + 2 : level,
      stars: st.isBoss ? Math.min(5, stars + 1) : stars,
      evolution,
      slotIndex: e.slotIndex,
      statScale: e.statScale ?? 1,
    }));

    return {
      id: `ch${chap.chapterIndex}_s${idx + 1}`,
      chapterIndex: chap.chapterIndex,
      chapterName: chap.chapterName,
      stageIndex: idx + 1,
      name: st.name,
      isBoss: st.isBoss,
      backdrop: chap.backdrop,
      enemies,
      rewards: {
        spiritStones: Math.round((300 + globalIdx * 110 + (globalIdx >= 39 ? (globalIdx - 38) * 180 : 0)) * (st.isBoss ? 1.8 : 1)),
        beastExp: Math.round((220 + globalIdx * 85 + (globalIdx >= 39 ? (globalIdx - 38) * 140 : 0)) * (st.isBoss ? 1.7 : 1)),
        eggs: st.isBoss ? (chap.chapterIndex === 10 ? 5 : chap.chapterIndex >= 7 ? 3 : chap.chapterIndex >= 3 ? 2 : 1) : undefined,
        jade: st.isBoss ? 120 + chap.chapterIndex * 45 : 25 + chap.chapterIndex * 12,
      },
      idlePerMin: {
        spiritStones: 30 + globalIdx * 8,
        beastExp: 22 + globalIdx * 6,
      },
    };
  }),
);

const TOWER_POOLS: string[][] = [
  ['fuzhu', 'yingzhao', 'jingwei', 'qinyuan', 'bifang'],
  ['luwu', 'chongmingniao', 'qinglong', 'zhuque', 'baihu'],
  ['taowu', 'qiongqi', 'xiangliu', 'xuanwu', 'baize'],
  ['taotie', 'jiuweihu', 'qilin', 'xingtian', 'dijiang'],
  ['jumang', 'rushou', 'xuanming', 'zhurong', 'gonggong'],
  ['kunpeng', 'yinglong', 'zhulong', 'hundun', 'donghuangtaiyi', 'nuwa', 'houtu'],
];

const TOWER_REALMS = ['玄岳境', '灵枢境', '瑶池境', '归墟境', '太荒境'] as const;

export function getTowerStage(floor: number): ChapterStage {
  const safeFloor = Number.isFinite(floor)
    ? Math.max(1, Math.min(999, Math.floor(floor)))
    : 1;
  const isBoss = safeFloor % 5 === 0;
  const realmIdx = Math.floor((safeFloor - 1) / 10) % TOWER_REALMS.length;
  const realmLabel = TOWER_REALMS[realmIdx];
  const tier = Math.min(TOWER_POOLS.length - 1, Math.floor((safeFloor - 1) / 10));
  const pool = TOWER_POOLS[tier];
  const level = Math.min(120, 3 + safeFloor * 2);
  const stars = Math.min(5, 1 + Math.floor(safeFloor / 12));
  const evolution = Math.min(3, Math.floor(safeFloor / 15)) as EvolutionStage;
  const enemyCount = safeFloor <= 2 ? 3 : safeFloor <= 5 ? 4 : 5;
  const statScale = 0.85 + safeFloor * 0.045 + (isBoss ? 0.2 : 0);

  const enemies: StageEnemySpec[] = Array.from({ length: enemyCount }, (_, idx) => ({
    templateId: pool[(safeFloor + idx) % pool.length],
    level: isBoss && idx === 2 ? level + 3 : level,
    stars,
    evolution,
    slotIndex: idx,
    statScale,
  }));

  const backdrops: StageBackdrop[] = ['kunlun', 'guixu', 'dahuang'];
  const backdrop = backdrops[Math.floor((safeFloor - 1) / 10) % backdrops.length];

  return {
    id: `tower_f${safeFloor}`,
    chapterIndex: 99,
    chapterName: '昆仑镇妖塔',
    stageIndex: safeFloor,
    name: `镇妖塔 第${safeFloor}层 · ${realmLabel}${isBoss ? '【守关妖王】' : ''}`,
    isBoss,
    backdrop,
    enemies,
    rewards: {
      spiritStones: Math.round((400 + safeFloor * 90) * (isBoss ? 1.8 : 1)),
      beastExp: Math.round((300 + safeFloor * 70) * (isBoss ? 1.7 : 1)),
      jade: isBoss ? 80 + safeFloor * 4 : 20 + Math.floor(safeFloor / 2) * 3,
      eggs: safeFloor % 10 === 0 ? 2 : isBoss ? 1 : undefined,
    },
    idlePerMin: {
      spiritStones: 0,
      beastExp: 0,
    },
  };
}

export const WORLD_BOSS_TIERS: WorldBossTier[] = [
  { id: 'wb_tier_1', minDamage: 10000, label: '初窥凶威', jade: 40, essence: 50 },
  { id: 'wb_tier_2', minDamage: 30000, label: '浴血破甲', jade: 80, essence: 90 },
  { id: 'wb_tier_3', minDamage: 80000, label: '降魔伏妖', jade: 140, essence: 150 },
  { id: 'wb_tier_4', minDamage: 160000, label: '镇压洪荒', jade: 220, essence: 230 },
  { id: 'wb_tier_5', minDamage: 300000, label: '灭世天尊', jade: 350, essence: 350 },
];

const WORLD_BOSS_ROTATION: {
  id: string;
  bossId: string;
  leftId: string;
  rightId: string;
  name: string;
  backdrop: StageBackdrop;
}[] = [
  {
    id: 'world_boss_xiangliu',
    bossId: 'xiangliu',
    leftId: 'xuanwu',
    rightId: 'xuanming',
    name: '绝世凶兽·灭泽相柳',
    backdrop: 'guixu',
  },
  {
    id: 'world_boss_taotie',
    bossId: 'taotie',
    leftId: 'taowu',
    rightId: 'qiongqi',
    name: '绝世凶兽·灭世饕餮',
    backdrop: 'dahuang',
  },
  {
    id: 'world_boss_hundun',
    bossId: 'hundun',
    leftId: 'dijiang',
    rightId: 'qiongqi',
    name: '太初无相·大道混沌',
    backdrop: 'dahuang',
  },
  {
    id: 'world_boss_zhulong',
    bossId: 'zhulong',
    leftId: 'xingtian',
    rightId: 'zhurong',
    name: '钟山古神·太古烛九阴',
    backdrop: 'dahuang',
  },
  {
    id: 'world_boss_gonggong',
    bossId: 'gonggong',
    leftId: 'xiangliu',
    rightId: 'fuzhu',
    name: '沧溟水祖·怒触共工',
    backdrop: 'guixu',
  },
];

export function getWorldBossStage(seed?: number): ChapterStage {
  const daySeed =
    seed !== undefined && Number.isFinite(seed)
      ? Math.floor(seed)
      : Math.floor(Date.now() / 86400000);
  const idx =
    ((daySeed % WORLD_BOSS_ROTATION.length) + WORLD_BOSS_ROTATION.length) %
    WORLD_BOSS_ROTATION.length;
  const spec = WORLD_BOSS_ROTATION[idx];

  return {
    id: spec.id,
    chapterIndex: 100,
    chapterName: '洪荒凶兽讨伐',
    stageIndex: idx + 1,
    name: spec.name,
    isBoss: true,
    backdrop: spec.backdrop,
    enemies: [
      {
        templateId: spec.leftId,
        level: 45,
        stars: 4,
        evolution: 2,
        slotIndex: 0,
        statScale: 3.2,
      },
      {
        templateId: spec.bossId,
        level: 60,
        stars: 5,
        evolution: 3,
        slotIndex: 2,
        statScale: 10.5,
      },
      {
        templateId: spec.rightId,
        level: 45,
        stars: 4,
        evolution: 2,
        slotIndex: 4,
        statScale: 3.2,
      },
    ],
    rewards: {
      spiritStones: 2500,
      beastExp: 1800,
      jade: 150,
      eggs: 1,
    },
    idlePerMin: {
      spiritStones: 0,
      beastExp: 0,
    },
  };
}
