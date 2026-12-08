"""What a player may believe about the closed cupboards, worked out from an observation alone (cupboard_grid.observe).

The robot is told three chances (obs["chances"]): a zone was worked overnight with chance w; a cupboard in a worked
zone is full with chance a; in a zone not worked, with chance b. The paper's numbers are w = 0.5, a = 0.2, b = 0.9.
Zones are independent of each other, and inside a zone the cupboards are independent once it is known whether the
zone was worked. So after f cupboards of a zone were found full and e were found empty:

    chance the zone was worked   =   w a^f (1-a)^e  /  ( w a^f (1-a)^e  +  (1-w) b^f (1-b)^e )
    chance a closed cupboard of that zone is full   =   that chance times a,  plus  (1 minus that chance) times b

By hand, with the paper's numbers. Nothing opened: 0.5, and 0.5 x 0.2 + 0.5 x 0.9 = 0.55. One cupboard found
empty: 0.5 x 0.8 / (0.5 x 0.8 + 0.5 x 0.1) = 8/9, and 8/9 x 0.2 + 1/9 x 0.9 = 2.5/9 = 0.278. One found full:
0.5 x 0.2 / (0.5 x 0.2 + 0.5 x 0.9) = 2/11, and 2/11 x 0.2 + 9/11 x 0.9 = 8.5/11 = 0.773.
"""

from __future__ import annotations

import random


def worked_chance(found, chances):
    """The chance that a zone was worked overnight, given what its opened cupboards held: `found` is a list of
    True (the item was inside) and False (empty)."""
    worked, if_worked, if_not = chances
    yes, no = worked, 1 - worked
    for was_full in found:
        yes *= if_worked if was_full else 1 - if_worked
        no *= if_not if was_full else 1 - if_not
    return yes / (yes + no)


def zone_chances(obs):
    """{zone: the chance that it was worked}, from what has been opened so far."""
    opened = obs["opened"]
    return {zone: worked_chance([opened[k] for k in numbers if k in opened], obs["chances"])
            for zone, numbers in obs["zones"].items()}


def full_chances(obs):
    """{k: the chance that closed cupboard k is full}. Opened cupboards are left out: what they held is known."""
    _, if_worked, if_not = obs["chances"]
    worked = zone_chances(obs)
    return {k: worked[zone] * if_worked + (1 - worked[zone]) * if_not
            for zone, numbers in obs["zones"].items() for k in numbers if k not in obs["opened"]}


def likely_filling(obs):
    """One guess of what the closed cupboards hold: full where the chance of being full is one half or more."""
    return {k: chance >= 0.5 for k, chance in full_chances(obs).items()}


def guess_fillings(obs, count):
    """`count` guesses of what the closed cupboards hold, each {k: True or False}, drawn from the belief above:
    for every zone first whether it was worked, then each of its closed cupboards. The draws come from a stream of
    the player's own, named by what has been opened so far and what it held, and NOT by the room number, which a
    player is not told. So the guesses stay the same until the next opening, they are the same in two rooms that
    look the same, and no stream of the room is touched."""
    rng = random.Random(f"cupboard guesses after {sorted(obs['opened'].items())}")
    _, if_worked, if_not = obs["chances"]
    worked, guesses = zone_chances(obs), []
    for _ in range(count):
        guess = {}
        for zone, numbers in sorted(obs["zones"].items()):
            chance = if_worked if rng.random() < worked[zone] else if_not
            for k in numbers:
                if k not in obs["opened"]:
                    guess[k] = rng.random() < chance
        guesses.append(guess)
    return guesses
