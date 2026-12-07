The recorded games show these problems:

- **Repeated failed commands.** The planner retried the same failed command dozens of times ("no route", "refused", "blocked" loops), and the "blocked" loops burned a tick each. The program remembers failures and cools down or drops those commands.
- **Picks while carrying a person.** Once a person was with the robot, every "get" was refused, and the trips beyond the door ended trapped. With a person aboard, the program now only goes home.
- **Person with a full bag.** Rooms 102, 104, 105 and 108 lost their bag or their time through these refusals and trips. The program never tries "get" on a person unless the bag is empty.
- **Trapped beyond the partition.** The bag was lost when the doorway shut with the robot on the far side (105, 108). For any action that crosses the partition, the program estimates when the robot gets back. Before the alarm, the deadline is treated as uniform over the range still possible; after it, the deadline is exact. Value is weighed against the chance of being trapped times everything still unbanked.
- **Far side first.** Far-side work is boosted while the deadline is unknown, because its risk only grows. Items and people near the fire are also boosted.
- **Glass in the doorway.** Each crossing cost 15 health. The program sweeps one doorway glass cell at the start, so plain routes use the door and health is kept.
- **Banking.** The bag keeps filling only while the next item is a small detour compared with going home. It banks early on low health, when the alarm sounds on the far side, when time is short, or when the fire nears the 50 % end. That end time is estimated from the observed spread rate.

