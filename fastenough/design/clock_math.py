"""Check the maths of the timed-items clock rule (written at the top of fastenough/tasks/fire/timed.py) by drawing many clocks.

No simulator, no rooms; about 10 seconds. Run: python -m fastenough.design.clock_math

Rule: a phase has W ticks of work. Stage j is the next (1-g) share of the work left: work W(1-g)g^j.
Log-slowness x_j is an AR(1) chain with stationary sd `sigma`, correlation rho per stage, clipped at +-xmax.
Stage j lasts W(1-g)g^j * exp(x_j) ticks. The shown range is the central `cover` interval of the time left,
from a log-normal fit (Fenton-Wilkinson) to the weighted sum of future stages, given the current x.
"""
import dataclasses
import math

import numpy as np

from fastenough.tasks.fire.timed import ClockRules, chain, fit, stages


def study(name, W, g, sigma, corr_len, xmax, cover=0.8, n=200_000, seed=0):
    rng = np.random.default_rng(seed)
    z = {0.8: 1.2816, 0.9: 1.6449}[cover]  # the spec's table: z and shift as first proposed, before calibrate()
    rules = ClockRules(gamma=g, memory=max(corr_len, 1e-9), sigma=sigma, limit=math.exp(xmax), cover=cover, z=z, shift=0.0)
    rho, (work, _) = rules.rho, stages((W,), g)
    J = len(work) - 1  # stages until less than one tick of work is left; the last crumb is one more
    x = chain(rng.normal(size=(n, J + 1)), rules)
    dur = work * np.exp(x)
    T = dur.sum(axis=1)
    print(f"\n== {name}: W={W} g={g} sigma={sigma} corr_len={corr_len:.2f} (rho per stage {rho:.3f}) xmax={xmax:.2f} stages={J}")
    q = np.quantile(T / W, [0.001, 0.1, 0.5, 0.9, 0.999])
    print(f"   total time / W: min {T.min()/W:.2f}  0.1% {q[0]:.2f}  10% {q[1]:.2f}  median {q[2]:.2f}  90% {q[3]:.2f}  99.9% {q[4]:.2f}  max {T.max()/W:.2f}  sd of log {np.log(T).std():.3f}")
    print(f"   hard limits by the clip: {math.exp(-xmax):.2f} to {math.exp(xmax):.2f}")
    print("   at the start of stage j (x_j known):  work left | median left | shown range (as share of work left) | hi/lo | truth inside | below | above | share of log-variance explained by x_j")
    for j in sorted({0, J // 8, J // 4, J // 2, (3 * J) // 4, J - 3}):
        left = dur[:, j:].sum(axis=1)  # true time left at the start of stage j
        known = dur[:, j]  # this stage's own time is known once x_j is seen
        mu, s = fit(x[:, j], work[j + 1:], rules)
        lo, hi = known + np.exp(mu - z * s), known + np.exp(mu + z * s)
        wl = work[j:].sum()
        inside = ((left >= lo) & (left <= hi)).mean()
        r2 = np.corrcoef(x[:, j], np.log(left))[0, 1] ** 2
        print(f"     j={j:3d}  {wl:8.1f} | {np.median(left):8.1f} | {np.median(lo)/wl:.2f} to {np.median(hi)/wl:.2f} | {np.median(hi/lo):.2f} | {inside:.3f} | {(left<lo).mean():.3f} | {(left>hi).mean():.3f} | {r2:.2f}")
    return T


def calibrate(lengths=(120, 40, 20), n=100_000, seed=0, every=6, rules=ClockRules()):
    """Find `shift`, so that the median phase lasts its nominal time, and `z`, so that the truth is inside the shown
    range a share `cover` of the looks. A look: from the start of a stage to the end of its own or a later phase.
    The values printed here are the defaults of ClockRules; fastenough/tasks/fire/tests/test_timed_clock.py holds them to it."""
    work, phase_of = stages(lengths, rules.gamma)
    eps = np.random.default_rng(seed).normal(size=(n, len(work)))
    first, low, high = phase_of == 0, -0.5, 0.5
    for _ in range(30):  # the median time of a phase grows with shift: halve the bracket
        rules = dataclasses.replace(rules, shift=(low + high) / 2)
        ratio = np.median((work[first] * np.exp(chain(eps[:, first], rules))).sum(axis=1)) / lengths[0]
        low, high = (rules.shift, high) if ratio < 1 else (low, rules.shift)
    rules = dataclasses.replace(rules, shift=round(rules.shift, 4))
    dur = work * np.exp(chain(eps, rules))
    looks = []  # (phase, stage, how far the truth is from the fitted centre, in fitted standard deviations)
    for p in range(len(lengths)):
        last = int(np.flatnonzero(phase_of == p)[-1])
        for j in range(0, last, every):
            mu, s = fit(np.log(dur[:, j] / work[j]), work[j + 1 : last + 1], rules)
            looks.append((p, j, (np.log(dur[:, j + 1 : last + 1].sum(axis=1)) - mu) / s))
    z = round(float(np.quantile(np.abs(np.concatenate([q for _, _, q in looks])), rules.cover)), 4)
    inside = [float((np.abs(q) <= z).mean()) for _, _, q in looks]
    print(f"\n== calibrate: phases {lengths}, {n} clocks, {len(looks)} looks: shift = {rules.shift}, z = {z}")
    print(f"   median phase time / nominal: " + ", ".join(
        f"{np.median(dur[:, phase_of == p].sum(axis=1)) / w:.3f}" for p, w in enumerate(lengths)))
    print(f"   truth inside the range, over the looks: least {min(inside):.3f}, mean {np.mean(inside):.3f}, most {max(inside):.3f}")
    for (p, j, q), share in zip(looks, inside):
        print(f"     to the end of phase {p}, from stage {j:3d}: inside {share:.3f}, below {(q < -z).mean():.3f}, above {(q > z).mean():.3f}")
    return rules.shift, z


if __name__ == "__main__":
    calibrate()
    W = 200
    study("proposed: 10 % stages, memory of one halving", W, 0.9, 0.55, math.log(2), math.log(2.8))
    study("the owner's rule: one draw per halving, no memory", W, 0.5, 0.55, 0.0, math.log(2.8))
    study("batch-like: 10 % stages, long memory", W, 0.9, 0.55, 8.0, math.log(2.8))
    # fresh noise every tick, for contrast: rate uniform in [0.8, 1.2] per tick
    rng = np.random.default_rng(1)
    n = 100_000
    prog = rng.uniform(0.8, 1.2, size=(n, 200)).cumsum(axis=1)
    T = (prog < 100).sum(axis=1) + 1
    print(f"\n== fresh noise every tick, 100 ticks of work, rate in 0.8..1.2: hard range {100/1.2:.0f} to {100/0.8:.0f}; "
          f"truth 1% {np.quantile(T, 0.01):.0f}, median {np.median(T):.0f}, 99% {np.quantile(T, 0.99):.0f}")
