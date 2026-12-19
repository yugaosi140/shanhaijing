"""Official-formula-driven battle simulator for 山海经 mock server."""

from __future__ import annotations

import copy
import json
import os
import random
import re
import sys
import time
from dataclasses import dataclass, field
from typing import Any

_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
if _THIS_DIR not in sys.path:
    sys.path.insert(0, _THIS_DIR)

import formula_engine
import player_state
from config_loader import get_coefficients, get_partner_combat_spec, get_stage_info, get_table

FIGHT_JSON_PATH = r"E:\com\山海经\client\battle\fight.json"
ENEMY_POOL = (12020712, 12011012, 12011312, 12030112, 12011512)
ENEMY_SLOTS = (12, 14, 16, 17, 19)
ALL_ENEMY_SLOTS = (12, 14, 16, 17, 19, 11, 13, 15, 18)
DEFAULT_PLAYER_SLOTS = (2, 4, 6, 7, 9)

_DOT_SPECS: tuple[tuple[tuple[str, ...], str, float], ...] = (
    (("流血",), "bleed", 0.15),
    (("中毒",), "poison", 0.15),
    (("点燃", "灼烧"), "burn", 0.15),
    (("诅咒",), "curse", 0.30),
)

_CTRL_SPECS: tuple[tuple[tuple[str, ...], str], ...] = (
    (("眩晕",), "stun"),
    (("冰冻",), "freeze"),
    (("石化",), "petrify"),
    (("沉睡", "睡眠"), "sleep"),
    (("封印",), "seal"),
    (("沉默",), "silence"),
    (("混乱",), "stun"),
    (("定身", "禁锢"), "stun"),
    (("魅惑",), "silence"),
)

_CAMP_RESTRAINT_PAIRS: frozenset[tuple[int, int]] = frozenset(
    (
        (1, 2),  # 九天 克 四海
        (2, 3),  # 四海 克 八荒
        (3, 1),  # 八荒 克 九天
        (4, 5),  # 神道 克 混沌
        (5, 4),  # 混沌 克 神道
    )
)
_CAMP_RESTRAINT_BONUS = 0.25


def _camp_restraint_multiplier(attacker_camp: int, defender_camp: int) -> float:
    """Return official camp-counter damage multiplier (1.25 on restraint, else 1.0)."""
    if (int(attacker_camp or 0), int(defender_camp or 0)) in _CAMP_RESTRAINT_PAIRS:
        return 1.0 + _CAMP_RESTRAINT_BONUS
    return 1.0


_DOT_TOOLTIP_PCT_RE = re.compile(r"(流血|中毒|灼烧|点燃|诅咒)[：:][^<\n]*?(\d+(?:\.\d+)?)%")
_TRUE_DMG_RE = re.compile(r"真实伤害|真伤")
_IGNORE_SHIELD_RE = re.compile(r"无视护盾|破盾")

