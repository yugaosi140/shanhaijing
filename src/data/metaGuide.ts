import type { FormationStanceId, RuneSetId } from '../types/game';

export type LineupTier = 'starter' | 'mid' | 'endgame';

export interface RecommendedLineup {
  id: string;
  name: string;
  tier: LineupTier;
  /** 前排(0,1) + 后排(2,3,4) 推荐模板 ID */
  beastIds: [string, string, string, string, string];
  stanceId: FormationStanceId;
  artifactId: string;
  primaryRuneSet: RuneSetId;
  highlights: string;
  counterTips: string;
}

export interface ChapterChronicle {
  chapterIndex: number;
  chapterName: string;
  classicSource: string;
  summary: string;
  bossTemplateId: string;
  recommendedPower: number;
  tacticalTip: string;
}

export interface BeastBuildGuide {
  preferredRow: 'front' | 'back';
  recommendedRuneSet: RuneSetId;
  recommendedArtifactId: string;
  keyPartners: string[];
  roleSummary: string;
}

export const RECOMMENDED_LINEUPS: RecommendedLineup[] = [
  {
    id: 'lineup_starter_xuanhu',
    name: '玄虎镇岳四象入门阵',
    tier: 'starter',
    beastIds: ['xuanwu', 'luwu', 'baihu', 'jingwei', 'bifang'],
    stanceId: 'bagua',
    artifactId: 'donghuangzhong',
    primaryRuneSet: 'xuanming',
    highlights: '玄武+白虎直接激活「玄虎镇煞」羁绊与「玄虎镇岳破」合击，兼顾护盾、后排点杀与精卫续航。',
    counterTips: '前期推南山经与西山经最稳阵型，遇到高爆发后排可优先给白虎换上「破军赤印」。',
  },
  {
    id: 'lineup_qingqiu_fire',
    name: '青丘离火暴击连携队',
    tier: 'mid',
    beastIds: ['qilin', 'qinglong', 'jiuweihu', 'zhuque', 'chongmingniao'],
    stanceId: 'fengshi',
    artifactId: 'shennongding',
    primaryRuneSet: 'pojun',
    highlights: '激活「九州瑞气」「龙凤呈祥」「青丘瑞影」及「龙凤焚苍穹」合击，灼烧叠伤与全体爆发极强。',
    counterTips: '主克制太古洪荒阵营；若敌方有强力水系切后刺客，可将阵法切回「八卦玄武阵」保后排。',
  },
  {
    id: 'lineup_sihai_poison',
    name: '归墟沧溟毒潮持久阵',
    tier: 'mid',
    beastIds: ['xuanwu', 'gonggong', 'kunpeng', 'xiangliu', 'xuanming'],
    stanceId: 'jiugong',
    artifactId: 'lianyaohu',
    primaryRuneSet: 'niepan',
    highlights: '凑齐「四海同潮」「沧溟渊兽」「水伯幽冥」三重高额加成，九宫聚灵提速开大挂毒淹没敌阵。',
    counterTips: '专克八荒凶煞高爆发阵容；相柳毒伤可穿透高防前排，配合炼妖壶吸血极难被消耗击倒。',
  },
  {
    id: 'lineup_sixiong_burst',
    name: '四大凶兽吞天速杀阵',
    tier: 'endgame',
    beastIds: ['taowu', 'taotie', 'hundun', 'qiongqi', 'dijiang'],
    stanceId: 'heyi',
    artifactId: 'pangufu',
    primaryRuneSet: 'jifeng',
    highlights: '集齐「四大凶兽」「八荒凶威」「混沌太初」「天山玄音」四重共鸣与「太初吞天噬」合击，开局抢先手爆杀。',
    counterTips: '高暴伤加盘古斧足以秒破脆皮后排；需注意敌方四海归墟队克制八荒，可依阵位错开对位。',
  },
  {
    id: 'lineup_wuxing_zuwu',
    name: '五行祖巫不周山神阵',
    tier: 'endgame',
    beastIds: ['houtu', 'gonggong', 'zhurong', 'rushou', 'jumang'],
    stanceId: 'bagua',
    artifactId: 'nuwashi',
    primaryRuneSet: 'niepan',
    highlights: '激活「五行祖巫」「不周水火」与「水火不周怒」合击，攻防血全维度大幅拔高且自带回血控制链。',
    counterTips: '镇妖塔高层与混沌绝域秘境最稳健的万金油阵型，兼具前排硬度、水火控场与春木续航。',
  },
  {
    id: 'lineup_taigu_zhizun',
    name: '太古九歌双SP至尊阵',
    tier: 'endgame',
    beastIds: ['houtu', 'yinglong', 'donghuangtaiyi', 'zhulong', 'nuwa'],
    stanceId: 'fengshi',
    artifactId: 'xuanyuanjian',
    primaryRuneSet: 'pojun',
    highlights: '触发「太古至尊」「太古神诏」「九歌创世」及「混沌开天诏」合击，四位太古SP/UR神灵毁天灭地。',
    counterTips: '全游戏上限最高的巅峰体系，轩辕剑斩杀残血配女娲护盾回春，适合冲刺第十章与演武榜首。',
  },
];

