"""The interface every outside agent sits on (chunk 7a): the room as one dictionary, and the commands.

A Session wraps the robot in the simulator (fastenough.tasks.fire.skills.Skills). An agent that is not ours (a compiled
program, a language model, RRARA's checker) never touches the simulator: it reads `observe()` and answers with
a command, which `do()` carries out through the skills and answers with Result(ticks, done, reason).

Commands are tuples (lists are accepted):
  ("get", k)            walk into reach of item k by a fire-free route and pick it      ("get", k, True): may cross fire
  ("home",)             walk to the safe strip and bank the bag                         ("home", True): may cross fire
  ("go", (i, j))        walk to cell (i, j)                                             ("go", (i, j), True)
  ("pick", k) / ("pick",)   pick item k, or any item in reach, without walking
  ("drop",)             bank the bag here (only in the safe strip)
  ("wait", n)           stand n ticks (1 to 100)
Glass task only:
  ("clear", (i, j))     walk into reach of the pieces on cell (i, j) and sweep them    ("clear", (i, j), True): may cross fire
  ("sweep", (i, j)) / ("sweep",)   sweep the pieces on (i, j), or on any cell in reach, without walking
  Walking commands keep off cells with pieces. Add the word "glass" at the end to allow them (fewest pieces first):
  ("get", 3, "glass"), ("home", True, "glass"), ("go", (4, 2), "glass").
People task: a person is an item with "kind": "person"; ("get", k) helps them up, ("home",) brings them out.
Extinguisher task only:
  ("take",)             walk next to the extinguisher and take it                       ("take", True): may cross fire
  ("spray", (i, j))     (take it if needed,) walk to within reach of (i, j) and spray   ("spray", (i, j), True)
Lock tasks only:
  ("code", d)           walk next to the keypad and enter digit d (0-9)                  ("code", d, True): may cross fire
Wind and flood add no command: the routes wade as little as they can, and the wind is in the observation.
A command that is not well-formed or names something that is not there is not carried out: it costs one tick,
is recorded as illegal with the reason, and the episode goes on (as in scripts/compiled/API.md).
The room is fully observed: every item and every burning cell is in the dictionary (PLAN.md section 6).
"""

from __future__ import annotations

from fastenough.tasks.fire.fire import BLOCKED, BURNING
from fastenough.tasks.fire.items import BAG, FLOOR, LOST, SAVED
from fastenough.tasks.fire.skills import Result, Skills

API_VERSION = "4"  # 4: the lock tasks (key "lock"; command code). Earlier programs run unchanged.
# 2: the alarm and glass tasks (keys "task", "alarm", "glass"; commands clear and sweep)
# 3: the wind, flood, people and extinguisher tasks (keys "wind", "flood", "people", "extinguisher", item "kind";
#    commands take and spray). Version 1 and 2 programs run unchanged.
WHERE = {FLOOR: "floor", BAG: "bag", SAVED: "saved", LOST: "lost"}
MAX_WAIT = 100