_PROB_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*概率")
_ROUNDS_RE = re.compile(r"持续\s*(\d+)\s*回合")
_REVIVE_PCT_RE = re.compile(r"(?:回复|恢复)[^。；\n]*?(\d+(?:\.\d+)?)%")
_REFLECT_PCT_RE = re.compile(r"反弹\s*(\d+(?:\.\d+)?)%")
_ATK_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?攻击力?|攻击力?[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_ATK_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?攻击力?|攻击力?[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_CRIT_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?暴击率?(?!伤害)|暴击率?(?!伤害)[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_CRIT_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?暴击率?(?!伤害)|暴击率?(?!伤害)[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_CRIT_DMG_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?暴击伤害|暴击伤害[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_CRIT_DMG_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?暴击伤害|暴击伤害[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_ANTI_CRIT_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?抗暴率?|抗暴率?[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_DODGE_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?(?:闪避|躲闪)率?|(?:闪避|躲闪)率?[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_DODGE_UP_PCT_RE = re.compile(r"(?:提升|提高|增加|获得)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?(?:闪避|躲闪)率?|(?:闪避|躲闪)率?[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_HIT_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?命中率?|命中率?[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_DEF_DOWN_PCT_RE = re.compile(r"(?:降低|减少)(?:目标)?[^，,。；\n]*?(\d+(?:\.\d+)?)%的?\s*防御|防御(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_VULN_PCT_RE = re.compile(r"(?:受到的?伤害(?:增加|提升|提高)|额外承受|易伤)[^，,。；\n]*?(\d+(?:\.\d+)?)%")
_IGNORE_DEF_RE = re.compile(r"无视(?:目标|对方)?(?:(\d+(?:\.\d+)?)%[^。；\n]*?)?防御")
_HP_PCT_DMG_RE = re.compile(r"(?:目标|敌方)?(最大生命|生命上限|生命值上限|当前生命|已损生命|已损失生命)值?[^。；\n]*?(\d+(?:\.\d+)?)%[^。；\n]*?(?:的)?(?:额外)?伤害")
_LIFESTEAL_PCT_RE = re.compile(r"(?:吸血|(?:回复|恢复)(?:自身)?(?:相当于)?(?:本次)?(?:造成)?(?:总)?伤害量?的?|以伤害的)[^。；\n]*?(\d+(?:\.\d+)?)%")
_ALLY_REVIVE_RE = re.compile(r"复活[^。；\n]*?(?:友方|己方|队友)")
_DR_UP_PCT_RE = re.compile(r"(?:(?:提升|提高|增加|获得)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?\s*(?:免伤|伤害减免)|(?:免伤|伤害减免)(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%|受到的(?:所有|非直接)?伤害降低\s*(\d+(?:\.\d+)?)%)")
_DEF_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?防御|防御[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_DEF_UP_FLAT_RE = re.compile(r"防御(?:提升|提高|增加)\s*(\d+)\s*点")
_SPD_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?速度|速度[^，,。；\n]*?(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_SPD_DOWN_PCT_RE = re.compile(r"(?:降低|减少)[^，,。；\n]*?(\d+(?:\.\d+)?)%的?[^，,。；\n]*?速度|速度[^，,。；\n]*?(?:降低|减少)\s*(\d+(?:\.\d+)?)%")
_DETONATE_RE = re.compile(r"引爆[^。；\n]*?【(诅咒|灼烧|点燃|流血|中毒|灵印|神印)】")
_MARK_ATTACH_RE = re.compile(
    r"(?:附加|添加|使目标|给予|为自身附加|获得|转换[^，,。；\n]*?为)[^，,。；\n]*?[【\[](追魂|圣枪反射|神印|月光印记|灵印|黑岩印记|猎杀|死亡审判|虚无|凤凰烈焰|武魂钢印|风怒|风刃|流沙之力|青龙之力|剑意|神行|赤焰|炙烤|真火|天罚|咒灵|封神|封魔|深寒|深渊侵蚀|深渊诅咒|湮灭|破血|骨裂|黑月|黯灭|龙威|暴怒|吉兆|圣佑|七星续命灯|群星之力|混元珠|混乱|魅惑|沙尘暴|定身|天眼|天时|地利|神陨链接|金钟罩|绝断凤音|逐日|裁决|帝王|聆听|暴食|赏恶罚善|黑暗祝福|烈火精灵|龙之怒|守护符文|治愈符文|天帝祝福|慈悲|感知)[】\]]"
)
_DISPEL_BONUS_HP_RE = re.compile(r"每驱散\s*\d+\s*个[^。；\n]*?额外造成[^。；\n]*?(\d+(?:\.\d+)?)%")
_SPLIT_DMG_RE = re.compile(r"(?:由所有受击单位)?均摊[^。；\n]*?(?:不超过\s*(\d+(?:\.\d+)?)%)?")
_EXECUTE_HP_RE = re.compile(r"生命值?低于\s*(\d+(?:\.\d+)?)%[^。；\n]*?立即击杀")
_HIGH_HP_DMG_RE = re.compile(r"生命值?(?:高于|大于)\s*(\d+(?:\.\d+)?)%[^。；\n]*?(?:伤害|本次伤害)(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_HIGH_HP_SCALE_RE = re.compile(r"自身生命比例越高[^。；\n]*?(?:最高加成?|最多提升)\s*(\d+(?:\.\d+)?)%")
_BUFF_COUNT_DMG_RE = re.compile(r"自身每携带\s*\d+\s*[个层]增益(?:效果|状态)?[^。；\n]*?(?:伤害|造成伤害)(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_HIGH_HP_CRIT_RE = re.compile(r"生命值?(?:高于|大于)\s*(\d+(?:\.\d+)?)%[^。；\n]*?暴击率?(?:额外)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_SLOWER_DMG_RE = re.compile(r"速度比自身低[^。；\n]*?伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_DEBUFF_COUNT_DMG_RE = re.compile(r"每携带\s*\d+\s*[个层]负面[^。；\n]*?(?:伤害|受到的伤害)(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_CTRL_DMG_RE = re.compile(r"对处于(?:控制|无法行动)状态的?(?:单位|敌人|目标)[^。；\n]*?伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_CTRL_CRIT_RE = re.compile(r"对处于(?:控制|无法行动)状态的?(?:单位|敌人|目标)[^。；\n]*?暴击率?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_MULT_ROLL_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*概率造成\s*(\d+(?:\.\d+)?)\s*倍伤害")
_BONUS_DMG_ROLL_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*概率额外造成\s*(\d+(?:\.\d+)?)%伤害")
_EXTRA_BASIC_ATK_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*概率使用【普通攻击】再次攻击目标")
_SELF_SKIP_TURN_RE = re.compile(r"释放后+下回合将?停止行动\s*1?\s*回合")
_STATUS_GUARANTEED_CRIT_RE = re.compile(r"(?:对|若目标)(?:处于|携带)?【([^】]+)】(?:状态|单位)?[^。；\n]*?必定(?:命中且)?暴击")
_STATUS_EXTRA_HIT_RE = re.compile(r"若目标(?:处于|携带)?【([^】]+)】(?:状态|单位)?[^。；\n]*?额外攻击\s*(\d+)\s*次")
_PREFER_ORIENTA_RE = re.compile(r"优先攻击(战士|肉盾|法师|辅助|刺客|力量[型类]头目|防御[型类]头目|辅助[型类]头目)(?:职业)?")
_PREFER_STATUS_RE = re.compile(r"优先攻击(?:携带|处于)?【([^】]+)】")
_SINGLE_HIT_CAP_RE = re.compile(r"单次受到的伤害(?:最多)?不超过自身生命上限的?\s*(\d+(?:\.\d+)?)%")
_SPLASH_EXTRA_RE = re.compile(r"额外对除了?目标以外的?(?:随机)?\s*(\d+)\s*个敌方单位造成\s*(\d+(?:\.\d+)?)%伤害")
_EXTRA_STRIKE_PASSIVE_RE = re.compile(r"(?:(\d+(?:\.\d+)?)%\s*概率)?[^。；\n]*?以自身攻击力\s*(\d+(?:\.\d+)?)%[^。；\n]*?额外再攻击一次")
_ALIVE_FOE_CDMG_RE = re.compile(r"敌方场上每存在一名存活[^。；\n]*?暴击伤害[^。；\n]*?(?:提高|提升)\s*(\d+(?:\.\d+)?)%")
_BLOCK_HEAL_RE = re.compile(r"格挡[^。；\n]*?(?:回复|恢复)自身\s*(\d+(?:\.\d+)?)%生命")
_HEAL_UP_PCT_RE = re.compile(r"(?:提升|提高|增加)[^。；\n]*?(\d+(?:\.\d+)?)%[^。；\n]*?(?:被)?(?:治疗|受疗)(?:效果)?|(?:治疗效果|受疗)(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_ANTI_HEAL_PCT_RE = re.compile(r"降低[^。；\n]*?(\d+(?:\.\d+)?)%[^。；\n]*?(?:被)?治疗(?:和被治疗)?(?:效果)?|治疗(?:效果)?降低\s*(\d+(?:\.\d+)?)%")
_FULL_HEAL_BLOCK_RE = re.compile(r"禁疗|无法被治疗|无法恢复生命|无法回复生命")
_NO_REVIVE_RE = re.compile(r"禁止复活|无法复活")
_DEATH_LOCK_RE = re.compile(r"免死|锁血|濒死[^。；\n]*?(?:免疫死亡|保留|不死)|抵挡(?:一次)?致命|致命伤害[^。；\n]*?(?:保留|不死|免疫)|不屈")
_ALLY_DEATH_RE = re.compile(r"(?:友方|己方|队友|双方单位|任意单位|其他单位)[^。；\n]*?(?:阵亡|死亡)")
_RAGE_BURST_RE = re.compile(r"怒气爆发|获得\s*(\d+)\s*层怒气|怒气")
_REFLECT_SHIELD_RE = re.compile(r"反伤护盾")
_KILL_CHASE_MAX_RE = re.compile(r"(?:连斩|追击)[^。；\n]*?最多(?:触发)?\s*([一二三1-3])\s*次")
_ALL_DMG_UP_PCT_RE = re.compile(r"(?:所有)?伤害(?:提升|提高|增加)\s*(\d+(?:\.\d+)?)%")
_OPENING_AURA_RE = re.compile(r"(?:开局|战斗开始时?|战斗前\s*\d+\s*回合)")
_SHIELD_PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*的?(?:【[^】]*护盾】|护盾)|(?:【[^】]*护盾】|护盾)[^。；\n]*?(\d+(?:\.\d+)?)%")
_REGEN_PCT_RE = re.compile(r"(?:每回合(?:回复|恢复)|再生)[^。；\n]*?(\d+(?:\.\d+)?)%")

_LOW_HP_DMG_RE = re.compile(r"生命值低于\s*(\d+(?:\.\d+)?)%[^。；\n]*?(?:(?:伤害|造成[^。；\n]*伤害)(?:提升|提高)\s*(\d+(?:\.\d+)?)%|对目标造成\s*(\d+(?:\.\d+)?)%伤害)")
_ORIENTA_NAMES: dict[str, int] = {
    "战士": 1,
    "肉盾": 2,
    "法师": 3,
    "辅助": 4,
    "刺客": 5,
    "力量型头目": 1,
    "力量类头目": 1,
    "防御型头目": 2,
    "防御类头目": 2,
    "辅助型头目": 4,
    "辅助类头目": 4,
}
_ORIENTA_DMG_RE = re.compile(
    r"(战士|肉盾|法师|辅助|刺客|力量[型类]头目|防御[型类]头目|辅助[型类]头目)(?:职业)?[^。；\n]*?(?:额外造成|伤害(?:提升|提高))\s*(\d+(?:\.\d+)?)%"
)
_STATUS_NAME_MAP: dict[str, str] = {
    "流血": "bleed",
    "中毒": "poison",
    "点燃": "burn",
    "灼烧": "burn",
    "凤凰烈焰": "burn",
    "诅咒": "curse",
    "血魔诅咒": "curse",
    "眩晕": "stun",
    "混乱": "stun",
    "沉默": "silence",
    "冰冻": "freeze",
    "石化": "petrify",
    "沉睡": "sleep",
    "封印": "seal",
    "破甲": "def_down",
    "虚弱": "atk_down",
    "威慑": "spd_down",
    "易伤": "vuln",
    "神印": "mark",
    "月光印记": "mark",
    "灵印": "mark",
    "黑岩印记": "mark",
    "猎杀": "mark",
    "死亡审判": "mark",
    "虚无": "mark",
    "武魂钢印": "mark",
    "追魂": "mark",
    "圣枪反射": "mark",
    "风怒": "mark",
    "风刃": "mark",
    "流沙之力": "mark",
    "青龙之力": "atk_up",
    "剑意": "atk_up",
    "神行": "spd_up",
    "赤焰": "burn",
    "炙烤": "burn",
    "真火": "burn",
    "深渊诅咒": "curse",
    "天罚": "mark",
    "咒灵": "mark",
    "封神": "mark",
    "封魔": "mark",
    "深寒": "mark",
    "深渊侵蚀": "mark",
    "湮灭": "mark",
    "破血": "bleed",
    "骨裂": "mark",
    "黑月": "mark",
    "黯灭": "mark",
    "龙威": "mark",
    "暴怒": "atk_up",
    "吉兆": "mark",
    "圣佑": "dr_up",
    "七星续命灯": "regen",
    "群星之力": "atk_up",
    "混元珠": "atk_up",
    "魅惑": "silence",
}
_STATUS_CRIT_RE = re.compile(r"(?:对|若目标)(?:处于|携带)?【([^】]+)】(?:状态|单位)?[^。；\n]*?暴击率?(?:额外)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_STATUS_DMG_RE = re.compile(r"(?:对|若目标)(?:处于|携带)?【([^】]+)】(?:状态|单位)?[^。；\n]*?伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_DEBUFF_CRIT_RE = re.compile(r"(?:携带|拥有)负面状态[^。；\n]*?暴击率?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_DEBUFF_DMG_RE = re.compile(r"(?:携带|拥有)负面状态[^。；\n]*?伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_ANY_DOT_CRIT_RE = re.compile(r"(?:携带|处于)?持续伤害(?:效果|状态)?(?:的?目标)?[^。；\n]*?暴击率?(?:额外)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_ANY_DOT_DMG_RE = re.compile(r"(?:携带|处于)?持续伤害(?:效果|状态)?(?:的?目标)?[^。；\n]*?(?:攻击|伤害)(?:额外)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%")
_DOT_KINDS = frozenset(("bleed", "burn", "poison", "curse"))
_DEATH_CLAUSE_RE = re.compile(r"(?:阵亡时|死亡时|死后)[^。；\n]*")
_PCT_ANY_RE = re.compile(r"(\d+(?:\.\d+)?)%")
_COMBO_PROB_RE = re.compile(r"(\d+(?:\.\d+)?)%\s*概率[^。；\n]*?连击")
_COMBO_MAX_RE = re.compile(r"最多(?:触发|连击)\s*([一二三四五1-5])\s*次")
_CN_NUM = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5}
_NEGATIVE_KINDS = frozenset(("bleed", "poison", "burn", "curse", "stun", "silence", "freeze", "petrify", "sleep", "seal", "def_down", "atk_down", "crit_down", "crit_dmg_down", "dodge_down", "acc_down", "vuln", "mark", "taunt", "anti_heal", "heal_block", "no_revive", "spd_down"))
_POSITIVE_KINDS = frozenset(("atk_up", "crit_up", "crit_dmg_up", "anti_crit_up", "dr_up", "def_up", "spd_up", "block_up", "dodge_up", "hit_up", "shield", "reflect_shield", "regen", "counterattack", "immune_ctrl", "heal_up", "invincible", "death_lock"))
_CONTROL_KINDS = frozenset(("stun", "freeze", "petrify", "sleep", "seal", "silence", "taunt"))
_HARD_CONTROL_KINDS = frozenset(("stun", "freeze", "petrify", "sleep", "seal"))

# Official formationConfig (1..6) combat panel specializations + row bonuses
_FORMATION_SPECIALTY_BONUSES: dict[int, dict[str, float]] = {
    1: {"hp": 0.02, "atk": 0.02, "def": 0.02, "spd": 0.00, "crit": 0.00},  # 星斗阵: 均衡
    2: {"hp": 0.04, "atk": 0.03, "def": 0.00, "spd": 0.00, "crit": 0.00},  # 两仪阵: 攻守兼备
    3: {"hp": 0.04, "atk": 0.00, "def": 0.06, "spd": 0.00, "crit": 0.00},  # 九曲阵: 前排固守
    4: {"hp": 0.00, "atk": 0.06, "def": 0.00, "spd": 0.00, "crit": 0.03},  # 诛仙阵: 后排爆发
    5: {"hp": 0.00, "atk": 0.04, "def": 0.00, "spd": 0.05, "crit": 0.00},  # 神煞阵: 先手奇袭
    6: {"hp": 0.05, "atk": 0.00, "def": 0.05, "spd": 0.03, "crit": 0.00},  # 十绝阵: 中军稳健
}


def _compute_formation_combat_bonus(
    form_id: int,
    slot: int,
    formation_cfg: dict[str, Any] | None = None,
) -> dict[str, float]:
    """Compute formationConfig + 9-grid row (front/mid/back) combat panel modifiers."""
    fcfg = formation_cfg if isinstance(formation_cfg, dict) else get_table("formationConfig")
    fid = int(form_id or 1)
    row_cfg = (fcfg or {}).get(str(fid))
    if not isinstance(row_cfg, dict):
        fid = 1
        row_cfg = (fcfg or {}).get("1") or {}
    camp_slots = row_cfg.get("camp") if isinstance(row_cfg, dict) else None
    rel = _relative_slot(slot)
    in_active_slot = (
        isinstance(camp_slots, list)
        and 1 <= rel <= len(camp_slots)
        and int(camp_slots[rel - 1] or 0) > 0
    )
    synergy = 1.25 if in_active_slot else 1.0
    spec = _FORMATION_SPECIALTY_BONUSES.get(fid, _FORMATION_SPECIALTY_BONUSES[1])
    out = {k: float(v) * synergy for k, v in spec.items()}
    # Positional row bonus (front 1..3 = tanky, mid 4..6 = balanced, back 7..9 = offense/speed)
    if rel in (1, 2, 3):
        out["hp"] += 0.03
        out["def"] += 0.05
    elif rel in (4, 5, 6):
        out["atk"] += 0.02
        out["def"] += 0.02
    elif rel in (7, 8, 9):
        out["atk"] += 0.04
        out["spd"] += 0.02
    return out


@dataclass
class CombatUnit:
    idx: int
    side: int  # 0 = left (player), 1 = right (enemy)
    uid: str
    cid: int
    name: str
    camp: int
    orienta: int
    level: int
    star: int
    carry: str
    max_hp: int
    hp: int
    atk: int
    defense: int
    speed: int
    power: int
    atk_id: int
    active_skills: list[dict[str, Any]]
    rates: dict[str, float] = field(default_factory=dict)
    ratings: dict[str, float] = field(default_factory=dict)
    cooldown_until: dict[int, int] = field(default_factory=dict)
    dmg_dealt: int = 0
    heal_done: int = 0
    dmg_taken: int = 0
    statuses: list[dict[str, Any]] = field(default_factory=list)
    shield_hp: int = 0
    revive_used: bool = False
    revive_pct: float = 0.0
    reflect_pct: float = 0.0
    lifesteal_pct: float = 0.0
    kill_heal_pct: float = 0.0
    counter_pct: float = 0.0
    immune_ctrl: bool = False
    kill_chase: bool = False
    kill_chase_max: int = 1
    last_chase_bout: int = 0
    chase_count_in_bout: int = 0
    death_lock_max: int = 0
    death_lock_used: int = 0
    death_revenge_processed: bool = False
    rage: int = 0
    rage_max: int = 100
    on_hit_rage: int = 15
    on_atk_rage: int = 20
    kill_rage: int = 25
    rage_burst_crit: float = 0.0
    formation_id: int = 1
    death_triggered: bool = False
    death_effects: list[dict[str, Any]] = field(default_factory=list)
    ally_death_effects: list[dict[str, Any]] = field(default_factory=list)
    cond_passives: list[dict[str, Any]] = field(default_factory=list)
    opening_auras: list[dict[str, Any]] = field(default_factory=list)
    combo_prob: float = 0.0
    combo_max: int = 1
    # B1 R20 high-frequency beast passive hooks
    turn_start_passives: list[dict[str, Any]] = field(default_factory=list)
    on_hit_passives: list[dict[str, Any]] = field(default_factory=list)
    basic_atk_override: dict[str, Any] = field(default_factory=dict)
    extra_strike_prob: float = 0.0
    extra_strike_mul: float = 0.0
    splash_targets: int = 0
    splash_mul: float = 0.0
    single_hit_cap_pct: float = 0.0
    ctrl_negate_atk_up: float = 0.0
    passive_crit_dmg: float = 0.0
    alive_foe_crit_dmg: float = 0.0
    block_heal_pct: float = 0.0
    on_cast_ally_shield_pct: float = 0.0
    on_attack_hp_pct: float = 0.0
    prefer_orienta: int = 0
    prefer_status: str = ""
    active_skill_bonus_statuses: list[dict[str, Any]] = field(default_factory=list)
    # B1 R21 full-codex + artifact/guardBeast/talent/car hooks
    skip_next_turn: bool = False
    passive_dodge_up: float = 0.0
    passive_heal_up: float = 0.0
    passive_dmg_up: float = 0.0
    passive_dr_up: float = 0.0
    passive_ignore_def: float = 0.0
    when_ctrl_dr: float = 0.0
    turn_end_regen_pct: float = 0.0
    on_cursed_enemy_act_heal_pct: float = 0.0
    on_skill_cast_passives: list[dict[str, Any]] = field(default_factory=list)
    on_attack_passives: list[dict[str, Any]] = field(default_factory=list)
    on_healed_boost_prob: float = 0.0
    on_healed_boost_pct: float = 0.0
    reflect_spd_down_pct: float = 0.0
    ally_dmg_aura_pct: float = 0.0


def _resolve_buff_ids(buff_cfg: dict[str, Any]) -> dict[str, str]:
    """Resolve representative real buffConfig IDs for DoT, control, HoT, shield, taunt, counter, immune, cleanse/dispel, and stats."""
    preferred: dict[str, tuple[str, int]] = {
        "bleed": ("301045111", 704),
        "poison": ("302085211", 702),
        "burn": ("301095111", 706),
        "curse": ("305015111", 717),
        "stun": ("301035111", 601),
        "silence": ("301075111", 602),
        "freeze": ("301035122", 601),
        "petrify": ("301035132", 601),
        "sleep": ("301015112", 606),
        "seal": ("304075212", 601),
        "taunt": ("390021901", 606),
        "mark": ("304075111", 803),
        "atk_up": ("301065212", 102),
        "atk_down": ("301085115", 103),
        "crit_up": ("301065212", 102),
        "crit_down": ("301085115", 103),
        "crit_dmg_up": ("301065212", 102),
        "crit_dmg_down": ("301085115", 103),
        "anti_crit_up": ("301015211", 104),
        "dodge_up": ("301015211", 104),
        "dodge_down": ("301085115", 103),
        "hit_up": ("301065212", 102),
        "acc_down": ("301085115", 103),
        "block_up": ("301015211", 104),
        "vuln": ("301085115", 103),
        "invincible": ("304135112", 402),
        "dr_up": ("301015211", 104),
        "def_up": ("301015211", 104),
        "spd_up": ("301065212", 102),
        "spd_down": ("302025123", 103),
        "def_down": ("301085115", 103),
        "heal_up": ("304095111", 104),
        "anti_heal": ("305135112", 104),
        "heal_block": ("302065111", 104),
        "no_revive": ("305135112", 104),
        "death_lock": ("304135112", 402),
        "reflect_shield": ("302185213", 9004),
        "rage_burst": ("800100062", 9015),
        "revenge": ("800100010", 904),
        "shield": ("301023111", 609),
        "regen": ("390021502", 105),
        "cleanse": ("800100059", 403),
        "dispel": ("312185219", 408),
        "counterattack": ("314165211", 610),
        "immune_ctrl": ("304135112", 402),
        "nirvana": ("311025311", 605),
    }
    by_effect: dict[int, str] = {}
    for bid, row in (buff_cfg or {}).items():
        if isinstance(row, dict) and "effect_type" in row:
            et = int(row.get("effect_type", 0))
            by_effect.setdefault(et, str(bid))

    fallback = "301013112" if "301013112" in buff_cfg else next(iter(buff_cfg.keys()), "301013112")
    resolved: dict[str, str] = {}
    for kind, (cand_id, et) in preferred.items():
        if cand_id in buff_cfg:
            resolved[kind] = cand_id
        elif et in by_effect:
            resolved[kind] = by_effect[et]
        else:
            resolved[kind] = fallback
    return resolved


def _main_effect_clause(effect_dec: Any) -> str:
    """Extract primary combat effect text before trailing <font> tooltip footnotes, keeping inline <font> numbers."""
    raw = str(effect_dec or "").strip()
    body = re.split(r"\n+\s*<(?:font|color)\b", raw, maxsplit=1)[0].strip()
    body = re.sub(r"</?(?:font|color)[^>]*>", "", body).strip()
    if "\n" not in body:
        return body
    first, rest = body.split("\n", 1)
    first_s = first.strip()
    if first_s.endswith(("：", ":")) or "技能进化" in first_s or "技能觉醒" in first_s:
        return rest.strip().split("\n\n", 1)[0].strip()
    return first_s


def _parse_skill_statuses(effect_dec: str) -> list[dict[str, Any]]:
    """Parse DoT, control, and dynamic buff/debuff descriptors from ``skillConfig.effect_dec``."""
    raw = str(effect_dec or "").strip()
    main_clause = _main_effect_clause(raw)
    if not main_clause:
        return []

    tooltip_dot_pct: dict[str, float] = {}
    for m_tip in _DOT_TOOLTIP_PCT_RE.finditer(raw):
        tk = _STATUS_NAME_MAP.get(m_tip.group(1), "")
        if tk:
            tooltip_dot_pct[tk] = min(0.80, max(0.05, float(m_tip.group(2)) / 100.0))

    effects: list[dict[str, Any]] = []
    clauses = re.split(r"[；;。]", main_clause)
    for cl in clauses:
        cl_s = cl.strip()
        if not cl_s:
            continue
        m_prob = _PROB_RE.search(cl_s)
        prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.45
        m_rnd = _ROUNDS_RE.search(cl_s)
        rounds = max(1, int(m_rnd.group(1))) if m_rnd else 2
        is_undispellable = ("无法驱散" in cl_s or "不可驱散" in cl_s)

        is_cond_only_clause = bool(re.search(r"^(?:若目标|对处于|当目标|每驱散|该技能优先|优先攻击)", cl_s))

        for tokens, kind, default_pct in _DOT_SPECS:
            if (
                any(tok in cl_s for tok in tokens)
                and "处于【" not in cl_s
                and "携带【" not in cl_s
                and "免疫" not in cl_s
                and "引爆" not in cl_s
                and "优先攻击" not in cl_s
            ):
                dot_pct = tooltip_dot_pct.get(kind, default_pct)
                effects.append(
                    {
                        "kind": kind,
                        "category": "dot",
                        "target": "enemy",
                        "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                        "rounds": rounds,
                        "pct": dot_pct,
                        "undispellable": is_undispellable,
                    }
                )

        for tokens, kind in _CTRL_SPECS:
            if (
                any(tok in cl_s for tok in tokens)
                and (not is_cond_only_clause or "并" in cl_s)
                and "免疫" not in cl_s
                and "免控" not in cl_s
                and "若目标处于【" not in cl_s
                and "对处于【" not in cl_s
                and "携带【" not in cl_s
                and not cl_s.startswith("对【")
                and any(trig in cl_s for trig in ("概率", "几率", "使目标", "使其", "附加【", "【封印】目标", "【沉睡】", "封印目标", "眩晕目标", "沉默目标", "冰冻目标", "石化目标", "沉睡目标"))
            ):
                effects.append(
                    {
                        "kind": kind,
                        "category": "control",
                        "target": "enemy",
                        "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                        "rounds": max(1, min(2, rounds)),
                        "pct": 0.0,
                    }
                )

        m_mark = _MARK_ATTACH_RE.search(cl_s)
        if m_mark and "处于【" not in cl_s and "携带【" not in cl_s and "引爆" not in cl_s:
            mark_name = m_mark.group(1)
            mk_kind = _STATUS_NAME_MAP.get(mark_name, "mark")
            mk_cat = "dot" if mk_kind in ("bleed", "burn", "poison", "curse") else ("hot" if mk_kind == "regen" else "stat")
            mk_target = "self" if ("为自身" in cl_s or ("自身" in cl_s and "对" not in cl_s and "使目标" not in cl_s)) else "enemy"
            effects.append(
                {
                    "kind": mk_kind,
                    "category": mk_cat,
                    "target": mk_target,
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": max(2, rounds),
                    "pct": 0.15 if mk_cat == "dot" else 0.08,
                    "mark_name": mark_name,
                    "undispellable": is_undispellable,
                }
            )

        m_spd_dn = _SPD_DOWN_PCT_RE.search(cl_s)
        if m_spd_dn or ("减速" in cl_s and "免疫" not in cl_s):
            spd_dn_pct = (
                min(0.40, max(0.05, float(m_spd_dn.group(1) or m_spd_dn.group(2)) / 100.0))
                if m_spd_dn
                else 0.15
            )
            effects.append(
                {
                    "kind": "spd_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": spd_dn_pct,
                }
            )

        m_spd_up = _SPD_UP_PCT_RE.search(cl_s)
        if m_spd_up and not is_cond_only_clause:
            su_pct = min(0.40, max(0.05, float(m_spd_up.group(1) or m_spd_up.group(2)) / 100.0))
            su_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "spd_up",
                    "category": "stat",
                    "target": su_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": su_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_def_up = _DEF_UP_PCT_RE.search(cl_s)
        m_def_flat = _DEF_UP_FLAT_RE.search(cl_s)
        if (m_def_up or m_def_flat) and not is_cond_only_clause and "无视" not in cl_s:
            du_pct = (
                min(0.50, max(0.05, float(m_def_up.group(1) or m_def_up.group(2)) / 100.0))
                if m_def_up
                else 0.25
            )
            du_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "def_up",
                    "category": "stat",
                    "target": du_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": du_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_dr = _DR_UP_PCT_RE.search(cl_s)
        if m_dr:
            dr_pct = float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0
            dr_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "dr_up",
                    "category": "stat",
                    "target": dr_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": min(0.35, max(0.05, dr_pct)),
                }
            )

        m_atk = _ATK_UP_PCT_RE.search(cl_s)
        if m_atk and not is_cond_only_clause:
            pct_val = float(m_atk.group(1) or m_atk.group(2)) / 100.0
            atk_tgt = (
                "ally_atk"
                if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s
                else "self"
            )
            effects.append(
                {
                    "kind": "atk_up",
                    "category": "stat",
                    "target": atk_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": min(0.40, max(0.05, pct_val)),
                }
            )

        m_def_dn = _DEF_DOWN_PCT_RE.search(cl_s)
        if (m_def_dn or any(tok in cl_s for tok in ("破甲", "降低目标防御", "降低防御"))) and "处于【" not in cl_s and "无视" not in cl_s:
            dd_def_pct = (
                min(0.65, max(0.05, float(m_def_dn.group(1) or m_def_dn.group(2)) / 100.0))
                if m_def_dn
                else 0.20
            )
            effects.append(
                {
                    "kind": "def_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": dd_def_pct,
                }
            )

        if "【虚弱】" in cl_s and "处于【" not in cl_s and "携带【" not in cl_s and not is_cond_only_clause:
            effects.append(
                {
                    "kind": "atk_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": 0.20,
                    "undispellable": is_undispellable,
                }
            )

        m_dg_up = _DODGE_UP_PCT_RE.search(cl_s)
        if m_dg_up and not is_cond_only_clause:
            dgu_pct = min(0.50, max(0.05, float(m_dg_up.group(1) or m_dg_up.group(2)) / 100.0))
            dgu_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友", "我方", "目标")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "dodge_up",
                    "category": "stat",
                    "target": dgu_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": dgu_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_hit_dn = _HIT_DOWN_PCT_RE.search(cl_s)
        if m_hit_dn:
            hd_pct = min(0.50, max(0.05, float(m_hit_dn.group(1) or m_hit_dn.group(2)) / 100.0))
            effects.append(
                {
                    "kind": "acc_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": hd_pct,
                }
            )

        m_crit_dn = _CRIT_DOWN_PCT_RE.search(cl_s)
        if m_crit_dn:
            cd_pct = min(0.50, max(0.05, float(m_crit_dn.group(1) or m_crit_dn.group(2)) / 100.0))
            effects.append(
                {
                    "kind": "crit_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": cd_pct,
                }
            )

        m_cdmg_up = _CRIT_DMG_UP_PCT_RE.search(cl_s)
        if m_cdmg_up:
            cdu_pct = min(0.60, max(0.05, float(m_cdmg_up.group(1) or m_cdmg_up.group(2)) / 100.0))
            cdu_tgt = "ally_atk" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "crit_dmg_up",
                    "category": "stat",
                    "target": cdu_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": cdu_pct,
                }
            )

        m_cdmg_dn = _CRIT_DMG_DOWN_PCT_RE.search(cl_s)
        if m_cdmg_dn:
            cdd_pct = min(0.60, max(0.05, float(m_cdmg_dn.group(1) or m_cdmg_dn.group(2)) / 100.0))
            effects.append(
                {
                    "kind": "crit_dmg_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": cdd_pct,
                }
            )

        m_ac_up = _ANTI_CRIT_UP_PCT_RE.search(cl_s)
        if m_ac_up:
            ac_pct = min(0.45, max(0.05, float(m_ac_up.group(1) or m_ac_up.group(2)) / 100.0))
            ac_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "anti_crit_up",
                    "category": "stat",
                    "target": ac_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": ac_pct,
                }
            )

        m_dd_dn = _DODGE_DOWN_PCT_RE.search(cl_s)
        if m_dd_dn:
            dd_pct = min(0.50, max(0.05, float(m_dd_dn.group(1) or m_dd_dn.group(2)) / 100.0))
            effects.append(
                {
                    "kind": "dodge_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": dd_pct,
                }
            )

        if "偷取" in cl_s or "吸取" in cl_s:
            m_st = _PCT_ANY_RE.search(cl_s)
            st_pct = min(0.30, max(0.08, float(m_st.group(1)) / 100.0)) if m_st else 0.15
            if "攻击" in cl_s:
                effects.append(
                    {
                        "kind": "atk_down",
                        "category": "stat",
                        "target": "enemy",
                        "prob": prob if "概率" in cl_s else 1.0,
                        "rounds": rounds,
                        "pct": st_pct,
                    }
                )
                effects.append(
                    {
                        "kind": "atk_up",
                        "category": "stat",
                        "target": "self",
                        "prob": prob if "概率" in cl_s else 1.0,
                        "rounds": rounds,
                        "pct": st_pct,
                    }
                )
            else:
                effects.append(
                    {
                        "kind": "def_down",
                        "category": "stat",
                        "target": "enemy",
                        "prob": prob if "概率" in cl_s else 1.0,
                        "rounds": rounds,
                        "pct": st_pct,
                    }
                )

        m_atk_dn = _ATK_DOWN_PCT_RE.search(cl_s)
        if m_atk_dn and not re.search(r"降低自身|自身[^，,。；]*降低", cl_s):
            ad_pct = min(0.40, max(0.05, float(m_atk_dn.group(1) or m_atk_dn.group(2)) / 100.0))
            effects.append(
                {
                    "kind": "atk_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": ad_pct,
                    "undispellable": is_undispellable,
                }
            )
        elif "造成伤害降低" in cl_s and not is_cond_only_clause and not re.search(r"降低自身|自身[^，,。；]*降低", cl_s):
            m_vd = _PCT_ANY_RE.search(cl_s)
            vd_pct = min(0.45, max(0.04, float(m_vd.group(1)) / 100.0)) if m_vd else 0.10
            effects.append(
                {
                    "kind": "atk_down",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": vd_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_crit_up = _CRIT_UP_PCT_RE.search(cl_s)
        if m_crit_up and not is_cond_only_clause and not re.search(r"降低[^，,。；]*暴击", cl_s) and "处于【" not in cl_s:
            cu_pct = min(0.50, max(0.05, float(m_crit_up.group(1) or m_crit_up.group(2)) / 100.0))
            cu_tgt = "ally_atk" if any(t in cl_s for t in ("友方", "己方", "队友", "我方")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "crit_up",
                    "category": "stat",
                    "target": cu_tgt,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": cu_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_vuln = _VULN_PCT_RE.search(cl_s)
        if (m_vuln or "易伤" in cl_s) and "处于【" not in cl_s and "携带【" not in cl_s and "速度比自身低" not in cl_s:
            v_pct = min(0.45, max(0.10, float(m_vuln.group(1)) / 100.0)) if m_vuln else 0.20
            effects.append(
                {
                    "kind": "vuln",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": v_pct,
                    "undispellable": is_undispellable,
                }
            )

        if ("无敌" in cl_s or "免疫所有伤害" in cl_s) and "无视" not in cl_s:
            inv_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "invincible",
                    "category": "stat",
                    "target": inv_tgt,
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": max(1, min(2, rounds)),
                    "pct": 1.0,
                    "undispellable": is_undispellable,
                }
            )

        if ("护盾" in cl_s or "流沙盾" in cl_s) and "清除护盾" not in cl_s and "无视护盾" not in cl_s:
            m_sh = _SHIELD_PCT_RE.search(cl_s)
            sh_pct = float(m_sh.group(1) or m_sh.group(2)) / 100.0 if m_sh else (0.35 if "流沙盾" in cl_s else 0.60)
            sh_by_hp = ("生命上限" in cl_s or "最大生命" in cl_s) and "攻击力" not in cl_s
            sh_target = (
                "ally_atk"
                if any(t in cl_s for t in ("队友", "友方", "己方"))
                and "为自身" not in cl_s
                and "使自身" not in cl_s
                else "self"
            )
            effects.append(
                {
                    "kind": "shield",
                    "category": "stat",
                    "target": sh_target,
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": rounds,
                    "pct": min(1.50, max(0.10, sh_pct)),
                    "by_hp": sh_by_hp,
                    "undispellable": is_undispellable,
                }
            )

        m_reg = _REGEN_PCT_RE.search(cl_s)
        if m_reg and ("回复" in cl_s or "恢复" in cl_s or "再生" in cl_s):
            reg_pct = float(m_reg.group(1)) / 100.0
            reg_target = "ally_hp" if ("己方" in cl_s or "友方" in cl_s or "队友" in cl_s) else "self"
            effects.append(
                {
                    "kind": "regen",
                    "category": "hot",
                    "target": reg_target,
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": rounds,
                    "pct": min(0.50, max(0.05, reg_pct)),
                }
            )

        if ("嘲讽" in cl_s or "挑衅" in cl_s) and "免疫" not in cl_s:
            effects.append(
                {
                    "kind": "taunt",
                    "category": "control",
                    "target": "enemy",
                    "prob": prob if "概率" in cl_s else 0.35,
                    "rounds": max(1, min(2, rounds)),
                    "pct": 0.0,
                }
            )

        if "净化" in cl_s or (
            "驱散" in cl_s
            and "每驱散" not in cl_s
            and "增益" not in cl_s
            and any(t in cl_s for t in ("负面", "异常", "自身", "己方", "友方"))
        ):
            cln_target = "ally_hp" if ("己方" in cl_s or "友方" in cl_s) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "cleanse",
                    "category": "cleanse",
                    "target": cln_target,
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": 1,
                    "pct": 0.0,
                }
            )
        elif "驱散" in cl_s and "每驱散" not in cl_s:
            effects.append(
                {
                    "kind": "dispel",
                    "category": "dispel",
                    "target": "enemy",
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": 1,
                    "pct": 0.0,
                }
            )

        if "反击" in cl_s and "免疫" not in cl_s:
            effects.append(
                {
                    "kind": "counterattack",
                    "category": "stat",
                    "target": "self",
                    "prob": prob if "概率" in cl_s else 1.0,
                    "rounds": rounds,
                    "pct": 1.0,
                }
            )

        if any(tok in cl_s for tok in ("免疫控制", "免控", "免疫冰冻", "免疫沉默", "免疫眩晕", "免疫嘲讽")):
            effects.append(
                {
                    "kind": "immune_ctrl",
                    "category": "stat",
                    "target": "self",
                    "prob": 1.0,
                    "rounds": rounds,
                    "pct": 1.0,
                }
            )

        if "击杀" in cl_s and ("追击" in cl_s or "恢复" in cl_s or "回复" in cl_s):
            m_kh = _REVIVE_PCT_RE.search(cl_s)
            kh_pct = min(0.50, max(0.05, float(m_kh.group(1)) / 100.0)) if m_kh else 0.0
            effects.append(
                {
                    "kind": "kill_chase",
                    "category": "trigger",
                    "target": "self",
                    "prob": 1.0,
                    "rounds": 1,
                    "pct": kh_pct,
                }
            )

        m_ah = _ANTI_HEAL_PCT_RE.search(cl_s)
        is_full_heal_block = bool(_FULL_HEAL_BLOCK_RE.search(cl_s))
        if m_ah or is_full_heal_block or "重伤" in cl_s:
            if is_full_heal_block and not m_ah:
                ah_pct = 1.0
            elif m_ah:
                ah_pct = min(0.95, max(0.04, float(m_ah.group(1) or m_ah.group(2)) / 100.0))
            else:
                ah_pct = 0.35
            effects.append(
                {
                    "kind": "anti_heal",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": ah_pct,
                    "full_block": bool(is_full_heal_block and not m_ah),
                    "undispellable": is_undispellable,
                }
            )

        if _NO_REVIVE_RE.search(cl_s):
            effects.append(
                {
                    "kind": "no_revive",
                    "category": "stat",
                    "target": "enemy",
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": max(2, rounds),
                    "pct": 1.0,
                    "undispellable": is_undispellable,
                }
            )

        if _DEATH_LOCK_RE.search(cl_s) and "无视" not in cl_s:
            dl_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "death_lock",
                    "category": "stat",
                    "target": dl_tgt,
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": max(1, min(3, rounds)),
                    "pct": 1.0,
                    "undispellable": is_undispellable,
                }
            )

        if _REFLECT_SHIELD_RE.search(cl_s):
            m_rf = _REFLECT_PCT_RE.search(cl_s)
            rf_pct = min(0.45, max(0.10, float(m_rf.group(1)) / 100.0)) if m_rf else 0.20
            rf_tgt = "ally_hp" if any(t in cl_s for t in ("友方", "己方", "队友")) and "自身" not in cl_s else "self"
            effects.append(
                {
                    "kind": "reflect_shield",
                    "category": "stat",
                    "target": rf_tgt,
                    "prob": prob if ("概率" in cl_s or "几率" in cl_s) else 1.0,
                    "rounds": rounds,
                    "pct": rf_pct,
                    "undispellable": is_undispellable,
                }
            )

        m_hu = _HEAL_UP_PCT_RE.search(cl_s)
        if m_hu or "治疗效果提升" in cl_s or "受疗提升" in cl_s:
            hu_pct = (
                min(0.60, max(0.05, float(m_hu.group(1) or m_hu.group(2)) / 100.0))
                if m_hu
                else 0.20
            )
            hu_target = (
                "ally_hp"
                if any(t in cl_s for t in ("友方", "己方", "队友")) and "自身" not in cl_s
                else "self"
            )
            effects.append(
                {
                    "kind": "heal_up",
                    "category": "stat",
                    "target": hu_target,
                    "prob": 1.0 if "概率" not in cl_s else prob,
                    "rounds": rounds,
                    "pct": hu_pct,
                    "undispellable": is_undispellable,
                }
            )

    return effects


def _parse_cond_effects(effect_dec: str) -> list[dict[str, Any]]:
    """Parse conditional damage/crit passives (low HP, orienta counter, status synergy)."""
    raw = str(effect_dec or "").strip()
    main_clause = _main_effect_clause(raw)
    if not main_clause:
        return []

    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main_clause):
        cl_s = cl.strip()
        if not cl_s:
            continue
        for m in _LOW_HP_DMG_RE.finditer(cl_s):
            dmg_v = m.group(2) or m.group(3)
            out.append({
                "type": "low_hp_dmg",
                "hp_lt": min(0.95, max(0.05, float(m.group(1)) / 100.0)),
                "dmg_bonus": min(1.0, max(0.05, float(dmg_v) / 100.0)) if not m.group(3) else 0.15,
            })
        for m in _HIGH_HP_DMG_RE.finditer(cl_s):
            out.append({
                "type": "high_hp_dmg",
                "hp_gt": min(0.95, max(0.10, float(m.group(1)) / 100.0)),
                "dmg_bonus": min(1.0, max(0.05, float(m.group(2)) / 100.0)),
            })
        for m in _HIGH_HP_SCALE_RE.finditer(cl_s):
            out.append({
                "type": "high_hp_dmg",
                "hp_gt": 0.50,
                "dmg_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _BUFF_COUNT_DMG_RE.finditer(cl_s):
            out.append({
                "type": "buff_count_dmg",
                "dmg_bonus": min(0.25, max(0.02, float(m.group(1)) / 100.0)),
            })
        for m in _HIGH_HP_CRIT_RE.finditer(cl_s):
            out.append({
                "type": "high_hp_crit",
                "hp_gt": min(0.95, max(0.10, float(m.group(1)) / 100.0)),
                "crit_bonus": min(1.0, max(0.05, float(m.group(2)) / 100.0)),
            })
        for m in _SLOWER_DMG_RE.finditer(cl_s):
            out.append({
                "type": "slower_dmg",
                "dmg_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _DEBUFF_COUNT_DMG_RE.finditer(cl_s):
            out.append({
                "type": "debuff_count_dmg",
                "dmg_bonus": min(0.25, max(0.02, float(m.group(1)) / 100.0)),
            })
        for m in _STATUS_GUARANTEED_CRIT_RE.finditer(cl_s):
            sk = _STATUS_NAME_MAP.get(m.group(1), "any_debuff")
            out.append({
                "type": "status_crit",
                "status_kind": sk,
                "crit_bonus": 1.0,
            })
        for m in _ORIENTA_DMG_RE.finditer(cl_s):
            ori = _ORIENTA_NAMES.get(m.group(1))
            if ori:
                out.append({
                    "type": "orienta_dmg",
                    "orienta": ori,
                    "dmg_bonus": min(1.0, max(0.05, float(m.group(2)) / 100.0)),
                })
        for m in _STATUS_CRIT_RE.finditer(cl_s):
            sk = _STATUS_NAME_MAP.get(m.group(1), "any_debuff")
            out.append({
                "type": "status_crit",
                "status_kind": sk,
                "crit_bonus": min(1.0, max(0.05, float(m.group(2)) / 100.0)),
            })
        for m in _STATUS_DMG_RE.finditer(cl_s):
            sk = _STATUS_NAME_MAP.get(m.group(1), "any_debuff")
            out.append({
                "type": "status_dmg",
                "status_kind": sk,
                "dmg_bonus": min(1.0, max(0.05, float(m.group(2)) / 100.0)),
            })
        for m in _DEBUFF_CRIT_RE.finditer(cl_s):
            out.append({
                "type": "status_crit",
                "status_kind": "any_debuff",
                "crit_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _DEBUFF_DMG_RE.finditer(cl_s):
            out.append({
                "type": "status_dmg",
                "status_kind": "any_debuff",
                "dmg_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _ANY_DOT_CRIT_RE.finditer(cl_s):
            out.append({
                "type": "status_crit",
                "status_kind": "any_dot",
                "crit_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _ANY_DOT_DMG_RE.finditer(cl_s):
            out.append({
                "type": "status_dmg",
                "status_kind": "any_dot",
                "dmg_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _CTRL_DMG_RE.finditer(cl_s):
            out.append({
                "type": "ctrl_dmg",
                "dmg_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
        for m in _CTRL_CRIT_RE.finditer(cl_s):
            out.append({
                "type": "ctrl_crit",
                "crit_bonus": min(1.0, max(0.05, float(m.group(1)) / 100.0)),
            })
    return out


def _parse_death_effects(effect_dec: str) -> list[dict[str, Any]]:
    """Parse death-trigger (亡语) effects from ``effect_dec`` (ignoring pure revive clauses)."""
    raw = str(effect_dec or "").strip()
    main_clause = _main_effect_clause(raw)
    if not main_clause or not _DEATH_CLAUSE_RE.search(main_clause):
        return []
    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main_clause):
        cl_s = cl.strip()
        if not cl_s or not _DEATH_CLAUSE_RE.search(cl_s) or "复活" in cl_s:
            continue
        m_pct = _PCT_ANY_RE.search(cl_s)
        pct = min(3.0, max(0.05, float(m_pct.group(1)) / 100.0)) if m_pct else 0.30
        if "回复" in cl_s or "恢复" in cl_s or "治疗" in cl_s:
            out.append({"kind": "death_heal", "pct": pct, "by_atk": ("攻击" in cl_s)})
        if "护盾" in cl_s:
            out.append({"kind": "death_shield", "pct": pct, "by_atk": ("攻击" in cl_s)})
        if "造成" in cl_s and "伤害" in cl_s:
            out.append({"kind": "death_dmg", "pct": pct})
        if ("提升" in cl_s or "增加" in cl_s) and "攻击" in cl_s:
            out.append({"kind": "death_atk_up", "pct": min(0.50, pct)})
    return out


def _parse_opening_auras(effect_dec: str, skill_id: int = 0) -> list[dict[str, Any]]:
    """Parse bout-1 opening aura passives (开局 / 战斗开始) from ``passiveSkillConfig.effect_dec``."""
    raw = str(effect_dec or "").strip()
    main_clause = _main_effect_clause(raw)
    if not main_clause or not _OPENING_AURA_RE.search(main_clause):
        return []

    main_undispellable = ("该效果无法驱散" in main_clause or "该效果不可驱散" in main_clause)
    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main_clause):
        cl_s = cl.strip()
        if not cl_s or not _OPENING_AURA_RE.search(cl_s):
            continue
        is_undispellable = main_undispellable or ("无法驱散" in cl_s or "不可驱散" in cl_s)
        m_rnd = _ROUNDS_RE.search(cl_s)
        m_pre = re.search(r"战斗前\s*(\d+)\s*回合", cl_s)
        if m_rnd:
            rounds = max(1, int(m_rnd.group(1)))
        elif m_pre:
            rounds = max(1, int(m_pre.group(1)))
        elif "持续到战斗结束" in cl_s or "整场" in cl_s:
            rounds = 99
        else:
            rounds = 2

        if "敌方前排" in cl_s:
            scope = "front_row_enemies"
        elif "敌方后排" in cl_s:
            scope = "back_row_enemies"
        elif "敌方" in cl_s or "敌人" in cl_s:
            scope = "enemies"
        elif "同阵营" in cl_s:
            scope = "same_camp"
        elif "友方前排" in cl_s or "己方前排" in cl_s:
            scope = "front_row_allies"
        elif "友方后排" in cl_s or "己方后排" in cl_s:
            scope = "back_row_allies"
        elif any(tok in cl_s for tok in ("友方", "己方", "队友")):
            if "攻击最高" in cl_s:
                scope = "highest_atk_ally"
            elif "生命最低" in cl_s or "血量最低" in cl_s:
                scope = "lowest_hp_ally"
            else:
                scope = "allies"
        else:
            scope = "self"

        m_ah = _ANTI_HEAL_PCT_RE.search(cl_s)
        if m_ah or (("禁疗" in cl_s or "重伤" in cl_s) and "降低" in cl_s):
            ah_pct = min(0.80, max(0.05, float(m_ah.group(1) or m_ah.group(2)) / 100.0)) if m_ah else 0.30
            out.append({"skill_id": skill_id, "kind": "anti_heal", "category": "stat", "scope": scope, "rounds": rounds, "pct": ah_pct, "undispellable": is_undispellable})

        m_hu = _HEAL_UP_PCT_RE.search(cl_s)
        if m_hu:
            hu_pct = min(0.60, max(0.05, float(m_hu.group(1) or m_hu.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "heal_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": hu_pct, "undispellable": is_undispellable})

        if scope in ("enemies", "front_row_enemies", "back_row_enemies"):
            for tokens, dkind in (("灼烧", "burn"), ("点燃", "burn"), ("流血", "bleed"), ("中毒", "poison"), ("诅咒", "curse")):
                if tokens in cl_s and "免疫" not in cl_s:
                    out.append({"skill_id": skill_id, "kind": dkind, "category": "dot", "scope": scope, "rounds": rounds, "pct": 0.15, "undispellable": is_undispellable})
            if "伤害减免" in cl_s and ("降低" in cl_s or "减少" in cl_s):
                m_rd = _PCT_ANY_RE.search(cl_s)
                out.append({"skill_id": skill_id, "kind": "vuln", "category": "stat", "scope": scope, "rounds": rounds, "pct": min(0.40, max(0.05, float(m_rd.group(1)) / 100.0)) if m_rd else 0.20, "undispellable": is_undispellable})

        m_atk = _ATK_UP_PCT_RE.search(cl_s)
        if m_atk:
            atk_pct = min(0.40, max(0.05, float(m_atk.group(1) or m_atk.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "atk_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": atk_pct, "undispellable": is_undispellable})
        else:
            m_all_dmg = _ALL_DMG_UP_PCT_RE.search(cl_s)
            if m_all_dmg:
                dmg_pct = min(0.35, max(0.05, float(m_all_dmg.group(1)) / 100.0))
                out.append({"skill_id": skill_id, "kind": "atk_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": dmg_pct, "undispellable": is_undispellable})

        m_dr = _DR_UP_PCT_RE.search(cl_s)
        if m_dr:
            dr_pct = min(0.35, max(0.05, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "dr_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": dr_pct, "undispellable": is_undispellable})

        m_def = _DEF_UP_PCT_RE.search(cl_s)
        if m_def:
            def_pct = min(0.45, max(0.05, float(m_def.group(1) or m_def.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "def_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": def_pct, "undispellable": is_undispellable})

        m_spd = _SPD_UP_PCT_RE.search(cl_s)
        if m_spd:
            spd_pct = min(0.40, max(0.05, float(m_spd.group(1) or m_spd.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "spd_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": spd_pct, "undispellable": is_undispellable})

        m_spd_dn = _SPD_DOWN_PCT_RE.search(cl_s)
        if m_spd_dn:
            spd_dn_pct = min(0.40, max(0.05, float(m_spd_dn.group(1) or m_spd_dn.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "spd_down", "category": "stat", "scope": scope, "rounds": rounds, "pct": spd_dn_pct, "undispellable": is_undispellable})

        m_dg_up = _DODGE_UP_PCT_RE.search(cl_s)
        if m_dg_up:
            dg_pct = min(0.45, max(0.05, float(m_dg_up.group(1) or m_dg_up.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "dodge_up", "category": "stat", "scope": scope, "rounds": rounds, "pct": dg_pct, "undispellable": is_undispellable})

        m_atk_dn = _ATK_DOWN_PCT_RE.search(cl_s)
        if m_atk_dn:
            ad_pct = min(0.35, max(0.05, float(m_atk_dn.group(1) or m_atk_dn.group(2)) / 100.0))
            out.append({"skill_id": skill_id, "kind": "atk_down", "category": "stat", "scope": "self" if scope == "self" else scope, "rounds": rounds, "pct": ad_pct, "undispellable": is_undispellable})

    return out


def _parse_combo_spec(dec: str) -> tuple[float, int]:
    """Parse (combo_prob, combo_max) from a skill/passive description mentioning 连击."""
    if "连击" not in (dec or ""):
        return 0.0, 1
    m_prob = _COMBO_PROB_RE.search(dec)
    prob = min(0.85, max(0.10, float(m_prob.group(1)) / 100.0)) if m_prob else 0.35
    m_max = _COMBO_MAX_RE.search(dec)
    c_max = 1
    if m_max:
        tok = m_max.group(1)
        c_max = _CN_NUM.get(tok, int(tok) if tok.isdigit() else 1)
    return prob, max(1, min(3, c_max))


def _parse_ally_death_effects(effect_dec: str) -> list[dict[str, Any]]:
    """Parse teammate-death / any-death revenge buffs (e.g. 后土 祖巫之力, 队友阵亡复仇)."""
    raw = str(effect_dec or "").strip()
    main_clause = _main_effect_clause(raw)
    if not main_clause or not _ALLY_DEATH_RE.search(main_clause):
        return []
    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main_clause):
        cl_s = cl.strip()
        if not cl_s or not _ALLY_DEATH_RE.search(cl_s) or "复活" in cl_s:
            continue
        scope = "any" if any(tok in cl_s for tok in ("双方", "任意", "场上")) else "ally"
        m_pct = _PCT_ANY_RE.search(cl_s)
        pct = min(0.40, max(0.05, float(m_pct.group(1)) / 100.0)) if m_pct else 0.12
        m_stack = re.search(r"最多可?叠加\s*(\d+)\s*层", cl_s)
        max_stacks = min(8, max(1, int(m_stack.group(1)))) if m_stack else 4
        rounds = 99 if ("持续到战斗结束" in cl_s or "持续至战斗结束" in cl_s or "永久" in cl_s) else 3
        added = False
        if any(tok in cl_s for tok in ("攻击", "伤害加成", "伤害提升", "复仇", "祖巫", "死神")):
            out.append({"scope": scope, "kind": "atk_up", "pct": pct, "rounds": rounds, "max_stacks": max_stacks, "rage": 15})
            added = True
        if "暴击" in cl_s:
            out.append({"scope": scope, "kind": "crit_up", "pct": pct, "rounds": rounds, "max_stacks": max_stacks, "rage": 10})
            added = True
        if "免伤" in cl_s or "防御" in cl_s:
            out.append({"scope": scope, "kind": "dr_up", "pct": min(0.25, pct), "rounds": rounds, "max_stacks": max_stacks, "rage": 0})
            added = True
        if not added and "怒气" in cl_s:
            out.append({"scope": scope, "kind": "atk_up", "pct": 0.08, "rounds": rounds, "max_stacks": max_stacks, "rage": 25})
    return out


def _iter_unit_passive_ids(
    cid: int,
    star: int,
    partner_cfg: dict[str, Any],
    extra_passive_ids: list[int] | None = None,
) -> list[int]:
    """Return ordered active passive IDs for partner ``cid`` at ``star`` plus any equipped talent/car/poten passives."""
    p_row = partner_cfg.get(str(int(cid)), {}) or {}
    skill_group = p_row.get("skill_group") or {}

    def _order(item: tuple[str, Any]) -> tuple[int, str]:
        return (int(item[0]) if str(item[0]).isdigit() else 999, str(item[0]))

    chosen_ids: list[int] = []
    for _gk, tiers in sorted(skill_group.items(), key=_order):
        if not isinstance(tiers, dict):
            continue
        chosen_id: int | None = None
        for lv_key, sid in sorted(tiers.items(), key=_order):
            unlock_break = int(lv_key) if str(lv_key).lstrip("-").isdigit() else 0
            if star >= unlock_break:
                chosen_id = int(sid)
        if chosen_id is not None:
            chosen_ids.append(chosen_id)
    if extra_passive_ids:
        for eid in extra_passive_ids:
            try:
                iv = int(eid)
                if iv > 0 and iv not in chosen_ids:
                    chosen_ids.append(iv)
            except (TypeError, ValueError):
                pass
    return chosen_ids


def _extract_unit_passives(
    cid: int,
    star: int,
    partner_cfg: dict[str, Any],
    passive_cfg: dict[str, Any],
    extra_passive_ids: list[int] | None = None,
) -> tuple[dict[str, float], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Extract special passive triggers, conditional bonuses, death triggers, ally-death revenge, and opening auras."""
    out = {
        "revive_pct": 0.0,
        "reflect_pct": 0.0,
        "lifesteal_pct": 0.0,
        "kill_heal_pct": 0.0,
        "counter_pct": 0.0,
        "immune_ctrl": 0.0,
        "kill_chase": 0.0,
        "kill_chase_max": 1.0,
        "death_lock_max": 0.0,
        "rage_burst_crit": 0.0,
        "combo_prob": 0.0,
        "combo_max": 1.0,
    }
    conds: list[dict[str, Any]] = []
    deaths: list[dict[str, Any]] = []
    ally_deaths: list[dict[str, Any]] = []
    auras: list[dict[str, Any]] = []

    for chosen_id in _iter_unit_passive_ids(cid, star, partner_cfg, extra_passive_ids):
        psc = passive_cfg.get(str(chosen_id))
        if not isinstance(psc, dict):
            continue
        dec = str(psc.get("effect_dec", "") or "")
        name = str(psc.get("name", "") or "")
        if ("涅槃" in name or "复活" in dec) and "禁止复活" not in dec:
            m_rev = _REVIVE_PCT_RE.search(dec)
            pct = float(m_rev.group(1)) / 100.0 if m_rev else 0.25
            out["revive_pct"] = max(out["revive_pct"], min(0.50, max(0.05, pct)))
        if _DEATH_LOCK_RE.search(dec) or "不屈" in name or "免死" in name:
            out["death_lock_max"] = max(out["death_lock_max"], 1.0)
        if "反伤" in dec or "反弹" in dec:
            m_ref = _REFLECT_PCT_RE.search(dec)
            pct = float(m_ref.group(1)) / 100.0 if m_ref else 0.20
            out["reflect_pct"] = max(out["reflect_pct"], min(0.40, max(0.05, pct)))
        if "吸血" in dec or ("造成伤害" in dec and "回复" in dec and "自身" in dec) or ("以伤害的" in dec and "恢复" in dec):
            m_ls = _LIFESTEAL_PCT_RE.search(dec)
            ls_p = min(0.45, max(0.10, float(m_ls.group(1)) / 100.0)) if m_ls else 0.15
            out["lifesteal_pct"] = max(out["lifesteal_pct"], ls_p)
        if "击杀" in dec and ("回复" in dec or "恢复" in dec):
            m_kh = _REVIVE_PCT_RE.search(dec)
            kh_p = min(0.40, max(0.10, float(m_kh.group(1)) / 100.0)) if m_kh else 0.15
            out["kill_heal_pct"] = max(out["kill_heal_pct"], kh_p)
        if "反击" in dec and "提高反击伤害" not in dec:
            out["counter_pct"] = max(out["counter_pct"], 1.0)
        if any(tok in dec for tok in ("免疫控制", "免疫冰冻", "免疫沉默", "免疫眩晕", "免疫嘲讽")):
            out["immune_ctrl"] = 1.0
        if "追击" in dec or "连斩" in dec or ("击杀" in dec and ("追击" in name or "连斩" in name)):
            out["kill_chase"] = 1.0
            m_kcm = _KILL_CHASE_MAX_RE.search(dec)
            if m_kcm:
                tok = m_kcm.group(1)
                c_lim = _CN_NUM.get(tok, int(tok) if tok.isdigit() else 1)
                out["kill_chase_max"] = max(out["kill_chase_max"], float(min(2, max(1, c_lim))))
        if _RAGE_BURST_RE.search(dec):
            m_rb = _CRIT_UP_PCT_RE.search(dec)
            rb_pct = min(0.35, max(0.05, float(m_rb.group(1) or m_rb.group(2)) / 100.0)) if m_rb else 0.15
            out["rage_burst_crit"] = max(out["rage_burst_crit"], rb_pct)
        c_prob, c_max = _parse_combo_spec(dec)
        if c_prob > 0.0:
            out["combo_prob"] = max(out["combo_prob"], c_prob)
            out["combo_max"] = max(out["combo_max"], float(c_max))
        conds.extend(_parse_cond_effects(dec))
        deaths.extend(_parse_death_effects(dec))
        ally_deaths.extend(_parse_ally_death_effects(dec))
        auras.extend(_parse_opening_auras(dec, skill_id=int(chosen_id)))
    return out, conds, deaths, ally_deaths, auras


def _parse_turn_start_passives(effect_dec: str, skill_id: int = 0) -> list[dict[str, Any]]:
    """Parse per-turn-start passive triggers (每回合开始时 / 回合开始时)."""
    raw = str(effect_dec or "").strip()
    main = _main_effect_clause(raw)
    if not main or "回合开始时" not in main:
        return []
    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main):
        cl_s = cl.strip()
        if not cl_s:
            continue
        if "回合开始时" not in cl_s and not out:
            continue
        if ("回复" in cl_s or "恢复" in cl_s) and any(t in cl_s for t in ("己方", "友方", "我方", "队友")):
            m_prob = _PROB_RE.search(cl_s)
            prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 1.0
            m_p = _PCT_ANY_RE.search(cl_s[m_prob.end():] if m_prob else cl_s)
            pct = min(1.5, max(0.03, float(m_p.group(1)) / 100.0)) if m_p else 0.40
            heal_all = "全体" in cl_s
            out.append({"skill_id": skill_id, "action": "heal_all_allies" if heal_all else "heal_lowest_ally", "pct": pct, "prob": prob})
        elif "移除" in cl_s and "负面" in cl_s and any(t in cl_s for t in ("队友", "友方", "己方")):
            out.append({"skill_id": skill_id, "action": "cleanse_random_ally"})
        elif "反伤护盾" in cl_s and any(t in cl_s for t in ("队友", "友方", "己方")):
            m_rf = _REFLECT_PCT_RE.search(cl_s)
            rf_p = min(0.40, max(0.10, float(m_rf.group(1)) / 100.0)) if m_rf else 0.15
            out.append({"skill_id": skill_id, "action": "buff_lowest_ally", "kind": "reflect_shield", "pct": rf_p, "rounds": 1})
        elif any(t in cl_s for t in ("队友", "友方", "己方")) and ("受到的伤害降低" in cl_s or "免伤" in cl_s):
            m_dr = _DR_UP_PCT_RE.search(cl_s)
            dr_p = min(0.35, max(0.05, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0)) if m_dr else 0.20
            out.append({"skill_id": skill_id, "action": "buff_lowest_ally", "kind": "dr_up", "pct": dr_p, "rounds": 1})
        elif any(t in cl_s for t in ("队友", "友方", "己方")) and "攻击" in cl_s and ("提升" in cl_s or "提高" in cl_s):
            m_atk = _ATK_UP_PCT_RE.search(cl_s)
            atk_p = min(0.35, max(0.05, float(m_atk.group(1) or m_atk.group(2)) / 100.0)) if m_atk else 0.10
            out.append({"skill_id": skill_id, "action": "buff_random_ally", "kind": "atk_up", "pct": atk_p, "rounds": 1})
        elif "敌方" in cl_s and ("攻击力降低" in cl_s or "降低" in cl_s and "攻击" in cl_s):
            m_ad = _ATK_DOWN_PCT_RE.search(cl_s)
            ad_p = min(0.35, max(0.05, float(m_ad.group(1) or m_ad.group(2)) / 100.0)) if m_ad else 0.10
            out.append({"skill_id": skill_id, "action": "debuff_random_enemy", "kind": "atk_down", "category": "stat", "rounds": 1, "pct": ad_p, "stacks": 1})
        elif any(tok in cl_s for tok in ("灼烧", "点燃", "流血", "中毒", "诅咒", "灵印", "神印", "易伤")):
            m_prob = _PROB_RE.search(cl_s)
            prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 1.0
            m_rnd = _ROUNDS_RE.search(cl_s)
            rnds = max(1, int(m_rnd.group(1))) if m_rnd else 2
            m_st = re.search(r"(\d+)\s*[~～-]\s*(\d+)\s*层", cl_s)
            stacks = int(m_st.group(2)) if m_st else 1
            kind = "burn"
            cat = "dot"
            pct = 0.15
            if "流血" in cl_s:
                kind = "bleed"
            elif "中毒" in cl_s:
                kind = "poison"
            elif "诅咒" in cl_s:
                kind, pct = "curse", 0.30
            elif "易伤" in cl_s:
                kind, cat, pct = "vuln", "stat", 0.15
            elif "灵印" in cl_s or "神印" in cl_s:
                kind, cat, pct = "mark", "stat", 0.08
            out.append({"skill_id": skill_id, "action": "debuff_random_enemy", "kind": kind, "category": cat, "rounds": rnds, "pct": pct, "stacks": min(3, stacks), "prob": prob})
        elif "生命值低于" in cl_s and "免伤" in cl_s:
            m_hp = re.search(r"生命值?低于\s*(\d+(?:\.\d+)?)%", cl_s)
            m_dr = _DR_UP_PCT_RE.search(cl_s)
            hp_lt = min(0.90, max(0.10, float(m_hp.group(1)) / 100.0)) if m_hp else 0.50
            dr_p = min(0.35, max(0.05, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0)) if m_dr else 0.25
            out.append({"skill_id": skill_id, "action": "low_hp_self_dr", "hp_lt": hp_lt, "pct": dr_p, "rounds": 1})
        elif "随机获得" in cl_s and ("抗暴" in cl_s or "伤害降低" in cl_s):
            m_dr = _DR_UP_PCT_RE.search(cl_s)
            m_ac = _ANTI_CRIT_UP_PCT_RE.search(cl_s)
            dr_p = min(0.25, max(0.05, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0)) if m_dr else 0.10
            ac_p = min(0.35, max(0.05, float(m_ac.group(1) or m_ac.group(2)) / 100.0)) if m_ac else 0.15
            out.append({"skill_id": skill_id, "action": "self_random_def_buff", "dr_pct": dr_p, "ac_pct": ac_p, "rounds": 1})
        elif "流沙之力" in cl_s or ("自身" in cl_s and ("攻击" in cl_s or "暴击" in cl_s)):
            m_prob = _PROB_RE.search(cl_s)
            prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 1.0
            m_atk = _ATK_UP_PCT_RE.search(cl_s)
            atk_p = min(0.30, max(0.02, float(m_atk.group(1) or m_atk.group(2)) / 100.0)) if m_atk else 0.10
            out.append({"skill_id": skill_id, "action": "self_buff", "kind": "atk_up", "pct": atk_p, "rounds": 2, "prob": prob})
            m_cr = _CRIT_UP_PCT_RE.search(cl_s)
            if m_cr:
                cr_p = min(0.30, max(0.05, float(m_cr.group(1) or m_cr.group(2)) / 100.0))
                out.append({"skill_id": skill_id, "action": "self_buff", "kind": "crit_up", "pct": cr_p, "rounds": 2, "prob": prob})
    return out


def _parse_on_hit_passives(effect_dec: str) -> list[dict[str, Any]]:
    """Parse reactive on-hit passives (受到攻击时对攻击者附加状态 / 自身叠加免伤)."""
    raw = str(effect_dec or "").strip()
    main = _main_effect_clause(raw)
    if not main or not re.search(r"受到(?:直接)?攻击时", main):
        return []
    out: list[dict[str, Any]] = []
    for cl in re.split(r"[；;。]", main):
        cl_s = cl.strip()
        if not cl_s:
            continue
        m_prob = _PROB_RE.search(cl_s)
        prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.80
        m_rnd = _ROUNDS_RE.search(cl_s)
        rnds = max(1, int(m_rnd.group(1))) if m_rnd else 2
        if "对攻击者" in cl_s or "为攻击者" in cl_s:
            if "诅咒" in cl_s:
                out.append({"action": "debuff_attacker", "kind": "curse", "category": "dot", "pct": 0.25, "rounds": rnds, "prob": prob})
            elif "烈焰" in cl_s or "灼烧" in cl_s or "点燃" in cl_s:
                out.append({"action": "debuff_attacker", "kind": "burn", "category": "dot", "pct": 0.15, "rounds": rnds, "prob": prob})
            elif "流血" in cl_s:
                out.append({"action": "debuff_attacker", "kind": "bleed", "category": "dot", "pct": 0.15, "rounds": rnds, "prob": prob})
            elif "中毒" in cl_s:
                out.append({"action": "debuff_attacker", "kind": "poison", "category": "dot", "pct": 0.15, "rounds": rnds, "prob": prob})
            elif "灵印" in cl_s or "虚无" in cl_s or "印记" in cl_s or "附加" in cl_s or "【" in cl_s:
                out.append({"action": "debuff_attacker", "kind": "mark", "category": "stat", "pct": 0.08, "rounds": rnds, "prob": prob})
        m_dr = _DR_UP_PCT_RE.search(cl_s)
        if m_dr and "自身" in cl_s:
            dr_p = min(0.25, max(0.05, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0))
            out.append({"action": "self_dr_stack", "kind": "dr_up", "pct": dr_p, "rounds": rnds, "prob": 1.0})
        if ("回复" in cl_s or "恢复" in cl_s) and ("生命" in cl_s or "伤害量" in cl_s):
            m_p = _PCT_ANY_RE.search(cl_s[m_prob.end():] if m_prob else cl_s)
            hp_p = min(0.25, max(0.02, float(m_p.group(1)) / 100.0)) if m_p else 0.04
            out.append({"action": "self_heal_max_hp", "pct": hp_p, "prob": prob})
    return out


def _parse_basic_atk_override(effect_dec: str) -> dict[str, Any]:
    """Parse passive upgrades to basic attacks (普通攻击 / 普攻变为...)."""
    raw = str(effect_dec or "").strip()
    main = _main_effect_clause(raw)
    if not main or ("普通攻击" not in main and "普攻" not in main) or "普通攻击无法触发" in main:
        return {}
    ov: dict[str, Any] = {}
    m_mul = re.search(r"造成\s*(\d+(?:\.\d+)?)%伤害", main)
    if m_mul:
        ov["dmg_mul"] = min(2.5, max(1.0, float(m_mul.group(1)) / 100.0))
    else:
        m_up = re.search(r"普通攻击的?伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%", main)
        if m_up:
            ov["dmg_mul"] = min(2.0, 1.0 + float(m_up.group(1)) / 100.0)
    m_proc_dmg = re.search(r"普通攻击有\s*(\d+(?:\.\d+)?)%\s*概率使本次伤害(?:提升|提高)\s*(\d+(?:\.\d+)?)%", main)
    if m_proc_dmg:
        ov["proc_dmg_prob"] = min(1.0, float(m_proc_dmg.group(1)) / 100.0)
        ov["proc_dmg_bonus"] = min(2.0, float(m_proc_dmg.group(2)) / 100.0)
    m_self_heal = re.search(r"普通攻击有\s*(\d+(?:\.\d+)?)%\s*概率(?:恢复|回复)自身生命上限\s*(\d+(?:\.\d+)?)%", main)
    if m_self_heal:
        ov["self_heal_prob"] = min(1.0, float(m_self_heal.group(1)) / 100.0)
        ov["self_heal_max_hp_pct"] = min(0.35, max(0.03, float(m_self_heal.group(2)) / 100.0))
    if "流沙之力" in main or "【人气】" in main:
        m_p = _PROB_RE.search(main)
        ov["self_stack_prob"] = min(1.0, float(m_p.group(1)) / 100.0) if m_p else 0.80
    if "直线一列" in main or "一列" in main:
        ov["target_mode"] = "line"
        ov["max_targets"] = 3
    if "必定命中" in main:
        ov["guaranteed_hit"] = True
    if ("回复" in main or "恢复" in main) and any(t in main for t in ("己方", "友方", "队友")):
        m_h = _PCT_ANY_RE.search(main)
        ov["ally_heal_mul"] = min(1.2, max(0.15, float(m_h.group(1)) / 100.0)) if m_h else 0.50
    sts = _parse_skill_statuses(main)
    enemy_sts = [s for s in sts if s.get("target") == "enemy"]
    if enemy_sts:
        ov["status_effects"] = enemy_sts
    extras = _parse_skill_combat_extras(main)
    if extras.get("hp_pct_dmg", 0.0) > 0.0:
        ov["hp_pct_dmg"] = extras["hp_pct_dmg"]
        ov["hp_pct_mode"] = extras["hp_pct_mode"]
    return ov


def _extract_unit_extended_passives(
    cid: int,
    star: int,
    partner_cfg: dict[str, Any],
    passive_cfg: dict[str, Any],
    extra_passive_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Extract R20/R21 extended passive hooks (turn-start, on-hit, basic-atk, talent 3018*, car 3019*, god-beast augments)."""
    ext: dict[str, Any] = {
        "turn_start_passives": [],
        "on_hit_passives": [],
        "basic_atk_override": {},
        "extra_strike_prob": 0.0,
        "extra_strike_mul": 0.0,
        "splash_targets": 0,
        "splash_mul": 0.0,
        "single_hit_cap_pct": 0.0,
        "ctrl_negate_atk_up": 0.0,
        "passive_crit_dmg": 0.0,
        "alive_foe_crit_dmg": 0.0,
        "block_heal_pct": 0.0,
        "on_cast_ally_shield_pct": 0.0,
        "on_attack_hp_pct": 0.0,
        "prefer_orienta": 0,
        "prefer_status": "",
        "active_skill_bonus_statuses": [],
        "passive_dodge_up": 0.0,
        "passive_heal_up": 0.0,
        "passive_dmg_up": 0.0,
        "passive_dr_up": 0.0,
        "passive_ignore_def": 0.0,
        "when_ctrl_dr": 0.0,
        "turn_end_regen_pct": 0.0,
        "on_cursed_enemy_act_heal_pct": 0.0,
        "on_skill_cast_passives": [],
        "on_attack_passives": [],
        "on_healed_boost_prob": 0.0,
        "on_healed_boost_pct": 0.0,
        "reflect_spd_down_pct": 0.0,
        "ally_dmg_aura_pct": 0.0,
    }

    for chosen_id in _iter_unit_passive_ids(cid, star, partner_cfg, extra_passive_ids):
        psc = passive_cfg.get(str(chosen_id))
        if not isinstance(psc, dict):
            continue
        dec = str(psc.get("effect_dec", "") or "")
        main = _main_effect_clause(dec)
        if not main or main == "0":
            continue

        ext["turn_start_passives"].extend(_parse_turn_start_passives(main, skill_id=int(chosen_id)))
        ext["on_hit_passives"].extend(_parse_on_hit_passives(main))
        bov = _parse_basic_atk_override(main)
        if bov:
            ext["basic_atk_override"].update(bov)

        m_es = _EXTRA_STRIKE_PASSIVE_RE.search(main)
        if m_es:
            ep = min(1.0, max(0.10, float(m_es.group(1)) / 100.0)) if m_es.group(1) else 1.0
            em = min(1.8, max(0.40, float(m_es.group(2)) / 100.0))
            ext["extra_strike_prob"] = max(ext["extra_strike_prob"], ep)
            ext["extra_strike_mul"] = max(ext["extra_strike_mul"], em)
        elif "对额外一个目标" in main and "追加" in main:
            m_p = _PROB_RE.search(main)
            ep = min(1.0, float(m_p.group(1)) / 100.0) if m_p else 0.80
            ext["splash_targets"] = max(ext["splash_targets"], 1)
            ext["splash_mul"] = max(ext["splash_mul"], 0.75 * ep)

        m_sp = _SPLASH_EXTRA_RE.search(main)
        if m_sp:
            ext["splash_targets"] = max(ext["splash_targets"], min(3, int(m_sp.group(1))))
            ext["splash_mul"] = max(ext["splash_mul"], min(1.0, max(0.20, float(m_sp.group(2)) / 100.0)))

        m_cap = _SINGLE_HIT_CAP_RE.search(main)
        if m_cap:
            cap_p = min(0.60, max(0.15, float(m_cap.group(1)) / 100.0))
            ext["single_hit_cap_pct"] = cap_p if ext["single_hit_cap_pct"] <= 0.0 else min(ext["single_hit_cap_pct"], cap_p)

        if "受到控制" in main and "抵消" in main:
            m_atk = _ATK_UP_PCT_RE.search(main)
            ext["ctrl_negate_atk_up"] = max(
                ext["ctrl_negate_atk_up"],
                min(0.30, max(0.05, float(m_atk.group(1) or m_atk.group(2)) / 100.0)) if m_atk else 0.10,
            )

        if "受到控制状态影响时" in main and "伤害降低" in main:
            m_cdr = _DR_UP_PCT_RE.search(main)
            if m_cdr:
                ext["when_ctrl_dr"] = max(ext["when_ctrl_dr"], min(0.35, float(m_cdr.group(1) or m_cdr.group(2) or m_cdr.group(3)) / 100.0))

        m_af = _ALIVE_FOE_CDMG_RE.search(main)
        if m_af:
            ext["alive_foe_crit_dmg"] = max(ext["alive_foe_crit_dmg"], min(0.20, max(0.03, float(m_af.group(1)) / 100.0)))
        else:
            m_cd = _CRIT_DMG_UP_PCT_RE.search(main)
            if m_cd and "敌方" not in main and "目标" not in main:
                ext["passive_crit_dmg"] = max(ext["passive_crit_dmg"], min(0.80, max(0.02, float(m_cd.group(1) or m_cd.group(2)) / 100.0)))

        m_bh = _BLOCK_HEAL_RE.search(main)
        if m_bh:
            ext["block_heal_pct"] = max(ext["block_heal_pct"], min(0.20, max(0.03, float(m_bh.group(1)) / 100.0)))

        if "释放" in main and "护盾" in main and any(t in main for t in ("己方", "友方", "队友")):
            m_sh = _PCT_ANY_RE.search(main)
            ext["on_cast_ally_shield_pct"] = max(
                ext["on_cast_ally_shield_pct"],
                min(1.80, max(0.30, float(m_sh.group(1)) / 100.0)) if m_sh else 1.0,
            )

        if "每次攻击" in main and "当前生命" in main:
            m_hp = _HP_PCT_DMG_RE.search(main)
            if m_hp:
                ext["on_attack_hp_pct"] = max(ext["on_attack_hp_pct"], min(0.20, max(0.03, float(m_hp.group(2)) / 100.0)))

        if "每次攻击" in main and "无视" in main and "防御" in main:
            m_ig = _IGNORE_DEF_RE.search(main)
            if m_ig and m_ig.group(1):
                ext["passive_ignore_def"] = max(ext["passive_ignore_def"], min(0.35, float(m_ig.group(1)) / 100.0))

        m_po = _PREFER_ORIENTA_RE.search(main)
        if m_po:
            ext["prefer_orienta"] = _ORIENTA_NAMES.get(m_po.group(1), 0)
        m_ps = _PREFER_STATUS_RE.search(main)
        if m_ps:
            ext["prefer_status"] = _STATUS_NAME_MAP.get(m_ps.group(1), "")

        # Active-skill-augment passives (e.g. 九尾狐 月光印记, 后羿 神之箭矢, 重明 炙热充能, 相柳 毒火之息·改)
        if any(tok in main for tok in ("技能效果", "技能有", "月之波动有", "封印之箭", "技能，有", "技能，使目标")):
            for bonus_st in _parse_skill_statuses(main):
                ext["active_skill_bonus_statuses"].append(bonus_st)
            if "附加神印" in main:
                ext["active_skill_bonus_statuses"].append(
                    {"kind": "mark", "category": "stat", "target": "enemy", "prob": 0.35, "rounds": 2, "pct": 0.08, "mark_name": "神印"}
                )
            if "伤害" in main and ("提升" in main or "提高" in main) and "暴击伤害" not in main:
                m_prob = _PROB_RE.search(main)
                m_dmg = re.search(r"(?:提升|提高)\s*(\d+(?:\.\d+)?)%伤害", main)
                if m_dmg:
                    ext["on_skill_cast_passives"].append({
                        "action": "skill_dmg_bonus",
                        "prob": min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 1.0,
                        "pct": min(0.60, float(m_dmg.group(1)) / 100.0),
                    })
            if "反击伤害" in main and "生命上限" in main:
                m_p = re.search(r"生命上限\s*(\d+(?:\.\d+)?)%", main)
                if m_p:
                    ext["passive_dmg_up"] = max(ext["passive_dmg_up"], min(0.15, float(m_p.group(1)) / 100.0))

        # Static combat stat passives (e.g. 玄蜂 致命女王, 朱雀 觉醒之力, 3018* 战斗时, 3019* 初/中/高级 stat passives)
        if "回合开始时" not in main and "每次" not in main and "攻击时" not in main and "受到攻击" not in main and "战斗前" not in main and "回合结束" not in main:
            m_du = _DODGE_UP_PCT_RE.search(main)
            if m_du and "敌方" not in main and "目标" not in main:
                ext["passive_dodge_up"] = max(ext["passive_dodge_up"], min(0.45, float(m_du.group(1) or m_du.group(2)) / 100.0))
            m_hu = re.search(r"受到的?治疗(?:效果)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%", main)
            if m_hu or ("回血效果额外提升" in main):
                m_hp_u = m_hu or _PCT_ANY_RE.search(main)
                if m_hp_u:
                    ext["passive_heal_up"] = max(ext["passive_heal_up"], min(0.40, float(m_hp_u.group(1)) / 100.0))
            if ("战斗时" in main or "战斗中" in main or "额外提升" in main or "造成的伤害提升" in main or "受到的伤害降低" in main or "生命提升" in main or "防御提升" in main or "抵抗必杀" in main or "必杀" in main):
                m_dmg_u = re.search(r"(?:造成的伤害|攻击力?)(?:额外)?(?:提升|提高)\s*(\d+(?:\.\d+)?)%", main)
                if m_dmg_u and "队友" not in main:
                    ext["passive_dmg_up"] = max(ext["passive_dmg_up"], min(0.35, float(m_dmg_u.group(1)) / 100.0))
                m_dr_u = _DR_UP_PCT_RE.search(main)
                if m_dr_u and "敌方" not in main and "队友" not in main:
                    ext["passive_dr_up"] = max(ext["passive_dr_up"], min(0.30, float(m_dr_u.group(1) or m_dr_u.group(2) or m_dr_u.group(3)) / 100.0))
                if "队友造成的伤害提高" in main:
                    m_ad = re.search(r"队友造成的伤害提高\s*(\d+(?:\.\d+)?)%", main)
                    if m_ad:
                        ext["ally_dmg_aura_pct"] = max(ext["ally_dmg_aura_pct"], min(0.20, float(m_ad.group(1)) / 100.0))
                if "必杀" in main and "暴击时" in main:
                    m_prob = _PROB_RE.search(main)
                    ext["passive_crit_dmg"] = max(ext["passive_crit_dmg"], 0.15 if not m_prob else min(0.35, float(m_prob.group(1)) / 100.0 * 0.5))
                elif any(k in main for k in ("速度", "命中", "暴击率", "抗暴", "格挡", "穿透", "抵抗必杀", "防御提升", "生命提升")) and ext["passive_dmg_up"] == 0.0 and ext["passive_dr_up"] == 0.0:
                    # Pure static rate/stat passive (covered in formula_engine/extra_attrs or slight combat bonus)
                    m_any_p = _PCT_ANY_RE.search(main)
                    if m_any_p:
                        ext["passive_dmg_up"] = max(ext["passive_dmg_up"], min(0.10, float(m_any_p.group(1)) / 100.0 * 0.25))

        # 因陀罗 血魔诅咒: 携带【血魔诅咒】状态的敌方单位出手时，己方全体回复
        if "血魔诅咒" in main and "敌方单位出手时" in main:
            m_ch = _PCT_ANY_RE.search(main)
            ext["on_cursed_enemy_act_heal_pct"] = max(
                ext["on_cursed_enemy_act_heal_pct"],
                min(0.45, max(0.05, float(m_ch.group(1)) / 100.0)) if m_ch else 0.20,
            )

        # Turn-end regen (e.g. 再生 301900115/215/315)
        if "回合结束时" in main and ("恢复" in main or "回复" in main) and "生命" in main:
            m_tr = _PCT_ANY_RE.search(main)
            if m_tr:
                ext["turn_end_regen_pct"] = max(ext["turn_end_regen_pct"], min(0.15, max(0.01, float(m_tr.group(1)) / 100.0)))

        # On-skill-cast passives (怒火攻心 301812111, 斗志坚决 301822111, 绝杀 301900123)
        if "每次成功释放技能" in main or "技能攻击有" in main:
            m_prob = _PROB_RE.search(main)
            prob = min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.50
            m_rnd = _ROUNDS_RE.search(main)
            rnds = max(1, int(m_rnd.group(1))) if m_rnd else 3
            if "暴击率" in main:
                m_cr = _CRIT_UP_PCT_RE.search(main)
                if m_cr:
                    ext["on_skill_cast_passives"].append({"action": "self_buff", "kind": "crit_up", "prob": prob, "pct": min(0.35, float(m_cr.group(1) or m_cr.group(2)) / 100.0), "rounds": rnds})
            elif "伤害减免" in main or "免伤" in main:
                m_dr = _DR_UP_PCT_RE.search(main)
                if m_dr:
                    ext["on_skill_cast_passives"].append({"action": "self_buff", "kind": "dr_up", "prob": prob, "pct": min(0.25, float(m_dr.group(1) or m_dr.group(2) or m_dr.group(3)) / 100.0), "rounds": rnds})
            elif "本次伤害" in main and ("提高" in main or "提升" in main):
                m_sd = re.search(r"本次伤害(?:提高|提升)\s*(\d+(?:\.\d+)?)%", main)
                if m_sd:
                    ext["on_skill_cast_passives"].append({"action": "skill_dmg_bonus", "prob": prob, "pct": min(1.5, float(m_sd.group(1)) / 100.0)})

        # On-action / on-attack passives (冲动 301813111, 重伤 301813211, 血性爆发 301813311, 禁疗/挑衅/驱散/荣耀/眩晕/冰冻/虚弱/破甲/致盲 301900118..130)
        if "战斗前" in main and "行动时" in main and "攻击力" in main:
            m_pre = re.search(r"战斗前\s*(\d+)\s*回合", main)
            m_prob = _PROB_RE.search(main)
            m_atk = _ATK_UP_PCT_RE.search(main)
            ext["on_attack_passives"].append({
                "action": "early_atk_buff",
                "max_bout": int(m_pre.group(1)) if m_pre else 4,
                "prob": min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.80,
                "pct": min(0.45, float(m_atk.group(1) or m_atk.group(2)) / 100.0) if m_atk else 0.30,
            })
        elif "每次行动后" in main and "血性爆发" in main:
            m_prob = _PROB_RE.search(main)
            m_hp = re.search(r"最大生命值\s*(\d+(?:\.\d+)?)%", main)
            ext["on_attack_passives"].append({
                "action": "blood_burst",
                "prob": min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.35,
                "pct": min(0.10, max(0.02, float(m_hp.group(1)) / 100.0)) if m_hp else 0.04,
            })
        elif "每次行动后" in main and "【重伤】" in main:
            m_prob = _PROB_RE.search(main)
            m_atk = re.search(r"攻击力\s*(\d+(?:\.\d+)?)%", main)
            ext["on_attack_passives"].append({
                "action": "post_action_bleed",
                "prob": min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.45,
                "pct": min(0.80, max(0.15, float(m_atk.group(1)) / 100.0)) if m_atk else 0.35,
            })
        elif ("攻击时" in main or re.search(r"^\d+%概率使目标", main)) and "受到攻击" not in main:
            sts_oa = _parse_skill_statuses(main)
            for s_oa in sts_oa:
                ext["on_attack_passives"].append({"action": "apply_status", "spec": s_oa})

        # On-healed boost (强效祝福 301823311)
        if "受到治疗影响时" in main:
            m_prob = _PROB_RE.search(main)
            m_hp = re.search(r"提高\s*(\d+(?:\.\d+)?)%本次治疗", main)
            ext["on_healed_boost_prob"] = max(ext["on_healed_boost_prob"], min(1.0, float(m_prob.group(1)) / 100.0) if m_prob else 0.70)
            ext["on_healed_boost_pct"] = max(ext["on_healed_boost_pct"], min(0.50, float(m_hp.group(1)) / 100.0) if m_hp else 0.20)

        # Reflect speed down (玄武 守御神兽·改 301912071)
        if "反弹伤害时" in main and "速度降低" in main:
            m_sd = _SPD_DOWN_PCT_RE.search(main)
            ext["reflect_spd_down_pct"] = max(ext["reflect_spd_down_pct"], min(0.30, float(m_sd.group(1) or m_sd.group(2)) / 100.0) if m_sd else 0.10)

    return ext


def _parse_skill_combat_extras(effect_dec: str) -> dict[str, Any]:
    """Parse armor-ignore, %HP bonus damage, active lifesteal, and active ally-revive from skill text."""
    raw = _main_effect_clause(effect_dec)
    ignore_def_pct = 0.0
    m_ig = _IGNORE_DEF_RE.search(raw)
    if m_ig:
        ignore_def_pct = min(0.85, max(0.15, float(m_ig.group(1)) / 100.0)) if m_ig.group(1) else 0.40

    hp_pct_dmg = 0.0
    hp_pct_mode = ""
    m_hp = _HP_PCT_DMG_RE.search(raw)
    if m_hp:
        tok = m_hp.group(1)
        hp_pct_dmg = min(0.25, max(0.03, float(m_hp.group(2)) / 100.0))
        if "当前" in tok:
            hp_pct_mode = "cur"
        elif "损" in tok:
            hp_pct_mode = "lost"
        else:
            hp_pct_mode = "max"

    skill_lifesteal_pct = 0.0
    m_ls = _LIFESTEAL_PCT_RE.search(raw)
    if m_ls:
        skill_lifesteal_pct = min(0.60, max(0.10, float(m_ls.group(1)) / 100.0))

    ally_revive_pct = 0.0
    m_ar = _ALLY_REVIVE_RE.search(raw)
    if m_ar and "禁止复活" not in raw:
        m_rv = _REVIVE_PCT_RE.search(raw[m_ar.start():])
        ally_revive_pct = min(0.80, max(0.20, float(m_rv.group(1)) / 100.0)) if m_rv else 0.35

    true_dmg = bool(_TRUE_DMG_RE.search(raw))
    ignore_shield = bool(_IGNORE_SHIELD_RE.search(raw))

    detonate_kind = ""
    m_det = _DETONATE_RE.search(raw)
    if m_det:
        detonate_kind = _STATUS_NAME_MAP.get(m_det.group(1), "")

    dispel_bonus_hp_pct = 0.0
    m_db = _DISPEL_BONUS_HP_RE.search(raw)
    if m_db:
        dispel_bonus_hp_pct = min(0.15, max(0.02, float(m_db.group(1)) / 100.0))

    split_dmg_cap = 0.0
    m_sp = _SPLIT_DMG_RE.search(raw)
    if m_sp:
        split_dmg_cap = min(5.0, max(0.5, float(m_sp.group(1)) / 100.0)) if m_sp.group(1) else 3.0

    execute_hp_lt = 0.0
    m_ex = _EXECUTE_HP_RE.search(raw)
    if m_ex:
        execute_hp_lt = min(0.40, max(0.10, float(m_ex.group(1)) / 100.0))

    status_extra_hit_kind = ""
    status_extra_hit_cnt = 0
    m_eh = _STATUS_EXTRA_HIT_RE.search(raw)
    if m_eh:
        status_extra_hit_kind = _STATUS_NAME_MAP.get(m_eh.group(1), "")
        status_extra_hit_cnt = max(1, min(2, int(m_eh.group(2))))

    prefer_orienta = 0
    m_po = _PREFER_ORIENTA_RE.search(raw)
    if m_po:
        prefer_orienta = _ORIENTA_NAMES.get(m_po.group(1), 0)

    prefer_status = ""
    m_ps = _PREFER_STATUS_RE.search(raw)
    if m_ps:
        prefer_status = _STATUS_NAME_MAP.get(m_ps.group(1), "")

    no_crit = ("无法造成暴击" in raw)
    mult_rolls: list[tuple[float, float]] = []
    for m_mr in _MULT_ROLL_RE.finditer(raw):
        mult_rolls.append((min(1.0, float(m_mr.group(1)) / 100.0), min(5.0, max(1.2, float(m_mr.group(2))))))
    mult_rolls.sort(key=lambda x: -x[1])

    bonus_dmg_roll: tuple[float, float] | None = None
    m_bdr = _BONUS_DMG_ROLL_RE.search(raw)
    if m_bdr:
        bonus_dmg_roll = (min(1.0, float(m_bdr.group(1)) / 100.0), min(1.5, float(m_bdr.group(2)) / 100.0))

    extra_basic_prob = 0.0
    m_eba = _EXTRA_BASIC_ATK_RE.search(raw)
    if m_eba:
        extra_basic_prob = min(1.0, float(m_eba.group(1)) / 100.0)

    self_skip_next_turn = bool(_SELF_SKIP_TURN_RE.search(raw))
    kill_recast = bool(re.search(r"击杀[^。；\n]*?(?:再次释放|再释放|额外攻击|再次攻击|进行攻击|造成[^。；\n]*?伤害)", raw))
    extra_chase = bool(re.search(r"(?:追击一次|额外再攻击一次|再攻击一次|分摊其受到的\s*\d+(?:\.\d+)?%\s*伤害)", raw))

    return {
        "ignore_def_pct": ignore_def_pct,
        "hp_pct_dmg": hp_pct_dmg,
        "hp_pct_mode": hp_pct_mode,
        "skill_lifesteal_pct": skill_lifesteal_pct,
        "ally_revive_pct": ally_revive_pct,
        "true_dmg": true_dmg,
        "ignore_shield": ignore_shield,
        "detonate_kind": detonate_kind,
        "dispel_bonus_hp_pct": dispel_bonus_hp_pct,
        "split_dmg_cap": split_dmg_cap,
        "execute_hp_lt": execute_hp_lt,
        "status_extra_hit_kind": status_extra_hit_kind,
        "status_extra_hit_cnt": status_extra_hit_cnt,
        "prefer_orienta": prefer_orienta,
        "prefer_status": prefer_status,
        "no_crit": no_crit,
        "mult_rolls": mult_rolls,
        "bonus_dmg_roll": bonus_dmg_roll,
        "extra_basic_prob": extra_basic_prob,
        "self_skip_next_turn": self_skip_next_turn,
        "kill_recast": kill_recast,
        "extra_chase": extra_chase,
    }


def _basic_attack_spec(unit: CombatUnit) -> dict[str, Any]:
    ov = unit.basic_atk_override or {}
    return {
        "skill_id": unit.atk_id,
        "is_active": False,
        "dmg_mul": float(ov.get("dmg_mul", 1.0)),
        "heal_mul": float(ov.get("ally_heal_mul", 0.0)),
        "target_mode": str(ov.get("target_mode", "single")),
        "max_targets": int(ov.get("max_targets", 1)),
        "ally_target_mode": "lowest_hp",
        "ally_max_targets": 1,
        "guaranteed_hit": bool(ov.get("guaranteed_hit", False)),
        "is_self_heal": False,
        "is_heal_only": False,
        "status_effects": list(ov.get("status_effects") or []),
        "cond_effects": [],
        "combo_prob": 0.0,
        "combo_max": 1,
        "ignore_def_pct": 0.0,
        "hp_pct_dmg": float(ov.get("hp_pct_dmg", 0.0)),
        "hp_pct_mode": str(ov.get("hp_pct_mode", "")),
        "skill_lifesteal_pct": 0.0,
        "ally_revive_pct": 0.0,
        "true_dmg": False,
        "ignore_shield": False,
        "detonate_kind": "",
        "dispel_bonus_hp_pct": 0.0,
        "split_dmg_cap": 0.0,
        "execute_hp_lt": 0.0,
        "status_extra_hit_kind": "",
        "status_extra_hit_cnt": 0,
        "prefer_orienta": unit.prefer_orienta,
        "prefer_status": unit.prefer_status,
    }


def _refine_skill_targeting(
    eff_dec: str,
    base_mode: str,
    base_max: int,
) -> tuple[str, int, str, int]:
    """Refine enemy (mode, max) and ally heal/buff (ally_mode, ally_max) from ``skillConfig.effect_dec``.

    Separates the primary enemy-attack clause from secondary ally-buff clauses so text like
    '对前方单体敌人造成177%伤害，为攻击最高的队友附加护盾' preserves enemy targeting as 'single'.
    """
    raw = _main_effect_clause(eff_dec)
    mode = str(base_mode or "single")
    max_t = max(1, int(base_max or 1))

    # Extract enemy damage subclause (first segment mentioning 造成...伤害 or targeting enemies)
    clauses = [c.strip() for c in re.split(r"[；;。]", raw) if c.strip()]
    dmg_clause = ""
    for cl in clauses:
        sub_parts = [p.strip() for p in re.split(r"[，,]", cl) if p.strip()]
        for sp in sub_parts:
            if "伤害" in sp or ("敌人" in sp or "敌方" in sp) and not any(a in sp for a in ("友方", "己方", "队友")):
                dmg_clause = sp
                break
        if dmg_clause:
            break
    if not dmg_clause and clauses:
        dmg_clause = re.split(r"[，,]", clauses[0])[0].strip()

    if dmg_clause and not any(a in dmg_clause for a in ("友方", "己方", "队友")):
        m_low_e = re.search(r"(?:生命|血量)最低的?\s*(?:(\d+)\s*个)?", dmg_clause)
        m_atk_e = re.search(r"攻击力?最高的?\s*(?:(\d+)\s*个)?", dmg_clause)
        m_def_e = re.search(r"防御力?最高的?\s*(?:(\d+)\s*个)?", dmg_clause)
        m_cnt_e = re.search(r"(?:最多|随机)?\s*(\d+)\s*[个名]", dmg_clause)
        if any(tok in dmg_clause for tok in ("直线一列", "同列", "纵列", "一列")):
            mode, max_t = "line", int(m_cnt_e.group(1)) if m_cnt_e else 3
        elif "前中排" in dmg_clause:
            mode, max_t = "front_mid", int(m_cnt_e.group(1)) if m_cnt_e else 5
        elif "中后排" in dmg_clause:
            mode, max_t = "mid_back", int(m_cnt_e.group(1)) if m_cnt_e else 5
        elif "前排" in dmg_clause and "若目标为前排" not in dmg_clause:
            mode, max_t = "front_row", int(m_cnt_e.group(1)) if m_cnt_e else 3
        elif "后排" in dmg_clause and "若目标为后排" not in dmg_clause:
            mode, max_t = "back_row", int(m_cnt_e.group(1)) if m_cnt_e else 3
        elif m_low_e:
            mode, max_t = "lowest_hp", max(1, int(m_low_e.group(1))) if m_low_e.group(1) else 1
        elif m_atk_e:
            mode, max_t = "highest_atk", max(1, int(m_atk_e.group(1))) if m_atk_e.group(1) else 1
        elif m_def_e:
            mode, max_t = "highest_def", max(1, int(m_def_e.group(1))) if m_def_e.group(1) else 1
        elif "全体" in dmg_clause or "所有敌人" in dmg_clause or "所有人" in dmg_clause:
            mode, max_t = "all", 5
        elif "随机" in dmg_clause and m_cnt_e:
            mode, max_t = "rand_n", max(1, int(m_cnt_e.group(1)))
        elif "前方单体" in dmg_clause or "敌方单体" in dmg_clause:
            mode, max_t = "single", 1

    ally_mode = "lowest_hp"
    ally_max = 1
    m_low = re.search(r"(?:生命|血量)最低的?\s*(?:(\d+)\s*个)?", raw)
    m_atk = re.search(r"攻击最高的?\s*(?:(\d+)\s*个)?", raw)
    if "全体友方" in raw or "全体己方" in raw or "所有友方" in raw or "所有己方" in raw:
        ally_mode, ally_max = "all_allies", 5
    elif "前排友方" in raw or "前排己方" in raw or "友方前排" in raw or "己方前排" in raw:
        ally_mode, ally_max = "front_row", 3
    elif "后排友方" in raw or "后排己方" in raw or "友方后排" in raw or "己方后排" in raw:
        ally_mode, ally_max = "back_row", 3
    elif m_low and (m_low.group(1) or any(t in raw for t in ("友方", "己方", "队友"))):
        ally_mode, ally_max = "lowest_hp", max(1, int(m_low.group(1))) if m_low.group(1) else 1
    elif m_atk and (m_atk.group(1) or any(t in raw for t in ("友方", "己方", "队友"))):
        ally_mode, ally_max = "highest_atk", max(1, int(m_atk.group(1))) if m_atk.group(1) else 1
    else:
        m_ally_cnt = re.search(r"(?:随机|最多)?\s*(\d+)\s*个?(?:己方|友方|队友)", raw)
        if m_ally_cnt:
            ally_mode = "rand_n" if "随机" in raw else "lowest_hp"
            ally_max = max(1, int(m_ally_cnt.group(1)))
    return mode, max_t, ally_mode, ally_max


def _pick_skill(unit: CombatUnit, bout: int, silenced: bool = False) -> dict[str, Any]:
    """Select an off-cooldown active skill with parsed metadata, or basic attack if silenced/on CD."""
    if silenced:
        return _basic_attack_spec(unit)
    for sk in unit.active_skills:
        sid = int(sk["skill_id"])
        rel = max(1, int(sk.get("release_round", 1)))
        cd = max(1, int(sk.get("cooldown", 1)))
        next_ready = unit.cooldown_until.get(sid, rel)
        if bout >= next_ready:
            unit.cooldown_until[sid] = bout + cd + 1
            eff_dec = sk.get("effect_dec", "")
            c_prob, c_max = _parse_combo_spec(eff_dec)
            extras = _parse_skill_combat_extras(eff_dec)
            t_mode, t_max, a_mode, a_max = _refine_skill_targeting(
                eff_dec,
                str(sk.get("target_mode", "single")),
                int(sk.get("max_targets", 1)),
            )
            return {
                "skill_id": sid,
                "is_active": True,
                "dmg_mul": float(sk.get("dmg_mul", 1.35)),
                "heal_mul": float(sk.get("heal_mul", 0.0)),
                "target_mode": t_mode,
                "max_targets": t_max,
                "ally_target_mode": a_mode,
                "ally_max_targets": a_max,
                "guaranteed_hit": bool(sk.get("guaranteed_hit", False)),
                "is_self_heal": bool(sk.get("is_self_heal", False)),
                "is_heal_only": bool(sk.get("is_heal_only", False)),
                "status_effects": _parse_skill_statuses(eff_dec),
                "cond_effects": _parse_cond_effects(eff_dec),
                "combo_prob": c_prob,
                "combo_max": c_max,
                **extras,
            }
    return _basic_attack_spec(unit)


def _relative_slot(idx: int) -> int:
    """Map global board idx (1..9 or 11..19) to relative 1..9 grid."""
    return idx - 10 if idx > 10 else idx


def _select_targets(
    actor: CombatUnit,
    enemies: list[CombatUnit],
    priority_map: dict[str, list[int]],
    target_mode: str,
    max_targets: int,
    rng: random.Random,
    forced_target: CombatUnit | None = None,
    prefer_orienta: int = 0,
    prefer_status: str = "",
) -> list[CombatUnit]:
    if forced_target is not None and forced_target.hp > 0 and forced_target in enemies:
        return [forced_target]

    alive_by_idx = {u.idx: u for u in enemies if u.hp > 0}
    if not alive_by_idx:
        return []

    prio_list = priority_map.get(str(actor.idx), [])
    flat_prio = [
        x
        for item in prio_list
        for x in (item if isinstance(item, (list, tuple)) else [item])
    ]
    ordered: list[CombatUnit] = []
    seen: set[int] = set()
    for pidx in flat_prio:
        u = alive_by_idx.get(int(pidx))
        if u is not None and u.idx not in seen:
            ordered.append(u)
            seen.add(u.idx)
    for u in sorted(alive_by_idx.values(), key=lambda x: x.idx):
        if u.idx not in seen:
            ordered.append(u)
            seen.add(u.idx)

    if prefer_status:
        has_st = [u for u in ordered if any(s["kind"] == prefer_status and s.get("rounds", 0) > 0 for s in u.statuses)]
        no_st = [u for u in ordered if u not in has_st]
        if has_st:
            ordered = has_st + no_st
    if prefer_orienta > 0:
        has_or = [u for u in ordered if u.orienta == prefer_orienta]
        no_or = [u for u in ordered if u not in has_or]
        if has_or:
            ordered = has_or + no_or

    if target_mode == "all":
        return ordered
    if target_mode == "lowest_hp":
        return sorted(ordered, key=lambda u: (u.hp / max(1, u.max_hp), u.hp, u.idx))[:max(1, max_targets)]
    if target_mode == "highest_atk":
        return sorted(ordered, key=lambda u: (-_effective_fighter_stats(u).atk, -u.atk, u.idx))[:max(1, max_targets)]
    if target_mode == "highest_def":
        return sorted(ordered, key=lambda u: (-_effective_fighter_stats(u).defense, -u.defense, u.idx))[:max(1, max_targets)]
    if target_mode == "rand_n":
        k = min(len(ordered), max(1, max_targets))
        if prefer_orienta > 0 or prefer_status:
            # Prefer matching units first, then fill remaining slots randomly
            matched = [
                u for u in ordered
                if (prefer_status and any(s["kind"] == prefer_status and s.get("rounds", 0) > 0 for s in u.statuses))
                or (prefer_orienta > 0 and u.orienta == prefer_orienta)
            ]
            if matched:
                rest = [u for u in ordered if u not in matched]
                picked_list = matched[:k]
                if len(picked_list) < k and rest:
                    picked_list.extend(rng.sample(rest, min(len(rest), k - len(picked_list))))
                return picked_list
        return rng.sample(ordered, k)
    if target_mode == "line":
        actor_col = (_relative_slot(actor.idx) - 1) % 3
        same_col = [u for u in ordered if (_relative_slot(u.idx) - 1) % 3 == actor_col]
        if same_col:
            same_col.sort(key=lambda u: ((_relative_slot(u.idx) - 1) // 3, u.idx))
            return same_col[:max(1, max_targets)]
        lead = ordered[0]
        col = (_relative_slot(lead.idx) - 1) % 3
        col_targets = [u for u in ordered if (_relative_slot(u.idx) - 1) % 3 == col]
        col_targets.sort(key=lambda u: ((_relative_slot(u.idx) - 1) // 3, u.idx))
        return col_targets[:max(1, max_targets)]

    row_fallbacks: dict[str, tuple[tuple[int, ...], ...]] = {
        "front_row": ((1, 2, 3), (4, 5, 6), (7, 8, 9)),
        "front_mid": ((1, 2, 3, 4, 5, 6), (7, 8, 9)),
        "mid_back": ((4, 5, 6, 7, 8, 9), (1, 2, 3)),
        "back_row": ((7, 8, 9), (4, 5, 6), (1, 2, 3)),
    }
    if target_mode in row_fallbacks:
        for row_slots in row_fallbacks[target_mode]:
            allowed = set(row_slots)
            preferred = [u for u in ordered if _relative_slot(u.idx) in allowed]
            if preferred:
                return preferred[:max(1, max_targets)]

    return ordered[:max(1, max_targets)]


def _select_ally_targets(
    actor: CombatUnit,
    allies: list[CombatUnit],
    ally_mode: str,
    ally_max: int,
    rng: random.Random,
    *,
    injured_only: bool = False,
) -> list[CombatUnit]:
    """Select alive ally targets for multi-target heals or ally buffs."""
    pool = [u for u in allies if u.hp > 0 and (not injured_only or u.hp < u.max_hp)]
    if not pool:
        return []
    cap = max(1, int(ally_max or 1))
    if ally_mode == "all_allies":
        return sorted(pool, key=lambda u: u.idx)
    if ally_mode == "front_row":
        pref = [u for u in pool if _relative_slot(u.idx) in (1, 2, 3)]
        return sorted(pref or pool, key=lambda u: u.idx)[:cap]
    if ally_mode == "back_row":
        pref = [u for u in pool if _relative_slot(u.idx) in (7, 8, 9)]
        return sorted(pref or pool, key=lambda u: u.idx)[:cap]
    if ally_mode == "highest_atk":
        return sorted(pool, key=lambda u: (-_effective_fighter_stats(u).atk, -u.atk, u.idx))[:cap]
    if ally_mode == "rand_n":
        return rng.sample(pool, min(len(pool), cap))
    return sorted(pool, key=lambda u: (u.hp / max(1, u.max_hp), u.hp, u.idx))[:cap]


def _make_combat_unit(
    *,
    idx: int,
    side: int,
    uid: str,
    cid: int,
    level: int,
    star: int,
    spec: dict[str, Any],
    carry: str,
    max_hp: int,
    atk: int,
    defense: int,
    speed: int,
    power: int,
    partner_cfg: dict[str, Any],
    passive_cfg: dict[str, Any],
    extra_passive_ids: list[int] | None = None,
) -> CombatUnit:
    p_hooks, conds, deaths, ally_deaths, auras = _extract_unit_passives(
        cid, star, partner_cfg, passive_cfg, extra_passive_ids=extra_passive_ids
    )
    ext = _extract_unit_extended_passives(
        cid, star, partner_cfg, passive_cfg, extra_passive_ids=extra_passive_ids
    )
    return CombatUnit(
        idx=idx,
        side=side,
        uid=uid,
        cid=cid,
        name=spec["name"],
        camp=spec["camp"],
        orienta=spec["orienta"],
        level=level,
        star=star,
        carry=carry,
        max_hp=max_hp,
        hp=max_hp,
        atk=atk,
        defense=defense,
        speed=speed,
        power=power,
        atk_id=spec["atk_id"],
        active_skills=spec["active_skills"],
        rates=dict(spec.get("rates", {})),
        ratings=dict(spec.get("ratings", {})),
        revive_pct=p_hooks["revive_pct"],
        reflect_pct=p_hooks["reflect_pct"],
        lifesteal_pct=p_hooks["lifesteal_pct"],
        kill_heal_pct=p_hooks["kill_heal_pct"],
        counter_pct=p_hooks["counter_pct"],
        immune_ctrl=bool(p_hooks["immune_ctrl"] > 0.0),
        kill_chase=bool(p_hooks["kill_chase"] > 0.0),
        kill_chase_max=max(1, min(2, int(p_hooks["kill_chase_max"]))),
        death_lock_max=max(0, min(2, int(p_hooks["death_lock_max"]))),
        rage_burst_crit=float(p_hooks["rage_burst_crit"]),
        death_effects=deaths,
        ally_death_effects=ally_deaths,
        cond_passives=conds,
        opening_auras=auras,
        combo_prob=p_hooks["combo_prob"],
        combo_max=int(p_hooks["combo_max"]),
        turn_start_passives=ext["turn_start_passives"],
        on_hit_passives=ext["on_hit_passives"],
        basic_atk_override=ext["basic_atk_override"],
        extra_strike_prob=float(ext["extra_strike_prob"]),
        extra_strike_mul=float(ext["extra_strike_mul"]),
        splash_targets=int(ext["splash_targets"]),
        splash_mul=float(ext["splash_mul"]),
        single_hit_cap_pct=float(ext["single_hit_cap_pct"]),
        ctrl_negate_atk_up=float(ext["ctrl_negate_atk_up"]),
        passive_crit_dmg=float(ext["passive_crit_dmg"]),
        alive_foe_crit_dmg=float(ext["alive_foe_crit_dmg"]),
        block_heal_pct=float(ext["block_heal_pct"]),
        on_cast_ally_shield_pct=float(ext["on_cast_ally_shield_pct"]),
        on_attack_hp_pct=float(ext["on_attack_hp_pct"]),
        prefer_orienta=int(ext["prefer_orienta"]),
        prefer_status=str(ext["prefer_status"]),
        active_skill_bonus_statuses=list(ext["active_skill_bonus_statuses"]),
        passive_dodge_up=float(ext["passive_dodge_up"]),
        passive_heal_up=float(ext["passive_heal_up"]),
        passive_dmg_up=float(ext["passive_dmg_up"]),
        passive_dr_up=float(ext["passive_dr_up"]),
        passive_ignore_def=float(ext["passive_ignore_def"]),
        when_ctrl_dr=float(ext["when_ctrl_dr"]),
        turn_end_regen_pct=float(ext["turn_end_regen_pct"]),
        on_cursed_enemy_act_heal_pct=float(ext["on_cursed_enemy_act_heal_pct"]),
        on_skill_cast_passives=list(ext["on_skill_cast_passives"]),
        on_attack_passives=list(ext["on_attack_passives"]),
        on_healed_boost_prob=float(ext["on_healed_boost_prob"]),
        on_healed_boost_pct=float(ext["on_healed_boost_pct"]),
        reflect_spd_down_pct=float(ext["reflect_spd_down_pct"]),
        ally_dmg_aura_pct=float(ext["ally_dmg_aura_pct"]),
    )


def _collect_partner_extra_passive_ids(state: dict[str, Any], p_uid: str) -> list[int]:
    """Collect equipped partnerTalentSkillConfig (3018*) and partner_cars / bag skills (3019*) for ``p_uid``."""
    out: list[int] = []
    if not isinstance(state, dict) or not p_uid:
        return out
    ptsc = get_table("partnerTalentSkillConfig") or {}
    t_rec = (state.get("partner_talents") or {}).get(p_uid)
    if isinstance(t_rec, dict):
        for sk in (t_rec.get("skills") or []):
            try:
                sk_i = int(sk or 0)
            except (TypeError, ValueError):
                continue
            if sk_i <= 0:
                continue
            mapped = ptsc.get(str(sk_i))
            real_sid = int((mapped or {}).get("skill_id", sk_i) or sk_i)
            if real_sid > 0 and real_sid not in out:
                out.append(real_sid)

    car_uids: set[str] = set()
    pcars = state.get("partner_cars")
    if isinstance(pcars, dict):
        raw_cu = pcars.get(p_uid)
        if isinstance(raw_cu, str) and raw_cu:
            car_uids.add(raw_cu)
        elif isinstance(raw_cu, (list, tuple)):
            for x in raw_cu:
                if x:
                    car_uids.add(str(x))
    for it in (state.get("bag") or []):
        if not isinstance(it, dict):
            continue
        iuid = str(it.get("uid") or "")
        if str(it.get("cuid") or "") == p_uid or (iuid and iuid in car_uids):
            for sk in (it.get("skills") or []):
                try:
                    sk_i = int(sk or 0)
                except (TypeError, ValueError):
                    continue
                if sk_i > 0 and sk_i not in out:
                    out.append(sk_i)
    return out


_FALLBACK_SKINNED_CID_CACHE: dict[tuple[int, int], int] | None = None


def _safe_partner_combat_spec(
    cid: int,
    *,
    level: int,
    star: int,
    camp_bonus: dict[str, float] | None = None,
    extra_attrs: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Resolve ``get_partner_combat_spec`` with deterministic fallback for skinless/missing partnerConfig entries."""
    global _FALLBACK_SKINNED_CID_CACHE
    try:
        spec_ok = get_partner_combat_spec(
            cid,
            level=level,
            star=star,
            camp_bonus=camp_bonus,
            extra_attrs=extra_attrs,
        )
        if "resolved_cid" not in spec_ok:
            spec_ok = dict(spec_ok)
            spec_ok["resolved_cid"] = int(cid)
        return spec_ok
    except KeyError:
        partner_cfg = get_table("partnerConfig") or {}
        skin_cfg = get_table("partnerSkinConfig") or {}
        row = partner_cfg.get(str(int(cid))) or {}
        camp = int(row.get("camp", 1) or 1)
        quality = int(row.get("quality", 5) or 5)
        if _FALLBACK_SKINNED_CID_CACHE is None:
            cache: dict[tuple[int, int], int] = {}
            for pk, pv in sorted(partner_cfg.items()):
                if not str(pk).isdigit() or not isinstance(pv, dict):
                    continue
                sk = pv.get("skin_id")
                if not sk or str(sk) not in skin_cfg:
                    continue
                p_camp = int(pv.get("camp", 1) or 1)
                p_qual = int(pv.get("quality", 5) or 5)
                cache.setdefault((p_camp, p_qual), int(pk))
                cache.setdefault((p_camp, 0), int(pk))
                cache.setdefault((0, p_qual), int(pk))
                cache.setdefault((0, 0), int(pk))
            _FALLBACK_SKINNED_CID_CACHE = cache
        fb_cid = (
            _FALLBACK_SKINNED_CID_CACHE.get((camp, quality))
            or _FALLBACK_SKINNED_CID_CACHE.get((camp, 0))
            or _FALLBACK_SKINNED_CID_CACHE.get((0, quality))
            or _FALLBACK_SKINNED_CID_CACHE.get((0, 0))
            or ENEMY_POOL[0]
        )
        spec = copy.deepcopy(
            get_partner_combat_spec(
                fb_cid,
                level=level,
                star=star,
                camp_bonus=camp_bonus,
                extra_attrs=extra_attrs,
            )
        )
        if row.get("name"):
            spec["name"] = str(row["name"])
        if row.get("camp"):
            spec["camp"] = camp
        if row.get("orienta"):
            spec["orienta"] = int(row["orienta"])
        spec["resolved_cid"] = int(cid) if str(int(cid)) in partner_cfg else int(fb_cid)
        return spec


def _build_player_units(
    state: dict[str, Any],
    skin_cfg: dict[str, Any],
    team_id: int = 1,
) -> list[CombatUnit]:
    partners = [p for p in (state.get("partners") if isinstance(state.get("partners"), list) else []) if isinstance(p, dict)]
    partner_cfg = get_table("partnerConfig")
    passive_cfg = get_table("passiveSkillConfig")
    camp_combo_cfg = get_table("campCombinationConfig")
    formation_cfg = get_table("formationConfig")
    by_uid = {str(p.get("uid", "")): p for p in partners}
    teams = state.get("teams", {})
    req_team = teams.get(str(int(team_id))) if isinstance(teams, dict) and isinstance(teams.get(str(int(team_id))), dict) else {}
    form_list = req_team.get("form_list") if isinstance(req_team.get("form_list"), list) else []
    active_form_id = int(req_team.get("form_id", 0) or 0)
    if not form_list and int(team_id) != 1 and isinstance(teams, dict):
        team1 = teams.get("1") if isinstance(teams.get("1"), dict) else {}
        form_list = team1.get("form_list") if isinstance(team1.get("form_list"), list) else []
        if active_form_id <= 0:
            active_form_id = int(team1.get("form_id", 1) or 1)
    if active_form_id <= 0:
        active_form_id = 1

    slots_and_partners: list[tuple[int, dict[str, Any]]] = []
    seen_slots: set[int] = set()
    for entry in form_list:
        if isinstance(entry, dict):
            slot = int(entry.get("key", 0))
            p_uid = str(entry.get("value", ""))
        else:
            slot = int(entry[0])
            p_uid = str(entry[1])
        p = by_uid.get(p_uid)
        if 1 <= slot <= 9 and slot not in seen_slots and p is not None:
            seen_slots.add(slot)
            slots_and_partners.append((slot, p))

    if not slots_and_partners:
        for slot, p in zip(DEFAULT_PLAYER_SLOTS, partners[:5]):
            slots_and_partners.append((slot, p))

    camps = []
    for _slot, p in slots_and_partners:
        try:
            p_cid_i = int(p.get("cid", 0) or 0)
        except (TypeError, ValueError):
            p_cid_i = 0
        camps.append(int((partner_cfg.get(str(p_cid_i), {}) or {}).get("camp", 1) or 1))
    camp_bonus = formula_engine.compute_camp_bonuses(camps, camp_combo_cfg)

    units: list[CombatUnit] = []
    for slot, p in slots_and_partners:
        try:
            cid = int(p.get("cid", 0) or 0)
        except (TypeError, ValueError):
            cid = 0
        lv = int(p.get("level", 65))
        star = int(p.get("star", 6))
        extra_attrs = player_state.get_partner_extra_attrs(state, p, include_talents_poten=True)
        spec = _safe_partner_combat_spec(
            cid,
            level=lv,
            star=star,
            camp_bonus=camp_bonus,
            extra_attrs=extra_attrs or None,
        )
        unit_cid = cid if str(cid) in partner_cfg else int(spec.get("resolved_cid", ENEMY_POOL[0]) or ENEMY_POOL[0])
        carry = str(p.get("carry") or spec["carry"])
        skin_row = skin_cfg.get(carry)
        spec_res_prefix = str((skin_cfg.get(str(spec["carry"])) or {}).get("res_id", ""))[:6]
        carry_res_prefix = str(skin_row.get("res_id", ""))[:6] if isinstance(skin_row, dict) else ""
        if not isinstance(skin_row, dict) or (
            spec_res_prefix and carry_res_prefix and carry_res_prefix != spec_res_prefix
        ):
            carry = spec["carry"]
        f_bonus = _compute_formation_combat_bonus(active_form_id, slot, formation_cfg)
        unit_hp = max(1, int(round(spec["hp"] * (1.0 + f_bonus["hp"]))))
        unit_atk = max(1, int(round(spec["atk"] * (1.0 + f_bonus["atk"]))))
        unit_def = max(0, int(round(spec["defense"] * (1.0 + f_bonus["def"]))))
        unit_spd = max(1, int(round(spec["speed"] * (1.0 + f_bonus["spd"]))))
        p_uid_str = str(p.get("uid", f"p_{slot}"))
        u_obj = _make_combat_unit(
            idx=slot,
            side=0,
            uid=p_uid_str,
            cid=unit_cid,
            level=lv,
            star=star,
            spec=spec,
            carry=carry,
            max_hp=unit_hp,
            atk=unit_atk,
            defense=unit_def,
            speed=unit_spd,
            power=int(spec["power"]),
            partner_cfg=partner_cfg,
            passive_cfg=passive_cfg,
            extra_passive_ids=_collect_partner_extra_passive_ids(state, p_uid_str),
        )
        u_obj.formation_id = active_form_id
        if f_bonus["crit"] > 0.0:
            u_obj.rates["2301"] = min(1.0, float(u_obj.rates.get("2301", 0.0)) + f_bonus["crit"])
        units.append(u_obj)
    return units


_CAMPAIGN_ROSTER_CACHE: dict[int, list[int]] | None = None


def _get_campaign_roster_by_camp(
    partner_cfg: dict[str, Any],
    skin_cfg: dict[str, Any],
) -> dict[int, list[int]]:
    """Build deterministic camp-grouped pool of real playable 5-star+ beasts from partnerConfig."""
    global _CAMPAIGN_ROSTER_CACHE
    if _CAMPAIGN_ROSTER_CACHE is not None:
        return _CAMPAIGN_ROSTER_CACHE
    by_camp: dict[int, list[int]] = {1: [], 2: [], 3: [], 4: [], 5: []}
    for k, row in sorted(partner_cfg.items()):
        if not str(k).isdigit() or not isinstance(row, dict):
            continue
        cid = int(k)
        qual = int(row.get("quality", 0) or 0)
        name = str(row.get("name", "") or "")
        sg = row.get("skill_group")
        if qual < 5 or not isinstance(sg, dict) or not sg:
            continue
        if any(tok in name for tok in ("木桩", "异兽", "测试", "碎片")):
            continue
        camp = int(row.get("camp", 1) or 1)
        if camp not in by_camp:
            camp = 1
        # Keep unique base species (cid // 100) preferring highest-star variant present
        by_camp[camp].append(cid)
    # Deduplicate by species prefix keeping deterministic representative per camp
    cleaned: dict[int, list[int]] = {}
    for camp, cids in by_camp.items():
        seen_sp: set[int] = set()
        picked: list[int] = []
        for cid in sorted(cids, reverse=True):
            sp = cid // 100
            if sp in seen_sp:
                continue
            seen_sp.add(sp)
            picked.append(cid)
        cleaned[camp] = sorted(picked) if picked else list(ENEMY_POOL)
    _CAMPAIGN_ROSTER_CACHE = cleaned
    return cleaned


def _pick_campaign_enemy_cids(pass_num: int, partner_cfg: dict[str, Any], skin_cfg: dict[str, Any]) -> list[int]:
    """Select chapter-themed, stage-varied real enemy lineup for campaign stage ``pass_num``."""
    by_camp = _get_campaign_roster_by_camp(partner_cfg, skin_cfg)
    chapter = max(1, (int(pass_num) - 1) // 10 + 1)
    primary_camp = ((chapter - 1) % 5) + 1
    secondary_camp = (primary_camp % 5) + 1
    pri_pool = by_camp.get(primary_camp) or list(ENEMY_POOL)
    sec_pool = by_camp.get(secondary_camp) or list(ENEMY_POOL)
    count = 3 if pass_num <= 5 else (4 if pass_num <= 15 else 5)

    chosen: list[int] = []
    # Boss stages (every 5th stage) pick a distinct high-index elite lead
    seed = int(pass_num) * 17 + chapter * 31
    for i in range(count):
        pool = pri_pool if (i < (count + 1) // 2) else sec_pool
        idx = (seed + i * 7 + (3 if (pass_num % 5 == 0 and i == 0) else 0)) % len(pool)
        cand = pool[idx]
        if cand in chosen:
            for alt in pool:
                if alt not in chosen:
                    cand = alt
                    break
        chosen.append(cand)
    return chosen


def _build_enemy_units(
    pass_num: int,
    player_units: list[CombatUnit],
    skin_cfg: dict[str, Any],
    stage_lv: int = 1,
) -> list[CombatUnit]:
    partner_cfg = get_table("partnerConfig")
    passive_cfg = get_table("passiveSkillConfig")
    camp_combo_cfg = get_table("campCombinationConfig")

    avg_p_hp = sum(u.max_hp for u in player_units) / max(1, len(player_units))
    avg_p_atk = sum(u.atk for u in player_units) / max(1, len(player_units))
    avg_p_def = sum(u.defense for u in player_units) / max(1, len(player_units))
    avg_p_spd = sum(u.speed for u in player_units) / max(1, len(player_units))

    prog = min(max(0, int(pass_num) - 1), 200) / 200.0
    is_boss_stage = (int(pass_num) % 5 == 0)
    hp_ratio = (0.56 if is_boss_stage else 0.50) + 0.24 * prog
    atk_ratio = (0.68 if is_boss_stage else 0.62) + 0.24 * prog
    def_ratio = 0.68 + 0.20 * prog
    spd_ratio = 0.86 + 0.10 * prog

    enemy_lv = max(max(1, int(stage_lv or 1)), min(200, 3 + int(pass_num * 0.85)))
    enemy_star = min(13, 3 + (max(1, int(pass_num)) - 1) // 20 + (1 if (is_boss_stage and pass_num >= 10) else 0))

    stage_cids = _pick_campaign_enemy_cids(pass_num, partner_cfg, skin_cfg)
    enemy_camps = [
        int((partner_cfg.get(str(cid), {}) or {}).get("camp", 1))
        for cid in stage_cids
    ]
    enemy_camp_bonus = formula_engine.compute_camp_bonuses(enemy_camps, camp_combo_cfg)

    units: list[CombatUnit] = []
    for i, (slot, cid) in enumerate(zip(ENEMY_SLOTS, stage_cids)):
        spec = _safe_partner_combat_spec(
            cid,
            level=enemy_lv,
            star=enemy_star,
            camp_bonus=enemy_camp_bonus,
        )
        carry = spec["carry"]
        if carry not in skin_cfg:
            carry = next(iter(skin_cfg.keys()), "1020501")

        hp_bias = 1.12 if spec["orienta"] == 2 else (0.92 if spec["orienta"] == 1 else 1.0)
        if is_boss_stage and i == 0:
            hp_bias *= 1.15
        atk_bias = 0.85 if spec["orienta"] == 2 else 1.05
        max_hp = max(1000, int(round(avg_p_hp * hp_ratio * hp_bias)))
        atk = max(100, int(round(avg_p_atk * atk_ratio * atk_bias)))
        defense = max(50, int(round(avg_p_def * def_ratio)))
        speed = max(50, int(round(avg_p_spd * spd_ratio - i * 4)))
        power = max(1000, int(round(spec["power"] * (0.68 + 0.12 * prog))))

        units.append(
            _make_combat_unit(
                idx=slot,
                side=1,
                uid=f"e_{pass_num}_{slot}",
                cid=cid,
                level=enemy_lv,
                star=enemy_star,
                spec=spec,
                carry=carry,
                max_hp=max_hp,
                atk=atk,
                defense=defense,
                speed=speed,
                power=power,
                partner_cfg=partner_cfg,
                passive_cfg=passive_cfg,
            )
        )
    return units


def _build_generic_enemy_units(
    enemy_cids: list[int] | tuple[int, ...],
    player_units: list[CombatUnit],
    skin_cfg: dict[str, Any],
    enemy_scale: float = 1.0,
    enemy_level: int | None = None,
    enemy_star: int | None = None,
    enemy_target_power: int | None = None,
) -> list[CombatUnit]:
    partner_cfg = get_table("partnerConfig")
    passive_cfg = get_table("passiveSkillConfig")
    camp_combo_cfg = get_table("campCombinationConfig")

    raw_cids = [int(c) for c in (enemy_cids or []) if int(c) > 0]
    if not raw_cids:
        raw_cids = list(ENEMY_POOL)

    valid_cids = [c if str(c) in partner_cfg else ENEMY_POOL[0] for c in raw_cids[: len(ALL_ENEMY_SLOTS)]]

    if enemy_level is not None:
        lv = max(1, int(enemy_level))
    elif player_units:
        lv = max(1, int(round(sum(u.level for u in player_units) / len(player_units))))
    else:
        lv = 60

    if enemy_star is not None:
        st = max(0, min(17, int(enemy_star)))
    elif player_units:
        st = max(0, min(17, int(round(sum(u.star for u in player_units) / len(player_units)))))
    else:
        st = 5

    enemy_camps = [
        int((partner_cfg.get(str(cid), {}) or {}).get("camp", 1))
        for cid in valid_cids
    ]
    enemy_camp_bonus = formula_engine.compute_camp_bonuses(enemy_camps, camp_combo_cfg)

    specs: list[tuple[int, int, dict[str, Any]]] = []
    for slot, cid in zip(ALL_ENEMY_SLOTS, valid_cids):
        spec = _safe_partner_combat_spec(cid, level=lv, star=st, camp_bonus=enemy_camp_bonus)
        specs.append((slot, cid, spec))

    scale = max(0.05, float(enemy_scale))
    if enemy_target_power is not None and int(enemy_target_power) > 0 and specs:
        base_sum = sum(max(1, int(sp["power"])) for _, _, sp in specs)
        scale = max(0.05, (float(enemy_target_power) / float(base_sum)) * scale)

    spd_scale = max(0.75, min(1.35, scale ** 0.25))

    units: list[CombatUnit] = []
    for slot, cid, spec in specs:
        carry = spec["carry"]
        if carry not in skin_cfg:
            carry = next(iter(skin_cfg.keys()), "1020501")

        max_hp = max(1, int(round(spec["hp"] * scale)))
        atk = max(1, int(round(spec["atk"] * scale)))
        defense = max(0, int(round(spec["defense"] * scale)))
        speed = max(1, int(round(spec["speed"] * spd_scale)))
        power = max(1, int(round(spec["power"] * scale)))

        units.append(
            _make_combat_unit(
                idx=slot,
                side=1,
                uid=f"eg_{slot}_{cid}",
                cid=cid,
                level=lv,
                star=st,
                spec=spec,
                carry=carry,
                max_hp=max_hp,
                atk=atk,
                defense=defense,
                speed=speed,
                power=power,
                partner_cfg=partner_cfg,
                passive_cfg=passive_cfg,
            )
        )
    return units


def _player_info_dict(u: CombatUnit) -> dict[str, Any]:
    return {
        "idx": u.idx,
        "cid": u.cid,
        "hp": f"{u.max_hp}_{u.max_hp}_0",
        "carry": u.carry,
        "level": u.level,
        "sp": 0,
        "uid": u.uid,
        "scale": "1",
        "xl_skills": "",
        "is_by": 0,
        "act_def_spe": f"{u.atk}_{u.defense}_{u.speed}",
        "awaken": "",
        "fashion_code": 0,
    }


def _normalize_awards(awards: Any) -> list[dict[str, Any]]:
    normalized: list[dict[str, Any]] = []
    for entry in awards or []:
        if isinstance(entry, dict):
            cid = entry.get("key", entry.get("cid", 0))
            val = entry.get("value", entry.get("count", 0))
        else:
            cid = entry[0]
            val = entry[1]
        val_int = int(val)
        if int(cid) > 0 and val_int > 0:
            normalized.append({"key": str(cid), "value": val_int})
    return normalized


def _effective_fighter_stats(unit: CombatUnit) -> formula_engine.FighterStats:
    """Build dynamic FighterStats reflecting stacked atk/def/crit/cdmg/anti-crit/dr/hit/dodge/block statuses."""
    atk_mul = 1.0 + float(unit.passive_dmg_up or 0.0)
    def_mul = 1.0
    dr_bonus = float(unit.passive_dr_up or 0.0)
    crit_bonus = 0.0
    anti_crit_bonus = 0.0
    cdmg_bonus = float(unit.passive_crit_dmg or 0.0)
    hit_bonus = 0.0
    dodge_bonus = float(unit.passive_dodge_up or 0.0)
    block_bonus = 0.0
    under_ctrl = False
    for st in unit.statuses:
        if st.get("rounds", 0) <= 0:
            continue
        stacks = max(1, int(st.get("stacks", 1)))
        kind = st["kind"]
        if kind in _CONTROL_KINDS:
            under_ctrl = True
        if kind == "atk_up":
            atk_mul += float(st.get("pct", 0.15)) * stacks
        elif kind == "atk_down":
            atk_mul = max(0.35, atk_mul - float(st.get("pct", 0.15)) * stacks)
        elif kind == "crit_up":
            crit_bonus += float(st.get("pct", 0.15)) * stacks
        elif kind == "crit_down":
            crit_bonus -= float(st.get("pct", 0.10)) * stacks
        elif kind == "crit_dmg_up":
            cdmg_bonus += float(st.get("pct", 0.20)) * stacks
        elif kind == "crit_dmg_down":
            cdmg_bonus -= float(st.get("pct", 0.25)) * stacks
        elif kind == "anti_crit_up":
            anti_crit_bonus += float(st.get("pct", 0.15)) * stacks
        elif kind == "def_up":
            def_mul += float(st.get("pct", 0.15)) * stacks
        elif kind == "def_down":
            def_mul = max(0.2, def_mul - float(st.get("pct", 0.20)) * stacks)
        elif kind == "dr_up":
            dr_bonus += float(st.get("pct", 0.15)) * stacks
        elif kind == "hit_up":
            hit_bonus += float(st.get("pct", 0.15)) * stacks
        elif kind == "acc_down":
            hit_bonus -= float(st.get("pct", 0.10)) * stacks
        elif kind == "dodge_up":
            dodge_bonus += float(st.get("pct", 0.15)) * stacks
        elif kind == "dodge_down":
            dodge_bonus -= float(st.get("pct", 0.20)) * stacks
        elif kind == "block_up":
            block_bonus += float(st.get("pct", 0.15)) * stacks
    if under_ctrl and float(unit.when_ctrl_dr or 0.0) > 0.0:
        dr_bonus += float(unit.when_ctrl_dr)

    rates = dict(unit.rates)
    if dr_bonus != 0.0:
        rates["2208"] = max(0.0, min(0.80, float(rates.get("2208", 0.0)) + dr_bonus))
    if crit_bonus != 0.0:
        rates["2301"] = max(0.0, min(1.0, float(rates.get("2301", 0.0)) + crit_bonus))
    if anti_crit_bonus != 0.0:
        rates["2302"] = max(0.0, min(0.85, float(rates.get("2302", 0.0)) + anti_crit_bonus))
    if cdmg_bonus != 0.0:
        rates["2217"] = max(-0.5, min(2.5, float(rates.get("2217", 0.0)) + cdmg_bonus))
    if hit_bonus != 0.0:
        rates["2303"] = max(-0.5, min(2.0, float(rates.get("2303", 0.0)) + hit_bonus))
    if dodge_bonus != 0.0:
        rates["2304"] = max(0.0, min(0.85, float(rates.get("2304", 0.0)) + dodge_bonus))
    if block_bonus != 0.0:
        rates["2307"] = max(0.0, min(0.85, float(rates.get("2307", 0.0)) + block_bonus))

    return formula_engine.FighterStats(
        atk=max(1, int(round(unit.atk * atk_mul))),
        defense=max(0, int(round(unit.defense * def_mul))),
        rates=rates,
    )


def _is_ctrl_immune(unit: CombatUnit) -> bool:
    """Return True if ``unit`` has permanent passive or active control immunity."""
    if unit.immune_ctrl:
        return True
    return any(st["kind"] == "immune_ctrl" and st.get("rounds", 0) > 0 for st in unit.statuses)


def _is_invincible(unit: CombatUnit) -> bool:
    """Return True if ``unit`` currently has active invincible (无敌) status."""
    return any(st["kind"] == "invincible" and st.get("rounds", 0) > 0 for st in unit.statuses)


def _has_no_revive(unit: CombatUnit) -> bool:
    """Return True if ``unit`` has active 禁止复活 status."""
    return any(st["kind"] == "no_revive" and st.get("rounds", 0) > 0 for st in unit.statuses)


def _effective_reflect_pct(unit: CombatUnit) -> float:
    """Return combined reflect percentage from passive reflect_pct and active reflect_shield status."""
    pct = max(0.0, float(unit.reflect_pct or 0.0))
    for st in unit.statuses:
        if st["kind"] == "reflect_shield" and st.get("rounds", 0) > 0:
            pct = max(pct, float(st.get("pct", 0.15) or 0.15))
    return min(0.50, pct)


def _attach_status(
    target: CombatUnit,
    *,
    kind: str,
    category: str,
    buff_id: str,
    rounds: int,
    pct: float,
    atk_snapshot: int,
    source_unit: CombatUnit,
    buff_cfg: dict[str, Any] | None = None,
    stackable: bool | None = None,
    max_stacks: int = 3,
    undispellable: bool = False,
    full_block: bool = False,
) -> bool:
    """Attach, refresh, or stack (per buffConfig.superposition) a status effect on ``target``."""
    if kind in _CONTROL_KINDS and _is_ctrl_immune(target):
        return False
    if kind in _CONTROL_KINDS and float(target.ctrl_negate_atk_up or 0.0) > 0.0:
        # e.g. 陆吾 猛虎之心: negate control and gain +10% ATK for 2 rounds
        _attach_status(
            target,
            kind="atk_up",
            category="stat",
            buff_id="301065212",
            rounds=2,
            pct=float(target.ctrl_negate_atk_up),
            atk_snapshot=target.atk,
            source_unit=target,
            buff_cfg=buff_cfg,
            stackable=True,
            max_stacks=5,
        )
        return False
    if kind == "mark" and max_stacks < 10:
        max_stacks = 10
    if stackable is None:
        if isinstance(buff_cfg, dict) and str(buff_id) in buff_cfg:
            row = buff_cfg[str(buff_id)]
            if isinstance(row, dict) and "superposition" in row and row["superposition"] is not None:
                is_stackable = int(row["superposition"] or 0) != 0
            else:
                # 2026 buffConfig omits "superposition": defensive/immunity/control statuses refresh only;
                # DoT, HoT, mark, heal_up, and standard stat modifiers stack up to max_stacks.
                _non_stack_kinds = (
                    "dr_up",
                    "def_up",
                    "invincible",
                    "death_lock",
                    "immune_ctrl",
                    "reflect_shield",
                    "heal_block",
                    "no_revive",
                    "counterattack",
                    "dodge_up",
                    "anti_crit_up",
                    "block_up",
                )
                is_stackable = not (
                    category == "control"
                    or kind in _CONTROL_KINDS
                    or kind in _non_stack_kinds
                )
        else:
            is_stackable = True
    else:
        is_stackable = bool(stackable)

    for existing in target.statuses:
        if existing["kind"] == kind:
            existing["rounds"] = max(int(existing["rounds"]), int(rounds))
            existing["pct"] = max(float(existing["pct"]), float(pct))
            existing["atk_snapshot"] = max(int(existing["atk_snapshot"]), int(atk_snapshot))
            existing["source_unit"] = source_unit
            existing["undispellable"] = bool(existing.get("undispellable") or undispellable)
            if full_block:
                existing["full_block"] = True
            if is_stackable:
                existing["stacks"] = min(max(1, int(max_stacks)), int(existing.get("stacks", 1)) + 1)
            return True
    target.statuses.append(
        {
            "kind": kind,
            "category": category,
            "buff_id": buff_id,
            "rounds": int(rounds),
            "pct": float(pct),
            "atk_snapshot": int(atk_snapshot),
            "stacks": 1,
            "source_unit": source_unit,
            "undispellable": bool(undispellable),
            "full_block": bool(full_block),
        }
    )
    return True


def _compute_conditional_modifiers(
    actor: CombatUnit,
    target: CombatUnit,
    skill_conds: list[dict[str, Any]],
) -> tuple[float, float]:
    """Compute (dmg_multiplier, crit_bonus) from actor's conditional passives & active skill (including stacks)."""
    dmg_bonus = 0.0
    crit_bonus = 0.0
    hp_ratio = target.hp / max(1, target.max_hp)
    actor_hp_ratio = actor.hp / max(1, actor.max_hp)
    target_stacks: dict[str, int] = {}
    max_debuff_stacks = 0
    total_debuff_count = 0
    for st in target.statuses:
        if st.get("rounds", 0) > 0:
            sk = st["kind"]
            stc = max(1, int(st.get("stacks", 1)))
            target_stacks[sk] = max(target_stacks.get(sk, 0), stc)
            if sk in _NEGATIVE_KINDS:
                max_debuff_stacks = max(max_debuff_stacks, stc)
                total_debuff_count += stc
    target_kinds = set(target_stacks.keys())
    has_any_debuff = max_debuff_stacks > 0

    for eff in (*actor.cond_passives, *skill_conds):
        etype = eff.get("type")
        if etype == "low_hp_dmg":
            if hp_ratio < float(eff.get("hp_lt", 0.4)):
                dmg_bonus += float(eff.get("dmg_bonus", 0.2))
        elif etype == "high_hp_dmg":
            if hp_ratio > float(eff.get("hp_gt", 0.6)):
                dmg_bonus += float(eff.get("dmg_bonus", 0.2))
        elif etype == "high_hp_crit":
            if actor_hp_ratio > float(eff.get("hp_gt", 0.8)):
                crit_bonus += float(eff.get("crit_bonus", 0.2))
        elif etype == "slower_dmg":
            if _effective_speed(target) < _effective_speed(actor):
                dmg_bonus += float(eff.get("dmg_bonus", 0.2))
        elif etype == "debuff_count_dmg":
            if total_debuff_count > 0:
                dmg_bonus += min(0.50, float(eff.get("dmg_bonus", 0.05)) * total_debuff_count)
        elif etype == "buff_count_dmg":
            actor_buff_cnt = sum(
                max(1, int(st.get("stacks", 1)))
                for st in actor.statuses
                if st.get("rounds", 0) > 0 and st.get("kind") in _POSITIVE_KINDS
            )
            if actor_buff_cnt > 0:
                dmg_bonus += min(1.0, float(eff.get("dmg_bonus", 0.06)) * actor_buff_cnt)
        elif etype == "orienta_dmg":
            if target.orienta == int(eff.get("orienta", 0)):
                dmg_bonus += float(eff.get("dmg_bonus", 0.15))
        elif etype in ("status_crit", "status_dmg"):
            sk = eff.get("status_kind", "any_debuff")
            if sk == "any_debuff":
                stc = max_debuff_stacks if has_any_debuff else 0
            elif sk == "any_dot":
                stc = max((target_stacks.get(dk, 0) for dk in _DOT_KINDS), default=0)
            else:
                stc = target_stacks.get(sk, 0) if sk in target_kinds else 0
            if stc > 0:
                if etype == "status_crit":
                    crit_bonus += float(eff.get("crit_bonus", 0.15)) * (1.0 + 0.25 * (stc - 1))
                else:
                    dmg_bonus += float(eff.get("dmg_bonus", 0.20)) * (1.0 + 0.25 * (stc - 1))
        elif etype == "ctrl_dmg":
            if any(k in _CONTROL_KINDS for k in target_kinds):
                dmg_bonus += float(eff.get("dmg_bonus", 0.20))
        elif etype == "ctrl_crit":
            if any(k in _CONTROL_KINDS for k in target_kinds):
                crit_bonus += float(eff.get("crit_bonus", 0.30))

    # Stacked mark debuff (神印 / 月光印记 / 灵印 / 黑岩印记) increases incoming damage slightly per stack
    mark_stacks = target_stacks.get("mark", 0)
    if mark_stacks > 0:
        dmg_bonus += min(0.50, 0.05 * mark_stacks)

    return 1.0 + dmg_bonus, crit_bonus


def _tick_turn_end_statuses(unit: CombatUnit) -> None:
    """Decrement all non-DoT/non-HoT statuses by 1 round and expire those reaching 0 (clear dead units)."""
    if unit.hp <= 0:
        unit.statuses = []
        unit.shield_hp = 0
        return
    next_statuses: list[dict[str, Any]] = []
    has_shield = False
    for st in unit.statuses:
        if st["category"] not in ("dot", "hot"):
            st["rounds"] -= 1
        if st["rounds"] > 0:
            next_statuses.append(st)
            if st["kind"] == "shield":
                has_shield = True
    unit.statuses = next_statuses
    if not has_shield:
        unit.shield_hp = 0


def _grant_shield(
    target: CombatUnit,
    *,
    shield_amt: int,
    buff_id: str,
    rounds: int,
    caster: CombatUnit,
) -> int:
    """Add ``shield_amt`` to ``target.shield_hp`` (capped at 2x max_hp) and attach/refresh the shield status."""
    if target.hp <= 0:
        return 0
    amt = max(1, int(shield_amt))
    cap = max(1, int(target.max_hp) * 2)
    target.shield_hp = min(cap, int(target.shield_hp) + amt)
    _attach_status(
        target,
        kind="shield",
        category="stat",
        buff_id=buff_id,
        rounds=max(1, int(rounds)),
        pct=0.0,
        atk_snapshot=caster.atk,
        source_unit=caster,
    )
    return amt


def _apply_damage_with_shield(
    target: CombatUnit,
    dmg: int,
    *,
    clamp_min_one: bool = False,
    ignore_shield: bool = False,
    ignore_death_lock: bool = False,
) -> tuple[int, int]:
    """Absorb ``dmg`` via ``target.shield_hp`` before subtracting HP; enforces invincible & per-battle death_lock."""
    if _is_invincible(target):
        return 0, 0
    raw_dmg = max(0, int(dmg))
    if float(target.single_hit_cap_pct or 0.0) > 0.0 and raw_dmg > 0:
        hit_cap = max(1, int(round(target.max_hp * float(target.single_hit_cap_pct))))
        raw_dmg = min(raw_dmg, hit_cap)
    if ignore_shield:
        absorbed = 0
    else:
        absorbed = min(max(0, int(target.shield_hp)), raw_dmg)
        target.shield_hp = max(0, int(target.shield_hp) - absorbed)
        if target.shield_hp == 0:
            target.statuses = [st for st in target.statuses if st["kind"] != "shield"]
    hp_dmg = raw_dmg - absorbed
    if clamp_min_one and hp_dmg >= target.hp:
        hp_dmg = max(0, target.hp - 1)
    elif not ignore_death_lock and target.hp > 0 and hp_dmg >= target.hp:
        has_dl_buff = any(st["kind"] == "death_lock" and st.get("rounds", 0) > 0 for st in target.statuses)
        dl_cap = min(2, max(int(target.death_lock_max or 0), 1 if has_dl_buff else 0))
        if dl_cap > 0 and int(target.death_lock_used or 0) < dl_cap:
            target.death_lock_used = int(target.death_lock_used or 0) + 1
            if has_dl_buff:
                target.statuses = [st for st in target.statuses if st["kind"] != "death_lock"]
            hp_dmg = max(0, target.hp - 1)
    target.hp = max(0, target.hp - hp_dmg)
    return hp_dmg, absorbed


def _remaining_shield_rounds(target: CombatUnit) -> int:
    for st in target.statuses:
        if st["kind"] == "shield" and st.get("rounds", 0) > 0:
            return int(st["rounds"])
    return 0


def _fmt_dmg_hurt(code: str, hp_dmg: int) -> str:
    """Format damage hurt string without producing '-0' when damage is fully absorbed or negated."""
    d = max(0, int(hp_dmg))
    return f"{code}_0" if d == 0 else f"{code}_-{d}"


def _merge_same_wave_atk1_datas(datas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Merge contiguous non-damaging + healing/buffing ``atk==1`` rows for the same ``idx`` in one wave.

    Never merges backward across an intervening damage/HP-changing row for the same ``idx`` (so sequences like
    ``[903_0(H0), 903_-D(H1), 903_0(H1)]`` preserve chronological HP integrity and get monotonic ``atk`` 1, 2, 3).
    """
    if len(datas) <= 1:
        return datas
    out: list[dict[str, Any]] = []
    last_idx_pos: dict[int, int] = {}
    for entry in datas:
        uidx = int(entry.get("idx", -1))
        entry_hurt = str(entry.get("hurt", ""))
        entry_is_zero = entry_hurt in ("903_0", "904_0", "902_0")
        entry_is_heal = entry_hurt.startswith(("906_", "907_"))
        merged = False
        if (
            uidx in last_idx_pos
            and int(entry.get("atk", 1)) == 1
            and (entry_is_zero or entry_is_heal)
        ):
            prev = out[last_idx_pos[uidx]]
            if int(prev.get("atk", 1)) == 1:
                prev_hurt = str(prev.get("hurt", ""))
                prev_is_zero = prev_hurt in ("903_0", "904_0", "902_0")
                prev_is_non_dmg = prev_is_zero or prev_hurt.startswith(("906_", "907_"))
                same_hp_for_zero = (not entry_is_zero) or (
                    int(entry.get("hp", prev.get("hp", 0))) == int(prev.get("hp", 0))
                )
                if same_hp_for_zero and ((entry_is_zero and prev_is_non_dmg) or (entry_is_heal and prev_is_zero)):
                    prev_buffs = list(prev.get("buffs") or [])
                    prev_buffs.extend(entry.get("buffs") or [])
                    prev["buffs"] = prev_buffs
                    if not entry_is_zero:
                        prev["hurt"] = entry["hurt"]
                    prev["hp"] = int(entry.get("hp", prev.get("hp", 0)))
                    merged = True
        if not merged:
            out.append(entry)
            last_idx_pos[uidx] = len(out) - 1
    seen_per_idx: dict[int, int] = {}
    for entry in out:
        uidx = int(entry.get("idx", -1))
        prev_cnt = seen_per_idx.get(uidx, 0)
        cur_atk = int(entry.get("atk", 1) or 1)
        if prev_cnt > 0 and cur_atk <= prev_cnt:
            cur_atk = prev_cnt + 1
            entry["atk"] = cur_atk
        seen_per_idx[uidx] = max(prev_cnt + 1, cur_atk)
    return out


def _cleanse_unit(unit: CombatUnit, max_remove: int = 999, *, force: bool = False) -> list[str]:
    """Remove up to ``max_remove`` dispellable negative statuses (or all on ``force``) from ``unit``."""
    removed: list[str] = []
    kept: list[dict[str, Any]] = []
    for st in unit.statuses:
        if (
            len(removed) < max_remove
            and st["kind"] in _NEGATIVE_KINDS
            and (force or not st.get("undispellable"))
        ):
            removed.append(st["kind"])
        else:
            kept.append(st)
    unit.statuses = kept
    return removed


def _dispel_unit(unit: CombatUnit, max_remove: int = 999) -> list[str]:
    """Dispel up to ``max_remove`` dispellable positive statuses (buffs/shield/regen) from ``unit``."""
    removed: list[str] = []
    kept: list[dict[str, Any]] = []
    for st in unit.statuses:
        if (
            len(removed) < max_remove
            and st["kind"] in _POSITIVE_KINDS
            and not st.get("undispellable")
        ):
            removed.append(st["kind"])
            if st["kind"] == "shield":
                unit.shield_hp = 0
        else:
            kept.append(st)
    unit.statuses = kept
    return removed


def _apply_shenqi_opener(
    player_units: list[CombatUnit],
    enemy_units: list[CombatUnit],
    player_shenqi: dict[str, Any] | None,
    buff_ids: dict[str, str],
) -> dict[str, Any] | None:
    """Trigger equipped artifact aura/opener on bout 1 when ``player_shenqi`` has an active artifact."""
    if not isinstance(player_shenqi, dict) or not player_units:
        return None
    raw_unl = player_shenqi.get("unlocked")
    unlocked = [int(x) for x in (raw_unl if isinstance(raw_unl, list) else []) if str(x).isdigit()]
    active_id = int(player_shenqi.get("active_id", 0) or 0)
    if active_id <= 0 and unlocked:
        active_id = unlocked[0]
    if active_id <= 0 or (unlocked and active_id not in unlocked):
        return None

    levels = player_shenqi.get("levels") if isinstance(player_shenqi.get("levels"), dict) else {}
    stars = player_shenqi.get("stars") if isinstance(player_shenqi.get("stars"), dict) else {}
    art_lv = max(1, int(levels.get(str(active_id), 1) or 1))
    art_star = max(0, int(stars.get(str(active_id), 0) or 0))
    lead = player_units[0]
    pct = min(0.28, 0.05 + 0.01 * min(art_lv, 15) + 0.02 * min(art_star, 5))

    # Artifact archetype differentiation by active_id:
    # mod 3 == 1: offense (atk_up + crit_up + shield)
    # mod 3 == 2: defense (stronger shield + dr_up)
    # mod 3 == 0: support/control (shield + spd_up + atk_up)
    archetype = int(active_id) % 3
    shield_mul = 1.15 if archetype == 2 else 0.80

    datas: list[dict[str, Any]] = []
    for ally in player_units:
        if ally.hp <= 0:
            continue
        sh_amt = max(1, int(round(ally.max_hp * pct * shield_mul)))
        _grant_shield(ally, shield_amt=sh_amt, buff_id=buff_ids["shield"], rounds=2, caster=lead)
        tags = [f"{buff_ids['shield']}#{sh_amt}#2#{lead.idx}"]
        if archetype == 2:
            _attach_status(
                ally, kind="dr_up", category="stat", buff_id=buff_ids["dr_up"],
                rounds=2, pct=min(0.25, pct), atk_snapshot=lead.atk, source_unit=lead,
            )
            tags.append(f"{buff_ids['dr_up']}#0#2#{lead.idx}")
        elif archetype == 0:
            _attach_status(
                ally, kind="spd_up", category="stat", buff_id=buff_ids["spd_up"],
                rounds=2, pct=min(0.25, pct), atk_snapshot=lead.atk, source_unit=lead,
            )
            _attach_status(
                ally, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"],
                rounds=2, pct=pct, atk_snapshot=lead.atk, source_unit=lead,
            )
            tags.append(f"{buff_ids['spd_up']}#0#2#{lead.idx}")
            tags.append(f"{buff_ids['atk_up']}#0#2#{lead.idx}")
        else:
            _attach_status(
                ally, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"],
                rounds=2, pct=pct, atk_snapshot=lead.atk, source_unit=lead,
            )
            _attach_status(
                ally, kind="crit_up", category="stat", buff_id=buff_ids["crit_up"],
                rounds=2, pct=min(0.25, pct * 0.8), atk_snapshot=lead.atk, source_unit=lead,
            )
            tags.append(f"{buff_ids['atk_up']}#0#2#{lead.idx}")
            tags.append(f"{buff_ids['crit_up']}#0#2#{lead.idx}")
        datas.append(
            {
                "idx": ally.idx,
                "hurt": "903_0",
                "buffs": tags,
                "atk": 1,
                "hp": int(ally.hp),
            }
        )
    if not datas:
        return None
    skill_cfg = get_table("skillConfig") or {}
    cand_sid = 300101411 + max(0, active_id - 1) * 1000
    if str(cand_sid) in skill_cfg:
        skill_id = cand_sid
    elif "300101411" in skill_cfg:
        skill_id = 300101411
    else:
        skill_id = lead.atk_id
    return {
        "bout": 1,
        "atk_affect": {
            "skill_id": skill_id,
            "datas": datas,
            "idx": lead.idx,
            "ext": [],
        },
        "enemy_affects": [],
        "buffs": [],
        "sp": 0,
    }


def _effective_speed(unit: CombatUnit) -> int:
    """Return dynamic speed incorporating active ``spd_up`` and ``spd_down`` statuses."""
    spd_mul = 1.0
    for st in unit.statuses:
        if st.get("rounds", 0) <= 0:
            continue
        stacks = max(1, int(st.get("stacks", 1)))
        kind = st["kind"]
        if kind == "spd_up":
            spd_mul += float(st.get("pct", 0.10)) * stacks
        elif kind == "spd_down":
            spd_mul -= float(st.get("pct", 0.10)) * stacks
    return max(1, int(round(max(0, int(unit.speed)) * max(0.25, spd_mul))))


def _compute_heal_multiplier(unit: CombatUnit) -> float:
    """Compute effective healing received multiplier: 0.0 under full 禁疗 (heal_block), else clamped [0.10, 2.50]."""
    bonus = float(unit.passive_heal_up or 0.0)
    if float(unit.on_healed_boost_pct or 0.0) > 0.0 and float(unit.on_healed_boost_prob or 0.0) > 0.0:
        bonus += float(unit.on_healed_boost_pct) * float(unit.on_healed_boost_prob)
    malus = 0.0
    for st in unit.statuses:
        if st.get("rounds", 0) <= 0:
            continue
        stacks = max(1, int(st.get("stacks", 1)))
        kind = st["kind"]
        if kind == "heal_block" or (
            kind == "anti_heal" and (st.get("full_block") or float(st.get("pct", 0.0)) >= 1.0)
        ):
            return 0.0
        if kind == "heal_up":
            bonus += float(st.get("pct", 0.20)) * stacks
        elif kind == "anti_heal":
            malus += float(st.get("pct", 0.30)) * stacks
        elif kind == "curse":
            malus += 0.25 * stacks
    return max(0.10, min(2.50, 1.0 + bonus - malus))


def _apply_heal(healer: CombatUnit, target: CombatUnit, raw_heal: int) -> int:
    """Apply overflow-safe healing to an alive ``target`` and credit ``healer.heal_done`` (0 when blocked)."""
    if target.hp <= 0 or int(raw_heal) <= 0:
        return 0
    cap_per_hit = max(1, int(target.max_hp) * 2)
    heal_amt = min(cap_per_hit, int(raw_heal))
    target.hp = min(int(target.max_hp), max(1, int(target.hp) + heal_amt))
    healer.heal_done += heal_amt
    return heal_amt


def _resolve_max_bouts(fight_type: int, fight_currency: dict[str, Any] | None = None) -> int:
    """Resolve official ``fightCurrencyConfig.fight_client[fight_type].round_max`` (clamped 1..99)."""
    fc = fight_currency if isinstance(fight_currency, dict) else get_table("fightCurrencyConfig")
    client_row = ((fc or {}).get("fight_client") or {}).get(str(int(fight_type))) or {}
    raw = client_row.get("round_max", 15)
    try:
        val = int(raw or 15)
    except (TypeError, ValueError):
        val = 15
    return max(1, min(99, val))


def _apply_opening_auras(
    player_units: list[CombatUnit],
    enemy_units: list[CombatUnit],
    buff_ids: dict[str, str],
    buff_cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Apply bout-1 opening aura passives (开局 / 战斗开始) and return opener wave entries."""
    waves: list[dict[str, Any]] = []
    skill_cfg = get_table("skillConfig")
    for owner in sorted(player_units + enemy_units, key=lambda u: u.idx):
        if owner.hp <= 0 or not owner.opening_auras:
            continue
        allies = player_units if owner.side == 0 else enemy_units
        foes = enemy_units if owner.side == 0 else player_units
        by_skill: dict[int, list[dict[str, Any]]] = {}
        for aura in owner.opening_auras:
            sid = int(aura.get("skill_id", 0) or owner.atk_id)
            by_skill.setdefault(sid, []).append(aura)

        for sid, aura_list in by_skill.items():
            target_tags: dict[int, list[str]] = {}
            target_ref: dict[int, CombatUnit] = {}
            for aura in aura_list:
                scope = aura.get("scope", "self")
                alive_foes = [u for u in foes if u.hp > 0]
                alive_allies = [u for u in allies if u.hp > 0]
                if scope == "enemies":
                    tgts = alive_foes
                elif scope == "front_row_enemies":
                    tgts = [u for u in alive_foes if _relative_slot(u.idx) in (1, 2, 3)] or alive_foes
                elif scope == "back_row_enemies":
                    tgts = [u for u in alive_foes if _relative_slot(u.idx) in (7, 8, 9)] or alive_foes
                elif scope == "same_camp":
                    tgts = [u for u in alive_allies if u.camp == owner.camp]
                elif scope == "front_row_allies":
                    tgts = [u for u in alive_allies if _relative_slot(u.idx) in (1, 2, 3)] or alive_allies
                elif scope == "back_row_allies":
                    tgts = [u for u in alive_allies if _relative_slot(u.idx) in (7, 8, 9)] or alive_allies
                elif scope == "highest_atk_ally":
                    tgts = [max(alive_allies, key=lambda u: (_effective_fighter_stats(u).atk, -u.idx))] if alive_allies else [owner]
                elif scope == "lowest_hp_ally":
                    tgts = [min(alive_allies, key=lambda u: (u.hp / max(1, u.max_hp), u.hp, u.idx))] if alive_allies else [owner]
                elif scope == "allies":
                    tgts = alive_allies
                else:
                    tgts = [owner]

                kind = aura["kind"]
                bid = buff_ids[kind]
                rnds = max(1, int(aura.get("rounds", 2)))
                pct = float(aura.get("pct", 0.15))
                for tgt in tgts:
                    if _attach_status(
                        tgt,
                        kind=kind,
                        category=aura.get("category", "stat"),
                        buff_id=bid,
                        rounds=rnds,
                        pct=pct,
                        atk_snapshot=owner.atk,
                        source_unit=owner,
                        buff_cfg=buff_cfg,
                        undispellable=bool(aura.get("undispellable", False)),
                    ):
                        target_ref[tgt.idx] = tgt
                        target_tags.setdefault(tgt.idx, []).append(f"{bid}#0#{rnds}#{owner.idx}")

            if target_tags:
                datas = [
                    {
                        "idx": tidx,
                        "hurt": "903_0",
                        "buffs": tags,
                        "atk": 1,
                        "hp": int(target_ref[tidx].hp),
                    }
                    for tidx, tags in sorted(target_tags.items())
                ]
                valid_sid = sid if (sid and str(sid) in skill_cfg) else owner.atk_id
                waves.append(
                    {
                        "bout": 1,
                        "atk_affect": {
                            "skill_id": valid_sid,
                            "datas": datas,
                            "idx": owner.idx,
                            "ext": [],
                        },
                        "enemy_affects": [],
                        "buffs": [],
                        "sp": 0,
                    }
                )
    return waves


def _apply_holy_beast_and_car_openers(
    player_units: list[CombatUnit],
    player_holy_beast: dict[str, Any] | None,
    player_cars: dict[str, Any] | None,
    buff_ids: dict[str, str],
    buff_cfg: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Emit bout-1 opener waves for active Holy Beasts (神兽) and equipped 法宝 (partner_cars)."""
    if not player_units:
        return []
    waves: list[dict[str, Any]] = []
    lead = player_units[0]

    # 1. Holy Beast team blessing
    if isinstance(player_holy_beast, dict):
        beasts = [b for b in (player_holy_beast.get("beasts") or []) if isinstance(b, dict) and int(b.get("activation", 1) or 0) == 1]
        team_ids = {str(x) for x in (player_holy_beast.get("team") or []) if str(x) and str(x) != "0"}
        active_beasts = [b for b in beasts if not team_ids or str(b.get("id", "")) in team_ids]
        if active_beasts:
            avg_lv = sum(max(1, int(b.get("lv", 1) or 1)) for b in active_beasts) / len(active_beasts)
            avg_star = sum(max(1, int(b.get("star", 1) or 1)) for b in active_beasts) / len(active_beasts)
            pct = min(0.25, 0.04 + 0.005 * min(20.0, avg_lv) + 0.015 * min(5.0, avg_star))
            datas: list[dict[str, Any]] = []
            for ally in player_units:
                if ally.hp <= 0:
                    continue
                _attach_status(
                    ally, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"],
                    rounds=2, pct=pct, atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                )
                _attach_status(
                    ally, kind="heal_up", category="stat", buff_id=buff_ids["heal_up"],
                    rounds=2, pct=pct, atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                )
                datas.append(
                    {
                        "idx": ally.idx,
                        "hurt": "903_0",
                        "buffs": [f"{buff_ids['atk_up']}#0#2#{lead.idx}", f"{buff_ids['heal_up']}#0#2#{lead.idx}"],
                        "atk": 1,
                        "hp": int(ally.hp),
                    }
                )
            if datas:
                waves.append(
                    {
                        "bout": 1,
                        "atk_affect": {"skill_id": lead.atk_id, "datas": datas, "idx": lead.idx, "ext": []},
                        "enemy_affects": [],
                        "buffs": [],
                        "sp": 0,
                    }
                )

    # 2. Equipped 法宝 (partner_cars) opening shield on wearers
    if isinstance(player_cars, dict) and player_cars:
        car_datas: list[dict[str, Any]] = []
        for ally in player_units:
            if ally.hp <= 0 or not player_cars.get(ally.uid):
                continue
            sh_amt = max(1, int(round(ally.max_hp * 0.08)))
            _grant_shield(ally, shield_amt=sh_amt, buff_id=buff_ids["shield"], rounds=2, caster=ally)
            car_datas.append(
                {
                    "idx": ally.idx,
                    "hurt": "903_0",
                    "buffs": [f"{buff_ids['shield']}#{sh_amt}#2#{ally.idx}"],
                    "atk": 1,
                    "hp": int(ally.hp),
                }
            )
        if car_datas:
            waves.append(
                {
                    "bout": 1,
                    "atk_affect": {"skill_id": lead.atk_id, "datas": car_datas, "idx": lead.idx, "ext": []},
                    "enemy_affects": [],
                    "buffs": [],
                    "sp": 0,
                }
            )

    return waves


def _apply_shenqi_bout_skill(
    bout: int,
    player_units: list[CombatUnit],
    enemy_units: list[CombatUnit],
    player_shenqi: dict[str, Any] | None,
    buff_ids: dict[str, str],
    buff_cfg: dict[str, Any],
    rng: random.Random,
    *,
    guarantee_win: bool = False,
) -> dict[str, Any] | None:
    """Trigger equipped artifact's real ``lookerConfig`` -> ``skillConfig[4010*]`` active skill on bouts 3, 6, 9, 12, 15."""
    if bout < 3 or (bout - 3) % 3 != 0 or not isinstance(player_shenqi, dict):
        return None
    alive_players = [u for u in player_units if u.hp > 0]
    alive_enemies = [f for f in enemy_units if f.hp > 0]
    if not alive_players or not alive_enemies:
        return None
    raw_unl = player_shenqi.get("unlocked")
    unlocked = [int(x) for x in (raw_unl if isinstance(raw_unl, list) else []) if str(x).isdigit()]
    active_id = int(player_shenqi.get("active_id", 0) or 0)
    if active_id <= 0 and unlocked:
        active_id = unlocked[0]
    if active_id <= 0:
        return None

    looker_tbl = (get_table("lookerConfig") or {}).get("looker") or {}
    art_key = str(((active_id - 1) % 6) + 1)
    art_row = looker_tbl.get(str(active_id)) or looker_tbl.get(art_key) or {}
    levels = player_shenqi.get("levels") if isinstance(player_shenqi.get("levels"), dict) else {}
    art_lv = max(0, min(15, int(levels.get(str(active_id), 1) or 1) - 1))
    skills_map = art_row.get("skills") if isinstance(art_row, dict) else None
    skill_id = 0
    if isinstance(skills_map, dict):
        for sk_k, sk_v in sorted(skills_map.items(), key=lambda x: int(x[0]) if str(x[0]).isdigit() else 999):
            if isinstance(sk_v, dict) and int(sk_v.get("level", 0) or 0) <= art_lv:
                skill_id = int(sk_v.get("skill_id", 0) or 0)
    skill_cfg = get_table("skillConfig") or {}
    if not skill_id or str(skill_id) not in skill_cfg:
        skill_id = 401000000 + int(art_key) * 1000 + min(16, max(1, art_lv + 1))
    sk_row = skill_cfg.get(str(skill_id))
    if not isinstance(sk_row, dict):
        return None
    eff_dec = str(sk_row.get("effect_dec", "") or "")
    lead = alive_players[0]
    t_mode, t_max, a_mode, a_max = _refine_skill_targeting(eff_dec, "rand_n", 2)
    m_flat = re.search(r"造成\s*(\d+)\s*点伤害", eff_dec)
    flat_dmg = int(m_flat.group(1)) if m_flat else 1200
    # Scale artifact impact proportionally with player team ATK while respecting official flat floor
    avg_atk = sum(u.atk for u in alive_players) / max(1, len(alive_players))
    art_dmg = max(flat_dmg, int(round(avg_atk * (0.45 + 0.04 * art_lv))))
    st_list = _parse_skill_statuses(eff_dec)

    tgts = alive_enemies if t_mode == "all" else rng.sample(alive_enemies, min(len(alive_enemies), max(1, t_max)))
    datas: list[dict[str, Any]] = []
    for foe in tgts:
        if foe.hp <= 0:
            continue
        hp_d, abs_d = _apply_damage_with_shield(foe, art_dmg)
        lead.dmg_dealt += hp_d + abs_d
        foe.dmg_taken += hp_d + abs_d
        f_tags: list[str] = []
        if abs_d > 0:
            f_tags.append(f"{buff_ids['shield']}#-{abs_d}#{_remaining_shield_rounds(foe)}#{foe.idx}")
        if foe.hp > 0:
            for se in st_list:
                if se.get("target") == "enemy" and rng.random() < float(se.get("prob", 1.0)):
                    bid = buff_ids.get(se["kind"], buff_ids["atk_down"])
                    if _attach_status(
                        foe, kind=se["kind"], category=se["category"], buff_id=bid,
                        rounds=int(se.get("rounds", 2)), pct=float(se.get("pct", 0.20)),
                        atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                    ):
                        f_tags.append(f"{bid}#0#{int(se.get('rounds', 2))}#{lead.idx}")
        datas.append({"idx": foe.idx, "hurt": _fmt_dmg_hurt("903", hp_d), "buffs": f_tags, "atk": 1, "hp": int(foe.hp)})
        if foe.hp == 0:
            rev_f = _try_trigger_revive(foe, buff_ids)
            if rev_f > 0:
                datas.append({"idx": foe.idx, "hurt": f"906_{rev_f}", "buffs": [f"{buff_ids['nirvana']}#{rev_f}#2#{foe.idx}"], "atk": 2, "hp": int(foe.hp)})

    # Ally heal (神农鼎/女娲石) or ally crit_up (射日弓)
    m_ah = re.search(r"回复\s*(\d+(?:\.\d+)?)%生命", eff_dec)
    if m_ah:
        h_pct = min(0.30, max(0.03, float(m_ah.group(1)) / 100.0))
        a_tgts = _select_ally_targets(lead, alive_players, a_mode, a_max, rng, injured_only=True)
        for al in a_tgts:
            hm = _compute_heal_multiplier(al)
            if hm > 0.0:
                hd = _apply_heal(lead, al, max(1, int(round(al.max_hp * h_pct * hm))))
                if hd > 0:
                    datas.append({"idx": al.idx, "hurt": f"906_{hd}", "buffs": [], "atk": 1, "hp": int(al.hp)})
    for se in st_list:
        if se.get("target") in ("ally_atk", "ally_hp", "self") and rng.random() < float(se.get("prob", 1.0)):
            a_tgts = _select_ally_targets(lead, alive_players, a_mode, a_max, rng)
            bid = buff_ids.get(se["kind"], buff_ids["crit_up"])
            for al in a_tgts:
                if _attach_status(
                    al, kind=se["kind"], category=se["category"], buff_id=bid,
                    rounds=int(se.get("rounds", 2)), pct=float(se.get("pct", 0.10)),
                    atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                ):
                    datas.append({"idx": al.idx, "hurt": "903_0", "buffs": [f"{bid}#0#{int(se.get('rounds', 2))}#{lead.idx}"], "atk": 1, "hp": int(al.hp)})
    if not datas:
        return None
    datas = _merge_same_wave_atk1_datas(datas)
    safe_sid = _client_safe_skill_id(skill_id, lead.atk_id, skill_cfg)
    return {
        "bout": bout,
        "atk_affect": {"skill_id": safe_sid, "datas": datas, "idx": lead.idx, "ext": []},
        "enemy_affects": [],
        "buffs": [],
        "sp": 0,
    }


def _apply_holy_beast_bout_skill(
    bout: int,
    player_units: list[CombatUnit],
    enemy_units: list[CombatUnit],
    player_holy_beast: dict[str, Any] | None,
    buff_ids: dict[str, str],
    buff_cfg: dict[str, Any],
    priority_map: dict[str, list[int]],
    rng: random.Random,
) -> dict[str, Any] | None:
    """Trigger deployed Holy Beast's real ``skillConfig[3020*]`` active skill on bouts 2, 5, 8, 11, 14."""
    if bout < 2 or (bout - 2) % 3 != 0 or not isinstance(player_holy_beast, dict):
        return None
    alive_players = [u for u in player_units if u.hp > 0]
    alive_enemies = [f for f in enemy_units if f.hp > 0]
    if not alive_players or not alive_enemies:
        return None
    beasts = [b for b in (player_holy_beast.get("beasts") or []) if isinstance(b, dict) and int(b.get("activation", 1) or 0) == 1]
    team_ids = {str(x) for x in (player_holy_beast.get("team") or []) if str(x) and str(x) != "0"}
    active_beasts = [b for b in beasts if not team_ids or str(b.get("id", "")) in team_ids]
    if not active_beasts:
        return None

    chosen = active_beasts[((bout - 2) // 3) % len(active_beasts)]
    bid_num = max(1, int(chosen.get("id", 1) or 1))
    b_star = max(1, min(5, int(chosen.get("star", 1) or 1)))
    b_lv = max(1, int(chosen.get("lv", 1) or 1))
    fam = ((bid_num - 1) % 12) + 1
    sid = 302000000 + fam * 1000 + b_star
    skill_cfg = get_table("skillConfig") or {}
    sk_row = skill_cfg.get(str(sid))
    if not isinstance(sk_row, dict):
        return None
    eff_dec = str(sk_row.get("effect_dec", "") or "")
    lead = alive_players[0]
    t_mode, t_max, a_mode, a_max = _refine_skill_targeting(eff_dec, "rand_n", 3)
    st_list = _parse_skill_statuses(eff_dec)
    cond_list = _parse_cond_effects(eff_dec)
    is_heal_skill = ("回复等同于" in eff_dec or ("回复" in eff_dec and "伤害" not in eff_dec))
    avg_atk = sum(u.atk for u in alive_players) / max(1, len(alive_players))
    hb_power_scale = 0.55 + 0.015 * min(60, b_lv) + 0.08 * b_star

    datas: list[dict[str, Any]] = []
    if is_heal_skill:
        a_tgts = _select_ally_targets(lead, alive_players, a_mode, a_max, rng, injured_only=True) or [lead]
        for al in a_tgts:
            hm = _compute_heal_multiplier(al)
            if hm > 0.0:
                bonus = 1.20 if (al.hp / max(1, al.max_hp) < 0.20) else 1.0
                hd = _apply_heal(lead, al, max(1, int(round(avg_atk * hb_power_scale * bonus * hm))))
                if hd > 0:
                    datas.append({"idx": al.idx, "hurt": f"906_{hd}", "buffs": [], "atk": 1, "hp": int(al.hp)})
    else:
        tgts = _select_targets(lead, alive_enemies, priority_map, t_mode, t_max, rng)
        for foe in tgts:
            if foe.hp <= 0:
                continue
            cd_mul, _ = _compute_conditional_modifiers(lead, foe, cond_list)
            raw_d = max(1, int(round(avg_atk * hb_power_scale * cd_mul)))
            hp_d, abs_d = _apply_damage_with_shield(foe, raw_d)
            lead.dmg_dealt += hp_d + abs_d
            foe.dmg_taken += hp_d + abs_d
            f_tags: list[str] = []
            if abs_d > 0:
                f_tags.append(f"{buff_ids['shield']}#-{abs_d}#{_remaining_shield_rounds(foe)}#{foe.idx}")
            if foe.hp > 0:
                for se in st_list:
                    if se.get("target") == "enemy" and rng.random() < float(se.get("prob", 1.0)):
                        bid = buff_ids.get(se["kind"], buff_ids["def_down"])
                        if _attach_status(
                            foe, kind=se["kind"], category=se["category"], buff_id=bid,
                            rounds=int(se.get("rounds", 2)), pct=float(se.get("pct", 0.15)),
                            atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                        ):
                            f_tags.append(f"{bid}#0#{int(se.get('rounds', 2))}#{lead.idx}")
            datas.append({"idx": foe.idx, "hurt": _fmt_dmg_hurt("903", hp_d), "buffs": f_tags, "atk": 1, "hp": int(foe.hp)})
            if foe.hp == 0:
                rev_f = _try_trigger_revive(foe, buff_ids)
                if rev_f > 0:
                    datas.append({"idx": foe.idx, "hurt": f"906_{rev_f}", "buffs": [f"{buff_ids['nirvana']}#{rev_f}#2#{foe.idx}"], "atk": 2, "hp": int(foe.hp)})

    # Ally buffs / cleanse from Holy Beast skill (白羽鹰/角蝰蛇/铁甲鳄龟/疾风猎鹰)
    for se in st_list:
        if se.get("target") in ("ally_atk", "ally_hp", "self") and rng.random() < float(se.get("prob", 1.0)):
            am = "highest_atk" if se.get("target") == "ally_atk" else a_mode
            a_tgts = _select_ally_targets(lead, alive_players, am, a_max, rng)
            bid = buff_ids.get(se["kind"], buff_ids["atk_up"])
            for al in a_tgts:
                if se["kind"] == "cleanse":
                    if _cleanse_unit(al, max_remove=1):
                        datas.append({"idx": al.idx, "hurt": "903_0", "buffs": [f"{bid}#0#1#{lead.idx}"], "atk": 1, "hp": int(al.hp)})
                elif _attach_status(
                    al, kind=se["kind"], category=se["category"], buff_id=bid,
                    rounds=int(se.get("rounds", 2)), pct=float(se.get("pct", 0.12)),
                    atk_snapshot=lead.atk, source_unit=lead, buff_cfg=buff_cfg,
                ):
                    datas.append({"idx": al.idx, "hurt": "903_0", "buffs": [f"{bid}#0#{int(se.get('rounds', 2))}#{lead.idx}"], "atk": 1, "hp": int(al.hp)})

    if not datas:
        return None
    datas = _merge_same_wave_atk1_datas(datas)
    # 3020* entries lack skill_action in config.data; emit lead.atk_id so Egret FightControl always animates cleanly
    return {
        "bout": bout,
        "atk_affect": {"skill_id": lead.atk_id, "datas": datas, "idx": lead.idx, "ext": []},
        "enemy_affects": [],
        "buffs": [],
        "sp": 0,
    }


def _try_trigger_revive(unit: CombatUnit, buff_ids: dict[str, str]) -> int:
    """Trigger once-per-battle revive passive if ``unit`` just dropped to 0 HP (blocked by 禁止复活)."""
    if unit.hp > 0 or unit.revive_pct <= 0.0 or unit.revive_used or _has_no_revive(unit):
        return 0
    unit.revive_used = True
    unit.shield_hp = 0
    _cleanse_unit(unit, force=True)
    heal_amt = max(1, int(round(unit.max_hp * unit.revive_pct)))
    unit.hp = min(unit.max_hp, heal_amt)
    unit.heal_done += heal_amt
    _attach_status(
        unit,
        kind="dr_up",
        category="stat",
        buff_id=buff_ids.get("nirvana", buff_ids["dr_up"]),
        rounds=2,
        pct=0.20,
        atk_snapshot=unit.atk,
        source_unit=unit,
    )
    return heal_amt


def _client_safe_skill_id(skill_id: int, fallback_atk_id: int, skill_cfg: dict[str, Any] | None = None) -> int:
    """Guard against official config.data skillConfig entries whose ``power_effect`` is a bare int.

    In client ``main.min_35a9ab42.js``, FightControl calls ``r.power_effect && r.power_effect.map(...)``.
    All 18 Camp-4 skills (巨灵神/哮天/后羿/羲和) store ``power_effect`` as an int rather than an array,
    causing a runtime TypeError and 40657 combat timeout unless normalized. Falling back to the unit's
    crash-safe ``atk_id`` preserves 100% of simulated skill damage/buffs/marks while guaranteeing
    0-error playback in Egret FightControl.
    """
    sc = skill_cfg if isinstance(skill_cfg, dict) else get_table("skillConfig")
    row = (sc or {}).get(str(int(skill_id)))
    if isinstance(row, dict):
        pe = row.get("power_effect")
        if pe is not None and pe != 0 and not isinstance(pe, list):
            return int(fallback_atk_id)
    return int(skill_id)


def _simulate_battle(
    player_units: list[CombatUnit],
    enemy_units: list[CombatUnit],
    *,
    battle_id: int,
    lname: str,
    rname: str,
    awards: list[dict[str, Any]],
    rng: random.Random,
    buff_cfg: dict[str, Any],
    priority_map: dict[str, list[int]],
    coeffs: dict[str, float],
    guarantee_win: bool = False,
    write_json: bool = False,
    player_shenqi: dict[str, Any] | None = None,
    player_holy_beast: dict[str, Any] | None = None,
    player_cars: dict[str, Any] | None = None,
    max_bouts: int = 15,
) -> dict[str, Any]:
    all_units = player_units + enemy_units
    team_power = sum(u.power for u in player_units)
    buff_ids = _resolve_buff_ids(buff_cfg)
    skill_cfg_tbl = get_table("skillConfig")

    wave_infos: list[dict[str, Any]] = []
    shenqi_wave = _apply_shenqi_opener(player_units, enemy_units, player_shenqi, buff_ids)
    if shenqi_wave is not None:
        wave_infos.append(shenqi_wave)
    wave_infos.extend(_apply_opening_auras(player_units, enemy_units, buff_ids, buff_cfg))
    wave_infos.extend(
        _apply_holy_beast_and_car_openers(player_units, player_holy_beast, player_cars, buff_ids, buff_cfg)
    )
    final_bout = 1
    bout_limit = max(1, min(99, int(max_bouts or 15)))
    ramp_start = max(2, bout_limit // 2) if bout_limit < 12 else 7

    for bout in range(1, bout_limit + 1):
        final_bout = bout
        for _u in all_units:
            _u.chase_count_in_bout = 0
        acted_idxs: set[int] = set()
        while True:
            ready = [u for u in all_units if u.hp > 0 and u.idx not in acted_idxs]
            if not ready:
                break
            actor = max(ready, key=lambda u: (_effective_speed(u), -u.idx))
            acted_idxs.add(actor.idx)
            foes = enemy_units if actor.side == 0 else player_units
            allies = player_units if actor.side == 0 else enemy_units
            if not any(f.hp > 0 for f in foes):
                break

            # 0. Per-turn-start passives (e.g. 林中仙女 heal, 祝融 burn, 夔牛 low-HP DR, 灵鲲 mark, 流沙之王 stacks)
            if actor.turn_start_passives and actor.hp > 0:
                ts_datas: list[dict[str, Any]] = []
                for tsp in actor.turn_start_passives:
                    act_t = tsp.get("action")
                    if act_t == "heal_lowest_ally":
                        if rng.random() < float(tsp.get("prob", 1.0)):
                            inj = _select_ally_targets(actor, allies, "lowest_hp", 1, rng, injured_only=True)
                            if inj:
                                ht_ts = inj[0]
                                hm_ts = _compute_heal_multiplier(ht_ts)
                                if hm_ts > 0.0:
                                    h_raw_ts = max(1, int(round(actor.atk * float(tsp.get("pct", 0.40)) * hm_ts)))
                                    h_done_ts = _apply_heal(actor, ht_ts, h_raw_ts)
                                    if h_done_ts > 0:
                                        ts_datas.append({"idx": ht_ts.idx, "hurt": f"906_{h_done_ts}", "buffs": [], "atk": 1, "hp": int(ht_ts.hp)})
                    elif act_t == "heal_all_allies":
                        if rng.random() < float(tsp.get("prob", 1.0)):
                            for ht_ts in [a for a in allies if 0 < a.hp < a.max_hp]:
                                hm_ts = _compute_heal_multiplier(ht_ts)
                                if hm_ts > 0.0:
                                    h_raw_ts = max(1, int(round(ht_ts.max_hp * float(tsp.get("pct", 0.05)) * hm_ts)))
                                    h_done_ts = _apply_heal(actor, ht_ts, h_raw_ts)
                                    if h_done_ts > 0:
                                        ts_datas.append({"idx": ht_ts.idx, "hurt": f"906_{h_done_ts}", "buffs": [], "atk": 1, "hp": int(ht_ts.hp)})
                    elif act_t == "cleanse_random_ally":
                        alive_al = [a for a in allies if a.hp > 0]
                        if alive_al:
                            ct_al = rng.choice(alive_al)
                            if _cleanse_unit(ct_al, max_remove=2):
                                ts_datas.append({"idx": ct_al.idx, "hurt": "903_0", "buffs": [f"{buff_ids['cleanse']}#0#1#{actor.idx}"], "atk": 1, "hp": int(ct_al.hp)})
                    elif act_t in ("buff_lowest_ally", "buff_random_ally"):
                        alive_al = [a for a in allies if a.hp > 0]
                        if alive_al:
                            bt_al = min(alive_al, key=lambda u: (u.hp / max(1, u.max_hp), u.idx)) if act_t == "buff_lowest_ally" else rng.choice(alive_al)
                            bk = str(tsp.get("kind", "atk_up"))
                            bbid = buff_ids.get(bk, buff_ids["atk_up"])
                            brnds = max(1, int(tsp.get("rounds", 1)))
                            if _attach_status(bt_al, kind=bk, category="stat", buff_id=bbid, rounds=brnds, pct=float(tsp.get("pct", 0.12)), atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg):
                                ts_datas.append({"idx": bt_al.idx, "hurt": "903_0", "buffs": [f"{bbid}#0#{brnds}#{actor.idx}"], "atk": 1, "hp": int(bt_al.hp)})
                    elif act_t == "self_random_def_buff":
                        pick_dr = rng.random() < 0.5
                        sk_r = "dr_up" if pick_dr else "anti_crit_up"
                        sp_r = float(tsp.get("dr_pct", 0.10) if pick_dr else tsp.get("ac_pct", 0.15))
                        rbid = buff_ids.get(sk_r, buff_ids["dr_up"])
                        if _attach_status(actor, kind=sk_r, category="stat", buff_id=rbid, rounds=1, pct=sp_r, atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg):
                            ts_datas.append({"idx": actor.idx, "hurt": "903_0", "buffs": [f"{rbid}#0#1#{actor.idx}"], "atk": 1, "hp": int(actor.hp)})
                    elif act_t == "debuff_random_enemy":
                        alive_f = [f for f in foes if f.hp > 0]
                        if alive_f and rng.random() < float(tsp.get("prob", 1.0)):
                            ft_ts = rng.choice(alive_f)
                            dk = str(tsp.get("kind", "burn"))
                            dbid = buff_ids.get(dk, buff_ids["burn"])
                            drnds = max(1, int(tsp.get("rounds", 2)))
                            dpct = float(tsp.get("pct", 0.15))
                            dstacks = max(1, min(3, int(tsp.get("stacks", 1))))
                            applied_any = False
                            for _ in range(dstacks):
                                if _attach_status(
                                    ft_ts,
                                    kind=dk,
                                    category=str(tsp.get("category", "dot")),
                                    buff_id=dbid,
                                    rounds=drnds,
                                    pct=dpct,
                                    atk_snapshot=actor.atk,
                                    source_unit=actor,
                                    buff_cfg=buff_cfg,
                                ):
                                    applied_any = True
                            if applied_any:
                                ts_datas.append({"idx": ft_ts.idx, "hurt": "903_0", "buffs": [f"{dbid}#0#{drnds}#{actor.idx}"], "atk": 1, "hp": int(ft_ts.hp)})
                    elif act_t == "low_hp_self_dr":
                        if actor.hp / max(1, actor.max_hp) < float(tsp.get("hp_lt", 0.50)):
                            dr_bid = buff_ids["dr_up"]
                            dr_rnds = max(1, int(tsp.get("rounds", 1)))
                            if _attach_status(
                                actor,
                                kind="dr_up",
                                category="stat",
                                buff_id=dr_bid,
                                rounds=dr_rnds,
                                pct=float(tsp.get("pct", 0.25)),
                                atk_snapshot=actor.atk,
                                source_unit=actor,
                                buff_cfg=buff_cfg,
                            ):
                                ts_datas.append({"idx": actor.idx, "hurt": "903_0", "buffs": [f"{dr_bid}#0#{dr_rnds}#{actor.idx}"], "atk": 1, "hp": int(actor.hp)})
                    elif act_t == "self_buff":
                        if rng.random() < float(tsp.get("prob", 1.0)):
                            sk_ts = str(tsp.get("kind", "atk_up"))
                            sbid = buff_ids.get(sk_ts, buff_ids["atk_up"])
                            srnds = max(1, int(tsp.get("rounds", 2)))
                            if _attach_status(
                                actor,
                                kind=sk_ts,
                                category="stat",
                                buff_id=sbid,
                                rounds=srnds,
                                pct=float(tsp.get("pct", 0.10)),
                                atk_snapshot=actor.atk,
                                source_unit=actor,
                                buff_cfg=buff_cfg,
                                stackable=True,
                                max_stacks=6,
                            ):
                                ts_datas.append({"idx": actor.idx, "hurt": "903_0", "buffs": [f"{sbid}#0#{srnds}#{actor.idx}"], "atk": 1, "hp": int(actor.hp)})
                if ts_datas:
                    ts_datas = _merge_same_wave_atk1_datas(ts_datas)
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {"skill_id": 300999991, "datas": ts_datas, "idx": actor.idx, "ext": []},
                            "enemy_affects": [],
                            "buffs": [],
                            "sp": 0,
                        }
                    )

            # 1. Tick active DoTs first (via wave.buffs), then HoT regen (via single 906_ heal row in datas — never in wave.buffs)
            turn_wave_buffs: list[str] = []
            dot_revived = 0
            regen_healed = 0
            revived_in_dot = False
            for st in actor.statuses:
                stacks = max(1, int(st.get("stacks", 1)))
                if st["category"] == "dot" and st["rounds"] > 0 and actor.hp > 0 and not revived_in_dot:
                    dot_pct = float(st.get("pct", 0.0) or 0.0)
                    if dot_pct <= 0.0 and isinstance(buff_cfg, dict):
                        brow = buff_cfg.get(str(st.get("buff_id", ""))) or {}
                        try:
                            dot_pct = abs(float(brow.get("effect_value", 0.15) or 0.15))
                        except (TypeError, ValueError):
                            dot_pct = 0.15
                    if _is_invincible(actor):
                        st["rounds"] -= 1
                        turn_wave_buffs.append(f"{st['buff_id']}#0#{max(0, st['rounds'])}")
                    else:
                        dot_dmg = max(1, int(round(st["atk_snapshot"] * max(0.05, dot_pct) * stacks)))
                        d_clamp = bool(
                            guarantee_win
                            and actor.side == 0
                            and sum(1 for u in player_units if u.hp > 0) <= 2
                        )
                        dot_hp, dot_abs = _apply_damage_with_shield(actor, dot_dmg, clamp_min_one=d_clamp)
                        dot_total = dot_hp + dot_abs
                        st["source_unit"].dmg_dealt += dot_total
                        actor.dmg_taken += dot_total
                        st["rounds"] -= 1
                        turn_wave_buffs.append(f"{st['buff_id']}#{-dot_hp if dot_hp > 0 else 0}#{max(0, st['rounds'])}")
                        if dot_abs > 0:
                            turn_wave_buffs.append(
                                f"{buff_ids['shield']}#-{dot_abs}#{_remaining_shield_rounds(actor)}"
                            )
                        if actor.hp == 0:
                            rev = _try_trigger_revive(actor, buff_ids)
                            if rev > 0:
                                dot_revived = rev
                                revived_in_dot = True
            for st in actor.statuses:
                stacks = max(1, int(st.get("stacks", 1)))
                if st["category"] == "hot" and st["rounds"] > 0 and actor.hp > 0 and not revived_in_dot:
                    h_mul_hot = _compute_heal_multiplier(actor)
                    if h_mul_hot > 0.0:
                        reg_amt = max(1, int(round(st["atk_snapshot"] * st["pct"] * stacks * h_mul_hot)))
                        reg_amt = _apply_heal(st["source_unit"], actor, reg_amt)
                    else:
                        reg_amt = 0
                    st["rounds"] -= 1
                    regen_healed += reg_amt
            remaining_statuses = [st for st in actor.statuses if st["rounds"] > 0]
            if actor.hp <= 0:
                # Preserve no_revive & statuses until _emit_death_trigger_wave processes and clears them.
                if _has_no_revive(actor):
                    setattr(actor, "_no_revive_dead", True)
                actor.shield_hp = 0
            elif revived_in_dot:
                actor.statuses = [st for st in remaining_statuses if st["kind"] not in _NEGATIVE_KINDS]
            else:
                actor.statuses = remaining_statuses

            def _emit_death_trigger_wave(dead_unit: CombatUnit) -> None:
                if dead_unit.hp > 0:
                    return
                if _has_no_revive(dead_unit):
                    setattr(dead_unit, "_no_revive_dead", True)
                dead_unit.statuses = []
                dead_unit.shield_hp = 0
                d_allies = player_units if dead_unit.side == 0 else enemy_units
                d_foes = enemy_units if dead_unit.side == 0 else player_units

                # Teammate-death / battlefield-death revenge & buff passives (once per actual death)
                if not dead_unit.death_revenge_processed:
                    dead_unit.death_revenge_processed = True
                    rev_datas: list[dict[str, Any]] = []
                    for surv in all_units:
                        if surv.hp <= 0 or surv is dead_unit or not surv.ally_death_effects:
                            continue
                        same_side = (surv.side == dead_unit.side)
                        s_tags: list[str] = []
                        for aeff in surv.ally_death_effects:
                            if aeff.get("scope") == "ally" and not same_side:
                                continue
                            ekind = str(aeff.get("kind", "atk_up"))
                            ebid = buff_ids.get("revenge") if ekind == "atk_up" else buff_ids.get(ekind, buff_ids["atk_up"])
                            ernds = max(1, int(aeff.get("rounds", 3)))
                            epct = float(aeff.get("pct", 0.12))
                            emst = max(1, int(aeff.get("max_stacks", 4)))
                            if _attach_status(
                                surv,
                                kind=ekind,
                                category="stat",
                                buff_id=ebid,
                                rounds=ernds,
                                pct=epct,
                                atk_snapshot=surv.atk,
                                source_unit=surv,
                                buff_cfg=buff_cfg,
                                stackable=True,
                                max_stacks=emst,
                            ):
                                s_tags.append(f"{ebid}#0#{ernds}#{surv.idx}")
                            rg_add = int(aeff.get("rage", 0) or 0)
                            if rg_add > 0:
                                surv.rage = min(surv.rage_max, int(surv.rage) + rg_add)
                        if s_tags:
                            rev_datas.append(
                                {"idx": surv.idx, "hurt": "903_0", "buffs": s_tags, "atk": 1, "hp": int(surv.hp)}
                            )
                    if rev_datas:
                        rev_datas = _merge_same_wave_atk1_datas(rev_datas)
                        wave_infos.append(
                            {
                                "bout": bout,
                                "atk_affect": {"skill_id": 300999991, "datas": rev_datas, "idx": dead_unit.idx, "ext": []},
                                "enemy_affects": [],
                                "buffs": [],
                                "sp": 0,
                            }
                        )

                if dead_unit.death_triggered or not dead_unit.death_effects:
                    return
                dead_unit.death_triggered = True
                d_datas: list[dict[str, Any]] = []
                chained_deaths: list[CombatUnit] = []
                for deff in dead_unit.death_effects:
                    dkind = deff["kind"]
                    pct = float(deff.get("pct", 0.30))
                    if dkind == "death_heal":
                        base_val = dead_unit.atk if deff.get("by_atk") else dead_unit.max_hp
                        for ally in d_allies:
                            if ally.hp > 0:
                                h_mul_d = _compute_heal_multiplier(ally)
                                if h_mul_d <= 0.0:
                                    continue
                                h_amt = max(1, int(round(base_val * pct * h_mul_d)))
                                h_amt = _apply_heal(dead_unit, ally, h_amt)
                                if h_amt > 0:
                                    d_datas.append({"idx": ally.idx, "hurt": f"906_{h_amt}", "buffs": [], "atk": 1, "hp": int(ally.hp)})
                    elif dkind == "death_shield":
                        base_val = dead_unit.atk if deff.get("by_atk") else dead_unit.max_hp
                        s_amt = max(1, int(round(base_val * pct)))
                        for ally in d_allies:
                            if ally.hp > 0:
                                _grant_shield(ally, shield_amt=s_amt, buff_id=buff_ids["shield"], rounds=2, caster=dead_unit)
                                d_datas.append({"idx": ally.idx, "hurt": "903_0", "buffs": [f"{buff_ids['shield']}#{s_amt}#2#{dead_unit.idx}"], "atk": 1, "hp": int(ally.hp)})
                    elif dkind == "death_atk_up":
                        for ally in d_allies:
                            if ally.hp > 0:
                                _attach_status(
                                    ally, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"],
                                    rounds=2, pct=pct, atk_snapshot=dead_unit.atk, source_unit=dead_unit, buff_cfg=buff_cfg,
                                )
                                d_datas.append({"idx": ally.idx, "hurt": "903_0", "buffs": [f"{buff_ids['atk_up']}#0#2#{dead_unit.idx}"], "atk": 1, "hp": int(ally.hp)})
                    elif dkind == "death_dmg":
                        d_raw = max(1, int(round(dead_unit.atk * pct)))
                        for foe in d_foes:
                            if foe.hp > 0:
                                if _is_invincible(foe):
                                    d_datas.append({"idx": foe.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": int(foe.hp)})
                                    continue
                                d_clamp = bool(guarantee_win and foe.side == 0 and sum(1 for u in player_units if u.hp > 0) <= 2)
                                f_hp, f_abs = _apply_damage_with_shield(foe, d_raw, clamp_min_one=d_clamp)
                                dead_unit.dmg_dealt += f_hp + f_abs
                                foe.dmg_taken += f_hp + f_abs
                                dd_tags = [f"{buff_ids['shield']}#-{f_abs}#{_remaining_shield_rounds(foe)}#{foe.idx}"] if f_abs > 0 else []
                                d_datas.append({"idx": foe.idx, "hurt": _fmt_dmg_hurt("903", f_hp), "buffs": dd_tags, "atk": 1, "hp": int(foe.hp)})
                                if foe.hp == 0:
                                    rev_d = _try_trigger_revive(foe, buff_ids)
                                    if rev_d > 0:
                                        d_datas.append({"idx": foe.idx, "hurt": f"906_{rev_d}", "buffs": [f"{buff_ids['nirvana']}#{rev_d}#2#{foe.idx}"], "atk": 2, "hp": int(foe.hp)})
                                    elif foe.death_effects and not foe.death_triggered:
                                        if foe not in chained_deaths:
                                            chained_deaths.append(foe)
                if d_datas:
                    d_datas = _merge_same_wave_atk1_datas(d_datas)
                    # Use client NULL_SKILL_ID (300999991) so FightControl does not abort with "死了不应该出手了".
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {"skill_id": 300999991, "datas": d_datas, "idx": dead_unit.idx, "ext": []},
                            "enemy_affects": [],
                            "buffs": [],
                            "sp": 0,
                        }
                    )
                for c_foe in chained_deaths:
                    _emit_death_trigger_wave(c_foe)

            if actor.hp <= 0:
                if turn_wave_buffs:
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {
                                "skill_id": 300999991,
                                "datas": [
                                    {"idx": actor.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": 0}
                                ],
                                "idx": actor.idx,
                                "ext": [],
                            },
                            "enemy_affects": [],
                            "buffs": turn_wave_buffs,
                            "sp": 0,
                        }
                    )
                _emit_death_trigger_wave(actor)
                continue

            # 2. Check self-exhaust skip, hard control (stun / freeze / petrify / sleep / seal), silence & taunt.
            def _emit_skipped_turn_waves() -> None:
                # Preserve start-of-turn DoT revive (605 nirvana + 906 heal) or HoT heal before turn-end regen
                pre_tr_hp = int(actor.hp)
                if turn_wave_buffs or dot_revived > 0 or regen_healed > 0:
                    if dot_revived > 0:
                        sk_datas = [
                            {
                                "idx": actor.idx,
                                "hurt": f"906_{dot_revived}",
                                "buffs": [f"{buff_ids['nirvana']}#{dot_revived}#2#{actor.idx}"],
                                "atk": 1,
                                "hp": pre_tr_hp,
                            }
                        ]
                    elif regen_healed > 0:
                        sk_datas = [{"idx": actor.idx, "hurt": f"906_{regen_healed}", "buffs": [], "atk": 1, "hp": pre_tr_hp}]
                    else:
                        sk_datas = [{"idx": actor.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": pre_tr_hp}]
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {
                                "skill_id": 300999991,
                                "datas": sk_datas,
                                "idx": actor.idx,
                                "ext": [],
                            },
                            "enemy_affects": [],
                            "buffs": turn_wave_buffs,
                            "sp": 0,
                        }
                    )
                # P1-2: turn-end self-regen passive (再生 301900115/215/315) even on stunned/skipped turns
                if actor.hp > 0 and actor.hp < actor.max_hp and float(actor.turn_end_regen_pct or 0.0) > 0.0:
                    hm_tr_sk = _compute_heal_multiplier(actor)
                    if hm_tr_sk > 0.0:
                        tr_sk = _apply_heal(actor, actor, max(1, int(round(actor.max_hp * float(actor.turn_end_regen_pct) * hm_tr_sk))))
                        if tr_sk > 0:
                            wave_infos.append(
                                {
                                    "bout": bout,
                                    "atk_affect": {
                                        "skill_id": 300999991,
                                        "datas": [{"idx": actor.idx, "hurt": f"906_{tr_sk}", "buffs": [], "atk": 1, "hp": int(actor.hp)}],
                                        "idx": actor.idx,
                                        "ext": [],
                                    },
                                    "enemy_affects": [],
                                    "buffs": [],
                                    "sp": 0,
                                }
                            )
                _tick_turn_end_statuses(actor)

            if actor.skip_next_turn:
                actor.skip_next_turn = False
                _emit_skipped_turn_waves()
                continue

            is_stunned = any(
                st["kind"] in _HARD_CONTROL_KINDS and st["rounds"] > 0
                for st in actor.statuses
            )
            if is_stunned:
                _emit_skipped_turn_waves()
                continue

            taunter: CombatUnit | None = None
            for st in actor.statuses:
                if st["kind"] == "taunt" and st["rounds"] > 0:
                    src = st["source_unit"]
                    if src in foes and src.hp > 0:
                        taunter = src
                        break

            is_silenced = (taunter is not None) or any(
                st["kind"] == "silence" and st["rounds"] > 0
                for st in actor.statuses
            )

            # Rage burst (怒气满触发冷却缩减 + 暴击爆发)
            actor_buff_tags: list[str] = []
            if int(actor.rage) >= int(actor.rage_max) and actor.hp > 0:
                actor.rage = 0
                for sid_k in list(actor.cooldown_until.keys()):
                    actor.cooldown_until[sid_k] = max(bout, int(actor.cooldown_until[sid_k]) - 1)
                burst_crit = float(actor.rage_burst_crit or 0.10)
                rb_bid = buff_ids.get("rage_burst", buff_ids["crit_up"])
                _attach_status(
                    actor,
                    kind="crit_up",
                    category="stat",
                    buff_id=rb_bid,
                    rounds=1,
                    pct=burst_crit,
                    atk_snapshot=actor.atk,
                    source_unit=actor,
                    buff_cfg=buff_cfg,
                )
                actor_buff_tags.append(f"{rb_bid}#0#1#{actor.idx}")

            # 因陀罗 血魔诅咒: when a cursed unit acts, heal opposing team carrying on_cursed_enemy_act_heal_pct
            if any(st["kind"] == "curse" and st.get("rounds", 0) > 0 for st in actor.statuses):
                for f_healer in foes:
                    if f_healer.hp > 0 and float(f_healer.on_cursed_enemy_act_heal_pct or 0.0) > 0.0:
                        ch_datas: list[dict[str, Any]] = []
                        for f_ally in foes:
                            if 0 < f_ally.hp < f_ally.max_hp:
                                hm_ch = _compute_heal_multiplier(f_ally)
                                if hm_ch > 0.0:
                                    hd_ch = _apply_heal(f_healer, f_ally, max(1, int(round(f_healer.atk * float(f_healer.on_cursed_enemy_act_heal_pct) * hm_ch))))
                                    if hd_ch > 0:
                                        ch_datas.append({"idx": f_ally.idx, "hurt": f"906_{hd_ch}", "buffs": [], "atk": 1, "hp": int(f_ally.hp)})
                        if ch_datas:
                            wave_infos.append(
                                {
                                    "bout": bout,
                                    "atk_affect": {"skill_id": 300999991, "datas": _merge_same_wave_atk1_datas(ch_datas), "idx": f_healer.idx, "ext": []},
                                    "enemy_affects": [],
                                    "buffs": [],
                                    "sp": 0,
                                }
                            )

            picked = _pick_skill(actor, bout, silenced=is_silenced)
            skill_id = picked["skill_id"]
            is_active = picked["is_active"]
            dmg_mul = picked["dmg_mul"]
            heal_mul = picked["heal_mul"]
            guaranteed_hit = picked["guaranteed_hit"]
            status_effects = list(picked.get("status_effects") or [])
            if is_active and actor.active_skill_bonus_statuses:
                status_effects.extend(actor.active_skill_bonus_statuses)
            # R21B: on-action early ATK buff (冲动), on-skill-cast buffs/bonuses (怒火攻心/斗志坚决/绝杀), basic-atk procs
            for oap in actor.on_attack_passives:
                if oap.get("action") == "early_atk_buff" and bout <= int(oap.get("max_bout", 4)) and rng.random() < float(oap.get("prob", 0.80)):
                    eb_bid = buff_ids["atk_up"]
                    if _attach_status(actor, kind="atk_up", category="stat", buff_id=eb_bid, rounds=1, pct=float(oap.get("pct", 0.30)), atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg):
                        actor_buff_tags.append(f"{eb_bid}#0#1#{actor.idx}")
                elif oap.get("action") == "apply_status" and isinstance(oap.get("spec"), dict):
                    status_effects.append(oap["spec"])
            if is_active and actor.on_skill_cast_passives:
                for oscp in actor.on_skill_cast_passives:
                    if rng.random() >= float(oscp.get("prob", 0.50)):
                        continue
                    if oscp.get("action") == "self_buff":
                        ok = str(oscp.get("kind", "crit_up"))
                        obid = buff_ids.get(ok, buff_ids["crit_up"])
                        ornd = max(1, int(oscp.get("rounds", 3)))
                        if _attach_status(actor, kind=ok, category="stat", buff_id=obid, rounds=ornd, pct=float(oscp.get("pct", 0.12)), atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg, stackable=True, max_stacks=2):
                            actor_buff_tags.append(f"{obid}#0#{ornd}#{actor.idx}")
                    elif oscp.get("action") == "skill_dmg_bonus":
                        dmg_mul *= (1.0 + float(oscp.get("pct", 0.25)))
            if not is_active and actor.basic_atk_override:
                bov_now = actor.basic_atk_override
                if float(bov_now.get("proc_dmg_prob", 0.0)) > 0.0 and rng.random() < float(bov_now["proc_dmg_prob"]):
                    dmg_mul *= (1.0 + float(bov_now.get("proc_dmg_bonus", 0.50)))
                if float(bov_now.get("self_stack_prob", 0.0)) > 0.0 and rng.random() < float(bov_now["self_stack_prob"]):
                    if _attach_status(actor, kind="atk_up", category="stat", buff_id=buff_ids["atk_up"], rounds=3, pct=0.08, atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg, stackable=True, max_stacks=5):
                        actor_buff_tags.append(f"{buff_ids['atk_up']}#0#3#{actor.idx}")
            # R21B: skill multiplier roll (雷灵 2x/4x) & bonus dmg roll (欧拉欧拉拳)
            for mr_prob, mr_mul in (picked.get("mult_rolls") or ()):
                if rng.random() < float(mr_prob):
                    dmg_mul *= float(mr_mul)
                    break
            bdr = picked.get("bonus_dmg_roll")
            if isinstance(bdr, tuple) and len(bdr) == 2 and rng.random() < float(bdr[0]):
                dmg_mul *= (1.0 + float(bdr[1]))
            # R21B: ally damage aura (诱敌)
            ally_aura_bonus = sum(float(al.ally_dmg_aura_pct or 0.0) for al in allies if al.hp > 0 and al is not actor)
            if ally_aura_bonus > 0.0:
                dmg_mul *= (1.0 + min(0.30, ally_aura_bonus))
            if picked.get("self_skip_next_turn"):
                actor.skip_next_turn = True

            datas: list[dict[str, Any]] = []
            caster_post_waves: list[list[dict[str, Any]]] = []
            caster_pending_kind: str = ""  # "", "heal", "reflect"
            caster_pending_amt: int = 0
            caster_pending_hp: int = int(actor.hp)

            def _flush_caster_post_deltas(target_unit: CombatUnit) -> None:
                nonlocal caster_pending_kind, caster_pending_amt
                if caster_pending_amt > 0 and caster_pending_kind:
                    hurt_str = (
                        f"906_{caster_pending_amt}"
                        if caster_pending_kind == "heal"
                        else _fmt_dmg_hurt("903", caster_pending_amt)
                    )
                    caster_post_waves.append(
                        [
                            {
                                "idx": target_unit.idx,
                                "hurt": hurt_str,
                                "buffs": [],
                                "atk": 1,
                                "hp": int(caster_pending_hp),
                            }
                        ]
                    )
                    caster_pending_kind = ""
                    caster_pending_amt = 0

            def _record_caster_post_delta(
                target_unit: CombatUnit, kind: str, amt: int, post_hp: int
            ) -> None:
                nonlocal caster_pending_kind, caster_pending_amt, caster_pending_hp
                delta = int(amt)
                if delta <= 0:
                    return
                if caster_pending_kind and caster_pending_kind != kind:
                    _flush_caster_post_deltas(target_unit)
                caster_pending_kind = kind
                caster_pending_amt += delta
                caster_pending_hp = int(post_hp)

            if dot_revived > 0:
                datas.append(
                    {
                        "idx": actor.idx,
                        "hurt": f"906_{dot_revived}",
                        "buffs": [f"{buff_ids['nirvana']}#{dot_revived}#2#{actor.idx}"],
                        "atk": 1,
                        "hp": int(actor.hp),
                    }
                )
            elif regen_healed > 0:
                datas.append(
                    {
                        "idx": actor.idx,
                        "hurt": f"906_{regen_healed}",
                        "buffs": [],
                        "atk": 1,
                        "hp": int(actor.hp),
                    }
                )

            # Apply self/ally buffs, shields, HoTs & cleanses from active skill
            if is_active:
                for eff in status_effects:
                    if eff["kind"] == "kill_chase":
                        continue
                    tgt_kind = eff["target"]
                    if tgt_kind not in ("self", "ally_atk", "ally_hp") or rng.random() >= eff["prob"]:
                        continue
                    bid = buff_ids[eff["kind"]]
                    if tgt_kind == "ally_atk":
                        buff_targets = _select_ally_targets(
                            actor, allies, "highest_atk", int(picked.get("ally_max_targets", 1)), rng
                        ) or [actor]
                    elif tgt_kind == "ally_hp":
                        buff_targets = _select_ally_targets(
                            actor,
                            allies,
                            str(picked.get("ally_target_mode", "lowest_hp")),
                            int(picked.get("ally_max_targets", 1)),
                            rng,
                        ) or [actor]
                    else:
                        buff_targets = [actor]

                    for buff_target in buff_targets:
                        if eff["kind"] == "cleanse":
                            removed = _cleanse_unit(buff_target)
                            if removed:
                                tag = f"{bid}#0#1#{actor.idx}"
                                if buff_target is actor:
                                    actor_buff_tags.append(tag)
                                else:
                                    datas.append({"idx": buff_target.idx, "hurt": "903_0", "buffs": [tag], "atk": 1, "hp": int(buff_target.hp)})
                            continue

                        if eff["kind"] == "shield":
                            sh_base = actor.max_hp if eff.get("by_hp") else actor.atk
                            sh_amt = max(1, int(round(sh_base * eff["pct"])))
                            _grant_shield(buff_target, shield_amt=sh_amt, buff_id=bid, rounds=eff["rounds"], caster=actor)
                            tag = f"{bid}#{sh_amt}#{eff['rounds']}#{actor.idx}"
                        else:
                            _attach_status(
                                buff_target,
                                kind=eff["kind"],
                                category=eff["category"],
                                buff_id=bid,
                                rounds=eff["rounds"],
                                pct=eff["pct"],
                                atk_snapshot=actor.atk,
                                source_unit=actor,
                                buff_cfg=buff_cfg,
                                undispellable=bool(eff.get("undispellable", False)),
                            )
                            tag = f"{bid}#0#{eff['rounds']}#{actor.idx}"
                        if buff_target is actor:
                            actor_buff_tags.append(tag)
                        else:
                            datas.append({"idx": buff_target.idx, "hurt": "903_0", "buffs": [tag], "atk": 1, "hp": int(buff_target.hp)})
                # Passive on-cast ally shield (e.g. 巨灵神 神之卫士)
                if float(actor.on_cast_ally_shield_pct or 0.0) > 0.0:
                    other_allies = [a for a in allies if a.hp > 0 and a is not actor]
                    sh_tgts = _select_ally_targets(actor, other_allies or allies, "lowest_hp", 1, rng)
                    if sh_tgts:
                        stgt = sh_tgts[0]
                        sh_amt_p = max(1, int(round(actor.atk * float(actor.on_cast_ally_shield_pct))))
                        _grant_shield(stgt, shield_amt=sh_amt_p, buff_id=buff_ids["shield"], rounds=2, caster=actor)
                        sh_tag_p = f"{buff_ids['shield']}#{sh_amt_p}#2#{actor.idx}"
                        if stgt is actor:
                            actor_buff_tags.append(sh_tag_p)
                        else:
                            datas.append({"idx": stgt.idx, "hurt": "903_0", "buffs": [sh_tag_p], "atk": 1, "hp": int(stgt.hp)})

            eff_actor = _effective_fighter_stats(actor)
            pre_attack_actor_hp = int(actor.hp)
            counter_queue: list[tuple[CombatUnit, float]] = []
            death_queue: list[CombatUnit] = []

            def _execute_follow_strike(
                striker: CombatUnit, victim: CombatUnit, mul: float
            ) -> tuple[dict[str, Any], int, list[dict[str, Any]]]:
                if _is_invincible(victim):
                    return (
                        {"idx": victim.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": int(victim.hp)},
                        0,
                        [],
                    )
                s_stats = _effective_fighter_stats(striker)
                v_stats = _effective_fighter_stats(victim)
                f_camp_mul = _camp_restraint_multiplier(striker.camp, victim.camp)
                f_hurt, f_raw, f_out = formula_engine.resolve_attack(
                    s_stats, v_stats, mul, rng, coeffs, round_dmg_mul=f_camp_mul
                )
                if f_out == "dodge":
                    return (
                        {"idx": victim.idx, "hurt": "901_0", "buffs": [], "atk": 1, "hp": int(victim.hp)},
                        0,
                        [],
                    )
                f_clamp = bool(
                    guarantee_win
                    and victim.side == 0
                    and sum(1 for u in player_units if u.hp > 0) <= 2
                )
                f_hp_dmg, f_abs = _apply_damage_with_shield(victim, f_raw, clamp_min_one=f_clamp)
                f_buffs: list[str] = []
                if f_abs > 0:
                    f_buffs.append(f"{buff_ids['shield']}#-{f_abs}#{_remaining_shield_rounds(victim)}#{victim.idx}")
                if f_abs > 0 or f_hp_dmg != f_raw:
                    f_hurt = _fmt_dmg_hurt(f_hurt.split("_", 1)[0], f_hp_dmg)
                striker.dmg_dealt += f_hp_dmg + f_abs
                victim.dmg_taken += f_hp_dmg + f_abs
                if (f_hp_dmg > 0 or f_abs > 0) and victim.hp > 0:
                    victim.rage = min(victim.rage_max, int(victim.rage) + int(victim.on_hit_rage))
                follow_caster_datas: list[dict[str, Any]] = []
                if f_hp_dmg > 0 and striker.lifesteal_pct > 0.0 and striker.hp > 0:
                    h_mul_fl = _compute_heal_multiplier(striker)
                    if h_mul_fl > 0.0:
                        ls_f = max(1, int(round(f_hp_dmg * striker.lifesteal_pct * h_mul_fl)))
                        ls_f_done = _apply_heal(striker, striker, ls_f)
                        if ls_f_done > 0:
                            follow_caster_datas.append(
                                {
                                    "idx": striker.idx,
                                    "hurt": f"906_{ls_f_done}",
                                    "buffs": [],
                                    "atk": 1,
                                    "hp": int(striker.hp),
                                }
                            )
                return (
                    {"idx": victim.idx, "hurt": f_hurt, "buffs": f_buffs, "atk": 1, "hp": int(victim.hp)},
                    f_hp_dmg,
                    follow_caster_datas,
                )

            if dmg_mul > 0.0:
                targets = _select_targets(
                    actor,
                    foes,
                    priority_map,
                    picked["target_mode"],
                    picked["max_targets"],
                    rng,
                    forced_target=taunter,
                    prefer_orienta=int(picked.get("prefer_orienta", 0) or actor.prefer_orienta),
                    prefer_status=str(picked.get("prefer_status", "") or actor.prefer_status),
                )
                split_cap = float(picked.get("split_dmg_cap", 0.0))
                if split_cap > 0.0 and targets:
                    eff_dmg_mul = min(split_cap, dmg_mul / max(1, len(targets)))
                else:
                    eff_dmg_mul = dmg_mul
                round_dmg_mul = (
                    (1.0 + (bout - ramp_start + 1) * 0.25)
                    if (guarantee_win and actor.side == 0 and bout >= ramp_start)
                    else 1.0
                )
                chase_heal_pct = max(
                    [actor.kill_heal_pct]
                    + [float(e.get("pct", 0.0)) for e in status_effects if e.get("kind") == "kill_chase"]
                )
                has_chase = actor.kill_chase or any(e.get("kind") == "kill_chase" for e in status_effects)
                alive_foe_cnt_now = sum(1 for f in foes if f.hp > 0)
                detonate_kind = str(picked.get("detonate_kind", "") or "")
                dispel_bonus_hp_pct = float(picked.get("dispel_bonus_hp_pct", 0.0))
                execute_hp_lt = float(picked.get("execute_hp_lt", 0.0))
                status_extra_kind = str(picked.get("status_extra_hit_kind", "") or "")
                status_extra_cnt = int(picked.get("status_extra_hit_cnt", 0) or 0)
                for t_idx, target in enumerate(targets):
                    if actor.hp <= 0:
                        break
                    if target.hp <= 0:
                        continue
                    had_extra_status = bool(
                        status_extra_kind
                        and any(s["kind"] == status_extra_kind and s.get("rounds", 0) > 0 for s in target.statuses)
                    )
                    eff_target = _effective_fighter_stats(target)
                    ignore_def_pct = min(0.85, float(picked.get("ignore_def_pct", 0.0)) + float(actor.passive_ignore_def or 0.0))
                    if ignore_def_pct > 0.0 and eff_target.defense > 0:
                        eff_target = formula_engine.FighterStats(
                            atk=eff_target.atk,
                            defense=max(0, int(round(eff_target.defense * (1.0 - ignore_def_pct)))),
                            rates=eff_target.rates,
                        )
                    cond_dmg_mul, cond_crit_bonus = _compute_conditional_modifiers(
                        actor, target, picked.get("cond_effects") or []
                    )
                    # Vulnerability (易伤) debuff amplifies incoming damage
                    vuln_bonus = sum(
                        float(st.get("pct", 0.20)) * max(1, int(st.get("stacks", 1)))
                        for st in target.statuses
                        if st["kind"] == "vuln" and st.get("rounds", 0) > 0
                    )
                    if vuln_bonus > 0.0:
                        cond_dmg_mul *= (1.0 + min(0.75, vuln_bonus))
                    atk_stats = eff_actor
                    extra_cdmg = float(actor.alive_foe_crit_dmg or 0.0) * alive_foe_cnt_now
                    if cond_crit_bonus > 0.0 or extra_cdmg > 0.0 or picked.get("no_crit"):
                        mod_rates = dict(eff_actor.rates)
                        if picked.get("no_crit"):
                            mod_rates["2301"] = 0.0
                        elif cond_crit_bonus > 0.0:
                            mod_rates["2301"] = min(1.0, float(mod_rates.get("2301", 0.0)) + cond_crit_bonus)
                        if extra_cdmg > 0.0:
                            mod_rates["2217"] = min(2.5, float(mod_rates.get("2217", 0.0)) + extra_cdmg)
                        atk_stats = formula_engine.FighterStats(
                            atk=eff_actor.atk, defense=eff_actor.defense, rates=mod_rates
                        )
                    is_invincible = _is_invincible(target)
                    camp_mul = _camp_restraint_multiplier(actor.camp, target.camp)
                    is_true_dmg = bool(picked.get("true_dmg", False))
                    ignore_shield = bool(picked.get("ignore_shield", False))
                    pre_dispelled_cnt = 0
                    pre_dispel_tag = ""
                    if is_invincible:
                        hurt_str, dmg, outcome = "903_0", 0, "hit"
                    elif is_true_dmg:
                        # True damage bypasses defense and damage-reduction rates, still obeys invincible
                        dmg = max(1, int(round(atk_stats.atk * eff_dmg_mul * round_dmg_mul * cond_dmg_mul * camp_mul)))
                        hurt_str, outcome = _fmt_dmg_hurt("903", dmg), "hit"
                    else:
                        hurt_str, dmg, outcome = formula_engine.resolve_attack(
                            atk_stats,
                            eff_target,
                            eff_dmg_mul,
                            rng,
                            coeffs,
                            guaranteed_hit=guaranteed_hit,
                            round_dmg_mul=round_dmg_mul * cond_dmg_mul * camp_mul,
                        )
                        if outcome != "dodge" and dmg > 0:
                            # Dispel-before-damage bonus (e.g. 银灵子 天神斩: +5% target max HP per dispelled buff)
                            if dispel_bonus_hp_pct > 0.0:
                                removed_b = _dispel_unit(target)
                                pre_dispelled_cnt = len(removed_b)
                                if pre_dispelled_cnt > 0:
                                    pre_dispel_tag = f"{buff_ids['dispel']}#0#1#{actor.idx}"
                                    bonus_disp = min(
                                        int(round(eff_actor.atk * 5.0)),
                                        max(1, int(round(target.max_hp * dispel_bonus_hp_pct * pre_dispelled_cnt))),
                                    )
                                    dmg += bonus_disp
                            hp_pct_dmg = float(picked.get("hp_pct_dmg", 0.0))
                            if hp_pct_dmg > 0.0 and dispel_bonus_hp_pct <= 0.0:
                                hp_mode = str(picked.get("hp_pct_mode", "max"))
                                hp_ref = (
                                    target.hp if hp_mode == "cur"
                                    else (max(0, target.max_hp - target.hp) if hp_mode == "lost" else target.max_hp)
                                )
                                bonus_hp_dmg = min(
                                    int(round(eff_actor.atk * 2.5)),
                                    max(1, int(round(hp_ref * hp_pct_dmg))),
                                )
                                dmg += bonus_hp_dmg
                            # Passive on-attack current-HP bonus (e.g. 骨鲲 虚空形态)
                            if float(actor.on_attack_hp_pct or 0.0) > 0.0:
                                bonus_oak = min(
                                    int(round(eff_actor.atk * 3.0)),
                                    max(1, int(round(target.hp * float(actor.on_attack_hp_pct)))),
                                )
                                dmg += bonus_oak
                            # Instant DoT/Mark detonation (e.g. 蚩尤 灭魂斩, 旱魃 幽冥风暴)
                            if detonate_kind:
                                det_sum = 0
                                kept_sts: list[dict[str, Any]] = []
                                for st_d in target.statuses:
                                    if st_d["kind"] == detonate_kind and st_d.get("rounds", 0) > 0:
                                        det_sum += max(
                                            1,
                                            int(
                                                round(
                                                    st_d["atk_snapshot"]
                                                    * max(0.10, float(st_d.get("pct", 0.25)))
                                                    * max(1, int(st_d.get("stacks", 1)))
                                                    * max(1, int(st_d.get("rounds", 1)))
                                                )
                                            ),
                                        )
                                    else:
                                        kept_sts.append(st_d)
                                if det_sum > 0:
                                    target.statuses = kept_sts
                                    dmg += min(int(round(eff_actor.atk * 4.0)), det_sum)
                            # Crit mark detonation (e.g. 灵鲲 灵印)
                            if outcome in ("crit", "kill"):
                                m_st_cnt = sum(
                                    max(1, int(s.get("stacks", 1)))
                                    for s in target.statuses
                                    if s["kind"] == "mark" and s.get("rounds", 0) > 0
                                )
                                if m_st_cnt > 0:
                                    target.statuses = [s for s in target.statuses if s["kind"] != "mark"]
                                    dmg += min(
                                        int(round(eff_actor.atk * 2.5)),
                                        max(1, int(round(target.max_hp * 0.04 * m_st_cnt))),
                                    )
                            # Execute threshold (e.g. 因陀罗 死亡收割: target HP < 30% -> lethal up to 6x ATK)
                            if execute_hp_lt > 0.0 and (target.hp / max(1, target.max_hp)) < execute_hp_lt:
                                exec_dmg = min(int(round(eff_actor.atk * 6.0)), int(target.hp) + int(target.shield_hp))
                                dmg = max(dmg, exec_dmg)
                            hurt_str = _fmt_dmg_hurt(hurt_str.split("_", 1)[0], dmg)
                    clamp_min_one = bool(
                        guarantee_win
                        and target.side == 0
                        and sum(1 for u in player_units if u.hp > 0) <= 2
                    )
                    hp_dmg, absorbed = _apply_damage_with_shield(
                        target, dmg, clamp_min_one=clamp_min_one, ignore_shield=ignore_shield
                    )
                    if absorbed > 0 or hp_dmg != dmg:
                        tag = hurt_str.split("_", 1)[0]
                        hurt_str = _fmt_dmg_hurt(tag, hp_dmg)
                    dmg = hp_dmg

                    # Direct hit wakes up sleeping target
                    if dmg > 0 and target.hp > 0:
                        target.statuses = [s for s in target.statuses if s["kind"] != "sleep"]

                    actor.dmg_dealt += dmg + absorbed
                    target.dmg_taken += dmg + absorbed
                    if (dmg > 0 or absorbed > 0) and target.hp > 0:
                        target.rage = min(target.rage_max, int(target.rage) + int(target.on_hit_rage))

                    target_buffs: list[str] = []
                    if pre_dispel_tag:
                        target_buffs.append(pre_dispel_tag)
                    if absorbed > 0:
                        target_buffs.append(
                            f"{buff_ids['shield']}#-{absorbed}#{_remaining_shield_rounds(target)}#{target.idx}"
                        )
                    if status_effects and outcome != "dodge" and target.hp > 0:
                        for eff in status_effects:
                            if eff["target"] == "enemy" and rng.random() < eff["prob"]:
                                bid = buff_ids["heal_block"] if eff.get("full_block") else buff_ids[eff["kind"]]
                                if eff["kind"] == "dispel":
                                    if pre_dispelled_cnt > 0:
                                        continue
                                    if _dispel_unit(target):
                                        target_buffs.append(f"{bid}#0#1#{actor.idx}")
                                    continue
                                if _attach_status(
                                    target,
                                    kind=eff["kind"],
                                    category=eff["category"],
                                    buff_id=bid,
                                    rounds=eff["rounds"],
                                    pct=eff["pct"],
                                    atk_snapshot=eff_actor.atk,
                                    source_unit=actor,
                                    buff_cfg=buff_cfg,
                                    undispellable=bool(eff.get("undispellable", False)),
                                    full_block=bool(eff.get("full_block", False)),
                                ):
                                    target_buffs.append(f"{bid}#0#{eff['rounds']}#{actor.idx}")

                    # Reactive on-hit passives on surviving target (e.g. 刑天 黑暗战神, 朱雀 凤凰烈焰, 灵鲲, 骨鲲, 活血之术)
                    on_hit_heal_done = 0
                    if outcome != "dodge" and target.hp > 0 and actor.hp > 0 and target.on_hit_passives:
                        for ohp in target.on_hit_passives:
                            if rng.random() >= float(ohp.get("prob", 1.0)):
                                continue
                            oact = ohp.get("action")
                            okind = str(ohp.get("kind", "burn"))
                            obid = buff_ids.get(okind, buff_ids["burn"])
                            ornds = max(1, int(ohp.get("rounds", 2)))
                            opct = float(ohp.get("pct", 0.15))
                            if oact == "debuff_attacker":
                                if _attach_status(
                                    actor,
                                    kind=okind,
                                    category=str(ohp.get("category", "dot")),
                                    buff_id=obid,
                                    rounds=ornds,
                                    pct=opct,
                                    atk_snapshot=target.atk,
                                    source_unit=target,
                                    buff_cfg=buff_cfg,
                                ):
                                    actor_buff_tags.append(f"{obid}#0#{ornds}#{target.idx}")
                            elif oact == "self_dr_stack":
                                if _attach_status(
                                    target,
                                    kind="dr_up",
                                    category="stat",
                                    buff_id=buff_ids["dr_up"],
                                    rounds=ornds,
                                    pct=opct,
                                    atk_snapshot=target.atk,
                                    source_unit=target,
                                    buff_cfg=buff_cfg,
                                    stackable=True,
                                    max_stacks=4,
                                ):
                                    target_buffs.append(f"{buff_ids['dr_up']}#0#{ornds}#{target.idx}")
                            elif oact == "self_heal_max_hp":
                                hm_oh = _compute_heal_multiplier(target)
                                if hm_oh > 0.0 and target.hp < target.max_hp:
                                    on_hit_heal_done += max(1, int(round(target.max_hp * opct * hm_oh)))

                    datas.append(
                        {
                            "idx": target.idx,
                            "hurt": hurt_str,
                            "buffs": target_buffs,
                            "atk": 1,
                            "hp": int(target.hp),
                        }
                    )

                    if on_hit_heal_done > 0 and target.hp > 0:
                        oh_applied = _apply_heal(target, target, on_hit_heal_done)
                        if oh_applied > 0:
                            datas.append(
                                {
                                    "idx": target.idx,
                                    "hurt": f"906_{oh_applied}",
                                    "buffs": [],
                                    "atk": 2,
                                    "hp": int(target.hp),
                                }
                            )

                    # On-block self-heal passive (e.g. 骨鲲 混沌形态格挡回血)
                    if outcome == "block" and target.hp > 0 and float(target.block_heal_pct or 0.0) > 0.0:
                        hm_bh = _compute_heal_multiplier(target)
                        if hm_bh > 0.0:
                            bh_raw = max(1, int(round(target.max_hp * float(target.block_heal_pct) * hm_bh)))
                            bh_done = _apply_heal(target, target, bh_raw)
                            if bh_done > 0:
                                datas.append(
                                    {
                                        "idx": target.idx,
                                        "hurt": f"906_{bh_done}",
                                        "buffs": [],
                                        "atk": 2,
                                        "hp": int(target.hp),
                                    }
                                )

                    # Revive passive (e.g. 朱雀 涅槃重生) or kill rage + kill heal + capped chain chase + death trigger
                    if target.hp == 0:
                        rev_amt = _try_trigger_revive(target, buff_ids)
                        if rev_amt > 0:
                            datas.append(
                                {
                                    "idx": target.idx,
                                    "hurt": f"906_{rev_amt}",
                                    "buffs": [f"{buff_ids['nirvana']}#{rev_amt}#2#{target.idx}"],
                                    "atk": 2,
                                    "hp": int(target.hp),
                                }
                            )
                        else:
                            if target not in death_queue:
                                death_queue.append(target)
                            if actor.hp > 0:
                                actor.rage = min(actor.rage_max, int(actor.rage) + int(actor.kill_rage))
                            if chase_heal_pct > 0.0 and actor.hp > 0:
                                h_mul_kh = _compute_heal_multiplier(actor)
                                if h_mul_kh > 0.0:
                                    kh = max(1, int(round(actor.max_hp * chase_heal_pct * h_mul_kh)))
                                    kh_done = _apply_heal(actor, actor, kh)
                                    if kh_done > 0:
                                        _record_caster_post_delta(actor, "heal", kh_done, actor.hp)
                            chase_cap = min(2, max(1, int(actor.kill_chase_max or 1)))
                            while has_chase and actor.hp > 0 and actor.chase_count_in_bout < chase_cap:
                                alive_foes = [f for f in foes if f.hp > 0]
                                if not alive_foes:
                                    break
                                actor.last_chase_bout = bout
                                actor.chase_count_in_bout += 1
                                chase_tgt = min(
                                    alive_foes,
                                    key=lambda f: (f.hp / max(1, f.max_hp), f.hp, f.idx),
                                )
                                c_data, _c_dmg, c_ls = _execute_follow_strike(actor, chase_tgt, 1.0)
                                datas.append(c_data)
                                for c_ent in c_ls:
                                    _record_caster_post_delta(
                                        actor,
                                        "heal",
                                        int(str(c_ent["hurt"]).split("_", 1)[1]),
                                        int(c_ent["hp"]),
                                    )
                                if chase_tgt.hp == 0:
                                    rev_c = _try_trigger_revive(chase_tgt, buff_ids)
                                    if rev_c > 0:
                                        datas.append(
                                            {
                                                "idx": chase_tgt.idx,
                                                "hurt": f"906_{rev_c}",
                                                "buffs": [f"{buff_ids['nirvana']}#{rev_c}#2#{chase_tgt.idx}"],
                                                "atk": 2,
                                                "hp": int(chase_tgt.hp),
                                            }
                                        )
                                        break
                                    if chase_tgt not in death_queue:
                                        death_queue.append(chase_tgt)
                                    actor.rage = min(actor.rage_max, int(actor.rage) + int(actor.kill_rage))
                                    if chase_heal_pct > 0.0 and actor.hp > 0:
                                        h_mul_ck = _compute_heal_multiplier(actor)
                                        if h_mul_ck > 0.0:
                                            kh2 = max(1, int(round(actor.max_hp * chase_heal_pct * h_mul_ck)))
                                            kh2_done = _apply_heal(actor, actor, kh2)
                                            if kh2_done > 0:
                                                _record_caster_post_delta(actor, "heal", kh2_done, actor.hp)
                                else:
                                    break

                    # Conditional status extra hit (e.g. 祝融 熔岩喷射对灼烧目标额外攻击1次) & passive extra strike (e.g. 轩辕 瞬身诀)
                    extra_hits_to_run: list[float] = []
                    if outcome != "dodge" and had_extra_status and status_extra_cnt > 0 and target.hp > 0 and actor.hp > 0:
                        for _ in range(status_extra_cnt):
                            extra_hits_to_run.append(eff_dmg_mul)
                    if (
                        outcome != "dodge"
                        and float(picked.get("extra_basic_prob", 0.0)) > 0.0
                        and target.hp > 0
                        and actor.hp > 0
                        and rng.random() < float(picked.get("extra_basic_prob", 0.0))
                    ):
                        extra_hits_to_run.append(1.0)
                    if (
                        outcome != "dodge"
                        and float(actor.extra_strike_prob or 0.0) > 0.0
                        and float(actor.extra_strike_mul or 0.0) > 0.0
                        and target.hp > 0
                        and actor.hp > 0
                        and rng.random() < float(actor.extra_strike_prob)
                    ):
                        extra_hits_to_run.append(float(actor.extra_strike_mul))
                    for ex_mul in extra_hits_to_run:
                        if target.hp <= 0 or actor.hp <= 0:
                            break
                        ex_data, _ex_dmg, ex_ls = _execute_follow_strike(actor, target, ex_mul)
                        datas.append(ex_data)
                        for ex_ent in ex_ls:
                            _record_caster_post_delta(
                                actor,
                                "heal",
                                int(str(ex_ent["hurt"]).split("_", 1)[1]),
                                int(ex_ent["hp"]),
                            )
                        if target.hp == 0:
                            rev_ex = _try_trigger_revive(target, buff_ids)
                            if rev_ex > 0:
                                datas.append(
                                    {
                                        "idx": target.idx,
                                        "hurt": f"906_{rev_ex}",
                                        "buffs": [f"{buff_ids['nirvana']}#{rev_ex}#2#{target.idx}"],
                                        "atk": 2,
                                        "hp": int(target.hp),
                                    }
                                )
                            else:
                                if target not in death_queue:
                                    death_queue.append(target)

                    # Combo strikes (连击 from skill or passive)
                    combo_p = max(actor.combo_prob, float(picked.get("combo_prob", 0.0)))
                    combo_n = max(actor.combo_max, int(picked.get("combo_max", 1)))
                    if outcome != "dodge" and combo_p > 0.0 and target.hp > 0 and actor.hp > 0:
                        for _ in range(combo_n):
                            if target.hp <= 0 or rng.random() >= combo_p:
                                break
                            cb_data, _cb_dmg, cb_ls = _execute_follow_strike(actor, target, dmg_mul)
                            datas.append(cb_data)
                            for cb_ent in cb_ls:
                                _record_caster_post_delta(
                                    actor,
                                    "heal",
                                    int(str(cb_ent["hurt"]).split("_", 1)[1]),
                                    int(cb_ent["hp"]),
                                )
                            if target.hp == 0:
                                rev_cb = _try_trigger_revive(target, buff_ids)
                                if rev_cb > 0:
                                    datas.append(
                                        {
                                            "idx": target.idx,
                                            "hurt": f"906_{rev_cb}",
                                            "buffs": [f"{buff_ids['nirvana']}#{rev_cb}#2#{target.idx}"],
                                            "atk": 2,
                                            "hp": int(target.hp),
                                        }
                                    )
                                else:
                                    if target not in death_queue:
                                        death_queue.append(target)

                    # Queue counterattack when target survived a landed direct hit
                    if outcome != "dodge" and target.hp > 0 and actor.hp > 0:
                        tgt_stunned = any(
                            st["kind"] in _HARD_CONTROL_KINDS and st.get("rounds", 0) > 0
                            for st in target.statuses
                        )
                        if not tgt_stunned:
                            c_mul = target.counter_pct
                            for st in target.statuses:
                                if st["kind"] == "counterattack" and st.get("rounds", 0) > 0:
                                    c_mul = max(c_mul, float(st.get("pct", 1.0)))
                            if c_mul > 0.0:
                                counter_queue.append((target, c_mul))

                    # Lifesteal & reflect passives: NEVER place caster HP deltas into atk_affect.ext
                    # because client FightControl.dealAtkHurt applies ext to the hit target `i` instead of ext.idx!
                    # Emit dedicated NULL_SKILL_ID (300999991) post-attack settlement wave(s) on actor.idx so both
                    # FightControl and FightControl2 update actor's exact HP without polluting main attack datas.
                    eff_lifesteal = min(0.75, actor.lifesteal_pct + float(picked.get("skill_lifesteal_pct", 0.0)))
                    if dmg > 0 and eff_lifesteal > 0.0 and actor.hp > 0:
                        h_mul_ls = _compute_heal_multiplier(actor)
                        if h_mul_ls > 0.0:
                            ls = max(1, int(round(dmg * eff_lifesteal * h_mul_ls)))
                            ls_done = _apply_heal(actor, actor, ls)
                            if ls_done > 0:
                                _record_caster_post_delta(actor, "heal", ls_done, actor.hp)
                    eff_reflect = _effective_reflect_pct(target)
                    if dmg > 0 and eff_reflect > 0.0 and target.hp > 0 and actor.hp > 0 and not _is_invincible(actor):
                        ref = max(1, int(round(dmg * eff_reflect)))
                        r_clamp = bool(
                            guarantee_win
                            and actor.side == 0
                            and sum(1 for u in player_units if u.hp > 0) <= 2
                        )
                        r_hp, r_abs = _apply_damage_with_shield(actor, ref, clamp_min_one=r_clamp)
                        target.dmg_dealt += r_hp + r_abs
                        actor.dmg_taken += r_hp + r_abs
                        if actor.hp > 0:
                            if float(target.reflect_spd_down_pct or 0.0) > 0.0:
                                _attach_status(actor, kind="spd_down", category="stat", buff_id=buff_ids["spd_down"], rounds=2, pct=float(target.reflect_spd_down_pct), atk_snapshot=target.atk, source_unit=target, buff_cfg=buff_cfg)
                            if r_hp > 0:
                                _record_caster_post_delta(actor, "reflect", r_hp, actor.hp)
                        else:
                            _flush_caster_post_deltas(actor)
                            lethal_wave_datas: list[dict[str, Any]] = [
                                {
                                    "idx": actor.idx,
                                    "hurt": _fmt_dmg_hurt("903", r_hp),
                                    "buffs": [],
                                    "atk": 1,
                                    "hp": 0,
                                }
                            ]
                            rev_r = _try_trigger_revive(actor, buff_ids)
                            if rev_r > 0:
                                lethal_wave_datas.append(
                                    {
                                        "idx": actor.idx,
                                        "hurt": f"906_{rev_r}",
                                        "buffs": [f"{buff_ids['nirvana']}#{rev_r}#2#{actor.idx}"],
                                        "atk": 2,
                                        "hp": int(actor.hp),
                                    }
                                )
                            else:
                                if actor not in death_queue:
                                    death_queue.append(actor)
                            caster_post_waves.append(lethal_wave_datas)
                            if actor.hp == 0:
                                break
                # Passive splash to extra random foes (e.g. 银灵子 大杀四方, 英招 凌云气势)
                if actor.hp > 0 and targets and int(actor.splash_targets or 0) > 0 and float(actor.splash_mul or 0.0) > 0.0:
                    hit_idxs = {t.idx for t in targets}
                    other_foes = [f for f in foes if f.hp > 0 and f.idx not in hit_idxs]
                    if other_foes:
                        sp_tgts = rng.sample(other_foes, min(len(other_foes), int(actor.splash_targets)))
                        for s_foe in sp_tgts:
                            if actor.hp <= 0 or s_foe.hp <= 0:
                                break
                            sp_data, _sp_dmg, sp_ls = _execute_follow_strike(actor, s_foe, float(actor.splash_mul))
                            datas.append(sp_data)
                            for sp_ent in sp_ls:
                                _record_caster_post_delta(
                                    actor,
                                    "heal",
                                    int(str(sp_ent["hurt"]).split("_", 1)[1]),
                                    int(sp_ent["hp"]),
                                )
                            if s_foe.hp == 0:
                                rev_sp = _try_trigger_revive(s_foe, buff_ids)
                                if rev_sp > 0:
                                    datas.append(
                                        {
                                            "idx": s_foe.idx,
                                            "hurt": f"906_{rev_sp}",
                                            "buffs": [f"{buff_ids['nirvana']}#{rev_sp}#2#{s_foe.idx}"],
                                            "atk": 2,
                                            "hp": int(s_foe.hp),
                                        }
                                    )
                                else:
                                    if s_foe not in death_queue:
                                        death_queue.append(s_foe)
                if actor.hp > 0 and targets:
                    actor.rage = min(actor.rage_max, int(actor.rage) + int(actor.on_atk_rage))
                    # R21B: basic-atk self heal (心如止水) & post-action passives (重伤 bleed / 血性爆发)
                    if not is_active and float((actor.basic_atk_override or {}).get("self_heal_prob", 0.0)) > 0.0:
                        bov_h = actor.basic_atk_override
                        if actor.hp < actor.max_hp and rng.random() < float(bov_h["self_heal_prob"]):
                            hm_b = _compute_heal_multiplier(actor)
                            if hm_b > 0.0:
                                bh_d = _apply_heal(actor, actor, max(1, int(round(actor.max_hp * float(bov_h.get("self_heal_max_hp_pct", 0.13)) * hm_b))))
                                if bh_d > 0:
                                    _record_caster_post_delta(actor, "heal", bh_d, actor.hp)
                    for oap in actor.on_attack_passives:
                        if oap.get("action") == "post_action_bleed" and rng.random() < float(oap.get("prob", 0.45)):
                            for t_b in targets:
                                if t_b.hp > 0:
                                    _attach_status(t_b, kind="bleed", category="dot", buff_id=buff_ids["bleed"], rounds=1, pct=float(oap.get("pct", 0.35)), atk_snapshot=actor.atk, source_unit=actor, buff_cfg=buff_cfg)
                        elif oap.get("action") == "blood_burst" and actor.hp > 1 and rng.random() < float(oap.get("prob", 0.35)):
                            _flush_caster_post_deltas(actor)
                            bb_dmg = max(1, int(round(actor.max_hp * float(oap.get("pct", 0.04)))))
                            bb_wave_datas: list[dict[str, Any]] = []
                            bb_self, bb_self_abs = _apply_damage_with_shield(actor, bb_dmg, clamp_min_one=True)
                            if bb_self > 0 or bb_self_abs > 0:
                                self_tags = [f"{buff_ids['shield']}#-{bb_self_abs}#{_remaining_shield_rounds(actor)}#{actor.idx}"] if bb_self_abs > 0 else []
                                bb_wave_datas.append({"idx": actor.idx, "hurt": _fmt_dmg_hurt("903", bb_self), "buffs": self_tags, "atk": 1, "hp": int(actor.hp)})
                            for f_bb in [f for f in foes if f.hp > 0]:
                                if _is_invincible(f_bb):
                                    bb_wave_datas.append({"idx": f_bb.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": int(f_bb.hp)})
                                    continue
                                bb_clamp = bool(
                                    guarantee_win
                                    and f_bb.side == 0
                                    and sum(1 for u in player_units if u.hp > 0) <= 2
                                )
                                f_hp_b, f_abs_b = _apply_damage_with_shield(f_bb, bb_dmg, clamp_min_one=bb_clamp)
                                actor.dmg_dealt += f_hp_b + f_abs_b
                                f_bb.dmg_taken += f_hp_b + f_abs_b
                                bb_tags = [f"{buff_ids['shield']}#-{f_abs_b}#{_remaining_shield_rounds(f_bb)}#{f_bb.idx}"] if f_abs_b > 0 else []
                                bb_wave_datas.append({"idx": f_bb.idx, "hurt": _fmt_dmg_hurt("903", f_hp_b), "buffs": bb_tags, "atk": 1, "hp": int(f_bb.hp)})
                                if f_bb.hp == 0:
                                    rev_bb = _try_trigger_revive(f_bb, buff_ids)
                                    if rev_bb > 0:
                                        bb_wave_datas.append(
                                            {
                                                "idx": f_bb.idx,
                                                "hurt": f"906_{rev_bb}",
                                                "buffs": [f"{buff_ids['nirvana']}#{rev_bb}#2#{f_bb.idx}"],
                                                "atk": 2,
                                                "hp": int(f_bb.hp),
                                            }
                                        )
                                    elif f_bb not in death_queue:
                                        death_queue.append(f_bb)
                            if bb_wave_datas:
                                caster_post_waves.append(_merge_same_wave_atk1_datas(bb_wave_datas))

            # Active skill ally revival (e.g. 复活1名阵亡友方并回复X%生命) — skip if caster died to reflect or target blocked by 禁止复活
            ally_revive_pct = float(picked.get("ally_revive_pct", 0.0))
            revived_ally_idxs: set[int] = set()
            if is_active and actor.hp > 0 and ally_revive_pct > 0.0:
                dead_allies = [a for a in allies if a.hp <= 0 and not getattr(a, "_no_revive_dead", False)]
                if dead_allies:
                    rev_target = min(dead_allies, key=lambda u: u.idx)
                    rev_hp = max(1, int(round(rev_target.max_hp * ally_revive_pct)))
                    rev_target.hp = min(rev_target.max_hp, rev_hp)
                    rev_target.statuses = []
                    rev_target.shield_hp = 0
                    actor.heal_done += rev_target.hp
                    revived_ally_idxs.add(rev_target.idx)
                    datas.append(
                        {
                            "idx": rev_target.idx,
                            "hurt": f"906_{rev_target.hp}",
                            "buffs": [f"{buff_ids['nirvana']}#{rev_target.hp}#2#{actor.idx}"],
                            "atk": 1,
                            "hp": int(rev_target.hp),
                        }
                    )

            actor_buffs_emitted = False
            if actor.hp > 0 and (heal_mul > 0.0 or (is_active and actor.orienta == 4)):
                effective_heal_mul = heal_mul if heal_mul > 0.0 else 1.45
                if picked["is_self_heal"]:
                    heal_targets = [actor] if 0 < actor.hp < actor.max_hp else []
                else:
                    heal_targets = _select_ally_targets(
                        actor,
                        [a for a in allies if a.idx not in revived_ally_idxs],
                        str(picked.get("ally_target_mode", "lowest_hp")),
                        int(picked.get("ally_max_targets", 1)),
                        rng,
                        injured_only=True,
                    )
                for ht in heal_targets:
                    h_mul = _compute_heal_multiplier(ht)
                    if h_mul <= 0.0:
                        continue
                    heal_str, heal_amt, _h_out = formula_engine.resolve_heal(
                        eff_actor, ht, effective_heal_mul, rng, coeffs
                    )
                    if h_mul != 1.0:
                        heal_amt = max(1, int(round(heal_amt * h_mul)))
                    heal_amt = _apply_heal(actor, ht, heal_amt)
                    if heal_amt <= 0:
                        continue
                    h_tag = heal_str.split("_", 1)[0]
                    heal_str = f"{h_tag}_{heal_amt}"
                    if ht is actor and (caster_post_waves or caster_pending_amt > 0):
                        _record_caster_post_delta(actor, "heal", heal_amt, actor.hp)
                    else:
                        if ht is actor and actor_buff_tags:
                            actor_buffs_emitted = True
                        datas.append(
                            {
                                "idx": ht.idx,
                                "hurt": heal_str,
                                "buffs": actor_buff_tags if ht is actor else [],
                                "atk": 1,
                                "hp": int(ht.hp),
                            }
                        )

            if actor_buff_tags and not actor_buffs_emitted and actor.hp > 0:
                buff_hp = (
                    pre_attack_actor_hp
                    if (caster_post_waves or caster_pending_amt > 0)
                    else int(actor.hp)
                )
                datas.append(
                    {
                        "idx": actor.idx,
                        "hurt": "903_0",
                        "buffs": actor_buff_tags,
                        "atk": 1,
                        "hp": int(buff_hp),
                    }
                )

            # R21B / P1-2: turn-end self-regen passive (再生 301900115/215/315)
            pre_turn_end_hp = int(actor.hp)
            if actor.hp > 0 and actor.hp < actor.max_hp and float(actor.turn_end_regen_pct or 0.0) > 0.0:
                hm_tr = _compute_heal_multiplier(actor)
                if hm_tr > 0.0:
                    tr_done = _apply_heal(actor, actor, max(1, int(round(actor.max_hp * float(actor.turn_end_regen_pct) * hm_tr))))
                    if tr_done > 0:
                        _record_caster_post_delta(actor, "heal", tr_done, actor.hp)

            # Tick down non-DoT statuses (silence / stat buffs) at end of actor's turn.
            _tick_turn_end_statuses(actor)

            if not datas and not turn_wave_buffs:
                # Always flush post-deltas (e.g. turn_end_regen_pct) even when main wave is empty
                _flush_caster_post_deltas(actor)
                for p_datas in caster_post_waves:
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {
                                "skill_id": 300999991,
                                "datas": p_datas,
                                "idx": actor.idx,
                                "ext": [],
                            },
                            "enemy_affects": [],
                            "buffs": [],
                            "sp": 0,
                        }
                    )
                continue
            if not datas and turn_wave_buffs:
                datas.append(
                    {"idx": actor.idx, "hurt": "903_0", "buffs": [], "atk": 1, "hp": pre_turn_end_hp}
                )

            datas = _merge_same_wave_atk1_datas(datas)
            safe_sid = _client_safe_skill_id(skill_id, actor.atk_id, skill_cfg_tbl)
            wave_infos.append(
                {
                    "bout": bout,
                    "atk_affect": {
                        "skill_id": safe_sid,
                        "datas": datas,
                        "idx": actor.idx,
                        "ext": [],
                    },
                    "enemy_affects": [],
                    "buffs": turn_wave_buffs,
                    "sp": max(0, min(100, int(actor.rage))),
                }
            )

            _flush_caster_post_deltas(actor)
            for p_datas in caster_post_waves:
                wave_infos.append(
                    {
                        "bout": bout,
                        "atk_affect": {
                            "skill_id": 300999991,
                            "datas": p_datas,
                            "idx": actor.idx,
                            "ext": [],
                        },
                        "enemy_affects": [],
                        "buffs": [],
                        "sp": 0,
                    }
                )

            # Execute queued death triggers (non-revived deaths)
            for d_unit in death_queue:
                _emit_death_trigger_wave(d_unit)

            # Execute queued counterattacks (non-recursive)
            for c_unit, c_mul in counter_queue:
                if c_unit.hp <= 0 or actor.hp <= 0:
                    continue
                c_data, _, c_ls_datas = _execute_follow_strike(c_unit, actor, c_mul)
                c_datas = [c_data]
                actor_died = False
                if actor.hp == 0:
                    rev_a = _try_trigger_revive(actor, buff_ids)
                    if rev_a > 0:
                        c_datas.append(
                            {
                                "idx": actor.idx,
                                "hurt": f"906_{rev_a}",
                                "buffs": [f"{buff_ids['nirvana']}#{rev_a}#2#{actor.idx}"],
                                "atk": 2,
                                "hp": int(actor.hp),
                            }
                        )
                    else:
                        actor_died = True
                wave_infos.append(
                    {
                        "bout": bout,
                        "atk_affect": {
                            "skill_id": c_unit.atk_id,
                            "datas": c_datas,
                            "idx": c_unit.idx,
                            "ext": [],
                        },
                        "enemy_affects": [],
                        "buffs": [],
                        "sp": 0,
                    }
                )
                if c_ls_datas:
                    wave_infos.append(
                        {
                            "bout": bout,
                            "atk_affect": {
                                "skill_id": 300999991,
                                "datas": c_ls_datas,
                                "idx": c_unit.idx,
                                "ext": [],
                            },
                            "enemy_affects": [],
                            "buffs": [],
                            "sp": 0,
                        }
                    )
                if actor_died:
                    _emit_death_trigger_wave(actor)

            if not any(f.hp > 0 for f in enemy_units) or not any(u.hp > 0 for u in player_units):
                break

        if not any(f.hp > 0 for f in enemy_units) or not any(u.hp > 0 for u in player_units):
            break

        # R21B: End-of-bout real Holy Beast (3020*, bouts 2/5/8/11/14) & Artifact (4010*, bouts 3/6/9/12/15) skills
        hb_wave = _apply_holy_beast_bout_skill(
            bout, player_units, enemy_units, player_holy_beast, buff_ids, buff_cfg, priority_map, rng
        )
        if hb_wave is not None:
            wave_infos.append(hb_wave)
            if not any(f.hp > 0 for f in enemy_units):
                break
        sq_wave = _apply_shenqi_bout_skill(
            bout, player_units, enemy_units, player_shenqi, buff_ids, buff_cfg, rng, guarantee_win=guarantee_win
        )
        if sq_wave is not None:
            wave_infos.append(sq_wave)
            if not any(f.hp > 0 for f in enemy_units):
                break

    if guarantee_win and any(f.hp > 0 for f in enemy_units) and wave_infos and player_units:
        finisher = next((u for u in player_units if u.hp > 0), player_units[0])
        cleanup_datas: list[dict[str, Any]] = []
        for f in enemy_units:
            if f.hp > 0:
                dmg = f.hp
                f.hp = 0
                f.shield_hp = 0
                f.statuses = []
                finisher.dmg_dealt += dmg
                f.dmg_taken += dmg
                cleanup_datas.append(
                    {"idx": f.idx, "hurt": _fmt_dmg_hurt("904", dmg), "buffs": [], "atk": 1, "hp": 0}
                )
        if cleanup_datas:
            wave_infos.append(
                {
                    "bout": final_bout,
                    "atk_affect": {
                        "skill_id": finisher.atk_id,
                        "datas": cleanup_datas,
                        "idx": finisher.idx,
                        "ext": [],
                    },
                    "enemy_affects": [],
                    "buffs": [],
                    "sp": 0,
                }
            )

    if guarantee_win:
        result = 1 if player_units else 0
    else:
        player_alive = any(u.hp > 0 for u in player_units)
        enemy_alive = any(f.hp > 0 for f in enemy_units)
        result = 1 if (player_alive and not enemy_alive) else 0

    final_awards = awards if result == 1 else []

    fight_dict: dict[str, Any] = {
        "id": int(battle_id),
        "batch": 0,
        "lname": lname,
        "rname": rname,
        "result": result,
        "award": final_awards,
        "ext": [],
        "player_infos": [_player_info_dict(u) for u in all_units],
        "wave_infos": wave_infos,
        "uid": str(battle_id),
        "is_video": 0,
        "after_buffs": [],
        "hurt_value": [
            {"key": str(u.idx), "value": f"{max(0, int(u.dmg_dealt))}_{max(0, int(u.heal_done))}_{max(0, int(u.dmg_taken))}"}
            for u in all_units
        ],
        "round": final_bout,
        "team_power": str(team_power),
    }

    if write_json:
        os.makedirs(os.path.dirname(FIGHT_JSON_PATH), exist_ok=True)
        tmp_path = f"{FIGHT_JSON_PATH}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(fight_dict, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, FIGHT_JSON_PATH)

    return fight_dict


def record_battle_video(state: dict[str, Any], fight_dict: dict[str, Any], max_keep: int = 20) -> str:
    """Persist ``fight_dict`` into ``state['battle_videos']`` (bounded FIFO) and return video id."""
    videos = state.get("battle_videos")
    if not isinstance(videos, dict):
        videos = {}
        state["battle_videos"] = videos
    base = str(fight_dict.get("uid") or fight_dict.get("id") or int(time.time()))
    vid = base
    seq = 1
    while vid in videos:
        seq += 1
        vid = f"{base}_{seq}"

    stored = copy.deepcopy(fight_dict)
    stored["uid"] = vid
    stored["is_video"] = 1
    videos[vid] = stored

    keep = max(1, int(max_keep))
    while len(videos) > keep:
        oldest_key = next(iter(videos))
        del videos[oldest_key]
    return vid


def solve_campaign_battle(
    state: dict[str, Any],
    fight_type: int = 400,
    seed: int | None = None,
    write_json: bool = True,
) -> dict[str, Any]:
    """Simulate a campaign battle using official-formula-driven mechanics."""
    skin_cfg = get_table("partnerSkinConfig")
    buff_cfg = get_table("buffConfig")
    fight_currency = get_table("fightCurrencyConfig")
    priority_map: dict[str, list[int]] = fight_currency.get("targe_tpriority", {})
    coeffs = get_coefficients()

    role = state.get("role", {})
    raw_fb = role.get("fb_id", 401010001)
    try:
        fb_id = int(raw_fb)
    except (TypeError, ValueError):
        fb_id = 401010001
    explore_cfg = get_table("exploreConfig") or {}
    if str(fb_id) not in explore_cfg:
        valid_ids = sorted(int(k) for k in explore_cfg.keys() if str(k).isdigit())
        if valid_ids:
            if fb_id <= valid_ids[0]:
                fb_id = valid_ids[0]
            elif fb_id >= valid_ids[-1]:
                fb_id = valid_ids[-1]
            elif str(fb_id + 1) in explore_cfg:
                fb_id = fb_id + 1
            else:
                fb_id = max((vid for vid in valid_ids if vid <= fb_id), default=valid_ids[0])
        else:
            fb_id = 401010001
    stage = get_stage_info(fb_id)
    pass_num = int(stage.get("pass", 1))

    rng = random.Random(seed if seed is not None else (fb_id * 131 + int(role.get("exp", 0))))

    player_units = _build_player_units(state, skin_cfg)
    enemy_units = _build_enemy_units(pass_num, player_units, skin_cfg, stage_lv=int(stage.get("level", 1) or 1))

    drop_rates = stage.get("drop_resources", [10, 83, 163, 10])
    award_cids = (200000001, 200000009, 200000002, 200000006)
    award_mults = (10, 2, 5, 1)
    awards = []
    seen_award_cids: set[int] = set()
    for idx, cid in enumerate(award_cids):
        base = int(drop_rates[idx]) if idx < len(drop_rates) else 10
        awards.append({"key": str(cid), "value": max(1, base * award_mults[idx])})
        seen_award_cids.add(cid)
    # Include real exploreConfig drop_show items (进阶石/装备/异兽碎片 + boss stage 仙玉)
    drop_show = [int(x) for x in (stage.get("drop_show") or []) if str(x).isdigit()]
    is_boss_stage = (pass_num % 5 == 0)
    if 200000003 in drop_show and is_boss_stage:
        awards.append({"key": "200000003", "value": min(200, 30 + (pass_num // 5) * 10)})
        seen_award_cids.add(200000003)
    if 201000002 in drop_show:
        awards.append({"key": "201000002", "value": max(5, 5 + pass_num // 3)})
        seen_award_cids.add(201000002)
    extra_drops = [cid for cid in drop_show if cid not in seen_award_cids and cid != 200000003]
    if extra_drops:
        # Pick 1 guaranteed stage-appropriate shard/equipment drop (2 on boss stages)
        pick_cnt = 2 if is_boss_stage and len(extra_drops) >= 2 else 1
        for p_i in range(pick_cnt):
            dcid = extra_drops[(pass_num + p_i) % len(extra_drops)]
            if dcid in seen_award_cids:
                continue
            qty = 5 if (205000000 <= dcid < 206000000) else 1
            awards.append({"key": str(dcid), "value": qty})
            seen_award_cids.add(dcid)

    battle_id = int(fight_type) * 1_000_000 + pass_num
    # Avoid client hardcoded special-case in main.min_35a9ab42.js for "400000005" (reads missing fightDataConfig.fight_5).
    if battle_id == 400000005:
        battle_id = 400100005
    role_name = str(role.get("role_name", "本地道君")).replace("_", "")
    head = int(role.get("head", 60001312))
    head_frame = int(role.get("head_frame", 60100001))

    return _simulate_battle(
        player_units,
        enemy_units,
        battle_id=battle_id,
        lname=f"{role_name}_{head}_{head_frame}_1_0",
        rname=f"第{pass_num}关妖兽_60000003_60100001_2_0",
        awards=awards,
        rng=rng,
        buff_cfg=buff_cfg,
        priority_map=priority_map,
        coeffs=coeffs,
        guarantee_win=True,
        write_json=write_json,
        player_shenqi=state.get("shenqi"),
        player_holy_beast=state.get("holy_beast"),
        player_cars=state.get("partner_cars"),
        max_bouts=_resolve_max_bouts(fight_type, fight_currency),
    )


def solve_generic_battle(
    state: dict[str, Any],
    enemy_cids: list[int] | tuple[int, ...],
    fight_type: int,
    battle_id: int,
    rname: str = "秘境妖兽",
    awards: list[Any] | None = None,
    enemy_scale: float = 1.0,
    enemy_level: int | None = None,
    enemy_star: int | None = None,
    enemy_target_power: int | None = None,
    seed: int | None = None,
    write_json: bool = False,
    guarantee_win: bool = False,
    team_id: int = 1,
) -> dict[str, Any]:
    """Simulate a generic PvE/PvP battle against ``enemy_cids`` returning a FightDataVO dict."""
    skin_cfg = get_table("partnerSkinConfig")
    buff_cfg = get_table("buffConfig")
    fight_currency = get_table("fightCurrencyConfig")
    priority_map: dict[str, list[int]] = fight_currency.get("targe_tpriority", {})
    coeffs = get_coefficients()

    role = state.get("role", {})
    rng_seed = seed if seed is not None else (
        int(battle_id) * 131 + int(fight_type) * 17 + int(role.get("exp", 0))
    )
    rng = random.Random(rng_seed)

    player_units = _build_player_units(state, skin_cfg, team_id=team_id)
    enemy_units = _build_generic_enemy_units(
        enemy_cids,
        player_units,
        skin_cfg,
        enemy_scale=enemy_scale,
        enemy_level=enemy_level,
        enemy_star=enemy_star,
        enemy_target_power=enemy_target_power,
    )

    role_name = str(role.get("role_name", "本地道君")).replace("_", "")
    head = int(role.get("head", 60001312))
    head_frame = int(role.get("head_frame", 60100001))
    lname_str = f"{role_name}_{head}_{head_frame}_1_0"
    rname_str = str(rname or "秘境妖兽")
    if rname_str.count("_") < 4:
        rname_str = f"{rname_str.replace('_', '-')}_60000003_60100001_2_0"
    safe_battle_id = int(battle_id)
    if safe_battle_id == 400000005:
        safe_battle_id = 400100005

    return _simulate_battle(
        player_units,
        enemy_units,
        battle_id=safe_battle_id,
        lname=lname_str,
        rname=rname_str,
        awards=_normalize_awards(awards),
        rng=rng,
        buff_cfg=buff_cfg,
        priority_map=priority_map,
        coeffs=coeffs,
        guarantee_win=guarantee_win,
        write_json=write_json,
        player_shenqi=state.get("shenqi"),
        player_holy_beast=state.get("holy_beast"),
        player_cars=state.get("partner_cars"),
        max_bouts=_resolve_max_bouts(fight_type, fight_currency),
    )
