"""Figures of the manuscript, from the records in data/ and evidence/ (no measurement is made here).

    python3 docs/paper_rbe/make_figures.py

Each figure is written as Fig<n>.png (600 dpi) and Fig<n>.pdf (vector, fonts embedded). Lettering is Liberation
Sans (metric-compatible with Arial) at 7-9 pt on a 174 mm wide page; sources are told apart by marker and line style
as well as colour.
"""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                                     # noqa: E402
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch      # noqa: E402
import numpy as np                                                  # noqa: E402
from PIL import Image                                               # noqa: E402

HERE = Path(__file__).resolve().parent
FIG, DATA, EVID = HERE/"figures", HERE/"data", HERE/"evidence"
MM = 1/25.4
WIDE = 174*MM
plt.rcParams.update({"font.family": "Liberation Sans", "font.size": 8, "axes.labelsize": 8, "axes.titlesize": 8,
                     "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 7, "axes.linewidth": .6,
                     "lines.linewidth": 1., "pdf.fonttype": 42, "ps.fonttype": 42, "savefig.dpi": 600,
                     "axes.spines.top": False, "axes.spines.right": False, "legend.frameon": False})
# Okabe-Ito colours; every source also has its own marker and line style
STYLE = {"real": dict(color="#000000", marker="o", ls="-", label="Real, other records"),
         "apft": dict(color="#0072B2", marker="^", ls="-", label="APFT-GAN"),
         "gauss": dict(color="#D55E00", marker="s", ls="--", label="Three-Gaussian"),
         "lsm": dict(color="#009E73", marker="D", ls=":", label="LSM-GAN")}
KEYS = {"Real, other records": "real", "APFT-GAN v3": "apft", "Three-Gaussian": "gauss", "LSM-GAN": "lsm"}
LABELS = {"rate_bpm": "Autocorrelation rate", "acf_peak": "Autocorrelation peak", "diff_std": "SD of 1st difference",
          "diff2_std": "SD of 2nd difference", "skew": "Skewness", "kurtosis": "Kurtosis",
          "diff_skew": "Skewness of 1st difference", "mean_level": "Mean level", "centroid_hz": "Spectral centroid",
          "power_0.5-1.5 Hz": "Power 0.5–1.5 Hz", "power_1.5-3 Hz": "Power 1.5–3 Hz",
          "power_3-5 Hz": "Power 3–5 Hz", "power_5-8 Hz": "Power 5–8 Hz", "power_8-20 Hz": "Power 8–20 Hz",
          "beat_coverage": "Beat coverage", "rise_time_s": "Rise time", "systolic_fraction": "Systolic position",
          "width_50_s": "Width at half height", "area_fraction": "Area fraction",
          "template_corr": "Template correlation", "amp_cv": "Beat-amplitude variability",
          "ibi_cv": "Beat-interval variability"}


def save(fig, name):
    fig.savefig(FIG/f"{name}.png")
    fig.savefig(FIG/f"{name}.pdf")
    plt.close(fig)
    print("wrote", name)


def panel(ax, letter, x=-.02, y=1.04):
    ax.text(x, y, letter, transform=ax.transAxes, fontsize=9, fontweight="bold", va="bottom", ha="right")


# ---------------------------------------------------------------------------------------------- diagrams
def box(ax, x, y, w, h, text, fc="#F2F2F2", ec="#000000", size=7.5, weight="normal", lw=.8, style="round"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"{style},pad=0,rounding_size=1.2" if style == "round" else
                                "square,pad=0", fc=fc, ec=ec, lw=lw))
    ax.text(x+w/2, y+h/2, text, ha="center", va="center", fontsize=size, fontweight=weight, linespacing=1.25)


def arrow(ax, a, b, text=None, both=False, offset=(0, 0), size=6.5, color="#000000", ls="-", rad=0.):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<|-|>" if both else "-|>", mutation_scale=7, lw=.8, color=color,
                                 linestyle=ls, shrinkA=0, shrinkB=0, connectionstyle=f"arc3,rad={rad}"))
    if text:
        ax.text((a[0]+b[0])/2+offset[0], (a[1]+b[1])/2+offset[1], text, ha="center", va="center", fontsize=size,
                color=color)


def canvas(width_mm, height_mm):
    fig = plt.figure(figsize=(width_mm*MM, height_mm*MM))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width_mm)
    ax.set_ylim(0, height_mm)
    ax.axis("off")
    return fig, ax


