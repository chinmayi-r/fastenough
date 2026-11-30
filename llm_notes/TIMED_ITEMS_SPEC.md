# Timed items: the rule in maths, the item kinds, and the checklist

Written Nov 29, 2026, 23:40. A proposal for task 3 of the task list. No task code exists. What is calculated and what is not is said in section 9.

## 1. How I got here: three rules tried, two thrown away

I set CR's suggestions aside first and started from what the rule must do.

| attempt | the rule | why it fails or holds |
|---|---|---|
| A | The standard one for wear and ripening: progress = steady drift + fresh noise. Time left to a level $w$ then has mean $w/\mu$ and variance $w s^2/\mu^3$. | The spread relative to the time left is $s/\sqrt{w\mu}$. It grows without limit as $w \to 0$ and is smallest far away. If it is 0.3 at $w = 200$ it is 3.0 at $w = 2$. Progress can also go backward. Thrown away. |
| B | Draw the final time $T$ first, then show a range that tightens around it. | The display has to be built to hide $T$: a range centred on $T$ gives it away, and the moment a range updates gives it away if updates depend on $T$. Thrown away. |
| C | A slowness that is redrawn each time a fixed share of the remaining work is done. | Time left = work left $\times$ a random factor whose law does not depend on how much is left. Kept. Section 2. |

Then I went back to CR's suggestions. Her rule, "one draw per range, of the size of that range", is attempt C with the share set to one half and no memory between draws. Section 8 says what I kept and what I changed.

## 2. The clock

**Is the final time decided already? Yes.** Every random number of every clock is drawn once at reset from the stream `default_rng([room, 8])` and stored. The ready time $T$ of each phase is a number fixed at reset. No draw happens during the run, and no draw depends on what the robot does. So a room can be replayed, and it can be solved with every time known.

**The slowness chain of one item.** $x_n$ is the log of how slow the item runs in stage $n$. $x = 0$ is the nominal speed.

$$x_0 = \mathrm{clip}\big(\sigma\,\varepsilon_0,\ \pm x_{\max}\big), \qquad x_n = \mathrm{clip}\big(\rho\,x_{n-1} + \sigma\sqrt{1-\rho^2}\;\varepsilon_n,\ \pm x_{\max}\big), \qquad \varepsilon_n \sim \mathcal N(0,1)$$

**A phase** (for example "rising") has $W$ ticks of work at nominal speed. Stage $j$ is the next share $1-\gamma$ of the work still left. With $b_j = W\gamma^j$:

$$\text{work in stage } j = b_j - b_{j+1} = W(1-\gamma)\gamma^j, \qquad d_j = W(1-\gamma)\gamma^j\,e^{x_{n_0+j}} \ \text{ticks}$$

$n_0$ is where the item's chain stands when the phase starts. The stages stop at $J = \lceil \ln W / \ln(1/\gamma) \rceil$, when less than one tick of work is left. The phase that starts at tick $t_0$ ends at

$$T = t_0 + \sum_{j=0}^{J-1} d_j + b_J\,e^{x_{n_0+J}}$$

**What keeps track of time.** The room's own tick counter $t$. Each clock stores the stage end times $\tau_j = t_0 + \sum_{i<j} d_i$. In stage $j$ the work left and the share done are

$$w(t) = b_j - (t - \tau_j)\,e^{-x_{n_0+j}}, \qquad f(t) = 1 - \frac{w(t)}{W}$$

**The memory between draws.** $\rho = \gamma^{1/\ell}$, where $\ell$ is the memory length measured in the log of the work left. $\ell = \ln 2$ means: the slowness now says little about the slowness after the work left has halved.

## 3. The shown range

The time left in stage $j$ splits into the rest of this stage, which is known, and all later stages:

$$R(t) = \underbrace{\big(w(t) - b_{j+1}\big)\,e^{x_j}}_{\text{known}} + b_{j+1}\,A, \qquad A = \sum_{m \ge 1} c_m\,e^{x_{j+m}}, \quad c_m = (1-\gamma)\gamma^{m-1}$$

$A$ depends only on $x_j$, never on how much work is left. That is why the range is the same share of the time left at every distance.

Given $x_j$: $\ \mathbb E[x_{j+m}] = \rho^m x_j$ and $\ \mathrm{Cov}(x_{j+a}, x_{j+b}) = \sigma^2\big(\rho^{|a-b|} - \rho^{a+b}\big)$. With $\mu_m = \exp\!\big(\rho^m x_j + \tfrac12\sigma^2(1-\rho^{2m})\big)$:

