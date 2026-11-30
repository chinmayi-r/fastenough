# Draft for the Della session: the timed task

Written Nov 30, 16:44. A draft for CR to send or change. Not sent. Nothing here has run on Della.

## Why Della

- Opus cannot run from the laptop: the laptop's key file is refused. Della's key file worked on Nov 23.
- Three runs are too heavy for the laptop: the fair oracle, the 8-cup rows of task 8, and anything with a measured clock.
- The laptop has under 2 GB of memory free and slows down by itself.

## What has to happen first, by CR

1. Push the branch: `git -C G:\iw-thinking-fast\fastenough-tasks push -u origin spoil-delicate`
2. Open the Della session ("Della: cache fix, rule array, clocked sweeps"). It showed offline at 13:28 and at 16:43 today.

## The message

> In `~/fastenough`: `git fetch`, then check out `origin/spoil-delicate` as branch `spoil-delicate`. Do not merge it into anything.
>
> Step 1, a check, no cost: `python -m pytest -p no:cacheprovider -q fastenough/design fastenough/test_layers.py`. It should say 12 passed. Then `python -m fastenough.design.timed_grid --workers 8 --agents reflex planner_shown planner_known`. It should print 0.562, 0.890 and 0.959. Report both and stop if either differs.
>
> Step 2, Opus on 3 rooms, to get the cost: `FIRELAB_BUDGET_USD=3 python -m fastenough.research.fire.run_rooms --task timed --tag timed_opus_3rooms --first 0 --rooms 3 --agents model --model claude-opus-5-5 --key-file ~/iw-thinking-fast/.secrets/anthropic_key.txt --call-time declared --seconds-per-call 0.15 --no-board`. The key is passed only as a file path. Never print, copy or commit it. Report the three scores, the calls per room, the tokens in and out, and the dollars. Then stop and wait: do not run more rooms.
>
> Step 3, no cost, can run while waiting: `python -m fastenough.design.delicate_grid --lean --under timed --slow 3 4 --spill 0.005 0.01 --cups 8 --workers 16`. Report the four rows.
>
> No push.

## After the 3 rooms, each on CR's yes

| run | what it gives | my guess at the cost |
|---|---|---|
| Opus before every command, 0.15 s charged, rooms 0 to 49 | the Opus row of the deck | about 11 dollars, range 9 to 20 |
| Opus, real time charged, rooms 0 to 49 | whether it falls below the reflex, as on fire | about half of that |
| RRARA version 1 with Jev and with Opus | the RRARA rows | Jev cents; Opus as above |
| the fair oracle on the timed task, rooms 0 to 9 first | a second opinion on the planner's 0.89 from a method that shares no code with it | CPU only, 20 to 30 minutes a room by my guess |

- The cost guesses are from the stored fire runs, not from the timed task. The 3 rooms replace them.
- About half of a room's calls are "wait 10" with nothing left to fetch. Stopping the agent then would about halve the Opus cost. That is a change to shared agent code and is CR's call.

## Not known

- Whether the Della environment still has the `anthropic` package and the same `kindergarden` copy as on Nov 29.
- Whether `~/fastenough` has work of its own that a checkout would disturb. The Della session should look before checking out.
