"""Help for the rules editor: what each field means and how to write it.

HELP[(kind, field)] = (short text, [(key, meaning), ...]). The short text
becomes the field's help text; the keys are listed under "Format", together
with a real example from the data (example_for), so the format can be
copied. Fields not listed here keep the model's own help text.
"""
import json

from django.utils.translation import gettext_lazy as _

# Long texts (descriptions, benefits, ...) use the same small Markdown subset.
TEXT_FORMAT = [
    ("**bold**, _italic_", _("Bold and italic. An italic spell name (_fireball_) links to the spell; "
                             "a feat name as written in the rules (Power Attack) links to the feat.")),
    (_("empty line"), _("Starts a new paragraph.")),
    ("# Heading", _("A heading (one # per level).")),
    ("- item", _("A list item.")),
    ("[text](https://...)", _("A link.")),
    ("<table>...</table>", _("Tables: table, caption, thead, tbody, tr, th, td; attributes are dropped.")),
]

ALIGNMENTS = "LG, NG, CG, LN, N, CN, LE, NE, CE"
ABILITIES = '"str", "dex", "con", "int", "wis", "cha"'

HELP = {
    # --- classes ---------------------------------------------------------------
    ("classes", "class_skills"): (
        _("The class skills, as a list of names. A bare subject skill (\"Craft\", \"Knowledge\", "
          "\"Perform\", \"Profession\") covers every subject; a full name (\"Knowledge (religion)\") "
          "only that one."), []),
    ("classes", "allowed_alignments"): (
        _("The alignments a person of this class may have; empty means any."),
        [(_("each entry"), _("One of %(list)s.") % {"list": ALIGNMENTS})]),
    ("classes", "progression"): (
        _("The class table: one row per level, from 1st level up, in order."),
        [("level", _("The class level (1, 2, 3, ...).")),
         ("special", _("The Special column: a list of feature names gained at this level, e.g. "
                       "[\"Rage 1/day\", \"Fast movement\"]. A name like \"Sneak attack +2d6\" "
                       "replaces the earlier \"Sneak attack +1d6\" on a character sheet.")),
         ("spells_per_day", _("Spellcasters only: spells per day for each spell level in "
                              "spell_levels; null where the class cannot cast that level yet.")),
         ("spell_levels", _("Spellcasters only: the spell levels the columns stand for, e.g. "
                            "[0, 1, 2, ..., 9] (paladins and rangers [1, 2, 3, 4]).")),
         ("spells_known", _("Spontaneous casters only (bard, sorcerer): spells known per spell level, "
                            "in the same order.")),
         ("extra", _("Optional further columns as name: value, e.g. the monk's "
                     "{\"Unarmed Damage\": \"1d6\"}."))]),
    ("classes", "features"): (
        _("The class features as text, in the order of the class page."),
        [("name", _("The feature's name, e.g. \"Rage\".")),
         ("slug", _("Its address on the class page (lower case, hyphens); a Special entry links to "
                    "the feature whose name it starts with.")),
         ("text", _("The rules text (Markdown, see the description field)."))]),
    ("classes", "sections"): (
        _("Further text sections of the class page (ex-members, specialization, ...)."),
        [("title", _("The section heading.")), ("text", _("The text (Markdown)."))]),
    ("classes", "spellcasting"): (
        _("How the class casts spells; empty {} for classes without spells."),
        [("kind", _("\"arcane\" or \"divine\".")),
         ("style", _("\"spontaneous\" (a fixed set of spells known: bard, sorcerer), \"prepared\" "
                     "(prepares from the whole list: cleric, druid, paladin, ranger, adept) or "
                     "\"spellbook\" (prepares from a spellbook: wizard).")),
         ("ability", _("The casting ability: \"int\", \"wis\" or \"cha\".")),
         ("list", _("The spell list it uses: the key in each spell's class levels, e.g. \"wizard\" "
                    "(sorcerers use \"sorcerer\").")),
         ("domains", _("Optional: how many domains the class chooses from its deity (cleric: 2).")),
         ("domain_slots", _("Optional: true for one extra domain spell slot per spell level.")),
         ("caster_level_ratio", _("Optional: caster level as a share of the class level "
                                  "(paladin, ranger: 0.5)."))]),
    ("classes", "feat_grants"): (
        _("Feats the class gives besides the general ones; empty {} for none."),
        [("granted", _("Feats given outright, by level: {\"1\": [\"scribe-scroll\"]} (feat slugs).")),
         ("bonus", _("Bonus feats: a list of {\"levels\": [1, 2, 4, ...], \"from\": \"fighter\"} "
                     "(from the fighter or wizard bonus feat list) or {\"levels\": [1], "
                     "\"options\": [\"stunning-fist\", ...]} (one of these feats, no prerequisites).")),
         ("styles", _("Ranger combat styles: style name -> {level: feat slug}; one style is chosen "
                      "per person."))]),
    ("classes", "requirements"): (
        _("A prestige class's requirements, all of which a character must meet before its first "
          "level: a list of entries; empty [] for base classes. Its alignment is its allowed "
          "alignments. A progression row may add \"casting\": [\"arcane\"] (the level adds a "
          "spellcasting level to an arcane class taken before; \"divine\", \"any\") or "
          "\"caster_level\": [\"divine\"] (caster level only)."),
        [("race", _("{\"race\": [\"elf\", \"half-elf\"]}: one of these races.")),
         ("base_attack", _("{\"base_attack\": 6}: base attack bonus.")),
         ("skill", _("{\"skill\": \"Hide\", \"ranks\": 8}; a subject skill without subject "
                     "(\"Knowledge\") is met by any, \"count\": 2 asks for that many subjects.")),
         ("feat", _("{\"feat\": \"dodge\"}; optional \"choice\": [...] (one of these), "
                    "\"choice_prefix\": \"Knowledge\", \"count\": 2.")),
         ("feat_type", _("{\"feat_type\": [\"Metamagic\"], \"count\": 1}: feats of these types.")),
         ("casts", _("{\"casts\": \"arcane\", \"spell_level\": 3}: casts spells of that level; "
                     "optional \"style\": \"spontaneous\".")),
         ("spell", _("{\"spell\": \"mage-hand\"}: can cast that spell.")),
         ("school", _("{\"school\": \"divination\", \"count\": 7, \"min_level\": 3}.")),
         ("schools", _("{\"schools\": 5, \"spell_level\": 5}: spells of that level from that "
                       "many schools.")),
         ("class_feature", _("{\"class_feature\": \"sneak-attack\", \"dice\": 2}.")),
         ("language", _("{\"language\": \"Draconic\"}.")),
         ("proficiency", _("{\"proficiency\": \"martial\"}: all martial weapons."))]),
    ("classes", "next_classes"): (
        _("Which base classes people of this class take up as a second class, and how readily "
          "(only the ratios matter): {\"rogue\": 2, \"wizard\": 1.5}. Empty {}: none. For "
          "prestige classes, how readily people take them is the base weight and weight rules."),
        []),
    ("classes", "ability_priority"): (
        _("All six abilities, most important first: the best rolls go to the first."),
        [(_("each entry"), ABILITIES)]),
    ("classes", "alignment"): (_("The SRD's alignment text, e.g. \"Any nonlawful.\" Shown on the class "
                                 "page; the generator uses allowed alignments."), []),
    ("classes", "wealth_factor"): (
        _("The share of the DMG NPC gear value by level that people of this class own "
          "(1 for adventuring classes, a commoner 0.1)."), []),
    ("classes", "equipment"): (
        _("What people of this class own and how they choose it (engine/equipment.py)."),
        [("weapons", _("Weapon proficiency: \"simple\", \"martial\", \"exotic\" and/or weapon slugs, "
                       "e.g. [\"simple\", \"rapier\"].")),
         ("armor", _("Armor proficiency: any of \"light\", \"medium\", \"heavy\".")),
         ("shields", _("\"all\", \"no_tower\", \"wooden\" (druid) or \"none\".")),
         ("metal_armor", _("false: never metal armor or shields (druid).")),
         ("armed", _("Chance from 0 to 1 of owning a weapon; 1 = always (warrior, fighter).")),
         ("armored", _("Chance of owning armor (and a shield) when affordable.")),
         ("ranged", _("Chance of a ranged weapon as well.")),
         ("sidearm", _("Chance of a dagger as well.")),
         ("one_weapon", _("true: at most one weapon (commoner).")),
         ("spend", _("Share of wealth spent on gear beyond the essentials, e.g. 0.6.")),
         ("mounted", _("Chance of owning a mount when affordable.")),
         ("preferred", _("Weapon slug -> weight, e.g. {\"longsword\": 3}; other usable weapons weigh 0.02.")),
         ("deity_weapon", _("true: prefers the deity's favoured weapon (cleric).")),
         ("kit", _("Item slugs always wanted; a list inside means the first affordable of them, e.g. "
                   "[[\"holy-symbol-silver\", \"holy-symbol-wooden\"]]."))]),
    # --- feats -----------------------------------------------------------------
    ("feats", "effects"): (
        _("What the feat adds to spells cast by those who have it (Spell Focus, Spell Penetration)."),
        [("target", _("\"caster_level\", \"spell_dc\", \"caster_level_check\" (against spell resistance) or "
                      "\"ray_attack\".")),
         ("bonus", _("A whole number other than 0; below 0 is a penalty.")),
         ("type", _("The bonus type, e.g. \"untyped\" or \"racial\": bonuses of the same type do not stack "
                    "(except untyped, dodge, circumstance, synergy).")),
         ("spells", _("Optional: which spells, {\"school\": \"Illusion\"}, {\"subschool\": \"Healing\"} or "
                      "{\"descriptor\": \"Good\"}; on a feat \"choice\" means the school chosen for it.")),
         ("choice", _("Optional, feats only: counts only with this choice, e.g. \"ray\" for Weapon Focus."))]),
    ("domains", "effects"): (
        _("What the domain adds to the spells of a cleric who has it, e.g. the Good domain's +1 caster level "
          "for Good spells."),
        [("target", _("\"caster_level\", \"spell_dc\", \"caster_level_check\" (against spell resistance) or "
                      "\"ray_attack\".")),
         ("bonus", _("A whole number other than 0; below 0 is a penalty.")),
         ("type", _("The bonus type, e.g. \"untyped\" or \"racial\": bonuses of the same type do not stack "
                    "(except untyped, dodge, circumstance, synergy).")),
         ("spells", _("Optional: which spells, {\"school\": \"Illusion\"}, {\"subschool\": \"Healing\"} or "
                      "{\"descriptor\": \"Good\"}; on a feat \"choice\" means the school chosen for it.")),
         ("choice", _("Optional, feats only: counts only with this choice, e.g. \"ray\" for Weapon Focus."))]),
    ("feats", "types"): (_("The feat's types, e.g. [\"General\"], [\"Metamagic\"], [\"Item Creation\"], "
                           "[\"Special\"]."), []),
    ("feats", "prerequisites"): (
        _("The prerequisites the generator checks, as a list; all must be met. Write what cannot be "
          "checked as {\"text\": \"...\"}: such a feat is then never chosen by the generator."),
        [("{\"ability\": \"str\", \"minimum\": 13}", _("An ability score of at least the minimum.")),
         ("{\"feat\": \"power-attack\"}", _("Another feat (its slug). Add \"same_choice\": true when it "
                                            "must be for the same weapon or school.")),
         ("{\"base_attack\": 1}", _("A base attack bonus of at least this.")),
         ("{\"caster_level\": 3}", _("A caster level of at least this.")),
         ("{\"character_level\": 3}", _("A character level of at least this.")),
         ("{\"class\": \"fighter\", \"level\": 4}", _("Levels in a class.")),
         ("{\"skill\": \"Ride\", \"ranks\": 1}", _("Ranks in a skill.")),
         ("{\"class_feature\": \"...\"}", _("A class feature (text).")),
         ("{\"proficiency\": \"...\"}", _("Proficiency with a weapon (text)."))]),
    # --- spells ----------------------------------------------------------------
    ("spells", "descriptors"): (_("The descriptors in brackets after the school, e.g. [\"Fire\"]."), []),
    ("spells", "class_levels"): (
        _("The spell's level for each spell list: list name -> level, e.g. {\"sorcerer\": 3, "
          "\"wizard\": 3}. List names are those of the classes' spellcasting."), []),
    ("spells", "domain_levels"): (_("The spell's level in each domain: domain slug -> level, e.g. "
                                    "{\"fire\": 4}."), []),
    ("spells", "rolls"): (
        _("The dice that grow with the caster level, shown worked out on a caster's spell page. Plain dice in "
          "the description (\"1d4 rounds\") get a roll button by themselves and need no entry."),
        [("label", _("What is rolled, e.g. \"Fire damage\".")),
         ("dice", _("A formula with CL for the caster level: \"min(CL,10)d6\" (1d6 per caster level, at most "
                    "10d6), \"2d4+min(CL,10)\", \"max(1,CL//2)d8\" (1d8 per two levels), \"d20+CL\" (a caster "
                    "level check), or a number such as \"min(1+(CL-1)//2,5)\". Allowed: numbers, CL, + - * //, "
                    "min, max and brackets; one kind of dice.")),
         ("after", _("Optional: the words of the description after which the worked-out roll is shown.")),
         ("words", _("Optional: the roll in words for no caster in particular, when the formula does not "
                     "read well."))]),
    ("spells", "aim"): (
        _("The Target, Effect or Area lines of the spell's statistics, in order."),
        [("label", _("\"Target\", \"Targets\", \"Effect\" or \"Area\".")), ("text", _("What it says."))]),
    # --- races and traits ------------------------------------------------------
    ("races", "naming"): (
        _("How this race's names sound; empty uses the default profile. {\"given\": part, \"family\": "
          "part} or, for a mixed race, {\"blend\": {\"human\": 1, \"elf\": 1}}. A part is made of "
          "weighted choices: text -> weight."),
        [("syllables", _("How many syllables, e.g. {\"2\": 3, \"3\": 1}.")),
         ("onsets", _("How a syllable starts (\"\" = no consonant).")),
         ("vowels", _("The vowel sound of a syllable.")),
         ("codas", _("Optional: how a syllable ends.")),
         ("suffixes", _("Optional: {\"female\": {...}, \"male\": {...}, \"any\": {...}}, the end of the name.")),
         ("max_consonants", _("Optional: 2 to 5, the longest run of consonants (default 3)."))]),
    ("races", "palette"): (_("The colours of this race's skin, hair and eyes in portraits, each with the word "
                              "descriptions use. Skin and hair run from light to dark; people fall along them by "
                              "their inherited traits. Empty: the built-in colours."), []),
    ("races", "class_affinity"): (_("Classes this race favours: class slug -> multiplier, e.g. "
                                    "{\"fighter\": 2.0}. Empty: none."), []),
    ("traits", "effects"): (
        _("The trait's bonuses and penalties as a list; a trait that is only text (a sense, a "
          "proficiency) has none."),
        [("target", _("What changes: \"save.fort\", \"save.ref\", \"save.will\", \"save.all\", \"ac\", "
                      "\"attack\", \"initiative\", \"skill_points\", \"bonus_feats\", a skill: "
                      "\"skill.listen\", \"skill.craft-alchemy\", or a spell target: \"caster_level\", "
                      "\"spell_dc\", \"caster_level_check\", \"ray_attack\" (with \"spells\" for some spells "
                      "only, e.g. {\"school\": \"Illusion\"}).")),
         ("bonus", _("A whole number other than 0; below 0 is a penalty.")),
         ("type", _("The bonus type, e.g. \"racial\", \"size\", \"dodge\", \"untyped\": bonuses of the "
                    "same type do not stack (except untyped, dodge, circumstance, synergy).")),
         ("condition", _("Optional: when it applies, e.g. \"against poison\". Without it the bonus "
                         "always counts on the sheet."))]),
    # --- deities ---------------------------------------------------------------
    ("deities", "racial_affinity"): (_("Race slugs this deity belongs to, e.g. [\"dwarf\"]; empty means "
                                       "any race may worship it."), []),
    # --- professions and businesses ---------------------------------------------
    ("professions", "class_weights"): (_("Optional: which classes do this job, class slug -> weight; "
                                         "replaces the category's weights."), []),
    ("professions", "abilities"): (_("The key abilities, most important first."),
                                   [(_("each entry"), ABILITIES)]),
    ("professions", "skills"): (_("The job's skills, most important first: the first is raised to "
                                  "its maximum. Subject skills with their subject, e.g. "
                                  "\"Profession (miller)\", \"Craft (pottery)\"."), []),
    ("professions", "tools"): (_("Optional: the item slugs of this job's tools, e.g. [\"artisans-tools\"]. "
                                 "Empty: chosen from the job's skills."), []),
    ("personal-items", "conditions"): (
        _("Who can have this item; every condition given must hold. Empty {}: anyone."),
        [("classes / not_classes", _("Class slugs, e.g. [\"wizard\", \"sorcerer\"].")),
         ("alignments / not_alignments", _("Alignment codes: %(list)s.") % {"list": ALIGNMENTS}),
         ("races", _("Race slugs.")),
         ("categories / not_categories", _("Job categories, e.g. [\"craft\", \"trade\"].")),
         ("professions", _("Profession slugs.")),
         ("deity", _("true: only worshippers of a deity; false: only people without one.")),
         ("age_groups", _("\"adult\", \"middle\", \"old\", \"venerable\".")),
         ("sex", _("\"female\" or \"male\".")),
         ("min_wealth / max_wealth", _("Wealth in gp.")),
         ("married / widowed / spellcaster", _("true: only such people.")),
         ("min_level", _("The lowest class level."))]),
    ("personal-items", "details"): (
        _("Variants, one chosen per person, e.g. [\"tied with a faded ribbon\"]. {deity}, {partner} and "
          "{profession} are filled in; a variant whose value is missing is skipped."), []),
    ("personal-items", "base_weight"): (_("How common it is compared with the others (3 is usual)."), []),
    # --- settlement roles ---------------------------------------------------------
    ("roles", "seats"): (_("How many people hold the role in each settlement size: {size: [fewest, most]}. "
                           "A range from 0 makes the role optional (there by chance and the rules below). "
                           "Sizes: thorp, hamlet, village, small-town, large-town, small-city, large-city, "
                           "metropolis. Sizes left out take over the nearest smaller size, growing (see successor)."), []),
    ("roles", "successor"): (_("Slug of the role that replaces this one in larger settlements (the headman's is "
                               "mayor). Roles are cumulative: a role carries over to the larger sizes it is not "
                               "listed for, growing, until the size where its successor is first listed."), []),
    ("roles", "importance"): (_("1 leading figure (shown at the top of the settlement page), 2 notable, 3 other. "
                                "Leading figures are filled first within their section."), []),
    ("roles", "npc_classes"): (_("Class slugs of the likely NPC classes, e.g. [\"aristocrat\", \"expert\"]."), []),
    ("roles", "pc_classes"): (_("Class slugs of the likely player classes (exceptional holders)."), []),
    ("roles", "professions"): (_("Profession slugs that fit best: a holder with one of them is much likelier."),
                               []),
    ("roles", "profession_categories"): (_("Job categories that fit, e.g. [\"craft\"] for a master craftsman."),
                                         []),
    ("roles", "businesses"): (_("Business type slugs whose owner (or, less so, staff) fit the role."), []),
    ("roles", "qualities"): (_("Who is preferred: \"elder\" (middle-aged and older), \"wealthy\", "
                               "\"devout\" (worships a deity)."), []),
    ("roles", "rules"): (_("Weight rules, as for classes: [{\"parameter\": \"magic\", \"strength\": 3}], "
                           "{\"boost_tag\": \"forest\", \"strength\": 2}, {\"requires_tag\": \"coastal\"}. "
                           "They change how likely an optional role is and how many seats it has."), []),
    ("businesses", "stock"): (_("What a business of this kind may sell. A list of fixed entries {\"name\", "
                                "\"description\", \"tier\": poor/average/rich, \"kind\": goods/menu/magic/service/event/fee, "
                                "\"price_cp\", \"unit\", \"skill\", \"dc\", \"from\": optional smallest "
                                "community size, e.g. \"Large town\"} and draws from the SRD items: "
                                "{\"items\": [slugs] or \"pool\": {\"category\", \"group\"}, \"count\": [fewest, most], "
                                "\"masterwork\": chance, \"kind\": optional}. Each business carries its own "
                                "selection and prices; goods above the DMG gp limit of the community size are left out. "
                                "Fees (official charges: tolls, taxes, court fees) are always listed, at the same "
                                "price at every office of the kind, following only the settlement's wealth. "
                                "For the building of a race see also the rows below."),
                              [("stage", _("Any entry: sold from this stage of the building on (1 is the first).")),
                               ("always", _("true: this fixed entry is never missing.")),
                               ("quality", _("For a draw: a way of making of its own, e.g. {\"name\": \"Clan-forged "
                                             "{item}\", \"description\": \"what it does\", \"price_cp\": {\"weapon\": 60000, "
                                             "\"armor\": 30000}}. The price comes on top of the item's.")),
                               ("spells", _("A draw of spells for hire: {\"spells\": [spell slugs], \"count\": [3, 6]}. "
                                            "Only those are sold that someone of the building's race living in the "
                                            "settlement can cast, at caster level x spell level x 10 gp. Leave out "
                                            "spells with costly components.")),
                               ("bout", _("For an entry of kind event: a fight with betting. {\"fighters\": "
                                          "martial/magic/any, \"sides\": [1, 2] (one against two), \"prize_cp\": prize per "
                                          "level of the best fighter, \"beasts\": optional [{\"name\": \"wolf\", "
                                          "\"level\": 1}] in place of the second side}."))]),
    ("businesses", "stages"): (
        _("Only for the building of a race: what it grows into, from the smallest settlement to the largest. "
          "A list of objects; empty [] for an ordinary business."),
        [("from", _("The community size the stage begins at: Thorp, Hamlet, Village, Small town, Large town, "
                    "Small city, Large city or Metropolis.")),
         ("name", _("What the building is called then, in the singular: \"Clan forge\". Shown in the map's legend.")),
         ("description", _("A few plain sentences: how it looks and what happens there.")),
         ("staff", _("Optional: [fewest, most] people, in place of the type's.")),
         ("trade", _("Optional: the trade's nouns for the name, in place of the naming's.")),
         ("patterns", _("Optional: name patterns, in place of the naming's.")),
         ("map", _("Its building on the town map: \"large\" or \"huge\".")),
         ("not_with", _("Optional: settlement conditions that rule the stage out, e.g. [\"no-airships\"]."))]),
    ("businesses", "guards"): (_("Guards on top of the staff, for businesses that deal in valuables: "
                                 "{\"count\": [fewest, most], \"profession\": \"guard\"}; empty {} for none. The "
                                 "number drawn grows by a quarter per step of the business's fortune and by up to 30 % "
                                 "in a wealthy settlement (fewer in a poor one)."), []),
    ("businesses", "naming"): (_("How its businesses are named; empty {} for no names (temples, offices). "
                                 "{\"style\": sign (inns: The Drowsy Badger) / shop (The Silver Thimble) / house "
                                 "(House Ambrell, Corvin & Marsh) / band (The Grey Knives) / site (Blackcrag Quarry) / "
                                 "boat, \"trade\": [the trade's nouns: Smithy, Forge], \"words\": [theme words: Anvil], "
                                 "\"owner\": how much likelier an owner's name is (1 as usual, 0 never), "
                                 "\"patterns\": optional, e.g. \"The {adj} {word}\"}. Placeholders: {adj} {colour} "
                                 "{animal} {object} {plural} {number} {place} {compound} {word} {word2} {trade} "
                                 "{family} {family2}."), []),
    ("businesses", "staff"): (_("Fewest and most people working at one business, owner included: "
                                "[fewest, most], e.g. [2, 4]."), []),
    # --- guilds ----------------------------------------------------------------
    ("guilds", "businesses"): (_("The business type slugs of the guild's trades, e.g. [\"blacksmiths\", "
                                 "\"locksmiths\"]. A business type belongs to one guild at most."), []),
    # --- familiars -------------------------------------------------------------
    ("familiars", "boost_tags"): (_("Settlement tags where masters choose this familiar twice as often, "
                                    "e.g. [\"forest\", \"haunted\"]."), []),
    ("familiars", "master_effects"): (_("What the master gains, as effects on their sheet: "
                                        "[{\"target\": \"skill.move-silently\", \"bonus\": 3, \"type\": "
                                        "\"untyped\"}]. Targets as for racial traits, and \"hp\" for hit "
                                        "points; a \"condition\" makes it situational."), []),
    ("familiars", "attacks"): (_("The creature's full attack: [{\"name\": \"Bite\", \"count\": 1, "
                                 "\"bonus\": 4, \"kind\": \"melee\", \"damage\": \"1d3-4\"}], the bonus as "
                                 "in its stat block. A familiar's bonus changes by its master's base attack "
                                 "bonus minus the creature's."), []),
    # --- resources -------------------------------------------------------------
    ("resources", "terrains"): (_("Where it is found: a list of terrain and water tags (plains, hills, mountain, "
                                  "forest, jungle, marsh, desert, tundra, volcanic, island, underground, planar, "
                                  "river, lake, coastal, delta, oasis). Any one is enough; empty [] means anywhere."),
                                []),
    ("resources", "climates"): (_("The climates it is found in (arctic, cold, temperate, warm, tropical, arid); "
                                  "any one is enough, empty [] means any."), []),
    ("resources", "producers"): (_("Business type slugs that win or work it, e.g. [\"mines\", \"smelters\"]: "
                                   "x1.5, x2 or x2.5 more of them where it is local, plentiful or abundant."), []),
    ("resources", "users"): (_("Business type slugs that use it, e.g. [\"blacksmiths\"]: a few more of them "
                               "where it is local (x1.15 to x1.45); where it is not, it counts as a need."), []),
    ("resources", "goods"): (_("Words in the names of stock entries made from it, e.g. [\"iron\", \"nail\"]: "
                               "whole words, any case. Those goods and dishes are cheaper where it is local and "
                               "dearer where it must be imported."), []),
    ("resources", "staple"): (_("Everyone needs it (grain, salt, timber): demand grows with the population, "
                                "not only with the businesses that use it."), []),
    # --- district types --------------------------------------------------------
    ("district-types", "rings"): (_("Where its districts lie, the first preferred: 0 the centre, 1 the inner ring, "
                                    "2 the outer ring, 3 outside the walls (in a town without walls: the outer "
                                    "ring). E.g. [1, 2]. A district takes the first with room left."), []),
    ("district-types", "trades"): (_("Which businesses its districts draw: a weight per trade group, e.g. "
                                     "{\"cloth\": 3, \"metal\": 2}. Trade groups: food, lodging, cloth, metal, "
                                     "building, luxury, learned, magic, trade, religious, civic, military, "
                                     "maritime, farming, service, crime, entertainment (each business type has "
                                     "one)."), []),
    ("district-types", "names"): (_("Names for its districts, e.g. [\"Docks\", \"{dir} Docks\"]: {dir} becomes "
                                    "its direction from the centre (North, Southeast ...), {race} the race of a "
                                    "racial quarter. No two districts of a settlement share a name; when the "
                                    "names run out the first comes again with a number."), []),
    # --- items -----------------------------------------------------------------
    ("items", "stats"): (
        _("The numbers the category needs; other categories leave it {} or use only some keys."),
        [(_("weapon"), _("proficiency (simple, martial, exotic), use (unarmed, light, one-handed, "
                         "two-handed, ranged), damage_small, damage_medium, critical (\"19-20/×2\"), "
                         "range_increment (feet or null), damage_type, reach, double, nonlethal "
                         "(true or false).")),
         (_("ammunition"), _("used_with: the slugs of the weapons that shoot it.")),
         (_("armor, shield"), _("armor_type (light, medium, heavy, shield), armor_bonus, max_dex "
                                "(null: no limit), check_penalty, spell_failure (percent), speed_30, "
                                "speed_20.")),
         (_("poison"), _("delivery (contact, ingested, inhaled, injury), save_dc, initial_damage, "
                         "secondary_damage, permanent_drain.")),
         (_("material"), _("cost_modifiers: what it is used for -> extra cost.")),
         ("small_weighs_quarter", _("true: a quarter of the weight when made for Small characters.")),
         ("note", _("Any remark shown on the item's page."))]),
    ("items", "cost_cp"): (_("The price in copper pieces: 1 gp = 100 cp, 1 sp = 10 cp. Leave empty when "
                             "the price is not a plain amount and write it in cost text."), []),
    ("items", "weight_lb"): (_("The weight in pounds for a Medium character; empty when it is not a "
                               "plain amount (then weight text)."), []),
}

TEXT_FIELDS = {"description", "benefit", "normal", "special", "granted_power", "prerequisites_text",
               "notes"}


def help_for(kind_key, field_name, is_text=False):
    """(help text or "", format rows) for a field."""
    if (kind_key, field_name) in HELP:
        return HELP[(kind_key, field_name)]
    if is_text and field_name in TEXT_FIELDS:
        return "", TEXT_FORMAT
    return "", []


def example_for(model, field_name, entry=None):
    """A real value of this field to copy from: (entry name, pretty JSON), or None.
    The entry being edited if it has one, else the first entry that has one."""
    candidates = [entry] if entry is not None and getattr(entry, field_name, None) else []
    if not candidates:
        for other in model.objects.order_by("name").iterator():
            if getattr(other, field_name, None):
                candidates = [other]
                break
    if not candidates:
        return None
    value = getattr(candidates[0], field_name)
    text = json.dumps(value, ensure_ascii=False, indent=2)
    if len(text) > 2500:
        # Long tables: the first rows are enough to see the format.
        if isinstance(value, list):
            text = json.dumps(value[:2], ensure_ascii=False, indent=2) + "\n... " + str(_("and more rows"))
        else:
            text = text[:2500] + "\n..."
    return str(candidates[0]), text
