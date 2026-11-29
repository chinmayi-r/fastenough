The recorded games show five ways the planner lost value:
- **Person with a full bag:** it asked for the person while carrying items. The game refuses this, and it repeated the refusal dozens of times (rooms 102, 104, 107, 108).
- **Items with the person aboard:** it asked for items while the person was with it. Again refused, again and again (103, 105, 106), until the bag was lost.
- **Waiting instead of crossing fire:** when the fire-free way home closed with the person aboard, it stood still instead of crossing fire. A loaded bag is lost anyway when the episode ends, so crossing costs nothing.
- **Burned before rescue:** in room 100 the person burned before any attempt; in 101 and 104, fetching the person first worked well.
- **Idle waiting:** it often stood waiting while time and value ran out.

This program:
- Fetches the person first, and only with an empty bag.
- Once the person is aboard, goes straight home, through fire if there is no other way.
- Fills the bag with several items per trip, judged by value per tick, and heads home when the fire's spread rate or the clock says time is short.
- Never repeats a command that just failed at the same tick.
- Gambles on routes through fire only when the bag is empty, so nothing banked is at risk.

```python
"""People task: person first with an empty bag, straight home with them, items in multi-pick trips."""


class Policy:
    def __init__(self, rules):
        self.rules = rules
        self.skip = set()        # fire-free get failed
        self.skip_fire = set()   # through-fire get failed
        self.bad = set()         # (tick, command) that failed without using time
        self.hist = []           # (tick, burning_share)
        self.door = None

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return None

    # ---------- helpers ----------
    def _door_cols(self, obs):
        if self.door is None:
            cols = []
            try:
                for c in obs["grid"]["open"]:
                    if c[1] == 5:
                        cols.append(c[0])
            except Exception:
                cols = []
            self.door = cols or [7, 8]
        return self.door

    def _est_home(self, obs, cell):
        i, j = cell
        safe = obs["grid"].get("safe_rows_from", 11)
        if j >= safe:
            return 5
        t = (safe - j) * 4 + 5
        if j <= 4:
            t += min(abs(i - d) for d in self._door_cols(obs)) * 4
        return t

    def _end_in(self, obs):
        tick = obs["tick"]
        share = obs["burning_share"]
        end = obs.get("end_share", 0.5)
        old = None
        for t, s in self.hist:
            if t >= tick - 50 and t < tick:
                old = (t, s)
                break
        if old is None or share <= 0:
            return 10 ** 6
        rate = (share - old[1]) / max(1, tick - old[0])
        if rate <= 1e-6:
            return 10 ** 6
        return 0.7 * (end - share) / rate

    # ---------- main ----------
    def _decide(self, obs):
        tick = obs["tick"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            key = tuple(last)
            if not res.get("ticks"):
                self.bad.add((tick, key))
            if last[0] == "get" and len(last) >= 2:
                if len(last) >= 3 and last[2] is True:
                    self.skip_fire.add(last[1])
                else:
                    self.skip.add(last[1])
        self.hist.append((tick, obs["burning_share"]))
        if len(self.hist) > 200:
            self.hist = self.hist[-200:]

        def ok(cmd):
            return (tick, tuple(cmd)) not in self.bad

        people = obs.get("people") or {}
        pids = set(people.get("ids") or [])
        bag = obs.get("bag") or []
        with_robot = bool(people.get("with_robot")) or any(b in pids for b in bag)
        health = obs["health"]
        home = obs.get("home") or {}
        home_t = home.get("ticks")
        deadline = min(obs["ticks_left"], self._end_in(obs))
        loss = obs["costs"].get("item_loss_per_tick", 0.02)

        # 1. person aboard: straight home
        if with_robot:
            if home_t is not None and ok(("home",)):
                return ("home",)
            if ok(("home", True)):
                return ("home", True)
            return None

        floor = [i for i in obs["items"] if i["where"] == "floor" and i["value"] > 0.05]
        persons = [i for i in floor if i["id"] in pids or i.get("kind") == "person"]
        pset = set(i["id"] for i in persons)
        things = [i for i in floor if i["id"] not in pset]

        def ev(i):
            v = i["value"]
            t = i["ticks_to_get"] or 0
            if i["burning"]:
                v -= i["start"] * loss * t
            return v

        reach = [i for i in things if i["ticks_to_get"] is not None and i["id"] not in self.skip and ev(i) > 0.05]

        # 2. carrying items
        if bag:
            if home_t is None:
                if ok(("home", True)):
                    return ("home", True)
                return None
            margin = 20
            if home_t + margin >= deadline:
                return ("home",) if ok(("home",)) else ("home", True)
            person_waiting = any(p["ticks_to_get"] is not None and p["value"] >= 4 and p["id"] not in self.skip
                                 for p in persons)
            best, bs = None, 0.0
            for i in reach:
                ttg = i["ticks_to_get"]
                back = self._est_home(obs, i["cell"])
                if ttg > 45 or ttg + back + margin >= deadline:
                    continue
                if person_waiting and ttg > 14:
                    continue
                if obs["burning_share"] > 0.75 * obs.get("end_share", 0.5) and ttg > 14:
                    continue
                extra = max(1.0, ttg + back - home_t)
                s = ev(i) / extra
                if s > bs:
                    best, bs = i, s
            if best is not None and bs >= 0.03 and ok(("get", best["id"])):
                return ("get", best["id"])
            return ("home",) if ok(("home",)) else ("home", True)

        # 3. empty bag: person first
        slow = people.get("slow") or 2
        pc = []
        for p in persons:
            if p["ticks_to_get"] is None or p["id"] in self.skip or p["value"] < 3:
                continue
            back = self._est_home(obs, p["cell"]) * slow
            if p["ticks_to_get"] + back + 10 < deadline:
                pc.append(p)
        if pc:
            p = max(pc, key=lambda x: (x["value"], -x["ticks_to_get"]))
            if ok(("get", p["id"])):
                return ("get", p["id"])

        # 4. empty bag: items
        best, bs = None, 0.0
        for i in reach:
            ttg = i["ticks_to_get"]
            back = self._est_home(obs, i["cell"])
            if ttg + back + 15 >= deadline:
                continue
            s = ev(i) / (ttg + back)
            if s > bs:
                best, bs = i, s
        if best is not None and ok(("get", best["id"])):
            return ("get", best["id"])

        # 5. nothing fire-free left; bag empty so only the trip is at risk
        if health >= 50 and obs["ticks_left"] > 60:
            fp = [p for p in persons if p["value"] >= 4 and p["id"] not in self.skip_fire]
            if fp:
                p = max(fp, key=lambda x: x["value"])
                if ok(("get", p["id"], True)):
                    return ("get", p["id"], True)
            fi = [i for i in things if i["value"] >= 3 and i["id"] not in self.skip_fire]
            if fi:
                i = max(fi, key=lambda x: x["value"])
                if ok(("get", i["id"], True)):
                    return ("get", i["id"], True)
        return None
```