def fig1_system():
    fig, ax = canvas(174, 96)
    blue, green, grey, sand = "#DCEBF7", "#DDF0E3", "#F2F2F2", "#FBEFD5"
    box(ax, 62, 84, 50, 9, "Power supply (5 V)", grey, weight="bold")
    box(ax, 4, 38, 46, 36, "", green)
    ax.text(27, 70, "Raspberry Pi 4 Model B", ha="center", fontsize=8, fontweight="bold")
    box(ax, 7, 58.5, 40, 8, "Waveform sources: three-Gaussian,\nLSM-GAN, APFT-GAN", "#FFFFFF", size=6.3)
    box(ax, 7, 49, 40, 7.5, "Generator worker process\n(30 s strip, 40 Hz)", "#FFFFFF", size=6.3)
    box(ax, 7, 40, 40, 7, "Signal engine (DAC 200 Hz)\nreceiver thread (ADC 100 Hz)", "#FFFFFF", size=6.3)
    box(ax, 64, 38, 46, 36, "", grey)
    ax.text(87, 70, "Grove Base HAT", ha="center", fontsize=8, fontweight="bold")
    box(ax, 68, 56, 38, 9, "I²C port", "#FFFFFF")
    box(ax, 68, 42, 38, 9, "12-bit ADC (0x08)\ninputs A4 (IR), A0 (red)", "#FFFFFF", size=6.5)
    box(ax, 124, 60, 46, 12, "2 × MCP4725 12-bit DAC\nIR 0x61 · red 0x60", blue)
    box(ax, 124, 40, 46, 12, "LED current sinks\nLM358 + 2N4401, I ≈ V/200 Ω", blue, size=7)
    box(ax, 124, 14, 46, 14, "Light emitters\nIR LED 875 nm · red LED 625 nm", sand, size=7)
    box(ax, 64, 14, 46, 14, "Optical receivers\n2 × OPT101 (IR lane, red lane)", sand, size=7)
    box(ax, 4, 14, 21, 12, "Android\napplication", grey, size=7)
    box(ax, 29, 14, 21, 12, "7-inch touch\ndisplay", grey, size=7)
    # power
    for x, y in ((27, 74), (87, 74), (147, 72)):
        ax.plot([x, x], [88.5 if x != 87 else 84, y+3], color="#000000", lw=.8)
    ax.plot([27, 62], [88.5, 88.5], color="#000000", lw=.8)
    ax.plot([112, 147], [88.5, 88.5], color="#000000", lw=.8)
    for x, y in ((27, 74), (87, 74), (147, 72)):
        arrow(ax, (x, y+3), (x, y))
    # buses and signal path
    arrow(ax, (50, 60.5), (68, 60.5), "I²C", both=True, offset=(0, 2))
    arrow(ax, (106, 62), (124, 66), "I²C", offset=(0, 2.6))
    arrow(ax, (147, 60), (147, 52), "0–3.28 V", offset=(9, 0))
    arrow(ax, (147, 40), (147, 28), "LED current", offset=(10, 0))
    arrow(ax, (124, 21), (110, 21), "light", offset=(0, 2))
    ax.add_patch(FancyBboxPatch((58, 9), 116, 23, boxstyle="round,pad=0,rounding_size=1.5", fc="none", ec="#555555",
                                lw=.7, ls=(0, (4, 2))))
    ax.text(116, 5.3, "Dark chamber (one lane per wavelength)", ha="center", fontsize=6.8, color="#333333")
    arrow(ax, (87, 28), (87, 42), "0–3.3 V", offset=(8, 0))
    arrow(ax, (14.5, 26), (14.5, 38), "BLE", both=True, offset=(-4.5, 0))
    arrow(ax, (39.5, 26), (39.5, 38), "video, touch", both=True, offset=(9, 0))
    save(fig, "Fig1")


def fig2_hardware():
    names = ("enclosure_render.png", "pcb_component_side.png", "pcb_solder_side.png")
    images = [Image.open(FIG/"source"/n).convert("RGB") for n in names]
    ratios = [im.width/im.height for im in images]
    gap, height = 2.5, (174-2*2.5)/sum(ratios)
    fig = plt.figure(figsize=(174*MM, (height+5)*MM))
    x = 0.
    for im, ratio, letter in zip(images, ratios, "abc"):
        ax = fig.add_axes([x/174, 0, ratio*height/174, height/(height+5)])
        ax.imshow(im, interpolation="lanczos")
        ax.axis("off")
        ax.text(0, 1.02, letter, transform=ax.transAxes, fontsize=9, fontweight="bold", va="bottom")
        x += ratio*height+gap
    save(fig, "Fig2")


