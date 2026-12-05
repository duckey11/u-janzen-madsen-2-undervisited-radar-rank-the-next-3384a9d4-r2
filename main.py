#!/usr/bin/env python3
"""Undervisited Radar: rank the next Roblox breakout (make.fun).

Two small logistic models, fitted offline on the kit's 12 practice weeks
(68 breakouts in 2,325 eligible games): one for very young games
(age <= 4 days, thin history: rate + quality + launch trend) and one for
older games (growth slope, smoothness, quality, scale). A platform-drift
estimate (median log-slope of the big established games) picks the week
regime: viral / normal-quiet / dead. In a dead week nothing is picked:
an empty list scores 1.0 when nothing breaks out, any pick scores 0.

Stdlib only, no network, no randomness: the same input always yields the
same bytes. Reads $MAKEFUN_INPUT_DIR/<id>.in, writes
$MAKEFUN_OUTPUT_DIR/<id>.out (mode 0644).
"""
import json
import math
import os
import statistics
import sys

# --- fitted coefficients (logistic regression, standardised features) ---
# young model features: lm, fav, logsess, D, logr, ytrend
Y_MU = [2.282707, 0.05196, 2.413311, -0.003477, 5.814134, 0.011333]
Y_SD = [1.045758, 0.03125, 0.630357, 0.017098, 1.03229, 0.31002]
Y_W = [-0.429455, 0.408197, 0.666039, 1.194511, 0.53853, 0.575952]
Y_B = -4.281329
# old model features: lm, s, fav, logsess, D, logr, rstd, logage
O_MU = [3.65521, 0.009472, 0.052541, 2.466688, -0.002326, 4.383127, 0.177854, 3.967168]
O_SD = [1.523544, 0.057399, 0.029636, 0.618286, 0.017894, 1.486489, 0.048402, 1.269823]
O_W = [-1.181261, 1.017648, 0.388548, 0.648634, 0.615269, 1.1675, 0.393053, 0.443469]
O_B = -6.907947

# pick thresholds on the breakout probability, by week regime
T_NEG = 0.25    # dead week (drift < -0.015): almost never pick
T_VIRAL = 0.08  # viral week (drift >= 0.015): many breakouts, pick wide
T_MID_Y = 0.30  # normal/quiet week, young game: demand strong evidence
T_MID_O = 0.15  # normal/quiet week, older game


def clean_spikes(d):
    """Replace one-day spike runs (sharp jump + decaying tail) with the
    pre-spike baseline. Spikes fade within days and must not inflate the
    recent rate or the growth slope."""
    d = list(d)
    n = len(d)
    pos = [x for x in d if x > 0]
    if not pos:
        return d
    gmed = statistics.median(pos)
    out = list(d)
    i = 0
    while i < n:
        if d[i] > 3 * max(1, gmed) and (i == 0 or d[i - 1] < 0.5 * d[i]):
            pre = [x for x in d[:i] if x > 0]
            post = [x for x in d[i + 1:] if x > 0]
            if len(pre) >= 2:
                base = statistics.median(pre)
            elif post:
                base = statistics.median(post)
            else:
                base = gmed
            base = max(1, base)
            out[i] = base
            j = i + 1
            while j < n and d[j] > 2 * base:
                out[j] = base
                j += 1
            i = j
        else:
            i += 1
    return out


def logslope(d):
    """Log-linear slope of the positive days, plus residual std (how
    steady the growth is). Returns (slope, n_positive, resid_std)."""
    xs = [i for i, x in enumerate(d) if x > 0]
    ys = [math.log(d[i]) for i in xs]
    if len(xs) < 3:
        return 0.0, len(xs), 0.0
    mx = sum(xs) / len(xs)
    my = sum(ys) / len(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return 0.0, len(xs), 0.0
    s = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den
    res = [y - (my + s * (x - mx)) for x, y in zip(xs, ys)]
    rstd = (sum(r * r for r in res) / max(1, len(res) - 2)) ** 0.5
    return s, len(xs), rstd


def platform_drift(games):
    """Median log-slope of the big established games: the week's tide.
    Viral weeks lift everything (~+0.025), dead weeks drag (~-0.024)."""
    slopes = []
    for g in games:
        if g.get("visits", 0) >= 25000 and g.get("days_since_release", 0) >= 14:
            s, n, _ = logslope(clean_spikes(g.get("daily_visits") or []))
            if n >= 7:
                slopes.append(s)
    return statistics.median(slopes) if slopes else 0.0


def sigmoid(z):
    if z >= 0:
        return 1.0 / (1.0 + math.exp(-z))
    e = math.exp(z)
    return e / (1.0 + e)


def prob(mu, sd, w, b, x):
    z = b
    for m, s, wi, xi in zip(mu, sd, w, x):
        z += wi * (xi - m) / s
    return sigmoid(z)


def score_game(g, drift):
    """Breakout probability for one eligible game."""
    visits = g.get("visits", 0)
    age = g.get("days_since_release", 1)
    d = clean_spikes(g.get("daily_visits") or [])
    nz = [x for x in d if x > 0]
    r = sum(nz[-3:]) / len(nz[-3:]) if nz else 0.0
    s, n, rstd = logslope(d)
    if age <= 4 or n < 5:
        s_eff = 0.0
    else:
        s_eff = max(-0.05, min(0.30, s))
    fav = g.get("favorites", 0) / max(1, visits)
    sess = g.get("avg_session_min", 0) or 0
    need = 100000 - visits
    mreq = need / max(1.0, 30.0 * r) if r > 0 else 1e9
    lm = math.log(mreq)
    logsess = math.log(max(1, sess))
    logr = math.log(max(1, r))
    if age <= 4:
        # launch trend over the few days seen: rising launches break out,
        # flat/declining ones usually do not.
        ytrend = math.log(nz[-1] / max(1, nz[0])) if 2 <= len(nz) <= 4 else 0.0
        p = prob(Y_MU, Y_SD, Y_W, Y_B,
                 [lm, fav, logsess, drift, logr, ytrend])
        return p, True
    p = prob(O_MU, O_SD, O_W, O_B,
             [lm, s_eff, fav, logsess, drift, logr, rstd,
              math.log(max(1, age))])
    return p, False


def main():
    in_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    ins = sorted(f for f in os.listdir(in_dir) if f.endswith(".in"))
    if not ins:
        sys.stderr.write("no .in file in %s\n" % in_dir)
        return 1
    name = ins[0]
    case_id = name[:-3]
    with open(os.path.join(in_dir, name), "r", encoding="utf-8") as fh:
        snap = json.load(fh)
    games = snap.get("games") or []
    drift = platform_drift(games)
    if drift < -0.015:
        thr_y = thr_o = T_NEG
    elif drift >= 0.015:
        thr_y = thr_o = T_VIRAL
    else:
        thr_y, thr_o = T_MID_Y, T_MID_O
    ranked = []
    for g in games:
        if g.get("visits", 0) >= 25000:
            continue
        p, young = score_game(g, drift)
        if p > (thr_y if young else thr_o):
            ranked.append((p, str(g.get("id"))))
    ranked.sort(key=lambda t: (-t[0], t[1]))
    picks = [gid for _, gid in ranked[:10]]
    text = json.dumps({"ranked": picks}, separators=(",", ":")) + "\n"
    out_path = os.path.join(out_dir, case_id + ".out")
    fd = os.open(out_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)
    os.chmod(out_path, 0o644)
    return 0


if __name__ == "__main__":
    sys.exit(main())
