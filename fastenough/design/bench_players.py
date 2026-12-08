"""Players of the bench task (idea 6) that never search. Each is a function of the observation alone
(bench_grid.observe) and returns one command, or None when it has nothing more to do.

  random_play(seed)  the built tasks' random play, not the paper helper's narrower one
  built_simple       the built tasks' reflex put on the bench: it does not know that flasks tip
  fair_simple        the paper design's fair simple rule (doc_ideas_A.md, idea 6, sections 4 and 5)
  short_rule         the paper design's best short rule (same sections). The paper's author picked it among 9 after
                     seeing scores, and says so. Nothing in it was set or changed here after a score was seen.

What the two rules count, each from the observation only (class Look):
  arrive(k)   the tick the robot would stand where item k is taken, walking the shortest way from where it is now
  soonest(k)  the earliest tick flask k's wobble can start as far as can be known: the tick it began if it wobbles
              now, else the later of the low end of its shown range and the next tick
  latest(k)   the tick it began if it wobbles now, else the high end of its shown range
  slack       wobble - grab: how many ticks after a wobble starts a grab may still begin
  in_time(k)  arrive(k) <= soonest(k) + slack: the robot can be under it to grab even if it wobbles at the soonest
  home_by(k, tick)  leaving item k's place at `tick`, the strip is reached by the end of the run
Ties go to the item with the lower number. Three numbers of the short rule are the paper's: DEARER, AHEAD, and the
short wait (the paper's calculator stood "until the next thing shows, at most 2 seconds"; here a wait is a plain
wait of SHORT_WAIT ticks and the rule looks again after each).

One addition to both rules that is NOT in the paper design (as_paper=True takes it out): with nothing else to do
(no flask it can be under in time, no plain item it can still bring home, an empty bag), the paper's version-2 rules
stop or stand where they are, even while a flask whose range has begun is still on the bench. Here they go and
stand under such a flask. The paper's own version-1 fair rule already does this.

With the setting auto_grab off (bench_grid.py) "fetch" on a flask only walks under it, so the two rules give the
grab themselves (own_grab): where they would fetch a flask that they see wobbling, or that may be taken early, they
give ("grab", k). Under a quiet flask their fetch stands one tick and they are asked again. With auto_grab on
(today's rule) own_grab changes nothing. random_play and built_simple always took flasks with "grab".
"""

from __future__ import annotations

import random

from fastenough.design.bench_grid import FLASK, PLAIN, THERE, nearest

SHORT_WAIT = 1  # ticks of one short wait under the bench: the player is asked again every tick
DEARER = 20  # the short rule counts a flask as due this many ticks sooner for each point of value
AHEAD = 80  # the short rule keeps a free place in the bag for every flask due within this many ticks of its aim


class Look:
    """What the rules count. See the top of this file."""

    def __init__(self, obs: dict) -> None:
        self.obs, self.t, self.pos, self.floor, self.items = obs, obs["tick"], obs["robot"], obs["floor"], obs["items"]
        self.step, self.slack, self.free = obs["step"], obs["wobble"] - obs["grab"], obs["bag"] - len(obs["in_bag"])
        self.flasks = [i["id"] for i in self.items if i["where"] == THERE and i["kind"] == FLASK]
        self.plain = [i["id"] for i in self.items if i["where"] == THERE and i["kind"] == PLAIN]
        self.home_steps, self.home_cell = nearest(self.floor, self.pos, obs["strip"])

    def spot(self, k: int, cell=None) -> tuple:
        """(steps, cell): where item k is taken from, coming from `cell` (if not given: from where the robot is)."""
        return nearest(self.floor, self.pos if cell is None else cell, self.items[k]["stand"])

    def arrive(self, k: int) -> int:
        return self.t + self.step * self.spot(k)[0]

    def value(self, k: int) -> int:
        return self.items[k]["value"]

    def wobbling(self, k: int) -> bool:
        return self.items[k]["since"] is not None

    def soonest(self, k: int) -> int:
        item = self.items[k]
        return item["since"] if item["since"] is not None else max(item["range"][0], self.t + 1)

    def latest(self, k: int) -> int:
        item = self.items[k]
        return item["since"] if item["since"] is not None else item["range"][1]

    def in_time(self, k: int) -> bool:
        return self.arrive(k) <= self.soonest(k) + self.slack

    def may_catch(self, k: int) -> bool:
        """It has not surely tipped before the robot can be under it."""
        return self.arrive(k) <= self.latest(k) + self.slack

    def picked(self, k: int) -> int:
        """The tick plain item k would be in the bag."""
        return self.arrive(k) + self.obs["pick"]

    def home_by(self, k: int, tick: int) -> bool:
        return tick + self.step * nearest(self.floor, self.spot(k)[1], self.obs["strip"])[0] <= self.obs["end"]


