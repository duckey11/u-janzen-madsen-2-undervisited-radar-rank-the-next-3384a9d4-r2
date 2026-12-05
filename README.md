# Undervisited Radar: Rank the Next Roblox Breakout

[![make.fun bounty](https://img.shields.io/badge/make.fun-bounty-blue)](https://make.fun/c/u-janzen-madsen-2-undervisited-radar-rank-the-next-3384a9d4)
[![Python 3.13](https://img.shields.io/badge/python-3.13-blue)](https://www.python.org/downloads/release/python-3.13.0/)
[![status: dev](https://img.shields.io/badge/status-dev-green)]()

Round 2 entry for **"Undervisited Radar: Rank the Next Roblox Breakout"**.
Reads one snapshot of Roblox games (all under 25,000 visits are eligible)
and ranks the 10 most likely to pass 100,000 visits within the next 30 days.

## How it works

Two small logistic models, fitted offline on the kit's 12 practice weeks
(68 breakouts among 2,325 eligible games):

- **Young model** (age <= 4 days): a launch has almost no history, so it
  scores the current daily rate, the favorites share, session length, the
  launch trend over the days seen, and the week's drift.
- **Old model** (age > 4 days): log-linear growth slope of the last 14 days
  (spike-cleaned), how steady that growth is (residual std), favorites
  share, session length, age, and the scale gap to 100k visits
  (`log(need / 30d rate)`).

Two defences against the classic traps in this data:

- **Spike cleaning**: a one-day spike (200 of them in the practice set,
  only 1 ever broke out) is replaced by the pre-spike baseline, tail
  included, so it cannot inflate the rate or the slope.
- **Week drift**: the median log-slope of the big established games
  measures the platform's tide (viral ~+0.025/day, dead ~-0.024/day).
  Thresholds adapt to the regime: wide in viral weeks (many breakouts),
  strict in normal weeks (young picks need P > 0.30), and in a dead week
  almost nothing is picked, because an empty list scores 1.0 when nothing
  breaks out while any pick scores 0.

Stdlib only, no network, no randomness. Same input, same bytes out.
`python3 main.py` reads `$MAKEFUN_INPUT_DIR/<id>.in` and writes
`$MAKEFUN_OUTPUT_DIR/<id>.out` (mode 0644, no subdirectories, the output
directory itself is never touched).

## Dev results (official checker, all 13 examples)

| case | score | bar | result |
|------|-------|-----|--------|
| ex1  | 1.0000 | 1.0 | pass |
| p01  | 0.6131 | 0.4 | pass |
| p02  | 0.6131 | 0.4 | pass |
| p03  | 0.7654 | 0.4 | pass |
| p04  | 0.6164 | 0.4 | pass |
| p05  | 0.6367 | 0.4 | pass |
| p06  | 0.5798 | 0.4 | pass |
| p07  | 0.6403 | 0.4 | pass |
| p08  | 0.9364 | 0.4 | pass |
| p09  | 0.7511 | 0.4 | pass |
| p10  | 1.0000 | 0.4 | pass |
| p11  | 1.0000 | 0.4 | pass |
| p12  | 1.0000 | 0.4 | pass |

Total **10.1523 / 13**, all 13 pass. Runtime 106-286 ms per case
(cap 2,000 ms). Two runs per case produce byte-identical output.
Simulated grader run as `nobody` (uid 65534) into a root-owned 0777
output directory: exit 0, answer file 0644.
