from enum import Enum


class CardType(str, Enum):
    ATTACK = "attack"
    SKILL = "skill"
    POWER = "power"
    CURSE = "curse"
    STATUS = "status"


class Rarity(str, Enum):
    BASIC = "basic"
    COMMON = "common"
    UNCOMMON = "uncommon"
    RARE = "rare"
    SPECIAL = "special"


class CardColor(str, Enum):
    RED = "red"
    GREEN = "green"
    BLUE = "blue"
    PURPLE = "purple"
    COLORLESS = "colorless"
    CURSE = "curse"
    STATUS = "status"