export const CHAPTER_CHRONICLES: ChapterChronicle[] = [
  {
    chapterIndex: 1,
    chapterName: '南山经',
    classicSource: '《山海经·南山经》：「南山经之首曰鹊山。其首曰招摇之山，临于西海之上。」',
    summary: '初入山海界的起点，青丘与丹穴灵山间栖息着夫诸、精卫与初醒的九尾灵狐。',
    bossTemplateId: 'jiuweihu',
    recommendedPower: 3200,
    tacticalTip: '初期利用赠送的玄武与白虎激活「玄虎镇煞」，前排顶住即可轻松通关首章。',
  },
  {
    chapterIndex: 2,
    chapterName: '西山经',
    classicSource: '《山海经·西山经》：「西山经华山之首，曰钱来之山，其上多松，其下多洗石。」',
    summary: '西行踏入章莪与槐江帝圃，凶兽梼杌、穷奇携西荒庚金杀伐之气现身阻路。',
    bossTemplateId: 'baihu',
    recommendedPower: 8500,
    tacticalTip: '注意西荒白虎高暴击切后，建议把主力输出放在第 2/3 号位并强化前排防具符印。',
  },
  {
    chapterIndex: 3,
    chapterName: '昆仑丘',
    classicSource: '《山海经·西山经》：「昆仑之丘，是实惟帝之下都，神陆吾司之。」',
    summary: '天帝下都百神聚居之地，帝江歌舞、白泽展图，四象圣兽联袂镇守瑶池玉殿。',
    bossTemplateId: 'zhuque',
    recommendedPower: 18000,
    tacticalTip: '四象守关战具备群体灼烧与高盾，建议优先配备「伏羲琴」或「女娲石」稳住血线。',
  },
  {
    chapterIndex: 4,
    chapterName: '归墟海',
    classicSource: '《列子·汤问》：「渤海之东不知几亿万里，有大壑焉，实惟无底之谷，名曰归墟。」',
    summary: '北冥沧溟与无底深渊交汇之境，相柳毒泽漫延、应龙潜渊、鲲鹏振翼掀起万丈怒涛。',
    bossTemplateId: 'kunpeng',
    recommendedPower: 32000,
    tacticalTip: '归墟阵营偏四海居多，上阵「太古洪荒」系异兽（青龙、刑天、应龙）可获得显著阵营克制加成。',
  },
  {
    chapterIndex: 5,
    chapterName: '大荒经',
    classicSource: '《山海经·大荒北经》：「大荒之中，有山名曰成都载天。」',
    summary: '踏入太古洪荒腹地，常羊战魂刑天、四大凶兽与钟山烛龙齐聚，考验全军综合练度。',
    bossTemplateId: 'hundun',
    recommendedPower: 52000,
    tacticalTip: '第五章起敌军开始频繁施放连携大招，建议全队主力突破至 1 阶以上并激活 2 套以上羁绊。',
  },
  {
    chapterIndex: 6,
    chapterName: '海内南经',
    classicSource: '《山海经·海内南经》：「海内东南陬以西者……南方祝融，兽身人面，乘两龙。」',
    summary: '赤水与衡山烈焰炽盛，火正祝融驾驭双龙坐镇南岳，检验队伍对持续灼烧的抗压能力。',
    bossTemplateId: 'zhurong',
    recommendedPower: 78000,
    tacticalTip: '以「四海归墟」或「九州灵脉」系配合「东皇钟」开局厚盾抵御祝融首轮焚天暴击。',
  },
  {
    chapterIndex: 7,
    chapterName: '大荒东经',
    classicSource: '《山海经·大荒东经》：「汤谷上有扶木，一日方至，一日方出，皆载于乌。」',
    summary: '极东汤谷扶桑之地，青帝句芒与日耀至尊东皇太一临凡，日月神辉照彻十方。',
    bossTemplateId: 'donghuangtaiyi',
    recommendedPower: 112000,
    tacticalTip: '东皇太一高法伤带灼烧破甲，切忌前排脆皮单抗，需高星守护位配合「九州」克「太古」属性压制。',
  },
  {
    chapterIndex: 8,
    chapterName: '大荒西经',
    classicSource: '《山海经·大荒西经》：「有神十人，名曰女娲之肠，化为神，处栗广之野。」',
    summary: '日落泑山红霞如血，秋神蓐收司掌庚金刑罚，栗广之野再现女娲补天造化神迹。',
    bossTemplateId: 'nuwa',
    recommendedPower: 155000,
    tacticalTip: '女娲守关具备极强群体治疗与护盾，建议启用「八荒」克「九州」体系并携带「轩辕剑」斩杀。',
  },
  {
    chapterIndex: 9,
    chapterName: '海内北经',
    classicSource: '《山海经·海内北经》：「共工臣名曰相繇，九首，以食于九山。」',
    summary: '北冥冰川与幽都寒狱冻彻万古，水祖共工、玄冥与五行祖巫联手掀起沧溟狂澜。',
    bossTemplateId: 'gonggong',
    recommendedPower: 210000,
    tacticalTip: '极寒水系爆发与中毒叠加极快，提升宗门「灵脉归元」与 4 件「涅槃灵印」可有效化解长线压力。',
  },
  {
    chapterIndex: 10,
    chapterName: '不周天柱',
    classicSource: '《淮南子·天文训》：「怒而触不周之山，天柱折，地维绝，天倾西北，故日月星辰移焉。」',
    summary: '天柱断折的太古终战之地，东皇太一、混沌、应龙、后土与女娲五大至尊齐镇山巅。',
    bossTemplateId: 'donghuangtaiyi',
    recommendedPower: 280000,
    tacticalTip: '终章需满编 5 人高星三阶进化、4 件套高阶符印与满级法宝，推荐结合双 SP 合击技强攻破阵。',
  },
];