class Session:
    """One episode, seen from outside. Make a new one after every env.reset (and call skills.start())."""

    def __init__(self, skills: Skills, allow_fire: bool = True) -> None:
        self.skills = skills
        # False: no command may walk through fire, which is what the reflex is held to (A93 a, CR Nov 23). The menu
        # then lists only what a fire-free route reaches, and a "through fire" command is illegal.
        self.allow_fire = allow_fire
        self.history: list = []  # (command, Result), oldest first

    def observe(self) -> dict:
        """Everything an agent may know, as plain numbers, strings and lists (it survives json.dumps)."""
        s = self.skills
        fire, items, fl, rules = s.fire, s.items, s.inner.fl, s.items.rules
        pose, cell = s.inner.robot.base.get_pose(), s.cell()
        cells_of = lambda state: sorted([int(i), int(j)] for i, j in zip(*(fire.state == state).nonzero()))
        ticks_per_cell = round(fire.config.cell_size / fl.max_base_step)
        home = s.route(s.safe)
        glass = s.glass
        flood, ex, people = s.flood, s.extinguisher, items.people
        home_ticks = s.walk_ticks(home)
        listed = []
        for k in range(s.count):
            on_floor = items.where[k] == FLOOR
            path = s.route(s.near(k)) if on_floor else None
            pick = people.pick_ticks if items.is_person(k) else rules.pick_ticks
            listed.append({
                "id": k, "cell": list(items.cells[k]), "value": float(items.value[k]), "start": items.start[k],
                "where": WHERE[items.where[k]], "burning": bool(on_floor and fire.state[items.cells[k]] == BURNING),
                "cells_away": None if path is None else len(path),
                "ticks_to_get": None if path is None else s.walk_ticks(path) + pick,
            })
            if glass is not None:
                listed[-1]["over_glass"] = self._over_glass(s.near(k)) if on_floor else None
            if people is not None:
                listed[-1]["kind"] = "person" if items.is_person(k) else "item"
            if flood is not None and flood.started(s.ticks):
                listed[-1]["in_water"] = bool(on_floor and not items.is_person(k) and flood.wet[items.cells[k]])
        last = self.history[-1] if self.history else None
        return {
            "api_version": API_VERSION, "tick": s.ticks, "ticks_left": fl.max_ticks - s.ticks, "fire_routes_allowed": self.allow_fire,
            "health": s.info.get("health", fl.health), "max_health": fl.health,
            "burning_share": round(fire.coverage(), 4), "end_share": fl.end_coverage,
            "robot": {"cell": list(cell), "x": round(float(pose.x), 3), "y": round(float(pose.y), 3),
                      "in_safe": s.safe(cell), "in_fire": bool(fire.state[cell] == BURNING)},
            "bag": [k for k in range(s.count) if items.where[k] == BAG], "bag_value": round(items.total(BAG), 4),
            "banked_value": round(items.total(SAVED), 4), "total_value": sum(items.start), "score": round(s.score(), 4),
            "items": listed,
            "home": {"cells_away": None if home is None else len(home),
                     "ticks": None if home is None else home_ticks + rules.drop_ticks},
            "grid": {"nx": fire.config.shape[0], "ny": fire.config.shape[1], "cell_m": fire.config.cell_size,
                     "burning": cells_of(BURNING), "walls": cells_of(BLOCKED),
                     "safe_rows_from": min(j for i, j in s.open if s.safe((i, j))), "open": sorted(list(c) for c in s.open)},
            "job": (None if items.job is None else {"kind": items.job[0], "item": items.job[1], "ticks_left": items.left}) if not (
                ex is not None and ex.job) else {"kind": ex.job, "item": None, "ticks_left": ex.left},
            "last_command": None if last is None else _plain(last[0]),
            "last_result": None if last is None else {"ticks": last[1].ticks, "done": last[1].done, "reason": last[1].reason},
            "costs": {"ticks_per_cell": ticks_per_cell, "pick_ticks": rules.pick_ticks, "drop_ticks": rules.drop_ticks,
                      "item_loss_per_tick": rules.drain, "health_loss_per_tick": fl.health_loss_per_tick},
            "task": s.inner.task,
            "alarm": None if s.alarm is None or (s.alarm.rules.hidden and not s.alarm.on(s.ticks)) else {**s.alarm.seen(s.ticks), "door_open": not s.inner.door_closed,
                                                   "door_cells": sorted(list(c) for c in s.inner.door_cells)},
            "glass": None if glass is None else {
                "cells": sorted(list(c) for c in glass.cells), "damage": glass.rules.damage, "sweep_ticks": glass.rules.sweep_ticks,
                "reach": glass.rules.reach, "steps_on": glass.steps_on, "swept": glass.swept,
                "home_over_glass": self._over_glass(s.safe),
            },
            "wind": None if s.wind is None else s.wind.seen(s.ticks),
            "flood": None if flood is None or not flood.started(s.ticks) else {
                "wet": sorted([int(i), int(j)] for i, j in zip(*flood.wet.nonzero())), "leak": list(flood.leak),
                "slow": s.inner.fl.flood.slow, "item_loss_per_tick": s.inner.fl.flood.drain, "spread": s.inner.fl.flood.p_spread,
                "robot_wading": bool(flood.wet[cell]),
            },
            "people": None if people is None else {
                "ids": list(range(rules.count, s.count)), "value": people.value, "loss_per_tick_in_fire": people.drain,
                "help_up_ticks": people.pick_ticks, "slow": people.slow, "with_robot": items.with_person(),
            },
            "lock": None if s.lock is None else {
                **s.lock.seen(), "fire_start": None if s.inner.fire.ignition is None else list(s.inner.fire.ignition),
                "robot_start": list(s.inner.fire.cell_of(s.inner.config.robot_base_home_pose.x, s.inner.config.robot_base_home_pose.y)),
                "partition_row": min(j for _, j in s.inner.door_cells),
                "door_cells": sorted(list(c) for c in s.inner.door_cells),
                "cells_away": self._keypad_away(),
            },
            "extinguisher": None if ex is None else {
                "cell": list(ex.cell), "held": ex.held, "charges": ex.charges, "reach": ex.rules.reach, "radius": ex.rules.radius,
                "take_ticks": ex.rules.take_ticks, "spray_ticks": ex.rules.spray_ticks, "put_out": ex.put_out,
                "cells_away": self._ext_away(),
                "source": None if not ex.rules.source_burns or s.inner.fire.ignition is None else list(s.inner.fire.ignition),
                "regrows": ex.rules.source_burns,
            },
        }

    def _keypad_away(self) -> int | None:
        """Cells to walk until the keypad is in reach. None if no fire-free route."""
        path = self.skills.route(self.skills.lock.in_reach)
        return None if path is None else len(path)

    def _ext_away(self) -> int | None:
        """Cells to walk until the extinguisher is in reach (0 when held: no walk needed). None if no fire-free route."""
        ex = self.skills.extinguisher
        if ex.held:
            return 0
        ci, cj = ex.cell
        path = self.skills.route(lambda c: abs(c[0] - ci) <= 1 and abs(c[1] - cj) <= 1)
        return None if path is None else len(path)

    def _over_glass(self, goal) -> dict | None:
        """The fire-free route that may step on glass: its length and how many pieces it steps on. None if none."""
        path = self.skills.route(goal, glass=True)
        if path is None:
            return None
        return {"cells_away": len(path), "pieces": sum(c in self.skills.glass.cells for c in path)}

    def legal(self, obs: dict | None = None) -> list:
        """The menu: the commands worth offering now. Items by value; through fire only where no fire-free route exists."""
        obs = obs or self.observe()
        live = [i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0]
        glassy = obs.get("glass") is not None

        def way(command, clear: bool, over_glass) -> tuple:
            if clear:
                return command
            if glassy and over_glass:
                return command + ("glass",)  # no route clear of fire and glass, but one over glass
            return command + (True,)

        menu = [way(("get", i["id"]), i["cells_away"] is not None, i.get("over_glass"))
                for i in sorted(live, key=lambda i: -i["value"])]
        if obs["bag"]:
            menu.append(way(("home",), obs["home"]["cells_away"] is not None, glassy and obs["glass"]["home_over_glass"]))
        if not self.allow_fire:
            menu = [c for c in menu if c[-1] is not True]
        if glassy:  # the three nearest pieces to sweep, by a route clear of fire and glass
            here, s = tuple(obs["robot"]["cell"]), self.skills
            reachable = [tuple(c) for c in obs["glass"]["cells"] if s.route(self._reach_of(tuple(c))) is not None]
            reachable.sort(key=lambda c: abs(c[0] - here[0]) + abs(c[1] - here[1]))
            menu += [("clear", c) for c in reachable[:3]]
        ex = obs.get("extinguisher")
        if ex is not None and (not ex["held"] or ex["charges"] > 0):
            menu += self._spray_menu(obs, ex)
        lk = obs.get("lock")
        if lk is not None and lk["locked"]:
            # behind the shut door no route exists even through fire: offer only what can be reached
            menu = [c for c in menu if c[0] != "get" or obs["items"][c[1]]["cells_away"] is not None
                    or self.skills.route(self.skills.near(c[1]), cross=True) is not None]
            if lk["attempts_left"] > 0 and not lk["busy"]:
                menu += [("code", d) if lk["cells_away"] is not None else ("code", d, True) for d in lk["digits"]]
            if not self.allow_fire:
                menu = [c for c in menu if c[-1] is not True]
        return menu + [("wait", 10)]

    def _spray_menu(self, obs: dict, ex: dict) -> list:
        """Take the extinguisher (if not held), and spray at up to three burning cells: those under items first, by
        value, then the burning cells nearest the robot."""
        out = [] if ex["held"] or ex["cells_away"] is None else [("take",)]
        burning = [tuple(c) for c in obs["grid"]["burning"]]
        if not burning or (ex["held"] and ex["charges"] <= 0):
            return out
        live = sorted((i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0 and i["burning"]), key=lambda i: -i["value"])
        targets = [tuple(i["cell"]) for i in live]
        here = tuple(obs["robot"]["cell"])
        targets += sorted((c for c in burning if c not in targets), key=lambda c: abs(c[0] - here[0]) + abs(c[1] - here[1]))
        return out + [("spray", c) for c in targets[:3]]

    def _reach_of(self, cell):
        r = self.skills.glass.rules.reach
        return lambda c: abs(c[0] - cell[0]) <= r and abs(c[1] - cell[1]) <= r

    def check(self, command) -> str:
        """"" if the command can be attempted, else the reason it is illegal."""
        try:
            return self._check(command[0], list(command[1:]))
        except (TypeError, IndexError, ValueError):
            return "not a well-formed command"

    def _check(self, name, args: list) -> str:
        args, cross, glass = flags(args)
        if cross and not self.allow_fire:
            return "routes through fire are not allowed in this run"
        if glass and self.skills.glass is None:
            return "there is no glass in this task"
        items = self.skills.items
        if name == "code":
            lk = self.skills.lock
            if lk is None:
                return "there is no lock in this task"
            if not lk.locked:
                return "the door is already open"
            if lk.attempts <= 0:
                return "no attempts left"
            ok = len(args) == 1 and isinstance(args[0], int) and not isinstance(args[0], bool) and args[0] in lk.rules.digits
            return "" if ok else "code takes one digit from 0 to 9"
        if name in ("take", "spray"):
            ex = self.skills.extinguisher
            if ex is None:
                return "there is no extinguisher in this task"
            if name == "take":
                return "" if not args and not ex.held else "the robot already holds the extinguisher" if ex.held else "take takes no argument"
            ok = len(args) == 1 and len(args[0]) == 2 and self.skills.fire.in_bounds(*args[0])
            return "" if ok and (not ex.held or ex.charges > 0) else "no charges left" if ok else "spray takes one cell (i, j)"
        if name in ("clear", "sweep"):
            pieces = self.skills.glass.cells if self.skills.glass is not None else set()
            if self.skills.glass is None:
                return "there is no glass in this task"
            if name == "sweep" and not args:
                return ""
            ok = len(args) == 1 and len(args[0]) == 2 and tuple(args[0]) in pieces
            return "" if ok else "no pieces of glass on that cell"
        if name in ("home", "drop"):
            return "" if not args else f"{name} takes no argument"
        if name == "get" or (name == "pick" and args):
            ok = len(args) == 1 and isinstance(args[0], int) and 0 <= args[0] < self.skills.count
            return "" if ok and items.where[args[0]] == FLOOR else "no such item on the floor"
        if name == "pick":
            return ""
        if name == "go":
            ok = len(args) == 1 and len(args[0]) == 2 and tuple(args[0]) in self.skills.open
            return "" if ok else "not a cell the robot can stand on"
        if name == "wait":
            ok = len(args) == 1 and isinstance(args[0], int) and 1 <= args[0] <= MAX_WAIT
            return "" if ok else f"wait takes a number of ticks from 1 to {MAX_WAIT}"
        return f"unknown command {name!r}"

    def do(self, command) -> Result:
        """Carry out one command through the skills. Illegal: one tick is spent and nothing else happens."""
        s, reason = self.skills, self.check(command)
        if reason:
            result = Result(s.wait(1).ticks, False, "illegal: " + reason)
        else:
            name = command[0]
            args, cross, glass = flags(list(command[1:]))
            if name == "get":
                result = s.get(args[0], cross, glass=glass)
            elif name == "home":
                result = s.home(cross, glass=glass)
            elif name == "go":
                target = tuple(args[0])
                result = s.walk(lambda c: c == target, cross, glass=glass)
            elif name == "clear":
                result = s.clear(tuple(args[0]), cross, glass=glass)
            elif name == "sweep":
                result = s.sweep(tuple(args[0]) if args else None)
            elif name == "code":
                result = s.code(args[0], cross)
            elif name == "take":
                result = s.fetch(cross)
            elif name == "spray":
                result = s.douse(tuple(args[0]), cross)
            elif name == "pick":
                result = s.pick(args[0] if args else None)
            elif name == "drop":
                result = s.drop()
            else:
                result = s.wait(args[0])
        self.history.append((command, result))
        return result


def flags(args: list) -> tuple[list, bool, bool]:
    """Split the flags off the end of a command's arguments: True or "fire" (may cross fire), "glass" (may step on
    glass). Returns (arguments, cross, glass)."""
    args, cross, glass = list(args), False, False
    while args and (isinstance(args[-1], bool) or args[-1] in ("fire", "glass")):
        flag = args.pop()
        if flag == "glass":
            glass = True
        else:
            cross = cross or flag is True or flag == "fire"
    return args, cross, glass


def _plain(command) -> list:
    """A command as JSON-friendly lists."""
    if not isinstance(command, (list, tuple)):
        return [str(command)]
    return [list(part) if isinstance(part, tuple) else part for part in command]
