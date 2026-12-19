"""The falling object, one tick at a time: where each flask and item is, the bag, and the one grab or pick under way.

No simulator is in this file. The grid version (fastenough/design/bench_grid.py) plays a whole command in one go:
its `step` works out the tick the command ends. The 3D room moves one tick at a time, so the same rules are written
here for one tick. Nothing is new and no number is written down here: every one is read from the room (rooms.Room:
wobble, grab, pick, bag, end, take_early, stands, strip, hidden). fastenough/design/test_bench_3d.py plays the same
commands through this file and through bench_grid.step and holds the two to the same state, command by command.

The rules, each with the line of bench_grid.py it repeats:
  - A flask still on the bench when its wobble has ended is gone (settle).
  - A grab takes `grab` ticks and a pick `pick` ticks. The robot stands. The item is in the bag on the last tick.
  - A grab may start only while it can still END inside the wobble: at the latest at wobble start + wobble - grab
    (step: "if tick <= last"). Later than that it is refused, and nothing happens.
  - A grab that started before the wobble ruins the flask (it fills a place in the bag and is worth nothing), unless
    take_early is on (step: "BAG if start >= began or room.take_early else RUINED").
  - A grab or pick that cannot end by tick `end` does not take effect: the run is over first.
  - Putting the bag down takes no time and works only on the strip (step: "whole and name == 'home'").
  - The bag has `bag` places; a ruined flask fills one (legal: "free").
A start and a put-down cost no tick by themselves. Ticks pass only in pass_tick, which the room calls once a step.
"""

from __future__ import annotations

from fastenough.tasks.bench.rooms import BAG, FLASK, GONE, RUINED, SAVED, THERE, WASTED


class Bench:
    """The state of one run in one room. `hidden` is read here because the room itself knows when a flask tips;
    what a player may see of it is `since`: the tick a wobble began, once it has begun."""

    def __init__(self, room) -> None:
        self.room = room
        self.tick = 0
        self.where = [THERE] * len(room.items)
        self.job: int | None = None  # the item being grabbed or picked
        self.left = 0  # ticks until the job is done
        self.began = 0  # the tick the job started
        self.caught = 0  # flasks grabbed while they wobbled
        self._settle()

    def since(self, k: int) -> int | None:
        """The tick flask k's wobble began, if it has begun (whether or not the flask is still there). Else None."""
        moment = self.room.hidden[k]
        return moment if moment is not None and moment <= self.tick else None

    def wobbling(self, k: int) -> bool:
        return self.where[k] == THERE and self.since(k) is not None

    def carried(self) -> list:
        """The items in the bag, ruined flasks among them."""
        return [k for k, w in enumerate(self.where) if w in (BAG, RUINED)]

    def over(self) -> bool:
        return self.tick >= self.room.end

    def takeable(self, cell: tuple) -> list:
        """The items still there that can be taken from `cell`, lowest number first."""
        return [k for k, w in enumerate(self.where) if w == THERE and cell in self.room.stands[k]]

    def start(self, k: int, cell: tuple) -> bool:
        """Begin taking item k from `cell`: a grab of a flask, a pick of a plain item. False, and nothing changes, if
        a job is under way, the run is over, the item is not there, the bag is full, the item cannot be taken from
        `cell`, or (a flask) the grab could no longer end inside the wobble."""
        room = self.room
        if self.job is not None or self.over() or self.where[k] != THERE or cell not in room.stands[k]:
            return False
        if len(self.carried()) >= room.bag:
            return False
        flask = room.items[k].kind == FLASK
        if flask and self.tick > room.hidden[k] + room.wobble - room.grab:
            return False
        self.job, self.left, self.began = k, (room.grab if flask else room.pick), self.tick
        return True

    def put_down(self, cell: tuple) -> bool:
        """Put the bag down on the strip, in no time. False off the strip, during a job, or with an empty bag."""
        if self.job is not None or cell not in self.room.strip or not self.carried():
            return False
        self.where = [SAVED if w == BAG else WASTED if w == RUINED else w for w in self.where]
        return True

    def pass_tick(self) -> None:
        """One tick passes. The job in hand moves on and takes effect on its last tick; then flasks whose wobble has
        ended are gone. Nothing passes once the run is over."""
        if self.over():
            return
        if self.job is not None:
            self.left -= 1
            if self.left == 0:
                k, room, self.job = self.job, self.room, None
                in_wobble = room.items[k].kind == FLASK and self.began >= room.hidden[k]
                ruined = room.items[k].kind == FLASK and not in_wobble and not room.take_early
                self.where[k] = RUINED if ruined else BAG
                self.caught += in_wobble
        self.tick += 1
        self._settle()

    def _settle(self) -> None:
        room = self.room
        for k, moment in enumerate(room.hidden):
            if self.where[k] == THERE and moment is not None and moment + room.wobble <= self.tick:
                self.where[k] = GONE

    def saved(self) -> int:
        return sum(it.value for it, w in zip(self.room.items, self.where) if w == SAVED)

    def score(self) -> float:
        """Value on the strip over all value. Read it at the end of the run."""
        return self.saved() / self.room.total