def own_grab(obs: dict, command):
    """With auto_grab off: a fetch of a flask that is seen wobbling, or may be taken early, becomes a grab."""
    if command is None or obs["auto_grab"] or command[0] != "fetch":
        return command
    item = obs["items"][command[1]]
    return ("grab", command[1]) if item["kind"] == FLASK and (item["since"] is not None or obs["take_early"]) else command


def random_play(seed):
    """The built tasks' random play (fastenough.tasks.fire.agents.random_agent), with this task's commands. Each time
    one of these, all equally likely: walk to where item k is taken (one choice per item, gone or not; a walk only),
    walk to the strip (a walk only), pick (the lowest-numbered item that can be taken from this cell, without waiting:
    a flask by "grab"), drop (put the bag down, only when standing on the strip), wait one tick. A choice that
    cannot be done or changes nothing costs one tick. Its draws come from the stream "bench random <seed>"."""
    rng = random.Random(f"bench random {seed}")

    def player(obs: dict):
        n, here, free = len(obs["items"]), obs["robot"], len(obs["in_bag"]) < obs["bag"]
        c = rng.randrange(n + 4)
        if c <= n:
            goal = nearest(obs["floor"], here, obs["items"][c]["stand"] if c < n else obs["strip"])[1]
            return ("go", goal) if goal != here else ("wait", 1)
        if c == n + 1 and free:
            near = [i for i in obs["items"] if i["where"] == THERE and here in i["stand"]]
            if near:
                return ("grab" if near[0]["kind"] == FLASK else "fetch", near[0]["id"])
        if c == n + 2 and here in obs["strip"] and obs["in_bag"]:
            return ("home",)
        return ("wait", 1)

    return player


def built_simple(obs: dict):
    """The built tasks' reflex (timed_grid.reflex): home with anything in the bag; else the item worth most now, the
    nearer one on a tie, taken on arrival. It never waits, so a flask is taken with "grab". Worth now: a plain item
    its value; a flask its value if it wobbles or take_early is on, else nothing. When only flasks worth nothing now
    are left it still goes and grabs one, as the built reflex goes for an item that has not risen: with take_early
    off that ruins the flask. It does not check whether it can arrive in time. None when nothing is left."""
    if obs["in_bag"]:
        return ("home",)
    see = Look(obs)
    if not see.flasks + see.plain:
        return None
    now = lambda k: see.value(k) if k in see.plain or obs["take_early"] or see.wobbling(k) else 0
    k = max(see.flasks + see.plain, key=lambda k: (now(k), -see.arrive(k), -k))
    return ("grab" if k in see.flasks else "fetch", k)


def fair_simple(obs: dict, as_paper: bool = False):
    """The paper design's fair simple rule. With take_early off (version 2), in the paper's words: "stand by the most
    valuable flask I can surely reach before its range starts, catch it; bag full then home; then plain items by
    value." As its calculator played it, in this order:
      1. A free place in the bag: fetch the dearest flask that is in_time and can be home_by its latest tick plus a
         grab. None: fetch the dearest plain item that can still be brought home. Nearer first among equally dear.
      2. Otherwise home, if anything is in the bag.
      3. (the addition) Otherwise fetch the dearest flask that may_catch. Otherwise nothing more to do.
    With take_early on (version 1), the paper's "most valuable thing I can surely still get, bag full then home":
    step 1 ranks flasks that are in_time and plain items together; steps 2 and 3 as above (3 is the paper's here)."""
    see = Look(obs)
    dearest = lambda ks: own_grab(obs, ("fetch", max(ks, key=lambda k: (see.value(k), -see.arrive(k), -k))))
    if see.free:
        sure = [k for k in see.flasks if see.in_time(k)]
        plain = [k for k in see.plain if see.home_by(k, see.picked(k))]
        if obs["take_early"]:
            sure, plain = sure + plain, []
        else:
            sure = [k for k in sure if see.home_by(k, see.latest(k) + obs["grab"])]
        if sure or plain:
            return dearest(sure or plain)
    if obs["in_bag"]:
        return ("home",)
    maybe = [k for k in see.flasks if see.may_catch(k)] if obs["take_early"] or not as_paper else []
    return dearest(maybe) if maybe else None


