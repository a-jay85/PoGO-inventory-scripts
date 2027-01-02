#!/usr/bin/env python3
"""Tag names, rule numbers and species lists that skills and verdict.py (the rule book) use: one copy, here.
Imports nothing from the skills but settings.py (the accounts' names)."""
import datetime
import re

from settings import GIVER, TAKER  # Tradeable is the giver's; the taker's dex, candy and XL decide

CLEAN, TRANSFER, EVO = "Clean Trades", "Transfer", "Evo"
# evolve free once traded: Kadabra, Machoke, Graveler (Alolan too), Haunter, Boldore, Gurdurr, Karrablast, Shelmet,
# Phantump, Pumpkaboo. Not the base forms (Abra...). Dex numbers:
# the names make a search too long for the bar to read back
TRADE_EVOS = "64,67,75,93,525,533,588,616,708,710"
EVO_FOR = GIVER  # the account that wants the XP: the taker transfers them like the rest
# every family with an evolution that costs over 100 candy (Magikarp 400, Snom 400, Roggenrola 200, ...), from
# tradeable.py refresh's giv-evolved file (2026-10-29) and the family tree. Special trades left out (never Transfer).
# An untraded one gets GIV where it would get Transfer (the user, 2026-11-12), except a trade evolution on EVO_FOR,
# or when its holder has COSTLY_ENOUGH Candy of the family (the user, 2026-11-25: the trade is for the sender's candy)
COSTLY_LINES = ("129,130,320,321,333,334,524,525,526,532,533,534,588,589,616,617,636,637,708,709,710,711,714,715,"
                "759,760,767,768,840,841,842,848,849,854,855,872,873,1011,1012,1013,1019")
# families kept for Max Battle candy (the user, 2026-11-29): Power Spots farm their candy, so a Dynamax or Gigantamax
# one is never Transfer (only those go in Power Spots; a plain one is judged like any other). Where a Dynamax one would
# get Transfer, traded or not, it's a favorite instead (verdict.max_farm). Duraludon and Archaludon for
# now; more to come as new Dynamax and Gigantamax species come out. A Dynamax legendary: the same, see there
MAX_FARM_DEX = {884, 1018}
COSTLY_ENOUGH = 5000  # a costly line's holder with this much Candy of it needs no trade's candy (Magikarp)
NAMES = {"xxs": "xxs"}  # search term -> nickname, as ivc.make_name spells them. An XXL one is kept instead: XXL_OFF
# an XXL one, traded or not, isn't traded (it has value in showcases, the user 2026-11-04): a favorite, these come off
XXL_OFF = ("GuaranteedLucky", "Old", "GIV", "XLX", "2XL", "Reroll", "Special", "Luckydex", TRANSFER, "IVC")
# one on its holder's own raid team (roster/raidteam.py keep): a favorite, these come off. The user's own Old and
# GuaranteedLucky stay (verdict.py: the user's own tags come before the raid team rule)
RAID_OFF = tuple(t for t in XXL_OFF if t not in ("GuaranteedLucky", "Old"))

ALWAYS_KEEP = 44  # IV sum of 98%: 98% and 100% (a shadow: once purified) never get traded or transferred