$$M = \sum_m c_m\mu_m, \qquad V = \sum_{a,b} c_a c_b\,\mu_a\mu_b\Big(e^{\sigma^2(\rho^{|a-b|}-\rho^{a+b})} - 1\Big), \qquad s^2 = \ln\!\Big(1 + \frac{V}{M^2}\Big), \quad m_L = \ln M - \tfrac12 s^2$$

$$\text{shown range} = \Big[\ (w-b_{j+1})e^{x_j} + b_{j+1}\,e^{m_L - z s},\ \ (w-b_{j+1})e^{x_j} + b_{j+1}\,e^{m_L + z s}\ \Big]$$

$$\text{hard limits} = \big[\ w\,e^{-x_{\max}},\ \ w\,e^{x_{\max}}\ \big]$$

- The shown range is the usual range. The truth is inside it a stated share of the time. The hard limits are never broken.
- For a milestone further on (say "burnt" while the item is still rising) the same formula is used with the weights $c_m$ of every later stage of every phase in between. The chain runs on through the item's phases.
- The agent is told all of this in the rules text: the nominal $W$ of each kind, what the shown range means, and the hard limit.

## 4. The numbers, and what the calculation gave

Starting values: $\gamma = 0.9$, $\ell = \ln 2$ so $\rho = 0.859$, $\sigma = 0.55$, $x_{\max} = \ln 2.8 = 1.03$, $z = 1.2816$.

Calculated with `python -m fastenough.design.clock_math`: 200,000 clocks per row, $W = 200$, about 10 seconds, no simulator.

| rule | shown range, as a share of the work left | high end / low end | truth inside | total time / $W$: 10 %, median, 90 % | least and most seen | how much one look explains |
|---|---|---|---|---|---|---|
| proposed: 10 % stages, memory of one halving | 0.77 to 1.51 | 1.96 | 0.85 | 0.72, 1.08, 1.63 | 0.42, 2.53 | 0.43 |
| CR's rule: one draw per halving, no memory | 0.86 to 1.34 right after a draw | 1.56 | 0.83 | 0.74, 1.09, 1.64 | 0.39, 2.65 | 0.69 right after a draw |
| a rate fixed per batch (long memory) | 0.82 to 1.26 | 1.53 | 0.83 | 0.53, 1.02, 1.96 | 0.36, 2.76 | 0.89 |
| fresh noise every tick, rate 0.8 to 1.2 | hard range 83 to 125 for 100 ticks | | | truth 98 to 103 | | |

What the table says:
- **The same at every distance.** In the proposed rule the shown range is 0.77 to 1.51 of the work left at 200, 106, 56 and 14 ticks left. It widens a little only in the last 4 ticks.
- **"Says 1 to 2, 4 can happen, 20 cannot."** The high end is 1.96 times the low end. The most seen in 200,000 draws is 2.53 times nominal, and 2.8 is the hard limit.
- **One look is not enough.** The slowness now explains 0.43 of the variance of the log time left. With a rate fixed per batch it explains 0.89, which is CR's "just extrapolate" objection in a number.
- **CR's rule holds up.** Same spread of total time. Its weakness is a sawtooth: right after a draw half the remaining work has a known rate, so one look explains 0.69; just before the next draw it explains nothing. Finer stages with some memory remove the sawtooth.
- **Fresh noise every tick is useless**, as argued: the range says 83 to 125 and the truth is 98 to 103.

Two things to fix at build, both small:
- Done in chunk 12a, Nov 30: $z = 1.1362$ and a shift of $-0.0796$; the numbers in force are in `DESIGN.md`, chunk 12a, and one result is short of checklist item 6 (A107 b). What was owed:
- The truth is inside 0.85 of the time, not the 0.80 that $z = 1.2816$ aims at, because the clip is not in the formula. $z$ gets set by this calculation so that the stated share is true to within 0.01.
- The median total time is $1.08\,W$, not $W$, because $\mathbb E[e^x] > 1$. Shift $x$ by a constant so that the median is $W$.

## 5. The kinds of item, on one mechanism

An item is a chain of phases. Each phase has a nominal length and runs on the clock of section 2. The value the robot gets if it collects at tick $t$ is $V(t)$; $v$ is the item's base value (1, 2, 3, 5 or 8, as in the fire task); $f$ is the share done of the current phase.