export const BEAST_BUILD_GUIDES: Record<string, BeastBuildGuide> = {
  kunpeng: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'xuanyuanjian',
    keyPartners: ['zhulong', 'xiangliu', 'jingwei'],
    roleSummary: '北冥法尊，极速群攻清场核心，搭配烛龙可触发「冥海烛照劫」毁灭合击。',
  },
  taotie: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'lianyaohu',
    keyPartners: ['hundun', 'qiongqi', 'taowu'],
    roleSummary: '嗜血前排战将，自带强力吸血机制，破军暴伤配合炼妖壶可越战屹立不倒。',
  },
  qiongqi: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'pangufu',
    keyPartners: ['taotie', 'taowu', 'hundun'],
    roleSummary: '高速暴击刺客，专攻敌方后排脆皮，疾风先手抢斩敌方核心法尊或灵祝。',
  },
  taowu: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'kunlunjing',
    keyPartners: ['taotie', 'qiongqi', 'hundun'],
    roleSummary: '八荒硬核护盾壁垒，高血防搭配昆仑镜反震盾稳固四凶阵型最前线。',
  },
  hundun: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['taotie', 'dijiang', 'qiongqi'],
    roleSummary: '混沌无相法尊，超脱四象生克，兼顾虚无群伤与控制破甲。',
  },
  jiuweihu: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['yinglong', 'baize', 'qilin'],
    roleSummary: '青丘倾城狐火法尊，高暴高敏带魅惑眩晕控制，配合应龙可引动雷火天劫。',
  },
  yinglong: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'xuanyuanjian',
    keyPartners: ['jiuweihu', 'zhulong', 'kunpeng'],
    roleSummary: '太古全能战神，雷霆破甲兼具高机动爆发，适应前排半肉与副核位置。',
  },
  baize: {
    preferredRow: 'back',
    recommendedRuneSet: 'niepan',
    recommendedArtifactId: 'nuwashi',
    keyPartners: ['qilin', 'jiuweihu', 'qinglong'],
    roleSummary: '全能圣哲辅助，群疗加攻净邪，是九州与四象混搭队的强力基石。',
  },
  qilin: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['baize', 'jiuweihu', 'zhuque'],
    roleSummary: '九州仁德重坦，全队护盾庇护者，高难关卡中保护后排的可靠盾牌。',
  },
  qinglong: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'lianyaohu',
    keyPartners: ['zhuque', 'baihu', 'xuanwu'],
    roleSummary: '东方木德战将，持续回血兼备不俗单体斩杀，四象核心前排输出。',
  },
  zhuque: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['qinglong', 'bifang', 'chongmingniao'],
    roleSummary: '南明离火群攻法尊，高额灼烧叠层配合神农鼎伤害成倍放大。',
  },
  baihu: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'pangufu',
    keyPartners: ['xuanwu', 'qinglong', 'zhuque'],
    roleSummary: '新手核心庚金刺客，极速高暴专斩残血，和玄武组成前期最强二人组。',
  },
  xuanwu: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['baihu', 'qinglong', 'fuzhu'],
    roleSummary: '全能玄甲守护，开局与大招护盾覆盖率极高，新手一路用到大后期的神坦。',
  },
  zhulong: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'pangufu',
    keyPartners: ['kunpeng', 'donghuangtaiyi', 'nuwa'],
    roleSummary: '钟山极昼至强法尊，极致法术系数配合灼烧破敌，太古至尊体系核心炮台。',
  },
  xiangliu: {
    preferredRow: 'back',
    recommendedRuneSet: 'niepan',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['gonggong', 'xuanming', 'kunpeng'],
    roleSummary: '九首剧毒法尊，强力群体中毒持续流核心，长线 Boss 战输出极其惊人。',
  },
  bifang: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['zhuque', 'chongmingniao', 'qinyuan'],
    roleSummary: '疾速火焰刺客，前中期低成本易升星的后排切入好手，自带怪火灼烧。',
  },
  xingtian: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'lianyaohu',
    keyPartners: ['luwu', 'yingzhao', 'yinglong'],
    roleSummary: '断首猛志狂战士，血越残战意越盛，前排硬刚爆发与残血反杀极强。',
  },
  jingwei: {
    preferredRow: 'back',
    recommendedRuneSet: 'niepan',
    recommendedArtifactId: 'nuwashi',
    keyPartners: ['fuzhu', 'xuanwu', 'kunpeng'],
    roleSummary: '平民开荒神辅，稳健治疗与水泽护佑让新手前期推图几乎零战损。',
  },
  chongmingniao: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'fuxiqin',
    keyPartners: ['zhuque', 'bifang', 'baize'],
    roleSummary: '辟邪曦光辅助，提供团队增益与治疗净化，极适合火羽速攻队。',
  },
  dijiang: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'fuxiqin',
    keyPartners: ['hundun', 'nuwa', 'kunpeng'],
    roleSummary: '混沌歌舞增幅大师，提升全队攻速怒气节奏，先手一波流灵魂辅助。',
  },
  luwu: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'kunlunjing',
    keyPartners: ['xingtian', 'yingzhao', 'qilin'],
    roleSummary: '昆仑下都守门虎将，前期极其扎实的副坦选择，兼顾减伤与反制。',
  },
  fuzhu: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['jingwei', 'xuanwu', 'gonggong'],
    roleSummary: '入门级净水前排，护盾稳健、养成门槛低，前期过渡极佳。',
  },
  yingzhao: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'xuanyuanjian',
    keyPartners: ['luwu', 'xingtian', 'qinyuan'],
    roleSummary: '巡天翼马战士，均衡敏捷与正面突击能力，前期多面手前排。',
  },
  qinyuan: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['bifang', 'yingzhao', 'xiangliu'],
    roleSummary: '淬毒穿甲刺客，针对敌方单核脆皮与持续挂毒补充伤害。',
  },
  donghuangtaiyi: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['nuwa', 'zhulong', 'yinglong'],
    roleSummary: '九歌至高天帝，全游戏顶级群体毁灭法核，兼顾增伤压制与高星统治力。',
  },
  nuwa: {
    preferredRow: 'back',
    recommendedRuneSet: 'niepan',
    recommendedArtifactId: 'nuwashi',
    keyPartners: ['donghuangtaiyi', 'zhulong', 'dijiang'],
    roleSummary: '创世补天圣母，最强全队抬血加盾与增幅辅助，高难秘境定海神针。',
  },
  zhurong: {
    preferredRow: 'back',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'shennongding',
    keyPartners: ['gonggong', 'houtu', 'zhuque'],
    roleSummary: '南方火正大巫，极致爆发烈焰法尊，配共工触发「水火不周怒」毁灭控制。',
  },
  gonggong: {
    preferredRow: 'front',
    recommendedRuneSet: 'pojun',
    recommendedArtifactId: 'lianyaohu',
    keyPartners: ['zhurong', 'xuanming', 'xiangliu'],
    roleSummary: '怒海倾天水神战将，狂澜破甲兼具前排抗压，祖巫与水伯双体系核心。',
  },
  xuanming: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'pangufu',
    keyPartners: ['gonggong', 'xiangliu', 'xuanwu'],
    roleSummary: '幽冥寒冬刺客，极高速度与暴击撕裂敌方后排，海内北经极寒核心。',
  },
  jumang: {
    preferredRow: 'back',
    recommendedRuneSet: 'niepan',
    recommendedArtifactId: 'nuwashi',
    keyPartners: ['houtu', 'zhurong', 'qinglong'],
    roleSummary: '东方春木生机辅助，绵延群疗与增益加持，五行祖巫阵不可或缺的奶妈。',
  },
  rushou: {
    preferredRow: 'back',
    recommendedRuneSet: 'jifeng',
    recommendedArtifactId: 'xuanyuanjian',
    keyPartners: ['houtu', 'gonggong', 'baihu'],
    roleSummary: '西方庚金天刑刺客，极速高暴收割残血目标，祖巫阵型致命利刃。',
  },
  houtu: {
    preferredRow: 'front',
    recommendedRuneSet: 'xuanming',
    recommendedArtifactId: 'donghuangzhong',
    keyPartners: ['zhurong', 'gonggong', 'donghuangtaiyi'],
    roleSummary: '皇天后土至强神盾，全图鉴最高基数气血与防御，后期一切高端阵容的首选主坦。',
  },
};
