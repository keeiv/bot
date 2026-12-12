"""Addresses, limits and name tables of the Endfield integration."""

import re

API = "https://enka.network/api/ef/uid/{uid}"
STORE = (
    "https://raw.githubusercontent.com/EnkaNetwork/API-docs/master/store/ef/{name}.json"
)
STORE_FILES = ("avatars", "weapons", "equips", "locs")
STORE_DIR = "data/cache/endfield_store"
STORE_SECONDS = 24 * 3600  # names change with game updates; once a day is plenty
STORE_RETRY_SECONDS = 3600
USER_AGENT = "BOT. Discord bot (+https://github.com/keeiv/new_bot)"
TIMEOUT = 10
MIN_TTL = 60  # never ask Enka about one UID more often than this
CACHE_LIMIT = 500  # UIDs kept in memory
UID_RE = re.compile(r"^\d{6,12}$")
BINDINGS = "data/storage/endfield_bindings.json"

# Enka's store keeps these as codes; the names are the game's own.
ELEMENTS = {
    "Physical": ("物理", "Physical"),
    "Fire": ("灼熱", "Heat"),
    "Cryst": ("寒冷", "Cryo"),
    "Pulse": ("電磁", "Electric"),
    "Natural": ("自然", "Nature"),
}
PROFESSIONS = {
    "GUARD": ("近衛", "Guard"),
    "CASTER": ("術師", "Caster"),
    "DEFENDER": ("重裝", "Defender"),
    "SUPPORTER": ("輔助", "Supporter"),
    "VANGUARD": ("先鋒", "Vanguard"),
    "ASSAULT": ("突擊", "Striker"),
}
WEAPON_TYPES = {
    "Sword": ("單手劍", "Sword"),
    "Claymores": ("雙手劍", "Great Sword"),
    "Lance": ("長柄武器", "Polearm"),
    "Pistol": ("手銃", "Handcannon"),
    "Wand": ("施術單元", "Arts Unit"),
}
SKILLS = {
    "NormalAttack": ("普通攻擊", "Basic attack"),
    "NormalSkill": ("戰技", "Battle skill"),
    "ComboSkill": ("連攜技", "Combo skill"),
    "UltimateSkill": ("終結技", "Ultimate"),
}
# What SKPORT calls these (in English), to the codes above
SKPORT_ELEMENTS = {
    "Physical": "Physical",
    "Heat": "Fire",
    "Cryo": "Cryst",
    "Electric": "Pulse",
    "Nature": "Natural",
}
SKPORT_PROFESSIONS = {
    "Guard": "GUARD",
    "Caster": "CASTER",
    "Defender": "DEFENDER",
    "Supporter": "SUPPORTER",
    "Vanguard": "VANGUARD",
    "Striker": "ASSAULT",
}
SKPORT_SKILLS = {
    "skill_type_normal_attack": "NormalAttack",
    "skill_type_normal_skill": "NormalSkill",
    "skill_type_combo_skill": "ComboSkill",
    "skill_type_ultimate_skill": "UltimateSkill",
}
GEAR_SLOTS = ("bodyEquip", "armEquip", "firstAccessory", "secondAccessory")
LOGIN_SECONDS = 1800  # SKPORT's credential is reused this long
ACCOUNT_SECONDS = 300  # a linked account is read at most this often
ACCOUNT_CACHE_LIMIT = 500  # members' cards kept in memory, the oldest read leaves
MAX_ROSTER = 60  # operators listed for the AI, the highest first
REGIONS = {
    "ASIA": ("亞洲", "Asia"),
    "NA": ("美洲", "Americas"),
    "EU": ("歐洲", "Europe"),
}
