"""Check the maths of the timed-items clock rule (llm_notes/TIMED_ITEMS_SPEC.md) by drawing many clocks.

No simulator, no rooms; about 10 seconds. Run: python -m fastenough.design.clock_math

Rule: a phase has W ticks of work. Stage j is the next (1-g) share of the work left: work W(1-g)g^j.
Log-slowness x_j is an AR(1) chain with stationary sd `sigma`, correlation rho per stage, clipped at +-xmax.
Stage j lasts W(1-g)g^j * exp(x_j) ticks. The shown range is the central `cover` interval of the time left,
from a log-normal fit (Fenton-Wilkinson) to the weighted sum of future stages, given the current x.
"""
import math
import sys

import numpy as np


def chain(n_clocks, n_stages, sigma, rho, xmax, rng):
    x = np.empty((n_clocks, n_stages))
    x[:, 0] = np.clip(rng.normal(0, sigma, n_clocks), -xmax, xmax)
    for j in range(1, n_stages):
        x[:, j] = np.clip(rho * x[:, j - 1] + sigma * math.sqrt(1 - rho**2) * rng.normal(size=n_clocks), -xmax, xmax)
    return x


def fit(xj, weights, sigma, rho):
    """Log-normal fit to sum_m weights[m] * exp(x_{j+1+m}) given x_j (no clipping in the formula)."""
    m = np.arange(1, len(weights) + 1)
    mean_x = np.outer(xj, rho**m)  # E[x_{j+m} | x_j]
    var_x = sigma**2 * (1 - rho ** (2 * m))
    mu = np.exp(mean_x + var_x / 2)  # E[exp(x)]
    cov_x = sigma**2 * (rho ** np.abs(m[:, None] - m[None, :]) - rho ** (m[:, None] + m[None, :]))
    M = mu @ weights
    V = np.einsum("na,nb,ab,a,b->n", mu, mu, np.exp(cov_x) - 1, weights, weights)
    s2 = np.log1p(V / M**2)
    return np.log(M) - s2 / 2, np.sqrt(s2)


def study(name, W, g, sigma, corr_len, xmax, cover=0.8, n=200_000, seed=0):
    rng = np.random.default_rng(seed)
    du = -math.log(g)
    rho = math.exp(-du / corr_len) if corr_len > 0 else 0.0
    J = math.ceil(math.log(W) / du)  # stages until less than one tick of work is left
    work = W * (1 - g) * g ** np.arange(J)
    work = np.append(work, W * g**J)  # the last crumb, at the next slowness
    x = chain(n, J + 1, sigma, rho, xmax, rng)
    dur = work * np.exp(x)
    T = dur.sum(axis=1)
    z = {0.8: 1.2816, 0.9: 1.6449}[cover]
    print(f"\n== {name}: W={W} g={g} sigma={sigma} corr_len={corr_len:.2f} (rho per stage {rho:.3f}) xmax={xmax:.2f} stages={J}")
    q = np.quantile(T / W, [0.001, 0.1, 0.5, 0.9, 0.999])
    print(f"   total time / W: min {T.min()/W:.2f}  0.1% {q[0]:.2f}  10% {q[1]:.2f}  median {q[2]:.2f}  90% {q[3]:.2f}  99.9% {q[4]:.2f}  max {T.max()/W:.2f}  sd of log {np.log(T).std():.3f}")
    print(f"   hard limits by the clip: {math.exp(-xmax):.2f} to {math.exp(xmax):.2f}")
    print("   at the start of stage j (x_j known):  work left | median left | shown range (as share of work left) | hi/lo | truth inside | below | above | share of log-variance explained by x_j")
    for j in sorted({0, J // 8, J // 4, J // 2, (3 * J) // 4, J - 3}):
        left = dur[:, j:].sum(axis=1)  # true time left at the start of stage j
        known = dur[:, j]  # this stage's own time is known once x_j is seen
        mu, s = fit(x[:, j], work[j + 1:], sigma, rho)
        lo, hi = known + np.exp(mu - z * s), known + np.exp(mu + z * s)
        wl = work[j:].sum()
        inside = ((left >= lo) & (left <= hi)).mean()
        r2 = np.corrcoef(x[:, j], np.log(left))[0, 1] ** 2
        print(f"     j={j:3d}  {wl:8.1f} | {np.median(left):8.1f} | {np.median(lo)/wl:.2f} to {np.median(hi)/wl:.2f} | {np.median(hi/lo):.2f} | {inside:.3f} | {(left<lo).mean():.3f} | {(left>hi).mean():.3f} | {r2:.2f}")
    return T


if __name__ == "__main__":
    W = 200
    study("proposed: 10 % stages, memory of one halving", W, 0.9, 0.55, math.log(2), math.log(2.8))
    study("CR's rule: one draw per halving, no memory", W, 0.5, 0.55, 0.0, math.log(2.8))
    study("batch-like: 10 % stages, long memory", W, 0.9, 0.55, 8.0, math.log(2.8))
    # fresh noise every tick, for contrast: rate uniform in [0.8, 1.2] per tick
    rng = np.random.default_rng(1)
    n = 100_000
    prog = rng.uniform(0.8, 1.2, size=(n, 200)).cumsum(axis=1)
    T = (prog < 100).sum(axis=1) + 1
    print(f"\n== fresh noise every tick, 100 ticks of work, rate in 0.8..1.2: hard range {100/1.2:.0f} to {100/0.8:.0f}; "
          f"truth 1% {np.quantile(T, 0.01):.0f}, median {np.median(T):.0f}, 99% {np.quantile(T, 0.99):.0f}")
