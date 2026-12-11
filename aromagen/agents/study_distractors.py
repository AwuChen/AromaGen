"""3-AFC distractor pools — same rules as Final Study `pilot_assignment.pick_distractors`."""
from __future__ import annotations

import random
from typing import Dict, List, Optional, Set, Tuple

# Copied from user study/Final User Study/pilot_config.py — keep in sync when taxonomy changes.
CLUSTERS: Dict[str, List[str]] = {
    "Floral": ["Lavender", "rose", "jasmine tea", "peony and rose oil shampoo"],
    "Citrus": ["Orange", "mango", "Lemonade", "Lime soda (Sprite)"],
    "Woody & Resinous": ["birch", "patchouli", "Whiskey and oak candle", "Incense"],
    "Herbal & Cooling": ["Basil", "Cucumber", "Peppermint tea", "Mint chewing gum"],
    "Spice": ["Ginger", "Black pepper", "chai tea", "Cinnamon roll"],
    "Sweet & Gourmand": [
        "Coke",
        "dark chocolate",
        "Apple pie",
        "Sweet popcorn",
        "chocolate and marshmallow pop tarts",
    ],
    "Roasted & Smoky": ["coffee beans", "Bacon", "korean barbeque beef patty", "Hot dog with hot sauce"],
    "Fermented & Sour": ["Greek yogurt", "Pickled cucumber", "Fries with ranch sauce", "Nacho with sour cream"],
    "Putrid & Decay": ["Blue cheese", "durian", "Canned sardines", "Natto beans"],
    "Chemical & Solvent": ["Whiskey", "Tequila", "Mint Fluoride mouthwash", "Lavender nail polish remover"],
    "Perfumed & Clean": ["Aloe vera", "Hand sanitizer", "Mint fluoride toothpaste", "Almond oil shampoo"],
    "Savoury & Umami": [
        "Soy sauce",
        "Parmesan cheese",
        "Garlic",
        "Seasoned pull pork in barbeque sauce",
        "Salty popcorn",
    ],
}

EXCLUDED_CLUSTERS: Dict[str, List[str]] = {
    "Floral": ["Woody & Resinous", "Herbal & Cooling", "Perfumed & Clean", "Chemical & Solvent"],
    "Citrus": ["Sweet & Gourmand", "Chemical & Solvent", "Herbal & Cooling", "Spice"],
    "Woody & Resinous": ["Floral", "Herbal & Cooling", "Spice", "Perfumed & Clean", "Chemical & Solvent"],
    "Herbal & Cooling": ["Floral", "Citrus", "Woody & Resinous", "Spice", "Chemical & Solvent", "Sweet & Gourmand"],
    "Spice": ["Woody & Resinous", "Herbal & Cooling", "Sweet & Gourmand", "Citrus"],
    "Sweet & Gourmand": ["Citrus", "Herbal & Cooling", "Spice"],
    "Roasted & Smoky": ["Savoury & Umami", "Fermented & Sour"],
    "Fermented & Sour": ["Roasted & Smoky", "Putrid & Decay", "Savoury & Umami"],
    "Putrid & Decay": ["Fermented & Sour", "Savoury & Umami"],
    "Chemical & Solvent": ["Perfumed & Clean", "Citrus", "Herbal & Cooling", "Woody & Resinous", "Floral"],
    "Perfumed & Clean": ["Floral", "Chemical & Solvent", "Woody & Resinous"],
    "Savoury & Umami": ["Fermented & Sour", "Roasted & Smoky", "Putrid & Decay"],
}

DESCRIPTOR_TO_CLUSTER = {d: c for c, ds in CLUSTERS.items() for d in ds}


def eligible_distractor_words(cluster: str) -> List[str]:
    excluded = set(EXCLUDED_CLUSTERS.get(cluster, []))
    words: List[str] = []
    for c, ds in CLUSTERS.items():
        if c == cluster or c in excluded:
            continue
        words.extend(ds)
    return words


def _pick_least_used_from(words: List[str], tally: Dict[str, int], rng: random.Random) -> str:
    candidates = words[:]
    rng.shuffle(candidates)
    candidates.sort(key=lambda d: tally.get(d, 0))
    picked = candidates[0]
    tally[picked] = tally.get(picked, 0) + 1
    return picked


def pick_distractors(
    target: str,
    distractor_tally: Dict[str, int],
    rng: random.Random,
    cluster_used_sets: Dict[str, Set[str]],
    used_this_participant: Set[str],
) -> Optional[Tuple[str, str]]:
    """Mirrors `user study/Final User Study/pilot_assignment.py` (session + cluster rules)."""
    cluster = DESCRIPTOR_TO_CLUSTER.get(target)
    if not cluster:
        return None
    eligible_words = eligible_distractor_words(cluster)
    session_available = [w for w in eligible_words if w not in used_this_participant]
    if len(session_available) < 2:
        return None
    used_set = cluster_used_sets.setdefault(cluster, set())
    cycle_available = [w for w in session_available if w not in used_set]
    if len(cycle_available) < 2:
        used_set.clear()
        available = session_available
    else:
        available = cycle_available
    near_a = _pick_least_used_from(available, distractor_tally, rng)
    remaining = [w for w in available if w != near_a]
    near_b = _pick_least_used_from(remaining, distractor_tally, rng)
    used_set.add(near_a)
    used_set.add(near_b)
    used_this_participant.add(near_a)
    used_this_participant.add(near_b)
    return near_a, near_b


def build_descriptor_3afc(
    target: str,
    used_distractors: Set[str],
    rng: random.Random | None = None,
    distractor_tally: Optional[Dict[str, int]] = None,
    cluster_used_sets: Optional[Dict[str, Set[str]]] = None,
) -> Tuple[List[str], int, List[Dict[str, str]]]:
    """Three descriptor labels (shuffled) + correct index + option metadata for logging."""
    r = rng or random.Random()
    tally = distractor_tally if distractor_tally is not None else {}
    cycles = cluster_used_sets if cluster_used_sets is not None else {}
    picked = pick_distractors(target, tally, r, cycles, used_distractors)
    if picked:
        d1, d2 = picked
        bundled = [
            {"kind": "aromagen_target", "word": target},
            {"kind": "distractor", "word": d1},
            {"kind": "distractor", "word": d2},
        ]
        r.shuffle(bundled)
        words = [m["word"] for m in bundled]
        correct = words.index(target)
        return words, correct, bundled

    cluster = DESCRIPTOR_TO_CLUSTER.get(target)
    if not cluster:
        pool = [w for w in DESCRIPTOR_TO_CLUSTER if w != target]
        r.shuffle(pool)
        options = [target, pool[0], pool[1]]
        r.shuffle(options)
        meta = [{"kind": "aromagen_target" if w == target else "distractor", "word": w} for w in options]
        return options, options.index(target), meta

    eligible = [w for w in eligible_distractor_words(cluster) if w != target]
    session_ok = [w for w in eligible if w not in used_distractors]
    pick_from = session_ok if len(session_ok) >= 2 else eligible
    if len(pick_from) < 2:
        extra = [w for w in DESCRIPTOR_TO_CLUSTER if w != target and w not in pick_from]
        r.shuffle(extra)
        while len(pick_from) < 2 and extra:
            pick_from.append(extra.pop())
    r.shuffle(pick_from)
    d1, d2 = pick_from[0], pick_from[1]
    options = [target, d1, d2]
    r.shuffle(options)
    used_distractors.add(d1)
    used_distractors.add(d2)
    meta = [{"kind": "aromagen_target" if w == target else "distractor", "word": w} for w in options]
    return options, options.index(target), meta