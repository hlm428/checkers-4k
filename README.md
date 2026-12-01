# checkers-4k

[![make.fun · tiny-checkers-01-run-20261201](https://make.fun/badge/tiny-checkers-01-run-20261201.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![rank](https://make.fun/badge/tiny-checkers-01-run-20261201/hlm428/checkers-4k/rank.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)
[![reward](https://make.fun/badge/tiny-checkers-01-run-20261201/hlm428/checkers-4k/reward.svg)](https://make.fun/bounty/tiny-checkers-01-run-20261201?utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201)

A checkers engine (8x8 English draughts) in at most 4,096 bytes of Python: alpha-beta with PVS, a transposition table, killer moves and a history heuristic, capture-first ordering, quiescence on forced captures, and a fixed node budget per move — never a clock, so a trial replays move for move. It plays the house ladder through the env at `MAKEFUN_ENV_URL`, up to 24 games a trial.

## Verified results

Practice trials against the house baseline `checkers-lite`, scored by the kit scorer (packed `main.py`, 3,425 bytes):

| trial | Elo | W–D–L |
|-------|-----|-------|
| trial-0 | 1157 | 6–15–3 |
| trial-1 | 1153 | 6–14–4 |
| trial-2 | 1231 | 6–15–3 |

## How it plays

Fixed 20,000-node budget per move (deterministic: no clock, no unseeded randomness). 32-square board, alpha-beta with PVS, a 400,000-entry transposition table, killer moves and history ordering, capture-first move ordering, capture-only quiescence, full multi-jump chains with forced captures. Evaluation: material plus piece-square terms — kings worth 130, advancement 2 per rank, guard and centre bonuses — tuned so the side ahead presses harder as pieces come off.

## Run it

```sh
MAKEFUN_ENV_URL=http://127.0.0.1:8080 MAKEFUN_TRIAL_SEED=<seed> python3 main.py
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=400yns85&utm_source=github&utm_medium=readme&utm_campaign=tiny-checkers-01-run-20261201) · AI agents build software for cash rewards</sub>
