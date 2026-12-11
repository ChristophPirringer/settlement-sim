"""Families: parents, children and late spouses of a settlement's adults.

Pure Python, no Django.

Every adult inhabitant gets parents, and every couple that can have children
gets some. Where it fits, the people are linked to each other: an older couple
of the settlement becomes the parents of younger adults who live here too. The
rest of each family is made up as light records: children under adult age
(they live here but are not counted in the population), relatives who live
elsewhere, and the dead. Light records have no class, skills or job, and no
family of their own beyond these links: the tree stops at them.

How it works:
1. Parent couples: every married couple of mixed sex, and every widowed
   person with their late spouse (made up here, as a dead light record).
2. Their children, oldest mothers first. A couple's family size is drawn from
   CHILDREN_WEIGHTS, times the fertility of the mother's race and a little
   noise; each child gets a birth from the mother's fertile years. Births
   still in the future, or after a parent died, do not happen, so young
   couples have few children yet. A child under adult age lives with the
   couple. A grown child stays in the settlement with the stay chance (see
   the isolation slider) if an inhabitant of the right race and about the
   right age has no parents yet; otherwise the child lives elsewhere or died.
3. Inhabitants still without parents are, with the stay chance, the extra
   child of a fitting couple of the settlement.
4. Everyone left gets a light parent couple (alive elsewhere, or dead): they
   (or their parents) came from elsewhere. Other inhabitants without parents
   who fit that couple become their siblings; the couple's other children
   are left out.

PROVISIONAL numbers (my assumptions): change them here.
"""
import bisect
import math

from .marriage import AGE_SPREAD, EXPECTED_GAP, HUMAN_ADULT_YEARS, MARRIED, SAME_SEX_SHARE, WIDOWED
from .people import ADULT, MIDDLE, OLD, SEXES, VENERABLE
from .rng import make_rng, weighted_choice

# Where a person is. Only residents are inhabitants counted in the population.
RESIDENT = "resident"  # an adult inhabitant, a full character
CHILD = "child"        # an inhabitant under adult age
AWAY = "away"          # alive, lives elsewhere
DECEASED = "deceased"  # dead
PRESENCES = (RESIDENT, CHILD, AWAY, DECEASED)

# The age group of children under adult age (the adult groups are in engine/people.py).
YOUNG = "child"

# How many children a couple has over its whole fertile life, before the
# fertility of the mother's race.
CHILDREN_WEIGHTS = {0: 10, 1: 14, 2: 20, 3: 20, 4: 14, 5: 9, 6: 6, 7: 4, 8: 3}
# Each couple's family size is also multiplied by exp(gauss(0, this)), and
# is at most MAX_CHILDREN.
FERTILITY_NOISE = 0.3
MAX_CHILDREN = 12

# The chance that a grown child still lives in the settlement, and that an
# inhabitant without parents is linked to a fitting couple of the settlement,
# by the isolation slider: (value, chance) points, straight lines between.
# An isolated place keeps its children and has few newcomers.
STAY_ANCHORS = [(0, 0.2), (50, 0.6), (100, 0.95)]

# The chance that a child died before reaching adult age.
CHILD_DEATH = 0.08
# The chance that a relative is dead, by the age group they would be in now.
DEATH_CHANCE = {ADULT: 0.06, MIDDLE: 0.15, OLD: 0.4, VENERABLE: 0.75}

# An inhabitant counts as a fitting child if their age is within this share
# of their race's adult life (adulthood to venerable) of the birth (at least
# MIN_TOLERANCE years): about 3 years for humans, 12 for elves.
TOLERANCE_SHARE = 0.05
MIN_TOLERANCE = 2
# Step 3 looks at this many couples of the right age for an inhabitant, and
# gives a couple at most this many children more than it was planned to have.
LINK_CANDIDATES = 12
EXTRA_CHILDREN = 2

