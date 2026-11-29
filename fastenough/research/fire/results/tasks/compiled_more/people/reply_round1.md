The recorded games show these failures:

- **Standing in fire while thinking.** The slow agent lost 30 to 80 ticks per decision. Room 103 lost 68 health on one cell. A program does not think between commands, so this cost disappears.
- **Bags lost.** In rooms 103, 105, 108 and 109 the agent picked items with no check that the way home would stay open. It also crossed long stretches of fire carrying a person, which is slow and deadly.
- **Slow walking with a person.** A person walk costs about 15 to 16 ticks per cell, not the 8 the estimate shows (125 to 155 ticks against 69 to 85 estimated). The program starts from 15 and learns the real figure from each walk home.
- **Fire forecast.** The program estimates when each cell will catch fire, from the fire's distance and its growth rate so far. It also estimates when half the floor will burn. A walk, pick, help-up or way home is allowed only if it finishes before the fire reaches each cell, with a safety margin, and before the projected end.
- **Choosing a command.** Each decision tries every allowed command and plays the rest of the episode forward in a quick simulation under that forecast. In the simulation, the robot chains nearby items into one trip when that is cheaper than a separate trip, and fetches the person only with an empty bag. Banked value is discounted slightly with time, and the command with the best total is chosen. This compares "person first" against "items first" directly.
- **Fallbacks.** If nothing is safe, the program retries with looser margins. With a load it always heads home, through fire only if no other route exists. Otherwise it moves out of the fire and to the safe strip, waits, or stops.