TAGS = ["Luckydex", "Reroll", "GIV"]  # by species, in this order
XLX = "GIV"  # the tag a level 26+ one gets (XLX_LEVEL). It was its own tag, XLX, till the user folded it into GIV
OLD_XLX = "XLX"  # (2026-11-19): every #XLX was retagged GIV on both phones. Still taken off wherever it shows up
LUCKY_CANDY = 348  # under this, a lucky one of the family wants a new copy's candy
XL_CAP = 360
TEAM_SLOTS = 5  # a Team Future or Team Ideal (roster.ideal_firsts) holds 5 of a boss's #1 non-mega attacker.
# CyrillJan's GIV bar for that line: XL_CAP for each of its 100s, up to TEAM_SLOTS (the user, 2026-11-23: tradeable.team_xl_need)
DMAX_CANDY = 1000  # one that can Dynamax (not a Dynamax one): GIV while its account has this much Candy or less, or
# XL_CAP + what one Max Move costs in Candy XL or less (the user, 2026-11-16; one, not three: 2026-11-19; 1,000 Candy, was 2,500: 2026-11-20). Over both: no rule wants it
UNDER_360_XL = f"&countcandyxl0-{XL_CAP - 1}"  # (a count term can sit anywhere: tried 2026-11-23, SEARCH.md)
UNDER_348_CANDY = f"&countcandy0-{LUCKY_CANDY - 1}"
# What the account that trades a Pokémon away gets, of that Pokémon's family (the user, 2026-11-23). A transfer gives
# only TRANSFER_CANDY, so a trade always pays the sender more. CyrillJan's GIV bar (verdict.cyrill_short) is built on it
TRADE_SENDER_CANDY = {(0, 10): 2, (10, 100): 3, (100, None): 4}  # km between the two traded Pokémon's catch places
TRADE_SENDER_XL = 1  # 2 on a Friendship Friday (the 2XL tag), in NO_TRADE_XL's season too (confirmed, the user
# 2026-12-03). In that season, on any other day, only a trade of two caught 100 km+ apart pays it (the user, 2026-12-01): the far GIV (distance100-) comes before the XL rules, so those stay GIV
# A season with no Candy XL for the sender of a regular trade (the user, 2026-12-01): 2026-12-01 10:00 to 2027-03-01
# 10:00 local time, events aside. By day: the first day is in, the last day out. Inside it, what was GIV only for the
# trade's Candy XL gets 2XL instead, for a Friendship Friday (the user, 2026-12-01: verdict.team_short, cyrill_short's
# team line XL, dmax_short's XL half: xl_tag). One short of Candy too stays GIV
NO_TRADE_XL = (datetime.date(2026, 12, 1), datetime.date(2027, 3, 1))


def trade_xl(today=None):
    """does a regular trade pay the sender a Candy XL that day? Not in NO_TRADE_XL's season"""
    lo, hi = NO_TRADE_XL
    return not lo <= (today or datetime.date.today()) < hi


def xl_tag(today=None):
    """the tag for a trade made only for the sender's Candy XL: GIV, or 2XL in NO_TRADE_XL's season"""
    return "GIV" if trade_xl(today) else "2XL"


TRANSFER_CANDY = 1
XLX_LEVEL = 26  # from here a power-up costs 4 Candy or more (4,000 Stardust at 26-26.5, 4,500+ after)
# CyrillJan's pile only: Reroll, with the other reasons HashTagAJay needs one (GIV till 2026-11-23, when GIV became
# "CyrillJan needs the trade's candy" and Reroll "HashTagAJay needs it": the user)
REROLL_FOR_TAKER = {"TANDEMAUS_NORMAL": f"{TAKER} still wants the family of 3 Maushold"}
XLX_FOR = {TAKER: XLX_LEVEL, GIVER: XLX_LEVEL}  # by who'd get it: 4 Candy+ a power-up, both (the user, 2026-11-16)
PVE_TOP = 6  # verdict.py's "raid" list: a traded copy would be this high against some raid boss in DialgaDex
# HashTagAJay's pile (Leftovers), judged for CyrillJan or the user's wife's account, which is behind CyrillJan: "good
# for any account" (the user, 2026-11-16). hashtag_species() in tradeable.py
REROLL_ENOUGH = 5  # CyrillJan's Reroll: HashTagAJay holding this many 100s of a family needs no more (the user, 2026-11-20)
REROLL_ML = 20  # Reroll: PvPoke's Master League top this many (or evolves into one)
HARD_EGGS = ("10 km", "12 km")  # GIV: a family that hatches from these eggs (refresh keeps every one it has seen)
HARD_TO_FARM = ("SMEARGLE_NORMAL",)  # GIV: hard to farm too
# Leftovers: a likely special trade the user tags by hand (the user, 2026-11-16). PvPoke's "regional" tag, plus these
# it misses, and their earlier stages. Not SF_NATIVE. Spinda and Flabebe's line left it 2027-01-01 (the user): judged like
# any other, but a red or blue flower never gets Transfer (AWAY_FORMS)
BY_HAND = ("SAWK_NORMAL", "SCATTERBUG_ARCHIPELAGO", "SPEWPA_ARCHIPELAGO", "VIVILLON_ARCHIPELAGO",
           "ORICORIO_BAILE", "ORICORIO_PAU", "ORICORIO_SENSU", "SHELLOS_EAST_SEA", "GASTRODON_EAST_SEA", "FURFROU_DANDY")