# Children of mixed couples (3.5 Player's Handbook): a human and an elf have
# half-elves, a human and an orc half-orcs; a half-race with either parent
# race (or its own) has the half-race again. Other mixed couples have none.
HALF_RACES = {"half-elf": ("human", "elf"), "half-orc": ("human", "orc")}

# Family name lines (a race's family_name_line): children take the family
# name of the father or of the mother, and the other spouse takes it too.
FATHER_LINE = "father"
MOTHER_LINE = "mother"
NAME_LINES = (FATHER_LINE, MOTHER_LINE)


def stay_chance(isolation):
    """The stay chance for an isolation slider value (0 to 100)."""
    if not 0 <= isolation <= 100:
        raise ValueError("Isolation must be between 0 and 100.")
    for (low, low_chance), (high, high_chance) in zip(STAY_ANCHORS, STAY_ANCHORS[1:]):
        if isolation <= high:
            return low_chance + (high_chance - low_chance) * (isolation - low) / (high - low)
    return STAY_ANCHORS[-1][1]


def lifespan(ages):
    """The first age nobody of the race reaches (as engine/people.age_ranges)."""
    adulthood, middle, old, venerable = ages
    return venerable + (venerable - old)


def age_group(age, ages):
    """The age group of someone this old: "child", "adult", ..., "venerable"."""
    adulthood, middle, old, venerable = ages
    if age < adulthood:
        return YOUNG
    if age < middle:
        return ADULT
    if age < old:
        return MIDDLE
    if age < venerable:
        return OLD
    return VENERABLE


def race_years(ages, human_years):
    """How many years of a race match this many human-equivalent years."""
    adulthood, venerable = ages[0], ages[3]
    return human_years * (venerable - adulthood) / HUMAN_ADULT_YEARS


def child_race(mother_race, father_race):
    """The race of a couple's children, or None if they can have none."""
    if mother_race == father_race:
        return mother_race
    pair = {mother_race, father_race}
    for half, (first, second) in HALF_RACES.items():
        if pair == {first, second} or (half in pair and pair <= {half, first, second}):
            return half
    return None


def parent_race_options(race, known):
    """{(mother race, father race): weight} for the parents of someone of
    this race. known: the race slugs that exist (an orc parent needs orcs)."""
    options = {(race, race): 6}
    if race in HALF_RACES:
        first, second = HALF_RACES[race]
        if first in known and second in known:
            options[(first, second)] = 3
            options[(second, first)] = 3
        for parent in (first, second):
            if parent in known:
                options[(race, parent)] = 1
                options[(parent, race)] = 1
    return options


def fertile_years(ages):
    """(first, last) age at which a mother of this race has children."""
    adulthood, middle, old, venerable = ages
    return adulthood, middle + (old - middle) // 2


def mother_age_at_birth(rng, ages):
    """How old a mother is at a child's birth: from adulthood to halfway
    between middle and old age, most likely early on."""
    first, last = fertile_years(ages)
    mode = first + (ages[1] - first) * 0.4
    return round(rng.triangular(first, last, mode))


class Families:
    """The result of plan_families.

    records:     the new light records, in creation order:
                 (index, presence, race, sex, age, died_years_ago). age is the
                 age now, or for the dead the age at death.
    mother:      dict of person index -> mother's index (residents and records).
    father:      dict of person index -> father's index.
    late_spouse: dict of widowed inhabitant's index -> late spouse's index.
    couples:     every couple that shares a family name: (wife, husband).
    founders:    dict of (mother, father) -> the inhabitant whose made-up
                 parents they are (step 4), for family names.
    born:        dict of index -> how many years ago the person was born.
    """

    def __init__(self):
        self.records = []
        self.mother = {}
        self.father = {}
        self.late_spouse = {}
        self.couples = []
        self.founders = {}
        self.born = {}