def fig3_architecture():
    fig, ax = canvas(174, 118)
    blue, green, grey, sand, white = "#DCEBF7", "#DDF0E3", "#EDEDED", "#FBEFD5", "#FFFFFF"
    ax.text(2, 114, "a", fontsize=9, fontweight="bold")
    # token row
    box(ax, 6, 96, 18, 8, "start\ntoken", white, size=6.5)
    for i, t in enumerate(("patch 1", "patch 2", "…", "patch k−1")):
        box(ax, 27+19*i, 96, 17, 8, t, white, size=6.5)
    box(ax, 6, 82, 95, 8, "Linear patch embedding (40 samples → 768)", blue, size=7)
    for x in (15, 35.5, 54.5, 73.5, 92.5):
        arrow(ax, (x, 96), (x, 90))
    box(ax, 108, 94, 30, 10, "Requested heart rate\n(bpm)", sand, size=6.8)
    box(ax, 108, 80, 30, 10, "Fourier features of\nlog(HR/30) → MLP", sand, size=6.5)
    arrow(ax, (123, 94), (123, 90))
    ax.text(104.5, 76.6, "+", fontsize=11, ha="center", va="center")
    ax.add_patch(plt.Circle((104.5, 77), 2.4, fc="white", ec="black", lw=.7))
    ax.text(104.5, 76.9, "+", fontsize=9, ha="center", va="center")
    ax.plot([53.5, 53.5], [82, 77], color="black", lw=.8)
    arrow(ax, (53.5, 77), (102.1, 77))
    ax.plot([123, 123], [80, 77], color="black", lw=.8)
    arrow(ax, (123, 77), (106.9, 77))
    box(ax, 6, 54, 132, 17, "", blue)
    ax.text(72, 67, "Causal transformer × 12", ha="center", fontsize=7.5, fontweight="bold")
    ax.text(72, 59.3, "pre-norm RMSNorm · 12-head self-attention with rotary position embedding and causal mask\n"
            "SwiGLU feed-forward (2,048) · width 768 · key–value cache at sampling", ha="center", va="center",
            fontsize=6.5, linespacing=1.3)
    arrow(ax, (104.5, 74.6), (104.5, 71))
    arrow(ax, (72, 54), (72, 47), "context state  h$_k$  (depends on patches < k only)", offset=(36, 0))
    box(ax, 6, 27, 132, 20, "", green)
    ax.text(72, 43, "Flow-matching patch head", ha="center", fontsize=7.5, fontweight="bold")
    ax.text(72, 34.5, "4 residual MLP blocks (width 768) with adaptive layer norm on h$_k$ and flow time t\n"
            "predicts the velocity v$_θ$(x$_t$, t | h$_k$) of the straight path from noise to the patch\n"
            "16 Heun steps from x$_0$ ~ N(0, I) (31 head evaluations)", ha="center", va="center", fontsize=6.5,
            linespacing=1.3)
    box(ax, 144, 31, 26, 12, "Gaussian noise\nx$_0$ (40 samples)", grey, size=6.5)
    arrow(ax, (144, 37), (138, 37))
    box(ax, 34, 9, 44, 10, "patch k, clipped to [0, 1]\n(40 samples = 1 s at 40 Hz)", white, size=6.5)
    arrow(ax, (56, 27), (56, 19))
    box(ax, 96, 9, 74, 10, "after 30 patches: min–max normalisation\n→ 30 s window, 1,200 samples", white,
        size=6.5)
    arrow(ax, (78, 14), (96, 14))
    # autoregressive feedback
    ax.plot([34, 2.5, 2.5], [14, 14, 100], color="#0072B2", lw=.9, ls=(0, (3, 2)))
    arrow(ax, (2.5, 100), (6, 100), color="#0072B2")
    ax.text(4.6, 50, "appended to the context (autoregression)", rotation=90, fontsize=6.3, color="#0072B2",
            va="center", ha="center")
    ax.plot([0, 174], [4.5, 4.5], color="#999999", lw=.5)
    save(fig, "Fig3a")

    fig, ax = canvas(174, 62)
    ax.text(2, 58, "b", fontsize=9, fontweight="bold")
    box(ax, 4, 38, 50, 14, "1  Pretraining\n2.18 M windows (MIMIC-III)\nflow-matching + logit-Laplace loss", blue,
        size=6.5)
    box(ax, 4, 14, 50, 18, "2  Fine-tuning with a critic\nadversarial gradient → flow head only\n"
        "+ flow anchor + feature-distribution term\n+ heart-rate condition", blue, size=6.3)
    arrow(ax, (29, 38), (29, 32))
    box(ax, 4, 2, 50, 8, "Critic (3.6 M), used in training only", grey, size=6.5)
    arrow(ax, (29, 10), (29, 14))
    ax.plot([60, 60], [1, 60], color="#999999", lw=.5)
    ax.text(64, 58, "c", fontsize=9, fontweight="bold")
    box(ax, 64, 38, 30, 14, "User range\n[HR$_{min}$, HR$_{max}$]\nwithin 60–100 bpm", sand, size=6.5)
    box(ax, 100, 38, 32, 14, "Generator: 8 windows,\nrequests spread\nover the range", green, size=6.5)
    box(ax, 138, 38, 32, 14, "Beat detector:\nrate and regularity\nof each window", white, size=6.5)
    arrow(ax, (94, 45), (100, 45))
    arrow(ax, (132, 45), (138, 45))
    box(ax, 138, 14, 32, 14, "Rate inside range\nand ≤ 5 % irregular\nintervals?", white, size=6.5, style="square")
    arrow(ax, (154, 38), (154, 28))
    box(ax, 100, 2, 32, 9, "Play the window nearest\nthe middle of the range", sand, size=6.3)
    ax.plot([154, 154], [14, 6.5], color="black", lw=.8)
    arrow(ax, (154, 6.5), (132, 6.5), "yes", offset=(0, 1.8))
    ax.plot([138, 116], [21, 21], color="black", lw=.8)
    arrow(ax, (116, 21), (116, 38), "no: shift requests by the\nmedian miss, new batch\n(time budget 240 s)",
          offset=(-17.5, 0), size=6)
    box(ax, 64, 2, 30, 9, "No window: report,\nnothing is played", grey, size=6.3)
    arrow(ax, (100, 21), (79, 21))
    ax.plot([100, 116], [21, 21], color="black", lw=.8)
    arrow(ax, (79, 21), (79, 11), "budget\nspent", offset=(-6, 0), size=6)
    save(fig, "Fig3b")
    # one figure: panel a over panels b-c
    a, b = Image.open(FIG/"Fig3a.png"), Image.open(FIG/"Fig3b.png")
    both = Image.new("RGB", (a.width, a.height+b.height), "white")
    both.paste(a, (0, 0))
    both.paste(b, (0, a.height))
    both.save(FIG/"Fig3.png", dpi=(600, 600))
    both.save(FIG/"Fig3.pdf", resolution=600)
    for part in ("Fig3a.png", "Fig3a.pdf", "Fig3b.png", "Fig3b.pdf"):
        (FIG/part).unlink()
    print("wrote Fig3")