# regionals that spawn in San Francisco, CA: judged like any other, not by hand (the user, 2026-11-19). From Pokemon GO
# Hub's regional list (North America, the Americas, the Western Hemisphere). A form the page can't tell apart (Shellos'
# sea, Basculin's stripe, Tatsugiri, Furfrou's trim, Vivillon's pattern) stays by hand. Shellos' sea and Flabebe's
# flower are read off the page's colors (colorform.py, COLOR_FORMS): a form in SF_NATIVE_FORMS is judged like any other
SF_NATIVE = {"TAUROS_NORMAL", "TAUROS_PALDEA_AQUA", "ILLUMISE_NORMAL", "SEVIPER_NORMAL", "LUNATONE_NORMAL", "PANPOUR_NORMAL", "SIMIPOUR_NORMAL", "THROH_NORMAL", "DURANT_NORMAL",
             "ORICORIO_POMPOM"}
# the forms the game data folds into one species id (same stats: ui.species_for picks the first, SHELLOS_EAST_SEA,
# FLABEBE_BLUE), told apart by color on the page (colorform.py). dex -> (the id's start, the forms)
COLOR_FORMS = {422: ("SHELLOS", ("EAST_SEA", "WEST_SEA")), 423: ("GASTRODON", ("EAST_SEA", "WEST_SEA")),
               **{d: (n, ("RED", "YELLOW", "ORANGE", "BLUE", "WHITE"))
                  for d, n in ((669, "FLABEBE"), (670, "FLOETTE"), (671, "FLORGES"))}}
# the forms of those caught around San Francisco (Serebii's GO pages, 2026-12-07): West Sea is west of longitude 0.
# Flabebe: Red Europe/Middle East/Africa, Yellow the Americas, Blue Asia-Pacific, Orange and White every region
SF_NATIVE_FORMS = {"WEST_SEA", "YELLOW", "ORANGE", "WHITE"}
UNOWN = 201  # never GIV: Remote Trade + RT instead (the user, 2027-01-01)
# the user's own groups: verdict.py leaves one with any of these as it is (the user, 2027-01-01)
KEEP_TAGS = ("MEGAS", "FALLEN", "L35s", "PVPOKE", "NEW RECORD")
# Flabebe's line in a color not native here: Remote Trade + RT where it would get Transfer (the user, 2027-01-01)
AWAY_DEX, AWAY_FORMS = {669, 670, 671}, {"RED", "BLUE"}
# regional exclusives (each gives the game data's "regional" tag). PokeMiners' game master has no region field, so
# this is a hand list (the user, 2026-11-27): PvPoke's "regional" tag as of 2026-11-27
REGIONAL = ("FARFETCHD_NORMAL", "KANGASKHAN_NORMAL", "KANGASKHAN_NORMAL_MEGA", "MR_MIME_NORMAL", "TAUROS_NORMAL", "TAUROS_PALDEA_AQUA", "TAUROS_PALDEA_BLAZE",
            "TAUROS_PALDEA_COMBAT", "HERACROSS_NORMAL", "HERACROSS_NORMAL_MEGA", "CORSOLA_NORMAL", "VOLBEAT_NORMAL", "ILLUMISE_NORMAL", "TORKOAL_NORMAL", "ZANGOOSE_NORMAL",
            "SEVIPER_NORMAL", "LUNATONE_NORMAL", "SOLROCK_NORMAL", "TROPIUS_NORMAL", "RELICANTH_NORMAL", "PACHIRISU_NORMAL", "GASTRODON_EAST_SEA", "CHATOT_NORMAL", "CARNIVINE_NORMAL",
            "PANSAGE_NORMAL", "SIMISAGE_NORMAL", "PANSEAR_NORMAL", "SIMISEAR_NORMAL", "PANPOUR_NORMAL", "SIMIPOUR_NORMAL", "BASCULIN_BLUE_STRIPED", "MARACTUS_NORMAL", "SIGILYPH_NORMAL",
            "BOUFFALANT_NORMAL", "HEATMOR_NORMAL", "DURANT_NORMAL", "HAWLUCHA_NORMAL", "KLEFKI_NORMAL", "COMFEY_NORMAL", "STONJOURNER_NORMAL", "TATSUGIRI_CURLY",
            "TATSUGIRI_DROOPY", "TATSUGIRI_STRETCHY")
