The task says "lockdown", but the API never defines that name, so I am guessing. I treat it as the alarm and closing door of sections 6 and 8, and the program also handles glass, people, flood and wind if they appear.

What the recorded games and the planner's disagreements show:
- **Near items first loses value.** The previous program grabbed items near the safe strip first (rooms 120, 123, 124, 129). The planner instead fetches items beyond the partition or near the fire first, because those are lost soon. Items near home can wait.
- **Banking timing was wrong both ways.** It banked too early with small bags (rooms 126, 128). It also kept detouring for small items when the planner would have banked and gone back across (rooms 120, 123).
- **Fixed scores can't weigh time.** Neither score rule could weigh deadlines: when the fire reaches an item, when the way home closes, when the door shuts.

What the new program does:
- **Short look-ahead.** It simulates each first command and each pair of commands, then finishes with a greedy rule.
- **Simple timing model.** The fire's arrival at each cell is estimated from its distance to the fire times a measured spread speed. The wind is included, and wet floor counts as unburnable. Each plan is tested at that speed and at a faster one.
- **What a plan must respect.** It banks only what reaches the strip before the episode ends. A plan is dropped if a pick would leave the route home too close to the fire.
- **Door safety.** The next command is chosen assuming the worst case: the door could shut `warning` ticks from now (or at `earliest`). Any position beyond the door must allow getting back in time. With effect "end", the bag must be banked by then.
- **Other tasks.** Routes over glass are used when health allows. People are fetched only with an empty bag, then taken straight home.
- **Fallbacks.** Crossing fire is the last resort, with stricter health limits. The robot leaves the far side once the alarm sounds. Repeated failed commands cannot loop forever.