| kind | story | phases, nominal ticks | value if collected now | what stops the clock |
|---|---|---|---|---|
| melt | ice, cut fruit | melt 260 | $v\,(1-f)$; 0 after | banking it |
| bake | take it out when done | rise 120, hold 40, burn 20 | $v f^2$; then $v$; then $v(1-f)$; 0 after | picking it |
| ferment | has to go in the fridge when ready | rise 140, hold 80, sour 80 | as bake | banking it: it keeps going in the bag |
| stir | a pot that must be stirred | stir clock 90, three times; then finish 60 | banks $v\,(1-\delta)^{\text{misses}}$ by itself at the end, $\delta = 0.5$ | a stir (10 ticks, within one cell) restarts it; it counts only when $f \ge 0.5$ |
| rot | bad fruit to throw away | turn 160 | none; after it turns, every item on the floor within 2 cells loses $\eta = 0.01$ of its $v$ per tick | picking it |
| plain | an errand | none | $v$ | |
| late | any kind, not there yet | arrive 100, then its own phases | nothing until it arrives | |

- Starting mix for a room: 2 melt, 2 bake, 1 ferment, 1 stir, 2 plain, and 1 rot that carries no value. Two of the valued items are late.
- A pick takes 10 ticks, and the value is fixed at the tick it completes.
- Score $= \dfrac{\text{value banked}}{\sum_k v_k}$, as in the fire task. No fire by default, so the room needs a "no fire" setting.
- Every phase length and the mix are starting values. They are tuned with the checklist and then frozen.

## 6. How we know a room can be solved

- **Each timed item can be reached, even on its fastest clock.** At reset, with $D_k$ the cells from the start to item $k$ and 4 ticks per cell: $\ 4D_k + 10 \le e^{-x_{\max}} \times (\text{nominal ticks until its value is 0})$. A placement that fails is redrawn.
- **Each rise ends before the run does, even on its slowest clock.** $\ e^{x_{\max}}\,W_{\text{rise}} \le H - 100$ with $H = 500$, so $W_{\text{rise}} \le 143$. That is why the rises above are 120 and 140.
- **Three reference scores per room:**
  - $S^{\text{known}}$: the oracle, which replays the room and so knows every time. A lower bound on the best possible play.
  - $S^{\text{bound}}$: the sum of $v_k$ over items that can each be collected alone at full value. An upper bound on the best possible play.
  - $S^{\text{range}}$: the fair oracle, which sees only the shown state and redraws the unseen $\varepsilon$. This is what unlimited thinking can get without knowing the future.
- The redraw is exact because the chain is Markov: given $x_j$ and the work left, the future does not depend on the past.

## 7. The checklist: what this task has to fulfil

Targets marked * are my proposals for the pass line. None is measured.

**A. Bookkeeping**
1. Every random number is drawn at reset from its own stream; room $n$ has the same floor and item cells as room $n$ of the other tasks.
2. No draw depends on the robot. The same commands give the same episode, so the oracle's replay works.
3. Every $T$ is fixed at reset and is readable by the oracle and never by an agent.
4. No randomness per tick; the cost per tick is a table look-up.
5. Same score rule, same commands plus `stir`, same `task` switch as the other tasks.

**B. What is known**
6. The shown range holds the truth the stated share of the time, to within 0.01, at every distance. Calculated: 0.85 now, to be set.
7. The range is the same share of the time left at every distance. Calculated: yes.
8. The range uses only the present state, so nothing about the future leaks through it or through when it changes.
9. The hard limit is never broken. Calculated: 2.53 seen, 2.8 allowed.
10. One look does not settle it: the slowness now explains under half of the variance of the time left. Calculated: 0.43.
11. Surprises keep coming until the last few ticks. Calculated: yes.
12. A twin of every room that differs only in what is known: same clocks, exact times shown.
13. The rules text tells an agent the nominal lengths, what the range means and the hard limit.

**C. Whether it is a good task**
14. Random scores badly. * at most 0.10.
15. The reflex does not score well. * at most 0.60.
16. $S^{\text{known}}$ is clearly above the reflex. * at least 0.15 higher, interval leaving out 0.
17. Close to solvable with exact times: * $S^{\text{known}} \ge 0.85$ on average, and $S^{\text{known}} \ge 0.9\,S^{\text{bound}}$.
18. Rougher with ranges: * $S^{\text{known}} - S^{\text{range}}$ between 0.05 and 0.20.
19. Thinking pays without knowing the future: * $S^{\text{range}}$ at least 0.10 above the reflex.
20. No one-line rule matches thinking: the best of "nearest", "ends soonest" and "value per tick left" stays * at least 0.05 below $S^{\text{range}}$.
21. Rushing is punished: a rule that walks to a rising item and waits there loses to one that does something else and comes back.
22. Busy and slack both occur: the oracle waits for * between 5 % and 40 % of its ticks.
23. Each dial moves the score one way only: $\sigma$, $\ell$, the number of timed items, and the world speed.
24. Luck does not swamp skill: the same policy on the same room with fresh clocks varies less than the gap between policies. * interval half-width at most 0.05 with 100 rooms.
25. No trick wins: taking only the plain items, standing by one item, or picking everything early each score * below the reflex.
26. Every kind matters: removing a kind changes the oracle's score. A kind that changes nothing is dropped.
27. With the clock on, the model that thinks before every command falls below the reflex. Needs model runs; later.