```python
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


def _t(x):
    if isinstance(x, (list, tuple)):
        return tuple(_t(y) for y in x)
    return x


def _bfs(sources, passable):
    dist = {}
    dq = deque()
    for s in sources:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c]
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n in passable and n not in dist:
                dist[n] = d + 1
                dq.append(n)
    return dist


def _rd(dm, cell):
    best = None
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            v = dm.get((cell[0] + di, cell[1] + dj))
            if v is not None and (best is None or v < best):
                best = v
    return best


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        self.failed = {}
        self.hist = []
        self.swept_try = False
        self.waits = 0

    def ok(self, cmd, tick, cool=20):
        f = self.failed.get(cmd)
        if f is None:
            return True
        if f[1] >= 3:
            return False
        return tick - f[0] >= cool

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.ok(("home",), obs.get("tick", 0), 8):
                    return ("home",)
            except Exception:
                pass
            return ("wait", 5)

    def _decide(self, obs):
        t = obs["tick"]
        tl = obs["ticks_left"]
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            k = _t(last)
            f = self.failed.get(k)
            c = (f[1] + 1) if f else 1
            if res.get("reason") == "refused" and k and k[0] == "get":
                c = 3
            self.failed[k] = (t, c)

        share = obs.get("burning_share", 0.0) or 0.0
        end = obs.get("end_share", 0.5) or 0.5
        self.hist.append((t, share))

        g = obs["grid"]
        open_ = set(_t(c) for c in g["open"])
        burn = set(_t(c) for c in g["burning"])
        rc = _t(obs["robot"]["cell"])
        pas = (open_ - burn) | {rc}
        safe_from = g.get("safe_rows_from", 11)

        al = obs.get("alarm")
        glass = obs.get("glass")
        people = obs.get("people")
        health = obs.get("health", 100)
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value", 1.0) or 1.0
        costs = obs.get("costs", {}) or {}
        pick_t = costs.get("pick_ticks", 10)
        loss_i = costs.get("item_loss_per_tick", 0.02)

        door_cells = []
        if al and al.get("door_cells"):
            door_cells = [_t(c) for c in al["door_cells"]]
        pj = door_cells[0][1] if door_cells else 5

        d_near = _bfs([c for c in pas if c[1] > pj], pas)
        d_safe = _bfs([c for c in pas if c[1] >= safe_from], pas)
        d_fire = _bfs(list(burn), open_)

        robot_far = rc[1] <= pj

        p_ids = set()
        slow = 2
        loss_p = 0.05
        help_t = 20
        carrying = False
        if people:
            p_ids = set(people.get("ids") or [])
            slow = people.get("slow", 2) or 2
            loss_p = people.get("loss_per_tick_in_fire", 0.05) or 0.05
            help_t = people.get("help_up_ticks", 20) or 20
            if people.get("with_robot"):
                carrying = True
        if any(b in p_ids for b in bag):
            carrying = True

        # effective time left (fire end estimate)
        eff = tl
        past = [h for h in self.hist if 20 <= t - h[0] <= 80]
        if past:
            h0 = max(past, key=lambda h: h[0])
            rate = (share - h0[1]) / max(1, t - h0[0])
            if rate > 1e-5:
                eff = min(eff, (end - share) / rate * 0.8)

        effect_end = bool(al and al.get("effect") == "end")

        def ptrap(T):
            if not al:
                return 0.0
            if al.get("passed") or al.get("door_open") is False:
                return 1.0
            if al.get("deadline") is not None:
                return 1.0 if T > al["deadline"] - 3 else 0.0
            lo = max(al.get("earliest", 0) or 0, t + (al.get("warning", 0) or 0))
            hi = al.get("latest", lo) or lo
            if T <= lo:
                return 0.0
            if T >= hi or hi <= lo:
                return 1.0
            return (T - lo) / float(hi - lo)

        home = obs.get("home") or {}
        home_ticks = home.get("ticks")
        dmg = glass.get("damage", 15) if glass else 0

        def home_cmd():
            opts = []
            if home_ticks is not None:
                opts.append(("home",))
            if glass and health > dmg:
                opts.append(("home", "glass"))
            if home_ticks is None:
                opts.append(("home",))
            opts.append(("home", True))
            if glass and health > dmg:
                opts.append(("home", True, "glass"))
            for c in opts:
                if self.ok(c, t, 8):
                    return c
            return None

        # 1. carrying a person: straight home
        if carrying:
            hc = home_cmd()
            return hc if hc else ("wait", 5)

        items = obs.get("items") or []
        floor = [it for it in items if it.get("where") == "floor" and (it.get("value") or 0) > 0]
        far_value = sum(it["value"] for it in floor if it["cell"][1] < pj)

        # 2. sweep one doorway glass cell at the start
        if (not self.swept_try and glass and al and t < 25 and not robot_far
                and not bag and far_value >= 5 and not al.get("passed")):
            gc = set(_t(c) for c in glass.get("cells") or [])
            dc = door_cells if door_cells else [c for c in gc if c[1] == pj]
            gd = [c for c in dc if c in gc]
            self.swept_try = True
            if gd and len(gd) == len(dc):
                c = min(gd, key=lambda x: abs(x[0] - rc[0]) + abs(x[1] - rc[1]))
                cmd = ("clear", c)
                if self.ok(cmd, t):
                    return cmd

        stake_near = 0.6 * sum(it["value"] for it in floor
                               if it["cell"][1] > pj and it.get("ticks_to_get") is not None)

        cands = []
        for it in floor:
            k = it["id"]
            person = it.get("kind") == "person" or k in p_ids
            if person and bag:
                continue
            cmd = None
            ticks = None
            hcost = 0
            if it.get("ticks_to_get") is not None and self.ok(("get", k), t):
                cmd = ("get", k)
                ticks = it["ticks_to_get"]
            elif glass and it.get("over_glass") and self.ok(("get", k, "glass"), t):
                og = it["over_glass"]
                hcost = (og.get("pieces") or 0) * dmg
                if health - hcost >= 40 and og.get("cells_away") is not None:
                    cmd = ("get", k, "glass")
                    ticks = og["cells_away"] * 4 + (help_t if person else pick_t)
            if cmd is None:
                continue
            cell = _t(it["cell"])
            far = cell[1] < pj
            v = it["value"]
            if it.get("burning"):
                v -= (it.get("start") or v) * (loss_p if person else loss_i) * ticks
            if v <= 0.05:
                continue
            ds = _rd(d_safe, cell)
            if ds is None:
                ds = 15
            sl = slow if person else 1
            home_from = ds * 4 * sl + 5
            if ticks + home_from + 5 > eff:
                continue
            P = 0.0
            if far or robot_far:
                if far:
                    dn = _rd(d_near, cell)
                    if dn is None:
                        continue
                    T = t + ticks + dn * 4 * sl * 1.15 + 6
                else:
                    dn = d_near.get(rc, 3)
                    T = t + dn * 4 * 1.15 + 6
                P = ptrap(T)
            if effect_end:
                P = max(P, ptrap(t + ticks + home_from))
            stake = bag_value + stake_near - (0.6 * it["value"] if not far else 0)
            ev = v * (1 - P) - P * max(stake, 0) - 0.03 * hcost
            if ev <= 0:
                continue
            tm = ticks + (home_from if person else 0.5 * home_from)
            urg = 1.0
            fd = d_fire.get(cell)
            if fd is not None and fd <= 3:
                urg *= 2.0 if person else 1.4
            if far and al and not al.get("passed") and al.get("deadline") is None:
                urg *= 1.5
            score = ev * urg / max(tm, 1.0)
            cands.append((score, cmd, ticks, home_from, person))
        cands.sort(key=lambda c: -c[0])

        # 3. bag not empty: bank or keep collecting
        if bag:
            forced = (health < 35 or (end - share) < 0.07
                      or eff < (home_ticks or 30) + 20
                      or (effect_end and al and al.get("on"))
                      or (robot_far and al and al.get("on"))
                      or (home_ticks is None and not robot_far)
                      or bag_value >= 0.45 * total)
            best = next((c for c in cands if not c[4]), None)
            if not forced and best is not None:
                hn = home_ticks if home_ticks is not None else 30
                detour = best[2] + best[3] - hn
                if best[2] <= 50 and detour <= max(15, 1.2 * best[3]):
                    return best[1]
            hc = home_cmd()
            if hc:
                return hc
            if best is not None:
                return best[1]
            return ("wait", 5)

        # 4. empty bag
        if cands:
            self.waits = 0
            return cands[0][1]
        if robot_far and al and al.get("on") and not al.get("passed"):
            tgt = [c for c in pas if c[1] == pj + 1]
            if tgt:
                c = min(tgt, key=lambda x: abs(x[0] - rc[0]) + abs(x[1] - rc[1]))
                cmd = ("go", c)
                if self.ok(cmd, t, 8):
                    return cmd
        if floor and self.waits < 8 and eff > 40:
            self.waits += 1
            return ("wait", 10)
        return None
```