```python
import heapq
from collections import deque

NB4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
NB9 = tuple((a, b) for a in (-1, 0, 1) for b in (-1, 0, 1))
INF = 10 ** 9


def _num(x, default):
    try:
        if x is None:
            return default
        return float(x)
    except Exception:
        return default


def _bfs(sources, passable):
    d = {}
    dq = deque()
    for c in sources:
        if c in passable and c not in d:
            d[c] = 0
            dq.append(c)
    while dq:
        c = dq.popleft()
        nd = d[c] + 1
        for di, dj in NB4:
            n = (c[0] + di, c[1] + dj)
            if n in passable and n not in d:
                d[n] = nd
                dq.append(n)
    return d


class Policy:
    def __init__(self, rules):
        rules = rules if isinstance(rules, dict) else {}
        costs = rules.get("costs") or {}
        self.walk = _num(costs.get("ticks_per_cell"), 4.0) or 4.0
        self.pick_t = _num(costs.get("pick_ticks"), 10.0)
        self.drop_t = _num(costs.get("drop_ticks"), 5.0)
        self.hloss = _num(costs.get("health_loss_per_tick"), 2.0) or 2.0
        self.iloss = _num(costs.get("item_loss_per_tick"), 0.02)
        self.end_share = _num(rules.get("end_share"), 0.5) or 0.5
        self.fire_hist = []
        self.share_hist = []
        self.skip = set()
        self.home_bad = set()
        self.fails = 0

    def decide(self, obs):
        try:
            return self._decide(obs)
        except Exception:
            try:
                if obs.get("bag") and self.fails < 6:
                    return ("home",)
            except Exception:
                pass
            return None

    # ------------------------------------------------------------------
    def _home_cmd(self, obs, glass):
        home = obs.get("home") or {}
        opts = []
        if home.get("ticks") is not None:
            opts.append(())
        if glass is not None and glass.get("home_over_glass") is not None:
            opts.append(("glass",))
        opts.append((True,))
        if glass is not None:
            opts.append((True, "glass"))
        for o in opts:
            if o not in self.home_bad:
                return ("home",) + o
        return None

    def _fire_dist(self, floor_all, burning, wet, wind):
        vec, s, turned = None, 1.0, True
        if isinstance(wind, dict):
            vec = wind.get("vector")
            s = _num(wind.get("strength"), 1.0) or 1.0
            turned = bool(wind.get("turned"))
        dist = {}
        h = []
        for c in burning:
            dist[c] = 0.0
            h.append((0.0, c))
        heapq.heapify(h)
        while h:
            d, c = heapq.heappop(h)
            if d > dist.get(c, 1e9):
                continue
            for di, dj in NB4:
                n = (c[0] + di, c[1] + dj)
                if n not in floor_all or n in wet:
                    continue
                w = 1.0
                if vec and s > 1.0:
                    dot = di * vec[0] + dj * vec[1]
                    if dot > 0:
                        w = 1.0 / s
                    elif dot < 0:
                        w = s if turned else 1.0
                nd = d + w
                if nd < dist.get(n, 1e9):
                    dist[n] = nd
                    heapq.heappush(h, (nd, n))
        return dist

    # ------------------------------------------------------------------
    def _decide(self, obs):
        tick = _num(obs.get("tick"), 0.0)
        last = obs.get("last_command")
        res = obs.get("last_result")
        failed = bool(last) and isinstance(res, dict) and not res.get("done", True)
        self.fails = self.fails + 1 if failed else 0
        bag = list(obs.get("bag") or [])
        if not bag:
            self.home_bad = set()
        if failed and last:
            head = last[0]
            rest = tuple(last[1:])
            if head == "get" and rest:
                try:
                    self.skip.add((rest[0], tuple(rest[1:])))
                except Exception:
                    pass
            elif head == "home":
                self.home_bad.add(rest)
        if self.fails >= 6:
            return ("wait", 5) if bag else None

        walk, pick, drop = self.walk, self.pick_t, self.drop_t
        grid = obs.get("grid") or {}
        burning = set(tuple(c) for c in grid.get("burning") or [])
        open_cells = set(tuple(c) for c in grid.get("open") or [])
        floor_all = open_cells | burning
        safe_from = int(_num(grid.get("safe_rows_from"), 11))
        G = open_cells - burning
        robot = obs.get("robot") or {}
        rc = tuple(robot.get("cell") or (0, 0))
        health = _num(obs.get("health"), 100.0)
        bag_value = _num(obs.get("bag_value"), 0.0)
        items = obs.get("items") or []
        byid = {it.get("id"): it for it in items}
        total = max(_num(obs.get("total_value"), 1.0), 1e-6)
        home = obs.get("home") or {}
        rh = home.get("ticks")
        rh = None if rh is None else _num(rh, None)

        glass = obs.get("glass") if isinstance(obs.get("glass"), dict) else None
        gdmg = _num(glass.get("damage"), 0.0) if glass else 0.0
        people = obs.get("people") if isinstance(obs.get("people"), dict) else None
        pslow = _num(people.get("slow"), 2.0) if people else 1.0
        help_t = _num(people.get("help_up_ticks"), pick) if people else pick
        ploss = _num(people.get("loss_per_tick_in_fire"), self.iloss) if people else self.iloss
        carrying_person = False
        if people and people.get("with_robot"):
            carrying_person = True
        for b in bag:
            if (byid.get(b) or {}).get("kind") == "person":
                carrying_person = True
        if carrying_person:
            return self._home_cmd(obs, glass) or ("home",)

        flood = obs.get("flood") if isinstance(obs.get("flood"), dict) else None
        wet = set(tuple(c) for c in (flood.get("wet") or [])) if flood else set()
        wind = obs.get("wind") if isinstance(obs.get("wind"), dict) else None

        # ---- fire speed (ticks per cell of front advance) ----
        n = len(burning)
        self.fire_hist.append((tick, n))
        fs = 11.0
        past = [h for h in self.fire_hist if h[0] <= tick - 30]
        if past:
            t0, n0 = past[-1]
            r1, r0 = (n / 2.0) ** 0.5, (n0 / 2.0) ** 0.5
            if r1 > r0 + 0.2 and tick > t0:
                fs = (tick - t0) / (r1 - r0)
        fs = min(18.0, max(6.0, fs))

        # ---- estimated end of episode ----
        share = _num(obs.get("burning_share"), 0.0)
        end_share = _num(obs.get("end_share"), self.end_share)
        self.share_hist.append((tick, share))
        t_end = tick + _num(obs.get("ticks_left"), 500.0 - tick)
        old = [h for h in self.share_hist if tick - 60 <= h[0] <= tick - 20]
        if old:
            t0, s0 = old[0]
            if share > s0 and tick > t0:
                rate = (share - s0) / (tick - t0)
                if rate > 1e-7:
                    t_end = min(t_end, tick + (end_share - share) / rate)

        fd = self._fire_dist(floor_all, burning, wet, wind)

        # ---- alarm / lockdown ----
        alarm = obs.get("alarm")
        if not isinstance(alarm, dict):
            alarm = obs.get("lockdown") if isinstance(obs.get("lockdown"), dict) else None
        alarm_active, effect_end = False, False
        Dmin = Dest = None
        far_row = 5
        if alarm:
            dcs = alarm.get("door_cells") or []
            try:
                far_row = int(min(c[1] for c in dcs)) if dcs else 5
            except Exception:
                far_row = 5
            effect_end = alarm.get("effect") == "end"
            if alarm.get("door_open", True) and not alarm.get("passed", False):
                alarm_active = True
                if alarm.get("on") and alarm.get("deadline") is not None:
                    Dmin = Dest = _num(alarm.get("deadline"), tick)
                else:
                    e = _num(alarm.get("earliest"), tick)
                    l = _num(alarm.get("latest"), e)
                    w = _num(alarm.get("warning"), 0.0)
                    lo = max(e, tick + w + 1)
                    Dmin = lo
                    Dest = max(lo, e + 0.35 * (l - e))

        dhome = _bfs([c for c in G if c[1] >= safe_from], G)
        dnear = _bfs([c for c in G if c[1] > far_row], G) if alarm_active else {}

        # maximin distance to fire along the best route home
        S = {}
        heap = []
        for c in G:
            if c[1] >= safe_from:
                v = fd.get(c, 99.0)
                S[c] = v
                heap.append((-v, c))
        heapq.heapify(heap)
        while heap:
            nv, c = heapq.heappop(heap)
            v = -nv
            if S.get(c, -1) > v:
                continue
            for di, dj in NB4:
                nn = (c[0] + di, c[1] + dj)
                if nn in G:
                    cv = min(v, fd.get(nn, 99.0))
                    if cv > S.get(nn, -1):
                        S[nn] = cv
                        heapq.heappush(heap, (-cv, nn))

        if bag and (robot.get("in_fire") or health < 35):
            return self._home_cmd(obs, glass) or ("home",)

        # ---- candidates ----
        cands = []
        for it in items:
            if it.get("where") != "floor":
                continue
            val = _num(it.get("value"), 0.0)
            if val <= 0.05:
                continue
            k = it.get("id")
            isp = (it.get("kind") or "item") == "person"
            try:
                c = tuple(it.get("cell"))
            except Exception:
                continue
            R = [(c[0] + a, c[1] + b) for a, b in NB9 if (c[0] + a, c[1] + b) in G]
            if not R:
                continue
            hsl = [dhome[r] for r in R if r in dhome]
            if not hsl:
                continue
            first, mode = None, ()
            tg = it.get("ticks_to_get")
            if tg is not None and (k, ()) not in self.skip:
                first = _num(tg, None)
            elif glass is not None and isinstance(it.get("over_glass"), dict) \
                    and (k, ("glass",)) not in self.skip:
                og = it["over_glass"]
                ca = og.get("cells_away")
                pcs = _num(og.get("pieces"), 0.0)
                if ca is not None and health - pcs * gdmg >= 45:
                    first = _num(ca, 0.0) * walk + pick
                    mode = ("glass",)
            pos = c if c in G else max(R, key=lambda r: fd.get(r, 99.0))
            wr = 0.0
            if it.get("in_water") and flood:
                wr = _num(flood.get("item_loss_per_tick"), 0.0)
            ex = 0
            if alarm_active:
                ex = min(dnear.get(r, INF) for r in R)
            cands.append({
                "id": k, "person": isp, "val": val,
                "start": _num(it.get("start"), val) or val,
                "burning": bool(it.get("burning")), "R": R, "pos": pos,
                "fr": max(fd.get(r, 99.0) for r in R), "fc": fd.get(c, 99.0),
                "hs": min(hsl), "S": max(S.get(r, 0.0) for r in R), "ex": ex,
                "first": first, "mode": mode, "wr": wr,
                "pk": help_t if isp else pick,
                "loss": ploss if isp else self.iloss, "cell": c,
            })
        nc = len(cands)

        r_S = S.get(rc, 0.0)
        r_ex = dnear.get(rc, INF) if alarm_active else 0
        dkc = {}

        def dk(k):
            d = dkc.get(k)
            if d is None:
                d = _bfs(cands[k]["R"], G)
                dkc[k] = d
            return d

        def travel(pos, k):
            cd = cands[k]
            if pos is None:
                return cd["first"]
            extra = cd["pk"]
            if pos == -1:
                return cd["hs"] * walk + extra
            st = dk(k).get(cands[pos]["pos"])
            if st is None:
                return None
            return st * walk + extra

        def home_time(p, person):
            if p is None:
                return rh
            if p == -1:
                return None
            return cands[p]["hs"] * walk * (pslow if person else 1.0) + drop

        def S_of(p):
            if p is None:
                return r_S
            if p == -1:
                return 99.0
            return cands[p]["S"]

        def ex_of(p):
            if not alarm_active or p == -1:
                return 0
            if p is None:
                return r_ex
            return cands[p]["ex"]

        def safe_after(p, t, first, frac, person, strict, fsc):
            h = home_time(p, person)
            if h is None:
                return False
            lead = t - tick
            mg = (4.0 + 0.12 * lead + 10.0 * frac) if strict else 2.0
            if t + h > t_end - mg:
                return False
            if strict and t + h - drop > tick + S_of(p) * fsc - mg:
                return False
            if alarm_active:
                D = Dmin if first else Dest
                if effect_end:
                    if t + h > D - (3.0 + (0.05 * lead if strict else 0.0)):
                        return False
                else:
                    e = ex_of(p)
                    if e >= INF:
                        return False
                    if e > 0 and t + e * walk * (pslow if person else 1.0) > D - 5.0:
                        return False
            return True

        def val_at(cd, tp, fsc):
            v = cd["val"]
            rate = cd["start"] * cd["loss"]
            if cd["burning"]:
                v -= rate * (tp - tick)
            else:
                tc = tick + cd["fc"] * fsc
                if tp > tc:
                    v -= rate * (tp - tc)
            if cd["wr"]:
                v -= cd["start"] * cd["wr"] * (tp - tick)
            return v

        def try_item(st, k, fsc):
            pos, t, bagv, banked, person, mask, first = st
            if (mask >> k) & 1 or person:
                return None, 0.0
            cd = cands[k]
            isp = cd["person"]
            if isp and bagv > 0:
                return None, 0.0
            tt = travel(pos, k)
            if tt is None:
                return None, 0.0
            arr = max(t, t + tt - cd["pk"])
            lead = arr - tick
            tr = tick + cd["fr"] * fsc
            if arr > tr - (2.0 + 0.08 * lead):
                return None, 0.0
            v = val_at(cd, arr, fsc)
            if v <= 0.05:
                return None, 0.0
            tp = t + tt
            if not safe_after(k, tp, first, (bagv + v) / total, isp, True, fsc):
                return None, 0.0
            slack = max(0.0, tr - arr)
            sc = v / (tt + 8.0) * (1.0 + 20.0 / (slack + 20.0))
            return (k, tp, bagv + v, banked, isp, mask | (1 << k), False), sc

        def try_home(st, fsc):
            pos, t, bagv, banked, person, mask, first = st
            if (bagv <= 0 and not person) or pos == -1:
                return None
            h = home_time(pos, person)
            if h is None or not safe_after(pos, t, first, 0.0, person, False, fsc):
                return None
            return (-1, t + h, 0.0, banked + bagv, False, mask, False)

        def rollout(prefix, fsc):
            st = (None, float(tick), bag_value, 0.0, False, 0, True)
            for a in prefix:
                if a == "H":
                    nst = try_home(st, fsc)
                else:
                    nst, _ = try_item(st, a, fsc)
                if nst is None:
                    return None
                st = nst
            for _ in range(30):
                best, bs = None, -1.0
                for k in range(nc):
                    nst, sc = try_item(st, k, fsc)
                    if nst is not None and sc > bs:
                        best, bs = nst, sc
                if best is None:
                    if st[2] > 0 or st[4]:
                        h = try_home(st, fsc)
                        if h is None:
                            break
                        st = h
                        continue
                    break
                st = best
            return st[3] - 2e-5 * (st[1] - tick)

        scen = (fs, fs * 0.7)

        def evalp(prefix):
            tot = 0.0
            for i, f in enumerate(scen):
                r = rollout(prefix, f)
                if r is None:
                    if i == 0:
                        return None
                    r = 0.0
                tot += r
            return tot / len(scen)

        firsts = [k for k in range(nc) if cands[k]["first"] is not None]
        if bag_value > 0 or bag:
            firsts.append("H")
        scored = []
        for a in firsts:
            v = evalp([a])
            if v is not None:
                scored.append([v, a])
        scored.sort(key=lambda x: -x[0])
        seconds = list(range(nc)) + ["H"]
        for entry in scored[:5]:
            a = entry[1]
            for b in seconds:
                if b == a:
                    continue
                v = evalp([a, b])
                if v is not None and v > entry[0]:
                    entry[0] = v
        best = max(scored, key=lambda x: x[0]) if scored else None

        if best is not None and (best[0] > 1e-3 or bag):
            a = best[1]
            if a == "H":
                return self._home_cmd(obs, glass) or ("home",)
            cd = cands[a]
            return ("get", cd["id"]) + tuple(cd["mode"])

        # ---------------- fallbacks ----------------
        if bag:
            return self._home_cmd(obs, glass)

        cmd = self._through_fire(obs, cands, floor_all, burning, rc, health,
                                 t_end, tick, alarm_active, effect_end, Dmin, far_row, safe_from)
        if cmd is not None:
            return cmd

        if alarm_active and r_ex > 0 and r_ex < INF:
            d = _bfs([rc], G)
            near = [c for c in d if c[1] > far_row]
            if near:
                tgt = min(near, key=lambda c: (d[c], -c[1]))
                return ("go", tgt)
        return None

    # ------------------------------------------------------------------
    def _through_fire(self, obs, cands, floor_all, burning, rc, health, t_end,
                      tick, alarm_active, effect_end, Dmin, far_row, safe_from):
        if health < 60:
            return None

        def fdij(sources):
            dist = {}
            h = []
            for c in sources:
                if c not in floor_all:
                    continue
                cost = (1 if c in burning else 0, 0)
                if c not in dist or cost < dist[c]:
                    dist[c] = cost
                    h.append((cost, c))
            heapq.heapify(h)
            while h:
                cost, c = heapq.heappop(h)
                if dist.get(c) != cost:
                    continue
                for di, dj in NB4:
                    nn = (c[0] + di, c[1] + dj)
                    if nn in floor_all:
                        nc_ = (cost[0] + (1 if nn in burning else 0), cost[1] + 1)
                        if nn not in dist or nc_ < dist[nn]:
                            dist[nn] = nc_
                            heapq.heappush(h, (nc_, nn))
            return dist

        items = obs.get("items") or []
        targets = []
        for it in items:
            if it.get("where") != "floor" or (it.get("kind") or "item") == "person":
                continue
            k = it.get("id")
            if (k, (True,)) in self.skip:
                continue
            if it.get("ticks_to_get") is not None and (k, ()) not in self.skip:
                continue
            val = _num(it.get("value"), 0.0)
            if val < 1.5:
                continue
            targets.append(it)
        if not targets:
            return None
        from_robot = fdij([rc])
        to_safe = fdij([c for c in floor_all if c[1] >= safe_from])
        best, bs = None, None
        for it in targets:
            c = tuple(it.get("cell"))
            R = [(c[0] + a, c[1] + b) for a, b in NB9 if (c[0] + a, c[1] + b) in floor_all]
            go = [from_robot[r] for r in R if r in from_robot]
            back = [to_safe[r] for r in R if r in to_safe]
            if not go or not back:
                continue
            g, b = min(go), min(back)
            fires = g[0] + 1.5 * b[0] + 1.0
            cost = fires * self.walk * self.hloss
            if health - cost < 30:
                continue
            t_need = (g[1] + b[1]) * self.walk + self.pick_t + self.drop_t
            if tick + t_need + 30 > t_end:
                continue
            if alarm_active and Dmin is not None:
                if effect_end or c[1] < far_row:
                    if tick + t_need + 20 > Dmin:
                        continue
            val = _num(it.get("value"), 0.0)
            if it.get("burning"):
                val -= _num(it.get("start"), val) * self.iloss * g[1] * self.walk
            if val < 1.5:
                continue
            sc = val / (t_need + 5.0 + cost)
            if bs is None or sc > bs:
                best, bs = it.get("id"), sc
        if best is None:
            return None
        return ("get", best, True)
```