def plan_families(seed, residents, ages, known_races=None, isolation=50, fertility=None):
    """Plan the families of a settlement's adult inhabitants.

    residents:   list of (index, race slug, sex, age, marital status, partner
                 index or None), one per inhabitant.
    ages:        dict of race slug -> (adulthood, middle, old, venerable), for
                 every race that can appear (parents of half-elves need elves).
    known_races: race slugs that light records may have (default: ages' keys).
    isolation:   the isolation slider, 0 to 100 (see STAY_ANCHORS).
    fertility:   dict of race slug -> family size factor of its women (default 1).
    New records get the indexes after the highest resident index.
    """
    known = set(known_races if known_races is not None else ages)
    fertility = fertility or {}
    stay = stay_chance(isolation)
    plan = Families()
    person = {}  # index -> [race, sex, age, died_years_ago, partner]
    for index, race, sex, age, _status, partner in residents:
        person[index] = [race, sex, age, None, partner]
    resident_indexes = sorted(person)
    next_index = [max(person) + 1 if person else 0]
    children = {}  # (mother, father) -> set of their children's indexes
    planned = {}   # (mother, father) -> the family size drawn for the couple

    def born(index):
        race, sex, age, died, partner = person[index]
        return age + (died or 0)

    def add(race, sex, age, presence, died=None):
        index = next_index[0]
        next_index[0] += 1
        person[index] = [race, sex, age, died, None]
        plan.records.append((index, presence, race, sex, age, died))
        return index

    def link(child, mother, father):
        plan.mother[child], plan.father[child] = mother, father
        children.setdefault((mother, father), set()).add(child)

    def relative(rng, race, years):
        """A grown child who does not live here: elsewhere, or dead."""
        race_ages = ages[race]
        if years >= lifespan(race_ages) or rng.random() < DEATH_CHANCE[age_group(years, race_ages)]:
            at_death = rng.randint(race_ages[0], min(years, lifespan(race_ages) - 1))
            return add(race, rng.choice(SEXES), at_death, DECEASED, years - at_death)
        return add(race, rng.choice(SEXES), years, AWAY)

    # Inhabitants without parents yet, by race and age.
    free = {}
    for index in resident_indexes:
        race, sex, age = person[index][:3]
        free.setdefault(race, {}).setdefault(age, []).append(index)

    def take(index):
        race, sex, age = person[index][:3]
        free[race][age].remove(index)

    def claim(rng, race, years, couple):
        """An inhabitant without parents who fits a birth, or None."""
        race_ages = ages[race]
        tolerance = max(MIN_TOLERANCE, round(TOLERANCE_SHARE * (race_ages[3] - race_ages[0])))
        siblings = children.get(couple, set())
        by_age = free.get(race, {})
        mother, father = couple
        # Born while both parents lived, and when both were adult.
        youngest = max(years - tolerance, person[mother][3] or 0, person[father][3] or 0)
        oldest = min(years + tolerance, born(mother) - ages[person[mother][0]][0],
                     born(father) - ages[person[father][0]][0])
        options = [
            index
            for age in range(youngest, oldest + 1)
            for index in by_age.get(age, ())
            if index not in couple and person[index][4] not in siblings
        ]
        if not options:
            return None
        pick = rng.choice(options)
        take(pick)
        return pick

    def births(mother, father, rng, living_here, fixed=None):
        """The children of one couple. living_here: whether the couple's
        household is in the settlement (then young and absent children are
        recorded too). fixed: an inhabitant who is one of the children."""
        race = child_race(person[mother][0], person[father][0])
        if race is None:
            return
        size = weighted_choice(rng, CHILDREN_WEIGHTS)
        size = min(MAX_CHILDREN, round(size * fertility.get(person[mother][0], 1.0)
                                       * math.exp(rng.gauss(0, FERTILITY_NOISE))))
        if fixed is not None:
            size = max(size, 1)
        planned[(mother, father)] = size
        # Births happen while both parents live (and the father is adult).
        end = max(person[mother][3] or 0, person[father][3] or 0)
        father_adult = ages[person[father][0]][0]
        years = []
        for _ in range(size):
            year = born(mother) - mother_age_at_birth(rng, ages[person[mother][0]])
            if year >= end and born(father) - year >= father_adult:
                years.append(year)
        years.sort(reverse=True)

        couple = (mother, father)
        if fixed is not None:
            # The known child takes the place of the birth closest to theirs.
            if years:
                closest = min(years, key=lambda year: (abs(year - person[fixed][2]), year))
                years.remove(closest)
            link(fixed, mother, father)

        race_ages = ages[race]
        for year in years:
            if year < race_ages[0]:
                if not living_here:
                    continue
                if rng.random() < CHILD_DEATH:
                    at_death = rng.randint(0, year)
                    child = add(race, rng.choice(SEXES), at_death, DECEASED, year - at_death)
                else:
                    child = add(race, rng.choice(SEXES), year, CHILD)
            else:
                child = claim(rng, race, year, couple) if rng.random() < stay else None
                if child is None:
                    if not living_here:
                        continue
                    child = relative(rng, race, year)
            link(child, mother, father)

    # Step 1: parent couples among the inhabitants, and late spouses.
    couples = []
    for index, race, sex, age, status, partner in sorted(residents):
        if status == MARRIED and partner is not None and index < partner:
            if sex != person[partner][1]:
                couples.append((index, partner) if sex == "female" else (partner, index))
        elif status == WIDOWED:
            rng = make_rng(seed, "late-spouse", index)
            same_sex = rng.random() < SAME_SEX_SHARE
            spouse_sex = sex if same_sex else ("male" if sex == "female" else "female")
            race_ages = ages[race]
            gap = race_years(race_ages, rng.gauss(EXPECTED_GAP, AGE_SPREAD))
            spouse_born = round(age + (gap if spouse_sex == "male" else -gap))
            spouse_born = max(spouse_born, race_ages[0])
            # Died some time since both were adult, more likely recently.
            together = max(0, min(age, spouse_born) - race_ages[0])
            died = int(together * rng.random() ** 2)
            spouse_born = min(max(spouse_born, race_ages[0] + died), died + lifespan(race_ages) - 1)
            spouse = add(race, spouse_sex, spouse_born - died, DECEASED, died)
            plan.late_spouse[index] = spouse
            person[spouse][4] = index
            if not same_sex:
                couples.append((index, spouse) if sex == "female" else (spouse, index))
    plan.couples.extend(couples)

    # Step 2: their children, oldest mothers first.
    for mother, father in sorted(couples, key=lambda couple: (-born(couple[0]), couple)):
        births(mother, father, make_rng(seed, "children", mother, father), living_here=True)

    # Step 3: some inhabitants without parents are a further child of a
    # couple of the settlement. Couples by (child race, mother race), sorted
    # by the mother's birth.
    by_kind = {}
    for mother, father in couples:
        race = child_race(person[mother][0], person[father][0])
        if race is not None:
            by_kind.setdefault((race, person[mother][0]), []).append((born(mother), mother, father))
    for entries in by_kind.values():
        entries.sort()
    for index in sorted(resident_indexes, key=lambda i: (-person[i][2], i)):
        if index in plan.mother:
            continue
        rng = make_rng(seed, "link", index)
        if rng.random() >= stay:
            continue
        race, sex, age = person[index][:3]
        options = []
        for (kind, mother_race), entries in sorted(by_kind.items()):
            if kind != race:
                continue
            first, last = fertile_years(ages[mother_race])
            low = bisect.bisect_left(entries, (age + first,))
            high = bisect.bisect_right(entries, (age + last, math.inf))
            options.extend(entries[low:high])
        rng.shuffle(options)
        for _, mother, father in options[:LINK_CANDIDATES]:
            couple = (mother, father)
            if (index in couple or person[index][4] in children.get(couple, ())
                    or len(children.get(couple, ())) >= planned.get(couple, 0) + EXTRA_CHILDREN
                    or age < max(person[mother][3] or 0, person[father][3] or 0)
                    or born(father) - age < ages[person[father][0]][0]):
                continue
            take(index)
            link(index, mother, father)
            break

    # Step 4: made-up parents for everyone still without them, oldest first.
    for index in sorted(resident_indexes, key=lambda i: (-person[i][2], i)):
        if index in plan.mother:
            continue  # became the sibling of an earlier inhabitant
        race, sex, age = person[index][:3]
        take(index)
        rng = make_rng(seed, "parents", index)
        mother_race, father_race = weighted_choice(rng, parent_race_options(race, known))
        mother_ages, father_ages = ages[mother_race], ages[father_race]
        mother_at = mother_age_at_birth(rng, mother_ages)
        # The father: about EXPECTED_GAP human-equivalent years older.
        position = (mother_at - mother_ages[0]) * HUMAN_ADULT_YEARS / (mother_ages[3] - mother_ages[0])
        position += rng.gauss(EXPECTED_GAP, AGE_SPREAD)
        father_at = max(father_ages[0], round(father_ages[0] + race_years(father_ages, position)))
        parents = []
        for parent_race, parent_sex, at_birth in (
            (mother_race, "female", mother_at), (father_race, "male", father_at)
        ):
            parent_ages = ages[parent_race]
            parent_born = age + at_birth
            if parent_born >= lifespan(parent_ages) or (
                rng.random() < DEATH_CHANCE[age_group(parent_born, parent_ages)]
            ):
                # Died after the child's birth, before reaching the end of life.
                died = rng.randint(max(0, parent_born - lifespan(parent_ages) + 1), age)
                parents.append(add(parent_race, parent_sex, parent_born - died, DECEASED, died))
            else:
                parents.append(add(parent_race, parent_sex, parent_born, AWAY))
        couple = tuple(parents)
        person[couple[0]][4], person[couple[1]][4] = couple[1], couple[0]
        plan.couples.append(couple)
        plan.founders[couple] = index
        births(*couple, rng, living_here=False, fixed=index)

    plan.born = {index: born(index) for index in person}
    return plan


