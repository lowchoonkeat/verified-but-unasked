"""Draw Figs. 1-3 as vector PDF from numbers.json, which compute_numbers.py builds from the result files.

    python compute_numbers.py   (project environment, see its docstring)
    python make_figures.py      (any environment with matplotlib)
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

HERE = Path(__file__).resolve().parent
N = json.loads((HERE / "numbers.json").read_text(encoding="utf-8"))

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "TeX Gyre Termes", "DejaVu Serif"],
    "mathtext.fontset": "stix", "font.size": 8, "pdf.fonttype": 42, "axes.linewidth": 0.6,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6,
})
# Okabe-Ito palette (safe for colour-blind readers)
BLUE, ORANGE, GREEN, VERMILLION, PURPLE = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7"
TINT_RULE, TINT_LLM, TINT_CODE, TINT_PLAIN = "#D9ECF7", "#FBEBC8", "#DCEFE7", "#FFFFFF"
SERVICES_DATE = {"2025-07-16": "16 July"}


def save(fig, name: str) -> None:
    fig.savefig(HERE / name, bbox_inches="tight", pad_inches=0.01, metadata={"CreationDate": None})
    plt.close(fig)


def canvas(width: float, height: float):
    """A figure whose data units are inches."""
    fig = plt.figure(figsize=(width, height))
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, width)
    ax.set_ylim(0, height)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, text, fill=TINT_PLAIN, size=8, align="center", weight="normal", edge="black"):
    ax.add_patch(Rectangle((x, y), w, h, facecolor=fill, edgecolor=edge, linewidth=0.6))
    tx = x + w / 2 if align == "center" else x + 0.07
    ax.text(tx, y + h / 2, text, ha=align, va="center", fontsize=size, fontweight=weight, linespacing=1.3)


def arrow(ax, x0, y0, x1, y1):
    ax.annotate("", xy=(x1, y1), xytext=(x0, y0),
                arrowprops={"arrowstyle": "-|>", "lw": 0.7, "color": "black", "shrinkA": 0, "shrinkB": 0,
                            "mutation_scale": 7})


def figure1() -> None:
    f = N["figure1"]
    intent, plan = f["intent"], f["plan"]
    fig, ax = canvas(7.1, 2.30)
    box(ax, 0.02, 1.92, 7.06, 0.34,
        f"Request (synthetic, sent Tuesday 15 July 2025, 09:00): \u201c{f['request']}\u201d", size=8)
    # Formalizer row
    ax.text(0.02, 1.74, "Formalizer: reads the request and plans", fontsize=8.5, fontweight="bold", va="center")
    box(ax, 0.02, 0.92, 2.05, 0.70,
        "Intent read\nservices: " + ", ".join(s.lower() for s in intent["services"])
        + f"\ndate: {SERVICES_DATE[intent['date']]}\nearliest start: {intent['time']['start']}",
        TINT_LLM, align="left")
    lines = "\n".join(f"{p['start']}\u2013{p['end']}  {p['service']}, {p['vendor']}, RM{p['price']:g}" for p in plan)
    box(ax, 2.35, 0.92, 4.73, 0.70,
        f"Verified plan returned ({f['feasible_plans']} of {f['plans']} candidate plans are feasible)\n" + lines
        + f"\nno overlap, {f['travel_minutes']:g} min of travel fits in the gap",
        TINT_CODE, align="left")
    arrow(ax, 2.07, 1.27, 2.35, 1.27)
    # Hybrid row
    ax.text(0.02, 0.74, "Hybrid: stops before planning", fontsize=8.5, fontweight="bold", va="center")
    box(ax, 0.02, 0.04, 2.05, 0.58,
        "Rule match\n\u201cafter lunch\u201d is a vague time;\nno clock time is stated", TINT_RULE, align="left")
    box(ax, 2.35, 0.04, 4.73, 0.58,
        "Status: needs review. No plan is returned.\n"
        "The request goes back with the reason, so that the time can be confirmed before booking.",
        TINT_PLAIN, align="left")
    arrow(ax, 2.07, 0.33, 2.35, 0.33)
    save(fig, "fig1_example.pdf")


def figure2() -> None:
    fig, ax = canvas(3.45, 2.65)
    xs, ws = [0.0, 0.86, 1.74, 2.62], [0.86, 0.88, 0.88, 0.82]
    top, hh = 2.64, 0.22
    for x, w, t in zip(xs, ws, ["System", "Reading", "Stopping", "Repair"]):
        box(ax, x, top - hh, w, hh, t, weight="bold")
    rows = [
        ("Grammar", 0.40, [("Grammar rules", TINT_RULE, 0.40)], ("Fixed rules", TINT_RULE)),
        # Hybrid reads with rules and a model, so its reading cell is split into two colours
        ("Hybrid", 0.56, [("Grammar rules", TINT_RULE, 0.22), ("then bounded\nLLM fallback", TINT_LLM, 0.34)],
         ("Fixed rules", TINT_RULE)),
        ("Formalizer", 0.46, [("LLM", TINT_LLM, 0.46)], ("Only if service\nor date is\nmissing", TINT_CODE)),
        ("Formalizer+Stop", 0.40, [("LLM", TINT_LLM, 0.40)], ("LLM, given\nthe stop rule", TINT_LLM)),
        ("LLM-only", 0.40, [("LLM", TINT_LLM, 0.40)], ("LLM, given\nthe stop rule", TINT_LLM)),
    ]
    y = top - hh
    for name, rh, reading, stop in rows:
        part_top = y
        y -= rh
        box(ax, xs[0], y, ws[0], rh, name, size=7.8)
        for text, fill, part in reading:
            part_top -= part
            box(ax, xs[1], part_top, ws[1], part, text, fill, size=7.8)
        box(ax, xs[2], y, ws[2], rh, stop[0], stop[1], size=7.8)
    box(ax, xs[3], y, ws[3], top - hh - y,
        "Studied\nseparately,\non reference\nintents:\n\nexact search\n\nor\n\nLLM-guided\nloop", size=7.8)
    y -= 0.03
    for i, (label, fill) in enumerate([("rules", TINT_RULE), ("language model", TINT_LLM), ("fixed code", TINT_CODE)]):
        x = [0.45, 1.20, 2.40][i]
        ax.add_patch(Rectangle((x, y - 0.12), 0.14, 0.09, facecolor=fill, edgecolor="black", linewidth=0.5))
        ax.text(x + 0.19, y - 0.075, label, va="center", fontsize=7.8)
    save(fig, "fig2_decisions.pdf")


def figure3() -> None:
    style = {"Grammar": ("s", ORANGE, "Grammar"), "Hybrid": ("o", BLUE, "Hybrid"),
             "Formalizer": ("^", VERMILLION, "Formalizer"), "FormalizerStop": ("D", GREEN, "Formalizer+Stop"),
             "LLM-only": ("v", PURPLE, "LLM-only")}
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 2.0), sharey=True)
    handles = {}
    for ax, pack, title in zip(axes, ("test", "real"), ("(a) Synthetic", "(b) Human-written")):
        block = dict(N[pack], **{"LLM-only": N["llm_only"][pack]})
        for name, (marker, colour, label) in style.items():
            x, y = block[name]["false_stop"]["pct"], block[name]["correct_stop"]["pct"]
            # Grammar and Hybrid coincide on the synthetic set: draw Grammar larger and hollow around it
            hollow = name == "Grammar"
            handles[label] = ax.plot(x, y, marker, ms=8.5 if hollow else 5.5,
                                     mfc="none" if hollow else colour, mec=colour, mew=1.2, ls="none",
                                     clip_on=False, zorder=3)[0]
        ax.set_xlim(-2, 35)
        ax.set_ylim(0, 100)
        ax.set_xticks([0, 10, 20, 30])
        ax.set_yticks([0, 25, 50, 75, 100])
        ax.grid(True, lw=0.4, ls="--", color="#BBBBBB")
        ax.set_axisbelow(True)
        ax.set_title(title, fontsize=8, pad=3)
        ax.set_xlabel("False stops (%)", labelpad=1)
        ax.tick_params(labelsize=7.8, pad=1.5, length=2)
    axes[0].set_ylabel("Correct stops (%)", labelpad=1)
    order = ["Grammar", "Hybrid", "Formalizer", "Formalizer+Stop", "LLM-only"]
    fig.subplots_adjust(left=0.12, right=0.99, top=0.91, bottom=0.37, wspace=0.12)
    fig.legend([handles[k] for k in order], order, loc="lower center", ncol=3, frameon=False, fontsize=7.6,
               handletextpad=0.2, columnspacing=0.8, bbox_to_anchor=(0.52, 0.0))
    save(fig, "fig3_tradeoff.pdf")


if __name__ == "__main__":
    figure1()
    figure2()
    figure3()
    print("wrote fig1_example.pdf, fig2_decisions.pdf, fig3_tradeoff.pdf")