# not in GO yet (the game data's released: false). PokeMiners' game master holds every Pokémon the game knows, out or
# not, so this is a hand list (the user, 2026-11-27): the ones both PvPoke and DialgaDex called unreleased on
# 2026-11-27, plus Koraidon, Miraidon, Type: Null, and forms seen only in battle. Take one out when it comes out
UNRELEASED = (
    "PHIONE_NORMAL", "MANAPHY_NORMAL", "ARCEUS_NORMAL", "ARCEUS_BUG", "ARCEUS_DARK", "ARCEUS_DRAGON", "ARCEUS_ELECTRIC", "ARCEUS_FAIRY",
    "ARCEUS_FIGHTING", "ARCEUS_FIRE", "ARCEUS_FLYING", "ARCEUS_GHOST", "ARCEUS_GRASS", "ARCEUS_GROUND", "ARCEUS_ICE",
    "ARCEUS_POISON", "ARCEUS_PSYCHIC", "ARCEUS_ROCK", "ARCEUS_STEEL", "ARCEUS_WATER", "DARMANITAN_GALARIAN_ZEN",
    "DARMANITAN_ZEN", "MELOETTA_PIROUETTE", "WISHIWASHI_SOLO", "WISHIWASHI_SCHOOL", "PYUKUMUKU_NORMAL",
    "TYPE_NULL_NORMAL", "SILVALLY_NORMAL", "SILVALLY_BUG", "SILVALLY_DARK", "SILVALLY_DRAGON", "SILVALLY_ELECTRIC", "SILVALLY_FAIRY",
    "SILVALLY_FIGHTING", "SILVALLY_FIRE", "SILVALLY_FLYING", "SILVALLY_GHOST", "SILVALLY_GRASS", "SILVALLY_GROUND",
    "SILVALLY_ICE", "SILVALLY_POISON", "SILVALLY_PSYCHIC", "SILVALLY_ROCK", "SILVALLY_STEEL", "SILVALLY_WATER",
    "MINIOR_BLUE", "NECROZMA_ULTRA", "MAGEARNA_NORMAL", "CHEWTLE_NORMAL", "DREDNAW_NORMAL", "MILCERY_NORMAL", "ALCREMIE_NORMAL", "PINCURCHIN_NORMAL", "EISCUE_ICE", "EISCUE_NOICE",
    "CUFANT_NORMAL", "COPPERAJAH_NORMAL", "DRACOZOLT_NORMAL", "ARCTOZOLT_NORMAL", "DRACOVISH_NORMAL", "ARCTOVISH_NORMAL",
    "ETERNATUS_ETERNAMAX", "GLASTRIER_NORMAL", "SPECTRIER_NORMAL", "CALYREX_NORMAL", "CALYREX_ICE_RIDER", "CAPSAKID_NORMAL", "SCOVILLAIN_NORMAL", "RELLOR_NORMAL",
    "RABSCA_NORMAL", "FINIZEN_NORMAL", "PALAFIN_ZERO", "PALAFIN_HERO", "CYCLIZAR_NORMAL", "VELUZA_NORMAL", "FARIGIRAF_NORMAL", "GREATTUSK_NORMAL",
    "SCREAMTAIL_NORMAL", "BRUTEBONNET_NORMAL", "FLUTTERMANE_NORMAL", "SLITHERWING_NORMAL", "SANDYSHOCKS_NORMAL", "IRONTREADS_NORMAL", "IRONBUNDLE_NORMAL", "IRONHANDS_NORMAL",
    "IRONJUGULIS_NORMAL", "IRONMOTH_NORMAL", "IRONTHORNS_NORMAL", "WOCHIEN_NORMAL", "CHIENPAO_NORMAL", "TINGLU_NORMAL", "CHIYU_NORMAL", "ROARINGMOON_NORMAL",
    "IRONVALIANT_NORMAL", "WALKINGWAKE_NORMAL", "IRONLEAVES_NORMAL", "OKIDOGI_NORMAL", "MUNKIDORI_NORMAL", "FEZANDIPITI_NORMAL", "ARCHALUDON_NORMAL", "GOUGINGFIRE_NORMAL",
    "RAGINGBOLT_NORMAL", "IRONBOULDER_NORMAL", "IRONCROWN_NORMAL", "TERAPAGOS_NORMAL", "PECHARUNT_NORMAL", "KORAIDON_APEX", "MIRAIDON_ULTIMATE",
    # seen only in battle: none is ever in a storage
    "AEGISLASH_BLADE", "MIMIKYU_BUSTED", "MORPEKO_HANGRY", "CRAMORANT_GULPING", "CRAMORANT_GORGING")