# ---------------------------------------------------------------------------------------------- waveforms
def strips():
    previews = json.load(gzip.open(EVID/"optical_loop/previews.json.gz"))
    out = {}
    for key, p in previews.items():
        t, ir = np.array([r[0] for r in p["samples"]]), np.array([r[1] for r in p["samples"]])
        out[key] = (t, (ir-1.5)/.045, p)
    return out


def fig4_strips():
    s = strips()
    rows = (("reference", "real", "Real recording (MIMIC-III)"), ("apft", "apft", "APFT-GAN"),
            ("gaussian", "gauss", "Three-Gaussian, 75 bpm"), ("lsm", "lsm", "LSM-GAN"))
    fig, axes = plt.subplots(4, 1, figsize=(WIDE, 84*MM), sharex=True)
    for ax, (key, style, label), letter in zip(axes, rows, "abcd"):
        t, x, _ = s[key]
        ax.plot(t, x, color=STYLE[style]["color"], lw=.8)
        ax.set_ylim(-.08, 1.08)
        ax.set_yticks([0, 1])
        ax.set_ylabel("Amplitude\n(normalised)")
        ax.text(.005, 1.03, letter, transform=ax.transAxes, fontweight="bold", fontsize=9, va="bottom")
        ax.text(.03, 1.03, label, transform=ax.transAxes, fontsize=8, va="bottom")
    axes[-1].set_xlabel("Time (s)")
    axes[-1].set_xlim(0, 30)
    fig.tight_layout(h_pad=.8)
    save(fig, "Fig4")


