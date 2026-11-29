What the recorded games and the round-1 scores show:
- The large losses come from bags lost at the end. In rooms 113 and 118 a late "risky" fetch used a loose time budget (`t_end/0.85`), and the half-floor end came before the bag was banked.
- The end-of-episode estimate was too optimistic, because fire growth speeds up late in the episode. The new estimate uses the burn rate over the last 15 to 60 ticks with a 0.75 factor. The quadratic bound is kept.
- Risky fetches now have to fit the strict budget with a 10-tick margin. The loose budget is gone.
- After a spray that opens a route, the old program waited 20 ticks or more (room 113). It now goes at once: a fire-free `get` if there is one, otherwise `get k, True` when crossing a few burning cells is cheap in health.
- The safe strip can burn too (room 115 died there). When idle, the robot now moves to the safe-strip cell farthest from fire instead of waiting next to it.
- Kept from round 1, since these won rooms 114, 117 and 119: taking the extinguisher early when it is close, multi-pick trips judged against the predicted fire, and spray rescues of a blocked bag.

```python
"""Extinguisher-task program, round 2: fire-aware multi-pick fetching, extinguisher rescue,
tighter end-of-episode budget, immediate follow-through after sprays, safe idling."""
import math
import heapq
from collections import deque

N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
INF = float("inf")


def _bfs(sources, passable):
    dist = {}
    dq = deque()
    for s in sources:
        if s not in dist:
            dist[s] = 0
            dq.append(s)
    while dq:
        c = dq.popleft()
        d = dist[c] + 1
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n in passable and n not in dist:
                dist[n] = d
                dq.append(n)
    return dist


def _descend(dist, start):
    path = [start]
    c = start
    guard = 0
    while dist.get(c, 0) > 0 and guard < 500:
        d = dist[c]
        nxt = None
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if dist.get(n) == d - 1:
                nxt = n
                break
        if nxt is None:
            break
        path.append(nxt)
        c = nxt
        guard += 1
    return path


def _fire_path(start, goals, open_, burning):
    """Path with the fewest burning cells, then the shortest."""
    best = {start: 0}
    prev = {}
    h = [(0, start)]
    end = None
    while h:
        d, c = heapq.heappop(h)
        if d > best.get(c, INF):
            continue
        if c in goals:
            end = c
            break
        for di, dj in N4:
            n = (c[0] + di, c[1] + dj)
            if n not in open_:
                continue
            nd = d + 1 + (1000 if n in burning else 0)
            if nd < best.get(n, INF):
                best[n] = nd
                prev[n] = c
                heapq.heappush(h, (nd, n))
    if end is None:
        return None
    path = [end]
    guard = 0
    while path[-1] != start and guard < 1000:
        p = prev.get(path[-1])
        if p is None:
            break
        path.append(p)
        guard += 1
    path.reverse()
    return path


class Policy:
    def __init__(self, rules):
        self.rules = rules or {}
        c = self.rules.get("costs") or {}
        self.tpc = c.get("ticks_per_cell", 4)
        self.pick = c.get("pick_ticks", 10)
        self.drop = c.get("drop_ticks", 5)
        self.loss = c.get("item_loss_per_tick", 0.02)
        self.end_share = self.rules.get("end_share", 0.5)
        self.skip = {}
        self.spray_fail = set()
        self.no_take = False
        self.max_burn = 1
        self.hist = []
        self.commit = None

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag"):
                    return ("home", True)
            except Exception:
                pass
            return ("wait", 5)

    # ------------------------------------------------------------------
    def _t_end(self, tick, share, end_share):
        t_end = INF
        if share > 0.005 and tick > 10:
            quad = tick * (math.sqrt(end_share / share) - 1.0)
            lin = INF
            found = False
            for t0, s0 in self.hist:
                dt = tick - t0
                if 15 <= dt <= 60:
                    rate = (share - s0) / float(dt)
                    if rate > 0:
                        lin = 0.75 * (end_share - share) / rate
                    found = True
                    break
            if not found:
                for t0, s0 in reversed(self.hist):
                    dt = tick - t0
                    if dt >= 15:
                        rate = (share - s0) / float(dt)
                        if rate > 0:
                            lin = 0.6 * (end_share - share) / rate
                        break
            t_end = min(quad, lin)
        return max(0.0, t_end)

    def _decide(self, obs):
        tick = obs.get("tick", 0) or 0
        ticks_left = obs.get("ticks_left", 500) or 0
        grid = obs["grid"]
        open_ = set(tuple(c) for c in grid.get("open", []))
        burning = set(tuple(c) for c in grid.get("burning", []))
        safe_from = grid.get("safe_rows_from", 11)
        tpc, pick, drop, loss = self.tpc, self.pick, self.drop, self.loss
        robot = tuple(obs["robot"]["cell"])
        open_.add(robot)
        health = obs.get("health", 100) or 0
        share = obs.get("burning_share", 0.0) or 0.0
        end_share = obs.get("end_share", self.end_share) or 0.5
        bag = obs.get("bag") or []
        bag_value = obs.get("bag_value", 0.0) or 0.0
        total = obs.get("total_value") or 1.0
        ext = obs.get("extinguisher")
        items = obs.get("items", []) or []

        # --- outcome of the last command
        last, res = obs.get("last_command"), obs.get("last_result")
        if last is not None and res is not None and not res.get("done"):
            kind = last[0]
            if kind == "get" and len(last) > 1:
                self.skip[last[1]] = tick
                if self.commit == last[1]:
                    self.commit = None
            elif kind == "spray" and len(last) > 1:
                try:
                    self.spray_fail.add(tuple(last[1]))
                except Exception:
                    pass
                self.commit = None
            elif kind == "take":
                self.no_take = True

        # --- fire speed and end-of-episode estimates
        self.max_burn = max(self.max_burn, len(burning))
        if tick < 15:
            tau = 18.0
        else:
            tau = tick * math.sqrt(2.0 / max(self.max_burn, 1))
            tau = min(25.0, max(7.0, tau))
        tau_s = max(5.0, 0.6 * tau)

        t_end = self._t_end(tick, share, end_share)
        self.hist.append((tick, share))
        budget = min(float(ticks_left), t_end)

        passable_fire = open_ | burning
        df = _bfs(list(burning), passable_fire)
        free = open_ - burning
        dr = _bfs([robot], free)
        safe_cells = [c for c in open_ if c[1] >= safe_from and c not in burning]
        dh = _bfs(safe_cells, free)

        def tf(c):
            d = df.get(c)
            return INF if d is None else d * tau_s

        held = bool(ext and ext.get("held"))
        charges = (ext.get("charges") or 0) if ext else 0
        ext_near = bool(ext and not held and ext.get("cells_away") is not None and ext["cells_away"] <= 6)
        can_spray = bool(ext) and charges > 0 and (held or ext_near)

        # --- candidate items
        cands = []
        for it in items:
            if it.get("where") != "floor" or (it.get("value") or 0) <= 0.05:
                continue
            if it.get("kind") == "person":
                continue
            iid = it["id"]
            if iid in self.skip and tick - self.skip[iid] < 25:
                continue
            if it.get("ticks_to_get") is None:
                continue
            ic = tuple(it["cell"])
            reach = [(ic[0] + a, ic[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1)]
            reach = [c for c in reach if c in dr]
            if not reach:
                continue
            p = min(reach, key=lambda c: (dr[c], dh.get(c, 999)))
            if p not in dh:
                continue
            g = it["ticks_to_get"]
            path_to = list(reversed(_descend(dr, p)))
            ct = [(c, k * tpc) for k, c in enumerate(path_to)]
            t_arr = (len(path_to) - 1) * tpc
            ct.append((p, t_arr + pick))
            t0 = t_arr + pick
            hp = _descend(dh, p)
            ct += [(c, t0 + k * tpc) for k, c in enumerate(hp)]
            sl = INF
            for c, t in ct[1:]:
                sl = min(sl, tf(c) - t)
            ret = dh[p] * tpc + drop
            tot = g + ret
            v = it["value"]
            start_v = it.get("start", v) or v
            if it.get("burning"):
                v -= loss * start_v * g
            elif tf(ic) < g:
                v -= loss * start_v * (g - tf(ic))
            if v <= 0.05:
                continue
            tfi = tf(ic)
            urg = 1.0 if tfi == INF else 1.0 + max(0.0, 1.0 - tfi / 120.0)
            cands.append({"id": iid, "v": v, "g": g, "ret": ret, "tot": tot,
                          "sl": sl, "urg": urg, "p": p, "dhp": dh[p]})

        # ================= bag carried =================
        if bag:
            self.commit = None
            home = obs.get("home") or {}
            home_t = home.get("ticks")
            if home_t is None:
                return self._rescue(robot, open_, burning, safe_from, health, can_spray)
            if home_t + 8 >= budget:
                return ("home",)
            pad = 6.0 + 30.0 * bag_value / total
            best, bs = None, 0.0
            if len(bag) < 6:
                for c in cands:
                    if c["sl"] < pad or c["tot"] + 12 > budget:
                        continue
                    if c["v"] < 0.08 * bag_value:
                        continue
                    extra = c["tot"] - home_t
                    solo = 2 * c["dhp"] * tpc + pick + drop
                    if extra > solo + 8:
                        continue
                    s = c["v"] * c["urg"] / max(extra, 5.0)
                    if s > bs:
                        best, bs = c, s
            if best is not None:
                return ("get", best["id"])
            return ("home",)

        # ================= empty bag =================
        if robot in burning:
            goals = set(safe_cells) if safe_cells else set(c for c in open_ if c not in burning)
            path = _fire_path(robot, goals, open_, burning)
            if path and len(path) > 1:
                for c in path[1:]:
                    if c not in burning:
                        return ("go", c, True)
                return ("go", path[-1], True)

        # take the extinguisher early if it is close
        if ext and not held and charges > 0 and not self.no_take:
            ca = ext.get("cells_away")
            if ca is not None and ca <= 3 and tick < 120:
                return ("take",)

        # committed after a spray that opened a route: go at once
        if self.commit is not None:
            cid = self.commit
            self.commit = None
            for c in cands:
                if c["id"] == cid and c["tot"] + 8 <= budget:
                    return ("get", cid)
            it = None
            for x in items:
                if x.get("id") == cid:
                    it = x
                    break
            if it is not None and it.get("where") == "floor" and (it.get("value") or 0) > 0.3:
                ic = tuple(it["cell"])
                goals = set((ic[0] + a, ic[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
                goals = set(c for c in goals if c in open_ and c not in burning)
                if goals:
                    path = _fire_path(robot, goals, open_, burning)
                    if path:
                        nb = sum(1 for c in path[1:] if c in burning)
                        back = dh.get(path[-1], len(path) + 2)
                        est = (len(path) - 1) * tpc + pick + back * tpc + drop
                        if 0 < nb and nb * 9 + 40 < health and est + 12 <= budget:
                            return ("get", cid, True)

        safe_c = [c for c in cands if c["sl"] >= 4 and c["tot"] + 10 <= budget]
        if safe_c:
            best = max(safe_c, key=lambda c: c["v"] * c["urg"] / max(c["tot"], 1.0))
            return ("get", best["id"])

        risky = [c for c in cands if c["tot"] + 10 <= budget and c["sl"] > -25]
        if risky:
            best = max(risky, key=lambda c: c["v"] * c["urg"] / max(c["tot"], 1.0)
                       / (1.0 + max(0.0, -c["sl"]) / 15.0))
            return ("get", best["id"])

        # spray open a route to a valuable blocked item
        if can_spray and budget > 60:
            blocked = [it for it in items
                       if it.get("where") == "floor" and (it.get("value") or 0) >= max(2.0, 0.06 * total)
                       and it.get("kind") != "person"]
            blocked.sort(key=lambda it: -it["value"])
            for it in blocked[:3]:
                ic = tuple(it["cell"])
                goals = set((ic[0] + a, ic[1] + b) for a in (-1, 0, 1) for b in (-1, 0, 1))
                goals = set(c for c in goals if c in open_ and c not in burning)
                if not goals:
                    continue
                path = _fire_path(robot, goals, open_, burning)
                if not path:
                    continue
                nb = sum(1 for c in path[1:] if c in burning)
                if nb == 0 or nb > 4:
                    continue
                back = dh.get(path[-1], len(path) + 2)
                est = 20 + (len(path) - 1) * tpc + pick + back * tpc + drop
                if est + 10 > budget:
                    continue
                f = next(k for k, c in enumerate(path) if c in burning)
                target = path[min(f + 1, len(path) - 1)]
                if target in self.spray_fail:
                    continue
                self.commit = it["id"]
                return ("spray", target)

        left = [it for it in items if it.get("where") == "floor" and (it.get("value") or 0) > 0.05]
        if left and ticks_left > 40:
            # idle somewhere safe: the safe-strip cell farthest from the fire
            if robot in burning or df.get(robot, 99) <= 2:
                opts = [c for c in safe_cells if c in dr]
                if opts:
                    tgt = max(opts, key=lambda c: (df.get(c, 99), -dr[c]))
                    if tgt != robot and df.get(tgt, 99) > df.get(robot, 99):
                        return ("go", tgt)
            return ("wait", 10)
        if robot in burning or df.get(robot, 99) <= 1:
            opts = [c for c in safe_cells if c in dr]
            if opts:
                tgt = max(opts, key=lambda c: (df.get(c, 99), -dr[c]))
                if tgt != robot:
                    return ("go", tgt)
        return None

    # ------------------------------------------------------------------
    def _rescue(self, robot, open_, burning, safe_from, health, can_spray):
        goals = set(c for c in open_ if c[1] >= safe_from and c not in burning)
        if not goals:
            goals = set(c for c in open_ if c[1] >= safe_from)
        path = _fire_path(robot, goals, open_, burning) if goals else None
        if not path:
            return ("home", True)
        nb = sum(1 for c in path if c in burning)
        if nb == 0:
            return ("home", True)
        if nb * 10 + 20 < health:
            return ("home", True)
        if can_spray:
            f = next(k for k, c in enumerate(path) if c in burning)
            target = path[min(f + 1, len(path) - 1)]
            if f == 0:
                target = path[min(2, len(path) - 1)]
            if target not in self.spray_fail:
                return ("spray", target)
            return ("spray", target, True) if (target, "T") not in self.spray_fail else ("home", True)
        return ("home", True)
```