# dex numbers with a costume the game knows as a costume, not a form (Pikachu's party hat, Vulpix's ribbon): the game
# master doesn't list those, so this is a hand list. From PokeMiners' pogo_assets icons (Images/Pokemon/Addressable
# Assets, any pm<dex>.<...>c<COSTUME> icon, plus 263 from the older icon names), 2026-12-07, and from the Pixel: costume
# ones of dexes outside it, found by halving searches (CyrillJan 2026-12-07: Halloween 2026's Zubat, Crobat, Machamp,
# Teddiursa, Noibat, Sinistea, newer than the icons; their next stages too). gamedata.py adds the costume forms the game
# master does list (pvp.COSTUME_DEX). door.costume_list_ok checks it once a day per account: a dex it misses makes
# every costume search typed again until it's added here. One too many only costs a search
COSTUME_ICONS = (1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 20, 25, 26, 31, 33, 34, 37, 38, 39, 40, 41, 42, 50, 51,
                 54, 55, 68, 77, 78, 79, 88, 89, 94, 104, 105, 113, 125, 131, 133, 134, 135, 136, 143,
                 149, 150, 163, 164, 169, 172, 175, 176, 194, 195, 196, 197, 202, 215, 216, 217, 234,
                 238, 239, 242, 249, 263, 265, 281, 282, 287, 288, 289, 330, 355, 356, 359, 363, 387,
                 390, 393, 403, 426, 427, 428, 440, 453, 454, 466, 468, 470, 471, 477, 522, 546, 547,
                 572, 573, 656, 657, 658, 700, 702, 710, 711, 714, 715, 722, 723, 724, 831, 832, 854,
                 855, 907)
PVP_FLOOR = 5  # every rank 1 IV at least this
HARD_CANDY = 100  # a stage 1 that costs this much candy to evolve into counts for the evolved GIV rule
# dex numbers whose shiny the game hasn't released: one is never shiny, whatever the read says (Minior, the user
# 2026-11-22: its shiny icon read failed and left one unsure)
NO_SHINY = {774}
BABIES = {172, 173, 174, 175, 236, 238, 239, 240, 298, 360, 406, 433, 438, 439, 440, 446, 447, 458, 848}  # not a stage
SPECIAL = ("legendary", "mythical", "ultrabeast")  # special trades by species: traded by hand, never tagged
# every special trade: no search in tradeable.py tags or powers one up. (Not in the taker's dex is one too: the user
# checks that. A purified one is one too, but it isn't left out here: verdict.py has no rule for it, so it's tagged
# like any other, and /trade's searches leave it out instead, trade.py LEAVE_OUT, the user 2026-12-08)
NO_SPECIAL = "&!gigantamax&!shiny&!xxl" + "".join(f"&!{t}" for t in SPECIAL)  # (xxl: kept, tradeable.keep_xxl_ones)
DYNAMAX = "&dynamax&!traded"  # a real Dynamax one, never traded (a top one gets Reroll)
NEVER_TRADE = "&!#&!favorite&!traded&!shadow&!shiny&!XXL&!4*&!3*&"  # the user's: Luckydex never trades these
OLD, OLD_AGE = "Old", "&age300-"  # caught 300+ days ago: after Luckydex, before Reroll and GIV (verdict.py)
# verdict.py, HashTagAJay only, after Old: medal ones (by weight, read on the detail page) -> GIV, for any other account.
# The Youngster medal counts light Rattata (any region), the Fisherman medal heavy Magikarp. Weight only: the size
# class doesn't count (the user, 2026-11-29)
MEDALS = [("Rattata", "&19", lambda kg: kg <= 2.41), ("Magikarp", "&129", lambda kg: kg >= 13.13)]
MEDAL_KG = {"Rattata": (0.5, 10), "Magikarp": (2, 30)}  # a weight outside this is a misread (a lost decimal point)