```python
import math
import heapq
from collections import deque

INF = float("inf")
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Policy:
    def __init__(self, rules):
        rules = rules or {}
        self.rules = rules
        costs = rules.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", 4)
        self.pick = costs.get("pick_ticks", 10)
        self.drop = costs.get("drop_ticks", 5)
        self.loss = costs.get("item_loss_per_tick", 0.02)
        self.end_share = rules.get("end_share", 0.5)
        self.hist = []            # (tick, burning share)
        self.skip = {}            # item id -> tick until which it is skipped
        self.force_fire = False   # last plain "home" failed
        self.ptpc_learned = None  # learned ticks per cell while carrying a person
        self.pending_home = None  # (cells, carrying_person) for the home under way

    # ------------------------------------------------------------------ entry
    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    h = obs.get("home") or {}
                    return ("home", True) if h.get("cells_away") is None else ("home",)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------ helpers
    def _nbrs(self, c):
        for di, dj in N4:
            yield (c[0] + di, c[1] + dj)

    def _bfs(self, sources, passable):
        dist = {}
        dq = deque()
        for s in sources:
            if s not in dist:
                dist[s] = 0
                dq.append(s)
        while dq:
            c = dq.popleft()
            d = dist[c] + 1
            for n in self._nbrs(c):
                if n in passable and n not in dist:
                    dist[n] = d
                    dq.append(n)
        return dist

    def _latest(self, tpc_x, margin):
        """Latest time one may stand on each cell and still bank safely (forecast)."""
        L = {}
        heap = []
        for c in self.safe:
            v = min(self.E.get(c, INF) - margin, self.T_end - self.drop)
            if v >= self.tick:
                L[c] = v
                heapq.heappush(heap, (-v, c))
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if L.get(c) != v:
                continue
            for n in self._nbrs(c):
                if n not in self.walk:
                    continue
                cand = min(v - tpc_x, self.E.get(n, INF) - margin)
                if cand >= self.tick and cand > L.get(n, -INF):
                    L[n] = cand
                    heapq.heappush(heap, (-cand, n))
        return L

    def _fwd(self, start, t0, tpc_x, margin):
        arr = {start: t0}
        dq = deque([start])
        while dq:
            c = dq.popleft()
            t = arr[c] + tpc_x
            if t > self.T_end:
                continue
            for n in self._nbrs(c):
                if n in self.walk and n not in arr and t <= self.E.get(n, INF) - margin:
                    arr[n] = t
                    dq.append(n)
        return arr

    def _home(self, pos, t, carrying):
        L = self.Lp if carrying else self.Ln
        tp = self.ptpc if carrying else self.tpc
        if pos in L and t <= L[pos] and pos in self.hd:
            return t + self.hd[pos] * tp + self.drop
        best = None
        for n in self._nbrs(pos):
            if n in L and n in self.hd and t + tp <= L[n]:
                f = t + tp + self.hd[n] * tp + self.drop
                if best is None or f < best:
                    best = f
        return best

    def _val(self, rec, t):
        v = rec["value"]
        if rec["burning"]:
            tb = self.tick
        else:
            tb = self.E.get(rec["cell"], INF)
        if t > tb:
            v -= rec["lr"] * (t - tb)
        return max(0.0, v)

    def _safe_spot(self, pos):
        c = pos
        if c not in self.hd:
            nb = [n for n in self._nbrs(c) if n in self.hd]
            if not nb:
                return c
            c = min(nb, key=lambda n: self.hd[n])
        for _ in range(100):
            d = self.hd[c]
            if d == 0:
                return c
            nxt = None
            for n in self._nbrs(c):
                if self.hd.get(n, INF) < d:
                    nxt = n
                    break
            if nxt is None:
                return c
            c = nxt
        return c

    def _disc(self, t):
        return max(0.3, 1.0 - 0.0008 * (t - self.tick))

    # ------------------------------------------------------------------ planning
    def _prepare(self, relaxed):
        re = self.rate_eff * (1.4 if relaxed else 1.0)
        E = {}
        for c in self.floor:
            if c in self.burning:
                E[c] = -INF
            else:
                d = self.fdist.get(c)
                E[c] = INF if d is None else self.tick + d * re
        self.E = E
        self.m_go0 = 2 if relaxed else 4
        self.Ln = self._latest(self.tpc, 3 if relaxed else 6)
        self.Lp = self._latest(self.ptpc, 5 if relaxed else 10) if self.has_people else {}

    def _options(self, pos, t, bag_n, carrying, items):
        opts = []
        if carrying:
            ht = self._home(pos, t, True)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
            return opts
        if bag_n:
            ht = self._home(pos, t, False)
            if ht is not None:
                opts.append(("home", None, None, None, ht, 0.0))
        m_go = self.m_go0 + (4 if bag_n else 0)
        arr = self._fwd(pos, t, self.tpc, m_go)
        for k, rec in items.items():
            is_p = rec["kind"] == "person"
            if is_p and bag_n:
                continue
            ci, cj = rec["cell"]
            best = None
            for di in (-1, 0, 1):
                for dj in (-1, 0, 1):
                    r = (ci + di, cj + dj)
                    ta = arr.get(r)
                    if ta is None or r not in self.hd:
                        continue
                    if is_p:
                        td = ta + self.help
                        if td > self.E.get(r, INF) - m_go or td > self.Lp.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.ptpc + self.drop
                    else:
                        td = ta + self.pick
                        if td > self.E.get(r, INF) - m_go or td > self.Ln.get(r, -INF):
                            continue
                        fin = td + self.hd[r] * self.tpc + self.drop
                    if best is None or fin < best[2]:
                        best = (r, td, fin, ta)
            if best is not None:
                v = self._val(rec, best[3])
                if v > 0.05:
                    opts.append(("get", k, best[0], best[1], best[2], v))
        return opts

    def _base(self, pos, t, bag_n, carrying, items):
        opts = self._options(pos, t, bag_n, carrying, items)
        if not opts:
            return None
        if carrying:
            return opts[0]
        homes = [o for o in opts if o[0] == "home"]
        gets = [o for o in opts if o[0] == "get"]
        if bag_n == 0:
            if not gets:
                return None
            return max(gets, key=lambda o: o[5] / max(1.0, o[4] - t))
        if not homes:
            return None
        hf = homes[0][4]
        best, bs = None, 0.0
        for o in gets:
            extra = max(1.0, o[4] - hf)
            sep = 2 * self.hd.get(o[2], 0) * self.tpc + self.pick + self.drop
            if extra <= sep and o[5] / extra > bs:
                best, bs = o, o[5] / extra
        return best if best is not None else homes[0]

    def _rollout(self, pos, t, bag_v, bag_n, carrying, items, first):
        total = 0.0
        items = dict(items)
        act = first
        steps = 0
        while act is not None and steps < 25:
            steps += 1
            kind, k, r, td, fin, v = act
            if kind == "home":
                total += bag_v * self._disc(fin)
                bag_v, bag_n, carrying = 0.0, 0, False
                t = fin
                pos = self._safe_spot(pos)
            else:
                rec = items.pop(k, None)
                if rec is None:
                    break
                pos, t = r, td
                bag_v += v
                bag_n += 1
                if rec["kind"] == "person":
                    carrying = True
            act = self._base(pos, t, bag_n, carrying, items)
        return total, t

    # ------------------------------------------------------------------ main
    def _decide(self, obs):
        tick = obs["tick"]
        self.tick = tick
        costs = obs.get("costs") or {}
        self.tpc = costs.get("ticks_per_cell", self.tpc)
        self.pick = costs.get("pick_ticks", self.pick)
        self.drop = costs.get("drop_ticks", self.drop)
        self.loss = costs.get("item_loss_per_tick", self.loss)
        end_share = obs.get("end_share", self.end_share) or 0.5

        # ---- learn from the last result
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None:
            if res.get("done"):
                if last[0] == "home":
                    self.force_fire = False
                    ph = self.pending_home
                    if ph and ph[1] and ph[0]:
                        s = (res.get("ticks", 0) - self.drop) / float(ph[0])
                        if s > 0:
                            s = min(max(s, self.tpc), 6 * self.tpc)
                            self.ptpc_learned = s if self.ptpc_learned is None else 0.5 * (self.ptpc_learned + s)
            else:
                if last[0] == "get" and len(last) > 1:
                    self.skip[last[1]] = tick + 40
                elif last[0] == "home":
                    self.force_fire = True
        self.pending_home = None

        # ---- grid
        g = obs["grid"]
        walls = set(tuple(c) for c in g.get("walls", []))
        openc = set(tuple(c) for c in g.get("open", []))
        burning = set(tuple(c) for c in g.get("burning", []))
        sfrom = g.get("safe_rows_from", 11)
        self.burning = burning
        self.floor = (openc | burning) - walls
        self.walk = openc - burning - walls
        self.safe = [c for c in self.walk if c[1] >= sfrom]

        robot = obs["robot"]
        pos = tuple(robot["cell"])
        in_fire = bool(robot.get("in_fire")) or pos in burning
        in_safe = bool(robot.get("in_safe"))

        people = obs.get("people") or None
        self.has_people = bool(people)
        pids = set(people.get("ids") or []) if people else set()
        ploss = (people.get("loss_per_tick_in_fire", 0.05) if people else 0.05)
        self.help = (people.get("help_up_ticks", 20) if people else 20)
        pslow = (people.get("slow", 2) if people else 2)
        self.ptpc = self.ptpc_learned if self.ptpc_learned else self.tpc * pslow * 1.9

        bag = list(obs.get("bag") or [])
        bag_n = len(bag)
        bag_v = float(obs.get("bag_value") or 0.0)
        carrying = any(b in pids for b in bag)
        if people and bag_n and people.get("with_robot"):
            carrying = True

        # ---- fire model
        self.fdist = self._bfs(list(burning), self.floor) if burning else {}
        n = len(burning)
        if tick >= 25 and n >= 2:
            rate = tick / max(1.0, math.sqrt(n / 2.0))
            self.rate_eff = min(35.0, max(8.0, 0.55 * rate))
        else:
            self.rate_eff = 12.0

        share = float(obs.get("burning_share") or 0.0)
        self.hist.append((tick, share))
        cap = tick + obs.get("ticks_left", 500 - tick) - 1
        t_share = INF
        if share > 0 and tick > 0:
            rem = end_share - share
            quad = tick * math.sqrt(end_share / share) - tick
            lin = INF
            old = None
            for (tt, ss) in self.hist:
                if tt <= tick - 30:
                    old = (tt, ss)
            if old is not None and share > old[1]:
                lin = rem / ((share - old[1]) / float(tick - old[0]))
            if share < 0.12:
                if lin < INF:
                    t_share = tick + max(quad, 0.6 * lin)
            else:
                t_share = tick + min(quad, 0.85 * lin)
        self.T_end = min(cap, t_share) - 3

        self.hd = self._bfs(self.safe, self.walk)

        # ---- items
        items = {}
        for rec in obs.get("items", []):
            if rec.get("where") != "floor":
                continue
            k = rec["id"]
            if self.skip.get(k, -1) > tick:
                continue
            if (rec.get("value") or 0) <= 0.05:
                continue
            if rec.get("cells_away") is None and not in_fire:
                continue
            kind = rec.get("kind", "item")
            if k in pids:
                kind = "person"
            start = rec.get("start", rec["value"])
            cell = tuple(rec["cell"])
            items[k] = {
                "cell": cell,
                "value": float(rec["value"]),
                "kind": kind,
                "burning": bool(rec.get("burning")) or cell in burning,
                "lr": start * (ploss if kind == "person" else self.loss),
            }

        # ---- plan
        for relaxed in (False, True):
            self._prepare(relaxed)
            opts = self._options(pos, tick, bag_n, carrying, items)
            if not opts:
                continue
            best = None
            for o in opts:
                val, tend = self._rollout(pos, tick, bag_v, bag_n, carrying, items, o)
                key = val - 0.0001 * tend
                if best is None or key > best[0]:
                    best = (key, o)
            return self._command(best[1], obs, pos, in_fire, carrying)

        # ---- nothing safe
        if bag_n:
            return self._command(("home", None, None, None, None, 0.0), obs, pos, in_fire, carrying)
        left = any(r.get("where") == "floor" and (r.get("value") or 0) > 0.05 for r in obs.get("items", []))
        if not left or obs.get("ticks_left", 0) < 15:
            return None
        if in_fire:
            d = self._bfs([pos], self.floor)
            cands = [c for c in d if c in self.walk]
            if cands:
                tgt = min(cands, key=lambda c: (d[c], -c[1]))
                return ("go", tgt, True)
            return ("wait", 1)
        if not in_safe:
            tgt = self._safe_spot(pos)
            if tgt != pos and tgt in self.walk:
                return ("go", tgt)
        return ("wait", 10)

    def _command(self, o, obs, pos, in_fire, carrying):
        if o[0] == "home":
            h = obs.get("home") or {}
            cells = h.get("cells_away")
            if cells is None:
                cells = self.hd.get(pos)
            self.pending_home = (cells, carrying)
            if in_fire or self.force_fire or h.get("cells_away") is None:
                return ("home", True)
            return ("home",)
        k = o[1]
        rec = None
        for r in obs.get("items", []):
            if r.get("id") == k:
                rec = r
                break
        if rec is not None and rec.get("cells_away") is None:
            return ("get", k, True)
        return ("get", k)
```