# ---------------------------------------------------------------------------------------------- realism
def fig5_features():
    d = json.loads((DATA/"compare_sources.json").read_text())
    feats = d["features"]
    order = feats[::-1]
    fig, (ax, bar) = plt.subplots(1, 2, figsize=(WIDE, 110*MM), gridspec_kw=dict(width_ratios=[2.4, 1], wspace=.1))
    y = np.arange(len(order))
    for name, key in KEYS.items():
        sim = d["sources"][name]["similarity"]
        st = STYLE[key]
        ax.plot([100*sim[k] for k in order], y, ls="none", marker=st["marker"], ms=4.2, mfc="white" if key == "real"
                else st["color"], mec=st["color"], mew=.8, label=st["label"], zorder=3 if key != "real" else 4)
    ax.axvline(90, color="#555555", lw=.7, ls=(0, (4, 2)))
    ax.text(90, len(order)-.35, "90 % floor", fontsize=6.5, ha="right", va="bottom", color="#333333")
    ax.axhline(7.5, color="#BBBBBB", lw=.5)
    ax.text(1, 7.15, "beat features", fontsize=6.5, color="#555555", va="top")
    ax.text(1, 7.85, "signal features", fontsize=6.5, color="#555555", va="bottom")
    ax.set_yticks(y)
    ax.set_yticklabels([LABELS[k] for k in order])
    ax.set_xlim(-2, 102)
    ax.set_ylim(-.7, len(order)-.3)
    ax.set_xlabel("Similarity to held-out records, 1 − KS (%)")
    ax.grid(axis="x", color="#E5E5E5", lw=.5)
    ax.set_axisbelow(True)
    ax.legend(loc="lower left", bbox_to_anchor=(-.3, 1.005), ncol=4, columnspacing=1.2, handletextpad=.3)
    names = list(KEYS)
    means = [100*d["sources"][n]["mean"] for n in names]
    hatches = ("", "///", "xxx", "...")
    for i, (n, m, h) in enumerate(zip(names, means, hatches)):
        st = STYLE[KEYS[n]]
        bar.bar(i, m, color="white" if KEYS[n] == "real" else st["color"], edgecolor=st["color"] if KEYS[n] == "real"
                else "black", lw=.7, hatch=h, width=.68, alpha=1.)
        bar.text(i, m+1.5, f"{m:.1f}", ha="center", fontsize=7)
    bar.axhline(95, color="#555555", lw=.7, ls=(0, (4, 2)))
    bar.text(3.45, 95.8, "95 % criterion", fontsize=6.5, ha="right", va="bottom", color="#333333")
    bar.set_xticks(range(4))
    bar.set_xticklabels(["Real", "APFT-\nGAN", "Three-\nGauss.", "LSM-\nGAN"], fontsize=6.3)
    bar.set_ylim(0, 108)
    bar.yaxis.tick_right()
    bar.yaxis.set_label_position("right")
    bar.spines["right"].set_visible(True)
    bar.spines["left"].set_visible(False)
    bar.set_ylabel("Mean similarity over 22 features (%)")
    fig.text(.008, .955, "a", fontsize=9, fontweight="bold")
    fig.text(.715, .955, "b", fontsize=9, fontweight="bold")
    fig.subplots_adjust(left=.215, right=.93, top=.93, bottom=.085)
    save(fig, "Fig5")