# the bulk taggers (tradeable.py tag, cleantrades.py evo) only tag what's sure to get that same tag from verdict.py. These
# have rules of their own there, so they stay out of a tag search and go through the door one by one
GYM_DEX = (113, 143, 202, 242, 289, 977)  # ivc.GYM_DEFENDERS: the gym rule needs its top 20
ODD = ("lucky", "costume", "background")
TAG_SKIP = "".join(f"&!{t}" for t in (*ODD, *GYM_DEX, *sorted(MAX_FARM_DEX), UNOWN))  # (Max Battle candy lines: the door)  # NO_SPECIAL leaves out the others
BULK_GUARD = NO_SPECIAL + TAG_SKIP
NEVER_TRADED = {999, 1000}  # Gimmighoul, Gholdengo: can't be traded, so never lucky
LUCKY_YEARS = (2016, 2020)  # an untraded catch from these years is lucky once traded
GUARANTEED = "GuaranteedLucky"
LUCKY_YEAR = f"&year{LUCKY_YEARS[0]}-{LUCKY_YEARS[1]}"

# the terms each saved search on the phone must hold for the scripts to be right. Its other terms are the user's.
# savedsearches.py reads them off the phone. (): it only has to exist
SAVED = {GIVER: {CLEAN: ("traded", "!3*", "!4*", "!favorite", "!#"),
                 "Tradeable": ("!traded", "!3*", "!4*", "!favorite", "!shadow", "!#"),
                 "IV Check": ("4*,3*", "!favorite", "!#")},
         TAKER: {CLEAN: ("traded", "!3*", "!4*", "!favorite", "!#"),
                 "IV Check": ("4*,3*", "!favorite", "!#"),
                 "PvpC1": (), "PvpC2": (),
                 "Leftovers": ("!favorite", "!mythical", "!gigantamax", "!#", "age0-7")}}  # (leftovers.py: any tag or
# star takes one out of it. No mythical or Gigantamax: the door types no mythical&raid search, the walk adds nothing,
# 2026-11-19. age0-7, this week's catches (the user, 2026-11-26): the door splits it by traded only, all new)


# HashTagAJay's Leftovers search, whole (read off the iPhone 2026-11-16, !gigantamax 2026-11-19, age0-7 2026-11-26):
# /trade types it, since a distance goes after it. The user changed the saved search on the phone: change it here too
LEFTOVERS = ("!4*&!3*&!#&!favorite&!shiny&!lucky&!shadow&!legendary&!mythical&!ultrabeasts&!pvp&age0-7&!xxl"
             "&!gigantamax")
PVPC_SHORTCUTS = (("PvpC1", "PvpC"), ("PvpC2", "PvpC"))  # (saved search, the tag its Pokémon get)


def held(tags, among):
    """which of among these tags, as read, hold (letters only: the page's reader drops digits, so 2XL reads as XL)"""
    key = lambda s: re.sub(r"[^A-Z]", "", s.upper())
    have = {key(t) for t in tags}
    return tuple(t for t in among if key(t) in have)


def xxl_off(tags):
    return held(tags, XXL_OFF)
