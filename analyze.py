"""Regenerates every number, table and figure of the paper from the raw data.

    python analyze.py            # reads data/, writes paper/gen/ and paper/fig/

Dataset A: data/scanner-bursts.csv.gz   (ts, pipeline, sport, event, alerts)   from feed logs
Dataset B: data/ticks-*.ndjson.gz       price ticks written by recorder.js
"""
import bisect, collections, glob, gzip, json, math, os
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
GEN = os.path.join(HERE, "paper", "gen")
FIG = os.path.join(HERE, "paper", "fig")
os.makedirs(GEN, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

SPORT = {1: "Soccer", 2: "Tennis", 3: "Basketball", 4: "Ice hockey", 5: "American football", 6: "Baseball",
         7: "Rugby", 8: "Mixed martial arts", 9: "Boxing", 10: "Volleyball/handball", 11: "Esports", 12: "Golf"}
LIVE_C, PRE_C, INK, INK2 = "#257de0", "#f47230", "#191919", "#666666"
NAME = {"live": "Live", "prematch": "Pre-match"}
plt.rcParams.update({
    "font.family": "serif", "font.serif": ["STIXGeneral", "DejaVu Serif"], "mathtext.fontset": "stix",
    "font.size": 9, "axes.labelsize": 9, "axes.titlesize": 9, "xtick.labelsize": 8, "ytick.labelsize": 8,
    "legend.fontsize": 8, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": 0.6,
    "grid.color": "#e6e6e6", "grid.linewidth": 0.6, "axes.grid": True, "axes.axisbelow": True,
    "lines.linewidth": 1.6, "legend.frameon": False, "pdf.fonttype": 42, "savefig.bbox": "tight",
})

macros = {}


def num(n):
    return f"{int(round(n)):,}".replace(",", "{,}")


def put(name, value):
    macros[name] = value


def pct(x, d=1):
    return f"{100 * x:.{d}f}"


def table(name, header, rows, align):
    with open(os.path.join(GEN, name + ".tex"), "w", encoding="utf8") as f:
        f.write("\\begin{tabular}{" + align + "}\n\\toprule\n" + " & ".join(header) + " \\\\\n\\midrule\n")
        for r in rows:
            f.write("\\midrule\n" if r is None else " & ".join(str(c) for c in r) + " \\\\\n")
        f.write("\\bottomrule\n\\end{tabular}\n")


def save(fig, name):
    fig.savefig(os.path.join(FIG, name + ".pdf"))
    fig.savefig(os.path.join(FIG, name + ".png"), dpi=170)
    plt.close(fig)


def ccdf(values):
    v = np.sort(np.asarray(values, dtype=float))
    return v, 1.0 - np.arange(len(v)) / len(v)


# ───────────────────────────── Dataset A: alert log ─────────────────────────────
A = pd.read_csv(os.path.join(HERE, "data", "scanner-bursts.csv.gz"), names=["ts", "pipe", "sport", "event", "n"])
A["ts"] = pd.to_datetime(A["ts"], utc=True)
A["day"] = A.ts.dt.floor("D")
days = sorted(A.day.unique())
# First and last calendar day are partial. 11-12 Dec 2026 are excluded: the collector was
# degraded for about 20 hours (almost no updates from 11 Dec 21:00 to 12 Dec 15:00 UTC).
full = [d for d in days[1:-1] if d >= pd.Timestamp("2026-12-13", tz="UTC")]
A = A[A.day.isin(full)].copy()
put("Afirst", pd.Timestamp(full[0]).strftime("%-d %B %Y") if os.name != "nt" else pd.Timestamp(full[0]).strftime("%#d %B %Y"))
put("Alast", pd.Timestamp(full[-1]).strftime("%-d %B %Y") if os.name != "nt" else pd.Timestamp(full[-1]).strftime("%#d %B %Y"))
put("Adays", str(len(full)))
_g = A.sort_values("ts").ts.diff().dt.total_seconds() / 60
put("Agaps", str(int((_g > 10).sum())))
put("Agapmax", num(_g.max()))
# The collector's ingestion cadence changed on 18 Dec 2026 (13:28 UTC): bursts are finer after it.
CUT = pd.Timestamp("2026-12-19", tz="UTC")
A2 = A[A.day >= CUT]
put("Aburstdays", str(A2.day.nunique()))
put("Aburstfirst", "19 December 2026")
PRE = A[A.day < pd.Timestamp("2026-12-18", tz="UTC")]
for nm, part in (("pre", PRE), ("post", A2)):
    for pipe, tag in (("live", "L"), ("prematch", "P")):
        x = part[part["pipe"] == pipe]
        put(f"A{tag}burstmean{nm}", f"{x.n.mean():.1f}")
        put(f"A{tag}perev{nm}", num(x.n.sum() / x.groupby("day").event.nunique().sum()))
        put(f"A{tag}burstsperev{nm}", num(len(x) / x.groupby("day").event.nunique().sum()))
put("Abursts", num(len(A)))
put("Aalerts", num(A.n.sum()))
put("Aevents", num(A.groupby("pipe").event.nunique().sum()))
for pipe, tag in (("live", "L"), ("prematch", "P")):
    d = A[A["pipe"] == pipe]
    put(f"A{tag}bursts", num(len(d)))
    put(f"A{tag}alerts", num(d.n.sum()))
    put(f"A{tag}events", num(d.event.nunique()))
    put(f"A{tag}share", pct(d.n.sum() / A.n.sum()))
    d2 = A2[A2["pipe"] == pipe]
    put(f"A{tag}burstmed", num(d2.n.median()))
    put(f"A{tag}burstpninety", num(d2.n.quantile(.9)))
    put(f"A{tag}burstpnn", num(d2.n.quantile(.99)))
    put(f"A{tag}burstmax", num(d2.n.max()))
    put(f"A{tag}burstone", pct((d2.n == 1).mean()))
    per = d.groupby("event").n.sum().sort_values(ascending=False)
    put(f"A{tag}evmed", num(per.median()))
    put(f"A{tag}evpninety", num(per.quantile(.9)))
    put(f"A{tag}topone", pct(per.iloc[:max(1, len(per) // 100)].sum() / per.sum()))
    put(f"A{tag}topten", pct(per.iloc[:max(1, len(per) // 10)].sum() / per.sum()))
    x = np.sort(per.values)
    put(f"A{tag}gini", f"{(2 * np.sum(np.arange(1, len(x) + 1) * x) / (len(x) * x.sum()) - (len(x) + 1) / len(x)):.2f}")
    g2 = d2.sort_values(["event", "ts"])
    gap = g2.groupby("event").ts.diff().dt.total_seconds().dropna()
    g = d.sort_values(["event", "ts"])
    put(f"A{tag}gapmed", f"{gap.median():.1f}")
    put(f"A{tag}gappninety", num(gap.quantile(.9)))
    span = g.groupby("event").ts.agg(lambda s: (s.iloc[-1] - s.iloc[0]).total_seconds() / 60)
    put(f"A{tag}spanmed", num(span.median()))
    daily = d.groupby("day").n.sum()
    put(f"A{tag}daymin", num(daily.min()))
    put(f"A{tag}daymax", num(daily.max()))
    put(f"A{tag}dayratio", f"{daily.max() / daily.min():.1f}")
    hour = d.groupby(d.ts.dt.hour).n.sum().reindex(range(24), fill_value=0)
    put(f"A{tag}peakhour", f"{hour.idxmax():02d}:00")
    put(f"A{tag}lowhour", f"{hour.idxmin():02d}:00")
    put(f"A{tag}hourratio", f"{hour.max() / max(1, hour.min()):.1f}")

rows = []
for pipe in ("live", "prematch"):
    d = A[A["pipe"] == pipe]
    tot = d.n.sum()
    g = d.groupby("sport").agg(events=("event", "nunique"), bursts=("n", "size"), alerts=("n", "sum")).sort_values("alerts", ascending=False)
    for sid, r in g.iterrows():
        rows.append([NAME[pipe] if sid == g.index[0] else "", SPORT[sid], num(r.events), num(r.bursts), num(r.alerts),
                     num(r.alerts / r.events), pct(r.alerts / tot)])
    if pipe == "live":
        rows.append(None)
table("tab_a_sport", ["Feed", "Sport", "Events", "Bursts", "Alerts", "Alerts/event", "Share (\\%)"], rows, "llrrrrr")
bl = A[(A["pipe"] == "live") & (A.sport == 3)]
put("ALbasketshare", pct(bl.n.sum() / A[A["pipe"] == "live"].n.sum()))
put("ALbasketburst", f"{A2[(A2['pipe'] == 'live') & (A2.sport == 3)].n.mean():.1f}")
sl = A[(A["pipe"] == "live") & (A.sport == 1)]
put("ALsoccerburst", f"{A2[(A2['pipe'] == 'live') & (A2.sport == 1)].n.mean():.1f}")
put("ALsoccereventshare", pct(sl.event.nunique() / A[A["pipe"] == "live"].event.nunique()))

# Fig 1: daily volume (two panels: scales differ, so no shared axis)
fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.3))
for ax, pipe, c in zip(axes, ("live", "prematch"), (LIVE_C, PRE_C)):
    daily = A[A["pipe"] == pipe].groupby("day").n.sum() / 1e6
    ax.bar([pd.Timestamp(d).strftime("%d") for d in daily.index], daily.values, color=c, width=0.72)
    ax.set_title(f"{NAME[pipe]} feed", loc="left")
    ax.set_xlabel("Day of December 2026 (UTC)")
    ax.set_ylabel("Alerts per day (millions)")
    ax.grid(axis="x", visible=False)
    for lab, d in zip(ax.get_xticklabels(), daily.index):
        if pd.Timestamp(d).dayofweek >= 5:
            lab.set_fontweight("bold")
fig.tight_layout()
save(fig, "fig_daily")

# Fig 2: hour-of-day profile (share of the feed's alerts, so one axis)
fig, ax = plt.subplots(figsize=(4.6, 2.4))
for pipe, c, ls in (("live", LIVE_C, "-"), ("prematch", PRE_C, "--")):
    d = A[A["pipe"] == pipe]
    h = d.groupby(d.ts.dt.hour).n.sum().reindex(range(24), fill_value=0)
    h = 100 * h / h.sum()
    ax.plot(h.index, h.values, color=c, ls=ls, marker="o", ms=3, label=NAME[pipe])
ax.set_xticks(range(0, 24, 3))
ax.set_xlabel("Hour of day (UTC)")
ax.set_ylabel("Share of the feed's alerts (%)")
ax.set_ylim(bottom=0)
ax.legend(loc="upper left")
save(fig, "fig_hourly")

# Fig 3: burst size CCDF and concentration across events
fig, axes = plt.subplots(1, 2, figsize=(6.4, 2.5))
for pipe, c, ls in (("live", LIVE_C, "-"), ("prematch", PRE_C, "--")):
    d = A[A["pipe"] == pipe]
    vc = A2[A2["pipe"] == pipe].n.value_counts().sort_index()
    surv = 1 - (vc.cumsum() - vc) / vc.sum()
    axes[0].step(vc.index, surv.values, where="post", color=c, ls=ls, label=NAME[pipe])
    per = np.sort(d.groupby("event").n.sum().values)
    axes[1].plot(np.linspace(0, 100, len(per)), 100 * np.cumsum(per) / per.sum(), color=c, ls=ls, label=NAME[pipe])
axes[0].set_xscale("log"); axes[0].set_yscale("log")
axes[0].set_xlabel("Alerts in one burst, $k$"); axes[0].set_ylabel("Share of bursts with $\\geq k$ alerts")
axes[0].set_title("(a) Burst size", loc="left"); axes[0].legend(loc="lower left")
axes[1].plot([0, 100], [0, 100], color=INK2, lw=0.6, ls=":")
axes[1].set_xlabel("Events, ordered by alert count (%)"); axes[1].set_ylabel("Cumulative share of alerts (%)")
axes[1].set_title("(b) Concentration across events", loc="left"); axes[1].legend(loc="upper left")
fig.tight_layout()
save(fig, "fig_bursts")

# ───────────────────────────── Dataset B: tick panel ─────────────────────────────
ev, ticks, scores, nerr = {}, [], collections.defaultdict(list), 0
hdr = None
for f in sorted(glob.glob(os.path.join(HERE, "data", "ticks-*.ndjson.gz"))):
    try:
        with gzip.open(f, "rt", encoding="utf8") as fh:
            for line in fh:
                try:
                    v = json.loads(line)
                except Exception:
                    continue
                if isinstance(v, list):
                    ticks.append(v)
                elif "ev" in v:
                    ev.setdefault(v["ev"], v)
                elif "sc" in v:
                    scores[v["sc"]].append(v["t"])
                elif "hdr" in v:
                    hdr = hdr or v
                elif "err" in v:
                    nerr += 1
    except EOFError:
        pass

T0, T1 = ticks[0][0], ticks[-1][0]
hours = (T1 - T0) / 3.6e6
put("Bstart", pd.Timestamp(T0, unit="ms", tz="UTC").strftime("%#d %B %Y, %H:%M" if os.name == "nt" else "%-d %B %Y, %H:%M"))
put("Bend", pd.Timestamp(T1, unit="ms", tz="UTC").strftime("%#d %B %Y, %H:%M" if os.name == "nt" else "%-d %B %Y, %H:%M"))
put("Bhours", f"{hours:.1f}")
put("Bdays", f"{hours / 24:.1f}")
put("Blivems", f"{hdr['live_ms'] / 1000:g}")
put("Bprems", f"{hdr['pre_ms'] / 1000:g}")
put("Berrors", num(nerr))
put("ISPILOT", "1" if hours < 14 * 24 else "0")

mode = {k: v["mode"] for k, v in ev.items()}
sport = {k: v["sport"] for k, v in ev.items()}
starts = {k: pd.Timestamp(v["starts"]).value / 1e6 for k, v in ev.items() if v.get("starts")}
put("Bevents", num(len(ev)))
put("BLevents", num(sum(1 for m in mode.values() if m == "live")))
put("BPevents", num(sum(1 for m in mode.values() if m == "prematch")))

# Cross-section at the start of the recording (prematch board)
snap = [t for t in ticks if t[6] == 1 and t[0] <= T0 + 90_000 and mode.get(t[1]) == "prematch"]
put("Bsnapoutcomes", num(len(snap)))
put("Bsnapevents", num(len({t[1] for t in snap})))
per_ev = collections.Counter(t[1] for t in snap)
ml = collections.defaultdict(dict)
for t in snap:
    if t[2].startswith("0|ml|"):
        ml[t[1]][t[2].split("|")[3]] = (t[3], t[5])
cs = []
for e, legs in ml.items():
    if "home" in legs and "away" in legs and e in starts:
        over = sum(1 / p for p, _ in legs.values()) - 1
        cs.append(dict(event=e, sport=sport[e], over=over, limit=legs["home"][1], tau=(starts[e] - T0) / 3.6e6,
                       outcomes=per_ev[e], way=len(legs)))
CS = pd.DataFrame(cs)
CS = CS[(CS.tau > 0) & (CS.over > 0) & (CS.over < 0.25)]
put("Bcsevents", num(len(CS)))
rows = []
for sid, g in sorted(CS.groupby("sport"), key=lambda kv: -len(kv[1])):
    if len(g) < 15:
        continue
    rows.append([SPORT[sid], num(len(g)), num(g.outcomes.median()), f"{g.tau.median() / 24:.1f}", pct(g.over.median(), 2),
                 pct(g.over.quantile(.1), 2) + "--" + pct(g.over.quantile(.9), 2), num(g.limit.median())])
table("tab_b_cross", ["Sport", "Events", "Outcomes/event", "Days to start", "Margin (\\%)", "10--90\\% range", "Limit"], rows, "lrrrrrr")
put("Bcsover", pct(CS.over.median(), 2))
hi, lo = CS[CS.limit >= 1000], CS[CS.limit < 1000]
put("Bcshin", num(len(hi))); put("Bcshimargin", pct(hi.over.median(), 2))
put("Bcslon", num(len(lo))); put("Bcslomargin", pct(lo.over.median(), 2))
put("Bcsnolim", num(CS.limit.isna().sum()))
BINS = [(0, 6, "<6 h"), (6, 24, "6–24 h"), (24, 72, "1–3 d"), (72, 168, "3–7 d"), (168, 1e9, ">7 d")]

# Price changes
ch = [t for t in ticks if t[6] == 0 and t[3] is not None and t[4] is not None and t[3] != t[4] and t[1] in mode]
C = pd.DataFrame(ch, columns=["t", "event", "key", "p", "prev", "max", "first"])
C["r"] = np.log(C.p / C.prev)
C["dq"] = 1 / C.p - 1 / C.prev
C["mode"] = C.event.map(mode)
C["sport"] = C.event.map(sport)
C["mkt"] = C.key.str.split("|").str[1]
C["a"] = np.exp(C.r.abs()) - 1          # size of a change: max(p, p')/min(p, p') - 1
put("Bchanges", num(len(C)))
put("Bcloses", num(sum(1 for t in ticks if t[3] is None)))
put("Bnewlines", num(sum(1 for t in ticks if t[6] == 1 and t[0] > T0 + 90_000)))
put("Blimitonly", num(sum(1 for t in ticks if t[6] == 0 and t[3] is not None and t[3] == t[4])))
for m, tag in (("live", "L"), ("prematch", "P")):
    d = C[C["mode"] == m]
    put(f"B{tag}changes", num(len(d)))
    put(f"B{tag}chevents", num(d.event.nunique()))
    put(f"B{tag}persec", f"{len(d) / (hours * 3600):.1f}")
    put(f"B{tag}med", pct(d.a.median(), 2))
    put(f"B{tag}pninety", pct(d.a.quantile(.9), 2))
    put(f"B{tag}pnn", pct(d.a.quantile(.99), 1))
    put(f"B{tag}geone", pct((d.a >= 0.01).mean()))
    put(f"B{tag}gefive", pct((d.a >= 0.05).mean(), 2))
    put(f"B{tag}down", pct((d.r < 0).mean()))
    put(f"B{tag}dqmed", pct(d.dq.abs().median(), 2))
    put(f"B{tag}dqpnn", pct(d.dq.abs().quantile(.99), 1))
    put(f"B{tag}mid", pct(((d.prev >= 1.25) & (d.prev <= 5)).mean()))
rows = []
for m in ("live", "prematch"):
    d = C[C["mode"] == m]
    g = d.groupby("sport")
    first = True
    for sid in g.size().sort_values(ascending=False).index:
        x = g.get_group(sid)
        if len(x) < 300:
            continue
        rows.append([NAME[m] if first else "", SPORT[sid], num(x.event.nunique()), num(len(x)), pct(x.a.median(), 2),
                     pct(x.a.quantile(.9), 2), pct(x.a.quantile(.99), 1), pct((x.a >= 0.01).mean()),
                     pct((x.a >= 0.05).mean(), 2)])
        first = False
    if m == "live":
        rows.append(None)
table("tab_b_moves", ["Feed", "Sport", "Events", "Changes", "Median", "90th", "99th", "$\\geq$1\\%", "$\\geq$5\\%"], rows, "llrrrrrrr")
mk = {"ml": "Moneyline", "sp": "Handicap", "tot": "Total", "tth": "Team total", "tta": "Team total"}
C["mkname"] = C.mkt.map(mk)
rows = []
for m in ("live", "prematch"):
    d = C[C["mode"] == m]
    first = True
    for name in ("Moneyline", "Handicap", "Total", "Team total"):
        x = d[d.mkname == name]
        if len(x) < 100:
            continue
        rows.append([NAME[m] if first else "", name, num(len(x)), pct(len(x) / len(d)), pct(x.a.median(), 2), pct(x.a.quantile(.99), 1),
                     pct((x.a >= 0.05).mean(), 2)])
        first = False
    if m == "live":
        rows.append(None)
table("tab_b_market", ["Feed", "Market", "Changes", "Share (\\%)", "Median", "99th", "$\\geq$5\\%"], rows, "llrrrrr")

fig, ax = plt.subplots(figsize=(4.6, 2.6))
for m, c, ls in (("live", LIVE_C, "-"), ("prematch", PRE_C, "--")):
    v, s = ccdf(100 * C[C["mode"] == m].a.values)
    ax.plot(v, s, color=c, ls=ls, label=NAME[m])
ax.set_xscale("log"); ax.set_yscale("log")
ax.set_xlim(0.05, 300)
ax.axvline(5, color=INK2, lw=0.6, ls=":")
ax.annotate("5%", (5, ax.get_ylim()[1]), xytext=(3, -9), textcoords="offset points", fontsize=8, color=INK2)
ax.set_xlabel("Size of one price change, $x$ (%)")
ax.set_ylabel("Share of changes of size $\\geq x$")
ax.legend(loc="lower left")
save(fig, "fig_moves")

# What happens after a large fall
series = collections.defaultdict(list)
for t in ticks:
    series[(t[1], t[2])].append((t[0], t[3]))
HORIZ = (30, 120, 600)
rows = []
for m, tag in (("live", "L"), ("prematch", "P")):
    first = True
    for theta, thn in ((0.02, "two"), (0.05, "five")):
        d = C[(C["mode"] == m) & (C.r <= -math.log(1 + theta))]
        for h, hn in zip(HORIZ, ("a", "b", "c")):
            cnt = collections.Counter()
            for t, e, k, p, r in zip(d.t, d.event, d.key, d.p, d.r):
                s = series[(e, k)]
                if t + h * 1000 > T1:
                    cnt["censored"] += 1
                    continue
                ts = [x[0] for x in s]
                i = bisect.bisect_right(ts, t) - 1
                j = bisect.bisect_right(ts, t + h * 1000) - 1
                if any(x[1] is None for x in s[i + 1:j + 1]):
                    cnt["closed"] += 1
                    continue
                rho = math.log(s[j][1] / p) / abs(r)
                cnt["cont" if rho <= -0.25 else "hold" if rho < 0.25 else "part" if rho < 0.75 else "rev"] += 1
            n = cnt["cont"] + cnt["hold"] + cnt["part"] + cnt["rev"]
            base = n + cnt["closed"]
            if n >= 30:
                rows.append([NAME[m] if first else "", f"$\\geq${int(theta * 100)}\\%", f"{h} s", num(base), pct(cnt["closed"] / base),
                             num(n), pct(cnt["cont"] / n), pct(cnt["hold"] / n), pct(cnt["part"] / n), pct(cnt["rev"] / n)])
                first = False
                for nm in ("cont", "hold", "part", "rev"):
                    put(f"B{tag}{thn}{hn}{nm}", pct(cnt[nm] / n))
                put(f"B{tag}{thn}{hn}n", num(n))
                put(f"B{tag}{thn}{hn}closed", pct(cnt["closed"] / base))
    if m == "live":
        rows.append(None)
table("tab_b_after", ["Feed", "Fall", "Horizon", "Falls", "Pulled (\\%)", "Tracked", "Continued", "Held", "Part-reverted", "Reverted"], rows, "lllrrrrrrr")

# Prematch change intensity by time to kickoff
PC = C[C["mode"] == "prematch"].copy()
PC["tau"] = (PC.event.map(starts) - PC.t) / 3.6e6
first_seen = {k: v["t"] for k, v in ev.items()}
inten = []
for a, b, lab in BINS:
    expo = 0.0
    for e, st in starts.items():
        if mode.get(e) != "prematch":
            continue
        lo, hi = max(first_seen[e], st - b * 3.6e6), min(T1, st, st - a * 3.6e6)
        if hi > lo:
            expo += (hi - lo) / 3.6e6
    n = int(((PC.tau >= a) & (PC.tau < b)).sum())
    inten.append((lab, n, expo, n / expo if expo > 0 else float("nan")))
ok = [x for x in inten if x[2] >= 20]
if ok:
    put("Bintnear", f"{ok[0][3]:.1f}"); put("Bintfar", f"{ok[-1][3]:.2f}"); put("Bintratio", num(ok[0][3] / ok[-1][3]) if ok[-1][3] > 0 else "n/a")
fig, ax = plt.subplots(figsize=(4.2, 2.4))
ax.bar([x[0] for x in inten], [x[3] for x in inten], color=PRE_C, width=0.66)
for i, x in enumerate(inten):
    ax.annotate(f"{x[3]:.3g}", (i, x[3]), xytext=(0, 2), textcoords="offset points", ha="center", fontsize=7, color=INK2)
ax.set_xlabel("Time to scheduled start"); ax.set_ylabel("Price changes per event-hour")
ax.grid(axis="x", visible=False)
save(fig, "fig_kickoff")
for (lab, n, expo, rate), nm in zip(inten, ("a", "b", "c", "d", "e")):
    put(f"Bint{nm}", f"{rate:.3g}"); put(f"Bintn{nm}", num(n)); put(f"Bintexpo{nm}", num(expo))

# Large live moves and score changes (soccer and ice hockey only: discrete scoring)
big = C[(C["mode"] == "live") & (C.a >= 0.05) & (C.sport.isin([1, 4]))]
near = 0
for t, e in zip(big.t, big.event):
    s = scores.get(e, [])
    i = bisect.bisect_right(s, t)
    if i > 0 and t - s[i - 1] <= 60_000 and s[i - 1] > T0 + 90_000:
        near += 1
put("Bbiglive", num(len(big)))
put("Bbignearscore", pct(near / len(big)) if len(big) else "n/a")
put("Bscorechanges", num(sum(len(v) for v in scores.values())))

# Timeliness probe (latency-probe.js): store record time -> visible at the feed's HTTP interface
def read_probe(path):
    rows = []
    with gzip.open(path, "rt", encoding="utf8") as f:
        try:
            for line in f:
                rows.append(json.loads(line))
        except EOFError:
            pass
    return rows


probe = sorted(glob.glob(os.path.join(HERE, "data", "latency-probe-*.ndjson.gz")))
put("ISLAT", "1" if probe else "0")
if probe:
    R = read_probe(probe[-1])
    hdr = R[0]
    store = collections.defaultdict(list)          # event -> [(seen at store, sig)]
    for r in R:
        if r.get("o") == "s":
            store[r["id"]].append((r["t"], r["sig"]))
    fch = [r for r in R if r.get("o") == "f" and not r["full"]]
    # delay = time the probe saw the change at the interface - time it saw it at the store.
    # exact: the store showed the same prices; near: the last store change of that event.
    delay, near = [], []
    for r in fch:
        obs = [(t, sig) for t, sig in store.get(r["id"], []) if r["t"] - 2000 <= t <= r["t"] + hdr["store_ms"]]
        same = [t for t, sig in obs if sig == r["sig"]]
        if same:
            delay.append(r["t"] - max(same))
        if obs:
            near.append(r["t"] - max(t for t, _ in obs))
    delay, near = np.array(delay), np.array(near)
    put("Lnearn", num(len(near))); put("Lnearmed", f"{np.median(near):.0f}"); put("Lnearpnn", f"{np.percentile(near, 99):.0f}")
    qf = np.array([r["ms"] for r in R if r.get("q") == "f" and not r["full"]])
    lag = np.array([r["lag"] for r in R if r.get("h") and r.get("lag") is not None])
    ts = [r["t"] for r in R if "t" in r]
    put("Ldate", pd.Timestamp(hdr["t"], unit="ms").strftime("%d %B %Y").lstrip("0"))
    put("Lmins", f"{(max(ts) - min(ts)) / 60000:.0f}")
    put("Lsports", " and ".join(SPORT[s].lower() for s in hdr["sports"]))
    put("Lfeedms", str(hdr["feed_ms"])); put("Lstorems", str(hdr["store_ms"]))
    put("Lchanges", num(len(fch))); put("Lmatched", num(len(delay))); put("Lmatchpct", pct(len(delay) / len(fch)))
    put("Lmed", f"{np.median(delay):.0f}"); put("Lpninety", f"{np.percentile(delay, 90):.0f}")
    put("Lpnn", f"{np.percentile(delay, 99):.0f}"); put("Lmax", f"{delay.max():.0f}")
    put("Lreqn", num(len(qf))); put("Lreqmed", f"{np.median(qf):.1f}"); put("Lreqpnn", f"{np.percentile(qf, 99):.1f}")
    put("Lreplagmed", f"{np.median(lag):.0f}"); put("Lreplagmax", f"{lag.max():.0f}")
    put("Lerrors", num(sum(1 for r in R if "err" in r)))
    print("probe:", {k: v for k, v in macros.items() if k.startswith("L")})

ext = sorted(glob.glob(os.path.join(HERE, "data", "latency-ext-*.ndjson.gz")))
if ext:
    qx = np.array([r["ms"] for r in read_probe(ext[-1]) if r.get("q") == "f" and not r["full"]])
    put("Lextn", num(len(qx))); put("Lextmed", f"{np.median(qx):.0f}"); put("Lextpnn", f"{np.percentile(qx, 99):.0f}")

with open(os.path.join(GEN, "numbers.tex"), "w", encoding="utf8") as f:
    for k, v in macros.items():
        f.write(f"\\newcommand{{\\{k}}}{{{v}}}\n")
print(f"A: {macros['Adays']} days, {macros['Aalerts']} alerts | B: {hours:.2f} h, {len(C)} changes, {len(ev)} events, errors={nerr}")
for k in sorted(macros):
    print(f"  {k} = {macros[k]}")
print("intensity", inten)