def fig6_distributions():
    z = np.load(DATA/"compare_features.npz")
    chosen = (("ibi_cv", "Beat-interval variability (CV)", False), ("amp_cv", "Beat-amplitude variability (CV)", False),
              ("template_corr", "Template correlation", False), ("rise_time_s", "Rise time (s)", False),
              ("centroid_hz", "Spectral centroid (Hz)", False), ("power_5-8 Hz", "log$_{10}$ relative power, 5–8 Hz",
                                                                 False))
    sides = (("held", dict(color="#888888", ls="-", lw=2.2, label="Held-out records (real)")),
             ("other", dict(color="#000000", ls="-", lw=.9, label=STYLE["real"]["label"])),
             ("APFT-GAN v3", dict(color=STYLE["apft"]["color"], ls="-", lw=1.1, label="APFT-GAN")),
             ("Three-Gaussian", dict(color=STYLE["gauss"]["color"], ls="--", lw=1.1, label="Three-Gaussian")),
             ("LSM-GAN", dict(color=STYLE["lsm"]["color"], ls=":", lw=1.4, label="LSM-GAN")))
    fig, axes = plt.subplots(2, 3, figsize=(WIDE, 100*MM))
    for ax, (key, label, _), letter in zip(axes.ravel(), chosen, "abcdef"):
        held = z[f"held/{key}"]
        held = held[np.isfinite(held)]
        lo, hi = np.percentile(held, [.5, 99.5])
        pad = .25*(hi-lo)
        for side, st in sides:
            v = np.sort(z[f"{side}/{key}"][np.isfinite(z[f"{side}/{key}"])])
            ax.step(v, np.arange(1, len(v)+1)/len(v), where="post", **st)
        every = [z[f"{s}/{key}"] for s, _ in sides]
        low = min(lo-pad, *(np.nanpercentile(v, 2) for v in every))
        high = max(hi+pad, *(np.nanpercentile(v, 98) for v in every))
        ax.set_xlim(low-.03*(high-low), high+.03*(high-low))
        ax.set_ylim(0, 1.02)
        ax.set_xlabel(label)
        ax.text(-.02, 1.03, letter, transform=ax.transAxes, fontweight="bold", fontsize=9, va="bottom", ha="right")
    for ax in axes[:, 0]:
        ax.set_ylabel("Cumulative share of windows")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=5, columnspacing=1.4, handlelength=2.4,
               bbox_to_anchor=(.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, .95), w_pad=1.2, h_pad=1.2)
    save(fig, "Fig6")


# ---------------------------------------------------------------------------------------------- rate
def fig7_rate():
    d = json.loads((DATA/"rate_following.json").read_text())
    sel = json.loads((EVID/"hardware/apft_range_eval.json").read_text())["rows"]
    fig, (ax, bx) = plt.subplots(1, 2, figsize=(WIDE, 86*MM), gridspec_kw=dict(width_ratios=[1.15, 1]))
    req = d["requests"]
    rng = np.random.default_rng(0)
    for hr in req:
        m = [v for v in d["apft"][str(hr)]["measured"] if v is not None]
        ax.plot(hr+rng.uniform(-1.6, 1.6, len(m)), m, ls="none", marker="^", ms=2.6, mfc="none",
                mec=STYLE["apft"]["color"], mew=.4, alpha=.55)
    med = [d["apft"][str(h)]["median"] for h in req]
    lo = [d["apft"][str(h)]["iqr"][0] for h in req]
    hi = [d["apft"][str(h)]["iqr"][1] for h in req]
    ax.errorbar(req, med, yerr=[np.subtract(med, lo), np.subtract(hi, med)], color=STYLE["apft"]["color"], marker="^",
                ms=4.5, lw=1., capsize=2, label="APFT-GAN (median, IQR; 32 windows)", zorder=4)
    ax.plot(req, [d["gaussian"][str(h)]["median"] for h in req], color=STYLE["gauss"]["color"], marker="s", ms=3.8,
            ls="--", lw=.9, label="Three-Gaussian (median; 8 windows)", zorder=3)
    p5, p95 = d["lsm"]["p5_p95"]
    ax.axhspan(p5, p95, color=STYLE["lsm"]["color"], alpha=.16, lw=0)
    ax.axhline(d["lsm"]["median"], color=STYLE["lsm"]["color"], ls=":", lw=1.3,
               label="LSM-GAN, no rate input (median, 5th–95th pct)")
    ax.plot([45, 155], [45, 155], color="#777777", lw=.6, ls=(0, (1, 2)), label="Identity")
    ax.axvspan(60, 100, ymin=0, ymax=.03, color="#333333", lw=0)
    ax.text(102, 30.3, "range offered in the application", fontsize=6.3, ha="left", va="center")
    ax.set_xlim(44, 156)
    ax.set_ylim(28, 160)
    ax.set_xlabel("Requested heart rate (bpm)")
    ax.set_ylabel("Measured beat rate of the window (bpm)")
    handles, labels = ax.get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper left", bbox_to_anchor=(.05, 1.0), fontsize=6.3, handlelength=2.6, ncol=2,
               columnspacing=1.)
    panel(ax, "a", x=-.1, y=1.0)
    names = list(sel)
    for i, name in enumerate(names):
        lo_, hi_ = (float(v) for v in name.split("-"))
        bx.add_patch(plt.Rectangle((i-.36, lo_), .72, hi_-lo_, fc="#DCEBF7", ec="#0072B2", lw=.6))
        m = sel[name]["measured"]
        bx.plot(i+rng.uniform(-.24, .24, len(m)), m, ls="none", marker="^", ms=3, mfc=STYLE["apft"]["color"],
                mec="none")
        bx.text(i, hi_+1.6, f"{sel[name]['found']}/{sel[name]['trials']}", ha="center", fontsize=6.8)
    bx.set_xticks(range(len(names)))
    bx.set_xticklabels([n.replace("-", "–") for n in names], fontsize=6.5)
    bx.set_xlim(-.6, len(names)-.4)
    bx.set_ylim(55, 106)
    bx.set_xlabel("Requested range (bpm)")
    bx.set_ylabel("Measured rate of the selected window (bpm)")
    panel(bx, "b", x=-.12, y=1.0)
    fig.tight_layout(w_pad=1.6, rect=(0, 0, 1, .9))
    save(fig, "Fig7")