**D. The story**
28. Each kind is something a robot in a kitchen or lab would meet, and the range is what a "time remaining" display gives.

## 8. CR's suggestions, looked at again

| CR said | in this spec |
|---|---|
| a series of tasks while tending something | the stir kind and the plain items |
| after some time it has to go in | the ferment kind; too early earns $v f^2$, too late falls to 0 |
| the rate is random; but the robot would know the item | the nominal $W$ is known; what is hidden is the chain. A rate fixed per batch is the long-memory row, and it fails item 10. |
| see how much is done and extrapolate | item 10 measures exactly this: 0.43 |
| a range, not the exact time | section 3 |
| ranges get smaller closer to the time | follows from $R = w \times$ factor; nothing added |
| the change is plus or minus the range, once per range | kept as the idea. Changed in three ways: the draw is on the log, so time left can never go below zero and "half" and "double" are equally likely; a draw comes every 10 % of the work left, not every half, which removes the sawtooth; and draws have some memory, which is a dial. |
| says 1 to 2, 4 could happen, 20 is a stretch | range ratio 1.96, hard limit 2.8 |
| many timed things, all with the range rule | section 5: one clock, kinds are rows of a table |
| close to solvable with exact times, rougher with ranges | items 12, 17, 18 |
| travel there and pick up, stop, or put away | pick, stir, and banking; "throw away" is a pick |

## 9. What is and is not checked

- Calculated: every number in section 4.
- Not built, not run: the item kinds, the value curves, the room without fire, and every target in part C of the checklist. Those need the task in the simulator and the two oracles.
- Not decided: the phase lengths, the mix of kinds, $\delta$, $\eta$, and whether all kinds go into the first build. A first build of melt, bake and plain would already test items 6 to 22.
- The stir kind is the least certain. "Most urgent first" may already be close to the best play there, which would fail item 20.

## 10. Can the fixed final time be worked out from what is shown? (CR's question, Nov 29)

**From the shown numbers alone: no, neither at once nor over time.**
- At tick $t$ everything shown (share done, range, value) is a function of the draws $arepsilon_0, \dots, arepsilon_j$ already used. $T$ also depends on $arepsilon_{j+1}, \dots$, which are independent of those and appear in nothing shown until their stage begins. Fixed is not the same as revealed: a shuffled deck is fixed too.
- Over time: the chain is Markov, so past looks add nothing to the present one. Calculated on 400,000 clocks: the present slowness explains 0.3019 of the variance of the log time taken by all later stages; the present plus the last 10 looks, with curves, 0.3029.

**The real ways to cheat are around the display, not through it.** Added to the checklist as part E.

29. *The room number.* Every stream is `default_rng([room, n])` and the repository is public. Whoever knows the room number can redraw every clock. The observation has no room number (`interface.py`, `observe`), but the item cells come from `default_rng([room, 1])`, so a program can try room numbers until the cells match and then redraw stream 8. Programs may import `numpy` (`programs.py`, `ALLOWED_IMPORTS`). **This hole exists today in the fire task and in the seven tasks:** the fire's spread is `default_rng(room)`.
30. *Reaching into the room.* A program runs in the same Python process. The audit checks import lines only; it is not a wall. `T` must not be reachable from the observation, and the rule "a program uses only `obs`" has to be stated and, for anything published, enforced by running programs in their own process.
31. *Playing a room twice.* The second time the times are known. Each agent plays each room once; rooms used for preparation are never test rooms. A room can be recognised by its item cells even without its number.
32. *Undoing the random generator.* The slowness can be read from the share done, so the draws so far are visible. NumPy's generator is not built to resist being run backward. Showing numbers rounded (share done to 0.01, ranges to whole ticks) removes exact draws. Not a practical route for a model playing through text.

Ways to close 29, for CR and Liane to choose: refuse `numpy.random` in the audit (weak); draw the test rooms' clocks with an extra number kept out of the public repository (strong, and the lab can still reproduce); or state the rule and accept it for now.