def short_rule(obs: dict, as_paper: bool = False):
    """The paper design's best short rule. With take_early off (version 2), as its calculator played it:
      1. A free place and a wobbling flask I can still be under in time: fetch it, the dearest first.
      2. Bag full: home.
      3. The aim: among the quiet flasks that are in_time, the one with the least soonest - DEARER * value.
         No such flask: fetch the nearest plain item that can still be brought home; none: home if the bag holds
         anything; else (the addition) go and stand under the dearest quiet flask; else nothing more to do.
      4. due = the quiet flasks whose soonest is within AHEAD ticks of the aim's (the aim is one of them). If the bag
         holds something, has fewer free places than `due`, and a trip home still lets me be under the aim in
         time: home.
      5. If a free place is left over after `due`: fetch the nearest plain item that still lets me be under the aim
         in time.
      6. If the bag holds something and a trip home still lets me be under the aim in time: home.
      7. Go and stand under the aim, in short waits.
    With take_early on (version 1), the paper's "flasks first, the one whose range starts soonest first, then plain
    items nearest first": see _short_early."""
    see = Look(obs)
    if obs["take_early"]:
        return _short_early(see, as_paper)
    nearest_first = lambda ks: ("fetch", min(ks, key=lambda k: (see.arrive(k), k)))
    catch = [k for k in see.flasks if see.wobbling(k) and see.in_time(k)]
    if see.free and catch:
        return own_grab(obs, ("fetch", max(catch, key=lambda k: (see.value(k), -k))))
    if not see.free:
        return ("home",)
    quiet = [k for k in see.flasks if not see.wobbling(k)]
    reach = [k for k in quiet if see.in_time(k)]
    if not reach:
        plain = [k for k in see.plain if see.home_by(k, see.picked(k))]
        if plain:
            return nearest_first(plain)
        if obs["in_bag"]:
            return ("home",)
        if quiet and not as_paper:
            return _stand(see, max(quiet, key=lambda k: (see.value(k), -see.arrive(k), -k)))
        return ("wait", SHORT_WAIT) if quiet else None
    aim = min(reach, key=lambda k: (see.soonest(k) - DEARER * see.value(k), see.arrive(k), k))
    be_there = see.soonest(aim) + see.slack  # the latest tick to be under the aim
    due = len([k for k in quiet if see.soonest(k) <= see.soonest(aim) + AHEAD])
    home_first = see.t + see.step * (see.home_steps + see.spot(aim, see.home_cell)[0]) <= be_there
    if obs["in_bag"] and see.free < due and home_first:
        return ("home",)
    errand = lambda k: see.picked(k) + see.step * see.spot(aim, see.spot(k)[1])[0] <= be_there
    errands = [k for k in see.plain if errand(k)] if see.free - 1 >= due else []
    if errands:
        return nearest_first(errands)
    if obs["in_bag"] and home_first:
        return ("home",)
    return _stand(see, aim)


def _stand(see: Look, k: int):
    """Walk under flask k; once there, one short wait."""
    cell = see.spot(k)[1]
    return ("go", cell) if cell != see.pos else ("wait", SHORT_WAIT)


def _short_early(see: Look, as_paper: bool):
    """Version 1's short rule: a free place: fetch the flask that is in_time with the least soonest (the nearer on a
    tie); none: the nearest plain item that can still be brought home. Otherwise home if the bag holds anything.
    Otherwise (the addition) fetch the flask that may_catch with the least soonest. Otherwise nothing more to do."""
    first = lambda ks: own_grab(see.obs, ("fetch", min(ks, key=lambda k: (see.soonest(k), see.arrive(k), k))))
    if see.free:
        sure = [k for k in see.flasks if see.in_time(k)]
        if sure:
            return first(sure)
        plain = [k for k in see.plain if see.home_by(k, see.picked(k))]
        if plain:
            return ("fetch", min(plain, key=lambda k: (see.arrive(k), k)))
    if see.obs["in_bag"]:
        return ("home",)
    maybe = [] if as_paper else [k for k in see.flasks if see.may_catch(k)]
    return first(maybe) if maybe else None