# ---------------------------------------------------------------------------------------------- hardware
def fig8_optical():
    raw = json.load(gzip.open(EVID/"optical_loop/optloop.json.gz"))
    res = json.loads((DATA/"optical_loop.json").read_text())["runs"]
    rows = (("reference", "real", "Real recording (MIMIC-III)"), ("apft", "apft", "APFT-GAN"),
            ("gaussian", "gauss", "Three-Gaussian"), ("lsm", "lsm", "LSM-GAN"))
    fig, axes = plt.subplots(4, 2, figsize=(WIDE, 100*MM), sharex=True)
    for r, (key, style, label) in enumerate(rows):
        run = raw["runs"][key]
        rx, tx = np.array(run["rows"], float), np.array(run["tx"], float)
        tx_t = np.arange(len(tx))/run["fs"]
        for c, (lane, col, name) in enumerate((("ir", 1, "infrared"), ("red", 2, "red"))):
            ax, fit = axes[r, c], res[key][lane]
            cmd = fit["offset_mv"]+fit["gain"]*np.interp(rx[:, 0]-fit["delay_ms"]/1000, tx_t, tx[:, col-1])
            ax.plot(rx[:, 0], rx[:, col], color="#9A9A9A", lw=1.8, label="Received (OPT101)")
            ax.plot(rx[:, 0], cmd, color=STYLE[style]["color"], lw=.7, ls="-", label="Commanded (scaled)")
            ax.set_xlim(8, 18)
            seg = (rx[:, 0] >= 8) & (rx[:, 0] <= 18)
            lo, hi = min(rx[seg, col].min(), cmd[seg].min()), max(rx[seg, col].max(), cmd[seg].max())
            ax.set_ylim(lo-.12*(hi-lo), hi+.3*(hi-lo))
            ax.text(.985, .97, f"r = {fit['r']:.3f}", transform=ax.transAxes, ha="right", va="top", fontsize=7)
            ax.text(.012, .97, f"{label}, {name}", transform=ax.transAxes, ha="left", va="top", fontsize=7)
            if c == 0:
                ax.set_ylabel("Received (mV)")
    for ax in axes[-1]:
        ax.set_xlabel("Time (s)")
    for ax, letter in zip(axes.ravel(), "abcdefgh"):
        ax.text(-.02, 1.02, letter, transform=ax.transAxes, fontweight="bold", fontsize=9, va="bottom", ha="right")
    handles = [plt.Line2D([], [], color="#9A9A9A", lw=1.8), plt.Line2D([], [], color="#333333", lw=.7)]
    fig.legend(handles, ["Received at the OPT101", "Commanded waveform, scaled by the fitted gain and offset"],
               loc="upper center", ncol=2, bbox_to_anchor=(.5, 1.0))
    fig.tight_layout(rect=(0, 0, 1, .96), h_pad=.9, w_pad=1.2)
    save(fig, "Fig8")


if __name__ == "__main__":
    FIG.mkdir(exist_ok=True)
    for make in (fig1_system, fig2_hardware, fig3_architecture, fig4_strips, fig5_features, fig6_distributions,
                 fig7_rate, fig8_optical):
        make()