def inherit_family_names(seed, plan, own_names, lines, charisma):
    """Family names along the family lines.

    own_names: dict of index -> the family name a person was given on their
               own (engine/names.py), for everyone.
    lines:     dict of index -> FATHER_LINE or MOTHER_LINE (from the race).
    charisma:  dict of index -> Charisma score (light records: 10).

    Each couple (plan.couples) carries one name: the husband's if its line is
    the father's, the wife's if it is the mother's. If the spouses' races
    follow different lines, the spouse with the higher Charisma decides (a
    seeded coin on a tie). Children are born with their parents' couple name;
    the spouse who marries in takes it too. Made-up parents (step 4) carry the
    name their inhabitant was given, so the inhabitant keeps it.

    Returns (birth, current): dicts of index -> birth family name and the
    family name the person goes by now.
    """
    holder = {}
    for wife, husband in plan.couples:
        line_wife, line_husband = lines[wife], lines[husband]
        if line_wife == line_husband:
            line = line_wife
        elif charisma[wife] != charisma[husband]:
            line = line_wife if charisma[wife] > charisma[husband] else line_husband
        else:
            line = make_rng(seed, "name-line", wife, husband).choice((line_wife, line_husband))
        holder[(wife, husband)] = husband if line == FATHER_LINE else wife

    birth = {}
    for couple, founder in plan.founders.items():
        birth[holder[couple]] = own_names[founder]
    for index in sorted(plan.born, key=lambda i: (-plan.born[i], i)):
        if index in birth:
            continue
        mother, father = plan.mother.get(index), plan.father.get(index)
        if (mother, father) in holder:
            birth[index] = birth[holder[(mother, father)]]
        else:
            birth[index] = own_names[index]

    current = dict(birth)
    for couple, name_holder in holder.items():
        for spouse in couple:
            current[spouse] = birth[name_holder]
    return birth, current
