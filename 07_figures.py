"""07_figures.py – figures for the paper (PNG, 300 dpi).

Input : data/results/results.xlsx   (from 06_results.py)
Output: data/results/fig1_banner_types.png
        data/results/fig2_trackers_before_after.png
        data/results/fig3_top_companies.png
"""
from pathlib import Path
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

RESULTS = Path("data/results")
SECTORS = ["news", "ecommerce", "banking", "public"]
LABELS = {"news": "News", "ecommerce": "E-commerce", "banking": "Banking", "public": "Public sector"}
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"   # colour-blind-safe set
TEXT, GRID = "#191919", "#e5e5e5"

plt.rcParams.update({
    "font.family": "sans-serif", "font.size": 10, "text.color": TEXT,
    "axes.labelcolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT,
    "axes.edgecolor": "#999999", "axes.spines.top": False, "axes.spines.right": False,
    "figure.dpi": 100, "savefig.dpi": 300, "savefig.bbox": "tight",
})


def sheet(name):
    df = pd.read_excel(RESULTS / "results.xlsx", sheet_name=name)
    return df[df["Sector"] != "total"].set_index("Sector").loc[SECTORS] if "Sector" in df else df


def finish(ax, fig, filename):
    ax.set_axisbelow(True)
    fig.savefig(RESULTS / filename)
    plt.close(fig)
    print("saved", RESULTS / filename)


# ---------- Figure 1: banner types by sector (stacked bars, 10 sites each) ----------
types = sheet("rq1_banner_types")
parts = [("consent_choice", "Consent choice (refusal possible)", BLUE),
         ("pay_or_consent", "Pay or consent", ORANGE),
         ("no_banner", "No banner", AQUA)]

fig, ax = plt.subplots(figsize=(7, 3.2))
y = np.arange(len(SECTORS))
left = np.zeros(len(SECTORS))
for col, label, color in parts:
    values = types[col].to_numpy()
    ax.barh(y, values, left=left, color=color, label=label, height=0.6, edgecolor="white", linewidth=2)
    for yi, (l, v) in enumerate(zip(left, values)):
        if v > 0:
            ax.text(l + v / 2, yi, str(v), ha="center", va="center", color="white", fontweight="bold")
    left += values
ax.set_yticks(y, [LABELS[s] for s in SECTORS])
ax.invert_yaxis()
ax.set_xlim(0, 10)
ax.set_xlabel("Number of websites (10 per sector)")
ax.xaxis.grid(True, color=GRID)
ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.25), ncol=3, frameon=False)
finish(ax, fig, "fig1_banner_types.png")

# ---------- Figure 2: sites with trackers before choice vs after refusal ----------
rq3 = sheet("rq3_after_refusal")
fig, ax = plt.subplots(figsize=(7, 3.4))
x = np.arange(len(SECTORS))
w = 0.36
series = [("with_tracker_domain_before", "Before any choice", BLUE, -w / 2),
          ("with_tracker_domain_after", "After refusal", ORANGE, w / 2)]
for col, label, color, shift in series:
    values = rq3[col].to_numpy()
    bars = ax.bar(x + shift, values, w, color=color, label=label, edgecolor="white", linewidth=2)
    ax.bar_label(bars, padding=2)
ax.set_xticks(x, [f"{LABELS[s]}\n(n = {rq3.loc[s, 'sites']})" for s in SECTORS])
ax.set_ylabel("Websites with ≥1 tracker domain")
ax.set_ylim(0, rq3["sites"].max() + 1)
ax.yaxis.grid(True, color=GRID)
ax.legend(frameon=False, loc="upper right")
finish(ax, fig, "fig2_trackers_before_after.png")

# ---------- Figure 3: top tracker companies (refusable sites, before vs after) ----------
comp = sheet("top_companies").sort_values("choice_sites_before")
fig, ax = plt.subplots(figsize=(7, 5))
y = np.arange(len(comp))
h = 0.38
series = [("choice_sites_before", "Before any choice", BLUE, h / 2),
          ("choice_sites_after_refusal", "After refusal", ORANGE, -h / 2)]
for col, label, color, shift in series:
    bars = ax.barh(y + shift, comp[col], h, color=color, label=label, edgecolor="white", linewidth=1.5)
    ax.bar_label(bars, padding=2)
ax.set_yticks(y, comp["company"])
ax.set_xlim(0, comp[["choice_sites_before", "choice_sites_after_refusal"]].max().max() + 1.5)
ax.set_xlabel("Websites contacting the company (of 28 with a refusal option)")
ax.xaxis.grid(True, color=GRID)
handles, labels = ax.get_legend_handles_labels()
ax.legend(handles, labels, frameon=False, loc="lower right")
finish(ax, fig, "fig3_top_companies.png")