"""Pictures for each scene, all free to use and all credited.

  photo / video : NASA Image and Video Library (images-api.nasa.gov, no key; NASA media is
                  generally not copyrighted). Logos, insignia and portraits are skipped, and
                  every picture gets a credit line. ESA/Webb and ESA/Hubble images (CC BY 4.0)
                  can be pinned by URL with their credit.
  chart         : drawn here from live public data (NASA Exoplanet Archive, no key), so every
                  number on screen comes from a stored data row and the date it was read.
  diagram       : drawn here (planets to scale, orbit comparisons).
  stat / title  : text cards, drawn by render.py.
"""

from __future__ import annotations

import csv
import io
import json
import textwrap
import math
import re
import subprocess
import time
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

UA = {"User-Agent": "explainer-pipeline/1.0 (automated video builder)"}
NASA = "https://images-api.nasa.gov"
EXO = "https://exoplanetarchive.ipac.caltech.edu/TAP/sync"
SKIP_WORDS = re.compile(r"\b(logo|insignia|emblem|patch|portrait|headshot|meatball|worm|seal)\b", re.I)


def _get(url: str, binary=False, tries=4):
    for k in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                data = r.read()
                return data if binary else data.decode("utf-8", "replace")
        except Exception:
            if k == tries - 1:
                raise
            time.sleep(2 * (k + 1))


# --------------------------------------------------------------------------
# NASA photos and clips
# --------------------------------------------------------------------------

def nasa_search(q: str, media: str = "image", n: int = 20) -> list:
    url = f"{NASA}/search?" + urllib.parse.urlencode({"q": q, "media_type": media, "page_size": n})
    items = json.loads(_get(url))["collection"]["items"]
    out = []
    for it in items:
        d = it["data"][0]
        text = " ".join([d.get("title", ""), " ".join(d.get("keywords", []) or [])])
        if SKIP_WORDS.search(text):
            continue
        out.append(d)
    return out


def _credit(d: dict) -> str:
    who = d.get("secondary_creator") or d.get("photographer") or d.get("center") or ""
    who = who.split(";")[0].strip()
    base = "NASA" if not who or "NASA" in who.upper() else f"NASA / {who}"
    return base[:70]


def nasa_asset(nasa_id: str, media: str, dest: Path) -> Path:
    hrefs = json.loads(_get(f"{NASA}/asset/{urllib.parse.quote(nasa_id)}"))["collection"]["items"]
    hrefs = [h["href"].replace("http://", "https://") for h in hrefs]
    if media == "image":
        pref = ["~large.jpg", "~orig.jpg", "~medium.jpg", "~orig.png", "~large.png"]
    else:
        pref = ["~medium.mp4", "~orig.mp4", "~large.mp4", "~mobile.mp4"]
    for p in pref:
        for h in hrefs:
            if h.endswith(p):
                ext = Path(urllib.parse.urlparse(h).path).suffix
                out = dest.with_suffix(ext)
                if not out.exists():
                    out.write_bytes(_get(h, binary=True))
                return out
    raise RuntimeError(f"no usable file for {nasa_id}")


def nasa_details(nasa_id: str) -> dict:
    items = json.loads(_get(f"{NASA}/search?nasa_id={urllib.parse.quote(nasa_id)}"))["collection"]["items"]
    if not items:
        raise RuntimeError(f"NASA id not found: {nasa_id}")
    return items[0]["data"][0]


def pick(results: list, words: str, used: set) -> dict | None:
    want = {w.lower() for w in re.findall(r"[a-zA-Z0-9]+", words) if len(w) > 2}
    best, score = None, -1
    for d in results:
        if d["nasa_id"] in used:
            continue
        text = (d.get("title", "") + " " + " ".join(d.get("keywords", []) or [])).lower()
        s = sum(1 for w in want if w in text)
        if s > score:
            best, score = d, s
    return best


# --------------------------------------------------------------------------
# NASA Exoplanet Archive (live data for charts)
# --------------------------------------------------------------------------

_EXO_CACHE: dict = {}


def exo_planets(work: Path) -> list:
    """One row per confirmed planet (pscomppars), cached for the run."""
    if "rows" in _EXO_CACHE:
        return _EXO_CACHE["rows"]
    cache = work / "exoplanets.csv"
    if not cache.exists():
        q = ("select pl_name,hostname,disc_year,discoverymethod,disc_facility,pl_rade,pl_bmasse,pl_bmassprov,pl_orbper,"
             "pl_orbsmax,sy_dist,pl_eqt,st_teff,st_rad,st_spectype,sy_snum from pscomppars")
        cache.write_text(_get(f"{EXO}?" + urllib.parse.urlencode({"query": q, "format": "csv"})), encoding="utf-8")
    rows = list(csv.DictReader(io.StringIO(cache.read_text(encoding="utf-8"))))
    _EXO_CACHE["rows"] = rows
    _EXO_CACHE["date"] = date.today().isoformat()
    return rows


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


# --------------------------------------------------------------------------
# Earth Score: the channel's fixed, public scoring rule (never tuned per episode)
# --------------------------------------------------------------------------

EARTH = {"pl_name": "Earth", "pl_rade": 1.0, "pl_bmasse": 1.0, "pl_eqt": 254, "st_teff": 5772, "pl_orbper": 365.25}
SCORE_RULES = (
    "Earth Score: four parts, 25 points each, from NASA Exoplanet Archive values. "
    "Size: full points from 0.5 to 1.6 Earth widths, none at 2.5 or more. "
    "Ground (rocky or not): full if 1.6 Earth widths or less (or at most 5 Earth masses when the size is unknown), "
    "none at 2 widths or 10 masses or more. "
    "Temperature (the planet's equilibrium temperature): full from 180 to 310 K (Earth is 254 K, NASA fact sheet), none below 100 K "
    "or above 500 K. Star: full for a Sun-like star (4,500 to 6,000 K), 15 for 3,900-4,500 or 6,000-6,500 K, "
    "5 for cooler or hotter stars. Unknown values score 0 and show as '?'. Two deal-breakers: no solid ground "
    "(2 Earth widths or more), or a temperature below 100 K or above 500 K, caps the total at 39 (always red). "
    "Our score, not a NASA rating.")
SCORE_CAP = 39


def _ramp(x, full_lo, full_hi, zero_lo, zero_hi):
    if x is None:
        return None
    if full_lo <= x <= full_hi:
        return 25.0
    if x < full_lo:
        return 0.0 if x <= zero_lo else 25.0 * (x - zero_lo) / (full_lo - zero_lo)
    return 0.0 if x >= zero_hi else 25.0 * (zero_hi - x) / (zero_hi - full_hi)


def earth_score(row: dict) -> dict:
    r, m, t, st = (_num(row.get(k)) for k in ("pl_rade", "pl_bmasse", "pl_eqt", "st_teff"))
    size = _ramp(r, 0.5, 1.6, 0.0, 2.5)
    if r is not None:
        ground = 25.0 if r <= 1.6 else (0.0 if r >= 2.0 else 12.0)
    elif m is not None:
        ground = 25.0 if m <= 5 else (0.0 if m >= 10 else 12.0)
    else:
        ground = None
    temp = _ramp(t, 180, 310, 100, 500)
    if st is None:
        star = None
    elif 4500 <= st <= 6000:
        star = 25.0
    elif 3900 <= st < 4500 or 6000 < st <= 6500:
        star = 15.0
    else:
        star = 5.0
    parts = {"size": size, "ground": ground, "temperature": temp, "star": star}
    raw = int(round(sum(v or 0 for v in parts.values())))
    breakers = [k for k in ("ground", "temperature") if parts[k] == 0.0]
    total = min(raw, SCORE_CAP) if breakers else raw
    return {"parts": parts, "total": total, "raw": raw, "dealbreakers": breakers, "values": {"radius": r, "mass": m, "eqt": t, "st_teff": st,
                                                       "period": _num(row.get("pl_orbper"))}}


def find_planet(work: Path, name: str) -> dict:
    if name.lower() == "earth":
        return dict(EARTH)
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    for row in exo_planets(work):
        if re.sub(r"[^a-z0-9]", "", row["pl_name"].lower()) == key:
            return row
    raise KeyError(f"planet not in the archive: {name}")


def exo_facts(work: Path) -> dict:
    """Numbers the script's fact checks can test against."""
    rows = exo_planets(work)
    n = len(rows)
    by = {}
    for r in rows:
        by[r["discoverymethod"]] = by.get(r["discoverymethod"], 0) + 1
    rad = [x for x in (_num(r["pl_rade"]) for r in rows) if x]
    per = [x for x in (_num(r["pl_orbper"]) for r in rows) if x]
    kepler = sum(1 for r in rows if "Kepler" in (r["disc_facility"] or ""))
    tess = sum(1 for r in rows if "TESS" in (r["disc_facility"] or "") or "Transiting Exoplanet" in (r["disc_facility"] or ""))
    return {
        "total": n,
        "transit_share": by.get("Transit", 0) / n,
        "rv_share": by.get("Radial Velocity", 0) / n,
        "imaging": by.get("Imaging", 0),
        "microlensing": by.get("Microlensing", 0),
        "kepler": kepler,
        "tess": tess,
        "share_period_under_10d": sum(1 for p in per if p < 10) / len(per),
        "share_between_earth_and_neptune": sum(1 for r in rad if 1.25 <= r <= 4) / len(rad),
        "first_year": min(int(r["disc_year"]) for r in rows if r["disc_year"]),
        "share_score_75_plus": sum(1 for r in rows if earth_score(r)["total"] >= 75) / n,
        "count_score_75_plus": sum(1 for r in rows if earth_score(r)["total"] >= 75),
        "count_score_90_plus": sum(1 for r in rows if earth_score(r)["total"] >= 90),
        "count_score_100": sum(1 for r in rows if earth_score(r)["total"] >= 100),
        "best_score": max(earth_score(r)["total"] for r in rows),
        "as_of": _EXO_CACHE["date"],
    }


# --------------------------------------------------------------------------
# chart drawing (dark theme, large type, readable on a phone)
# --------------------------------------------------------------------------

COL = ["#ffc440", "#4fc3f7", "#ef6c8a", "#9ccc65", "#b39ddb", "#ffb74d", "#80cbc4"]


def _fig(W, H):
    plt.rcParams.update({"font.size": 26 * W / 1920 * (1.25 if H > W else 1), "font.family": "DejaVu Sans",
                         "axes.edgecolor": "#8890a8", "axes.labelcolor": "#e8e8f0", "xtick.color": "#c8c8d8",
                         "ytick.color": "#c8c8d8", "text.color": "#f0f0f5"})
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor="#0a0e1c")
    ax = fig.add_axes([0.1, 0.32, 0.84, 0.5] if W > H else [0.16, 0.36, 0.78, 0.38], facecolor="#0a0e1c")  # room below for captions
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    return fig, ax


_LAST_YLIM: list = [None]


def _save(fig, ax, out: Path, title: str, note: str) -> Path:
    _LAST_YLIM[0] = ax.get_ylim()
    fig.text(0.5, 0.9 if fig.get_figwidth() > fig.get_figheight() else 0.8, title, ha="center",
             fontsize=plt.rcParams["font.size"] * 1.45, weight="bold")
    fig.text(0.98, 0.015, note, ha="right", fontsize=plt.rcParams["font.size"] * 0.62, color="#a8a8bc")
    fig.savefig(out, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out


def chart_exo(name: str, work: Path, out: Path, W: int, H: int, title: str = "", opts: dict | None = None,
              k: float = 1.0, ylim=None) -> tuple[Path, str]:
    """k < 1 draws the bars part-grown (for the grow-in animation); ylim keeps the axes still while they grow."""
    opts = opts or {}

    def fix():
        if ylim:
            ax.set_ylim(*ylim)
    rows = exo_planets(work)
    note = f"Data: NASA Exoplanet Archive, confirmed planets, read {_EXO_CACHE['date']}"
    fig, ax = _fig(W, H)
    if name == "discoveries_by_year":
        years = sorted({int(r["disc_year"]) for r in rows if r["disc_year"]})
        if opts.get("years"):
            years = [y for y in years if opts["years"][0] <= y <= opts["years"][1]]
        methods = ["Transit", "Radial Velocity", "Microlensing", "Imaging"]
        bottom = np.zeros(len(years))
        for i, m in enumerate(methods + ["Other"]):
            c = np.array([sum(1 for r in rows if r["disc_year"] and int(r["disc_year"]) == y and
                              ((r["discoverymethod"] == m) if m != "Other" else r["discoverymethod"] not in methods))
                          for y in years])
            ax.bar(years, c * k, bottom=bottom, color=COL[i], label=m, width=0.85)
            bottom += c * k
        fix()
        ax.legend(frameon=False, loc="upper left")
        ax.set_ylabel("Planets found")
        hy = opts.get("highlight_year")
        if hy in years and k >= 1:
            top = bottom[years.index(hy)]
            ax.bar([hy], [top], width=0.95, fill=False, edgecolor="white", lw=4)
            ax.annotate(f"{hy}: {int(top):,}", (hy, top), xytext=(0, 18), textcoords="offset points",
                        ha="center", color="white", weight="bold")
        title = title or "Planets discovered each year, by method"
    elif name == "radius_histogram":
        rad = np.array([x for x in (_num(r["pl_rade"]) for r in rows) if x and 0.3 < x < 30])
        bins = np.logspace(np.log10(0.3), np.log10(30), 60)
        ax.hist(rad, bins=bins, color=COL[1], weights=np.full(len(rad), k))
        fix()
        ax.set_xscale("log")
        ax.set_xticks([0.5, 1, 2, 4, 11, 25])
        ax.set_xticklabels(["½", "Earth\n1", "2", "Neptune\n4", "Jupiter\n11", "25"])
        ax.set_xlabel("Planet size (Earth = 1)")
        ax.set_ylabel("Number of planets")
        lo, hi = opts.get("shade", [1.25, 4])
        ax.axvspan(lo, hi, color="#ffffff", alpha=0.09)
        if opts.get("shade_label"):
            ax.text((lo * hi) ** 0.5, ax.get_ylim()[1] * 0.93, opts["shade_label"], ha="center", color="white", weight="bold")
        title = title or "How big are the planets we've found?"
    elif name == "period_histogram":
        per = np.array([x for x in (_num(r["pl_orbper"]) for r in rows) if x and 0.1 < x < 100000])
        bins = np.logspace(-1, 5, 60)
        ax.hist(per, bins=bins, color=COL[2], weights=np.full(len(per), k))
        fix()
        ax.set_xscale("log")
        ax.axvline(365.25, color=COL[0], lw=3)
        ax.text(365.25 * 1.15, ax.get_ylim()[1] * 0.85, "Earth's year", color=COL[0])
        ax.axvline(88, color="#c8c8d8", lw=2, ls="--")
        ax.text(88 / 1.15, ax.get_ylim()[1] * 0.7, "Mercury", color="#c8c8d8", ha="right")
        ax.set_xticks([1, 10, 100, 1000, 10000])
        ax.set_xticklabels(["1 day", "10 days", "100 days", "1,000", "10,000"])
        ax.set_xlabel("Length of the planet's year")
        ax.set_ylabel("Number of planets")
        title = title or "How long is a year on these worlds?"
    elif name == "distance_histogram":
        d = np.array([x * 3.2616 for x in (_num(r["sy_dist"]) for r in rows) if x])
        bins = np.logspace(0, 4.6, 50)
        ax.hist(d, bins=bins, color=COL[3], weights=np.full(len(d), k))
        fix()
        ax.set_xscale("log")
        ax.set_xticks([4.2, 10, 100, 1000, 10000])
        ax.set_xticklabels(["4.2", "10", "100", "1,000", "10,000"])
        ax.set_xlabel("Distance from us (light-years)")
        ax.set_ylabel("Number of planets")
        title = title or "How far away are they?"
    else:
        raise ValueError(f"unknown chart {name}")
    return _save(fig, ax, out, title, note), ""


def chart_values(spec: dict, out: Path, W: int, H: int, k: float = 1.0, ylim=None) -> tuple[Path, str]:
    """A bar or line chart from values written in the script, each with its source."""
    fig, ax = _fig(W, H)
    x, y = spec["x"], spec["y"]
    if spec.get("type", "bar") == "bar":
        lo = min(y) * 0.02 if spec.get("log") else 0
        bars = ax.bar(range(len(x)), [lo + (v - lo) * k if spec.get("log") else v * k for v in y],
                      color=[COL[i % len(COL)] for i in range(len(x))])
        if ylim:
            ax.set_ylim(*ylim)
        ax.set_xticks(range(len(x)))
        width = 14 if len(x) <= 4 else 11
        ax.set_xticklabels([textwrap.fill(str(v), width, break_long_words=False) for v in x],
                           fontsize=plt.rcParams["font.size"] * (1 if len(x) <= 4 else 0.85))
        for b, v in zip(bars, y if k >= 1 else []):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(), spec.get("fmt", "{:,}").format(v),
                    ha="center", va="bottom")
    else:
        n = max(2, int(round(len(x) * k)))
        ax.plot(x[:n], y[:n], color=COL[0], lw=5)
        if ylim:
            ax.set_ylim(*ylim)
            ax.set_xlim(min(x), max(x))
    if spec.get("ylabel"):
        ax.set_ylabel(spec["ylabel"])
    if spec.get("log"):
        ax.set_yscale("log")
        if ylim:
            ax.set_ylim(*ylim)
    return _save(fig, ax, out, spec.get("title", ""), "Source: " + spec.get("source_name", "")), ""


# --------------------------------------------------------------------------
# diagrams
# --------------------------------------------------------------------------

def diagram(spec: dict, out: Path, W: int, H: int) -> tuple[Path, str]:
    fig = plt.figure(figsize=(W / 100, H / 100), dpi=100, facecolor="#0a0e1c")
    ax = fig.add_axes([0, 0, 1, 1], facecolor="#0a0e1c")
    ax.set_xlim(0, W)
    ax.set_ylim(0, H)
    ax.axis("off")
    rng = np.random.default_rng(len(json.dumps(spec)))
    ax.scatter(rng.uniform(0, W, 160), rng.uniform(0, H, 160), s=rng.uniform(0.5, 3, 160), c="white", alpha=0.5)
    fs = 24 * W / 1920 * (1.3 if H > W else 1)
    if spec["type"] == "scale":
        items = spec["items"]               # [{"name", "radius"(Earth=1), "color"}], drawn on one baseline
        biggest = max(i["radius"] for i in items)
        px = fs * 100 / 72                  # font size in points -> pixels
        text_w = [max(0.66 * px * len(it["name"]), 0.52 * px * len(it.get("note", ""))) + 24 for it in items]
        base = H * 0.34
        scale = H * 0.22 / biggest
        while True:
            widths = [max(2 * it["radius"] * scale, tw) for it, tw in zip(items, text_w)]
            if sum(widths) + 30 * len(items) <= W * 0.9 or scale < 0.05:
                break
            scale *= 0.95
        x = (W - sum(widths) - 30 * (len(items) - 1)) / 2
        for k, (it, w) in enumerate(zip(items, widths)):
            r = max(4, it["radius"] * scale)
            cx = x + w / 2
            ax.add_patch(plt.Circle((cx, base + r), r, color=it.get("color", COL[k % len(COL)])))
            ax.text(cx, base - fs * 0.8, it["name"], ha="center", va="top", fontsize=fs, color="white", weight="bold")
            if it.get("note"):
                ax.text(cx, base - fs * 2.5, it["note"], ha="center", va="top", fontsize=fs * 0.75, color="#b8b8c8")
            x += w + 30
        ax.plot([W * 0.05, W * 0.95], [base, base], color="#555b70", lw=2)
        ax.text(W / 2, H * 0.9, spec.get("title", "To scale"), ha="center", fontsize=fs * 1.5, weight="bold", color="white")
    elif spec["type"] == "orbits":
        items = spec["items"]               # [{"name", "au", "color"}]
        far = max(i["au"] for i in items)
        cx, cy = W * 0.5, H * 0.47
        R = min(W, H) * 0.38
        ax.add_patch(plt.Circle((cx, cy), max(10, R * 0.035), color="#ffd54f"))
        ax.text(cx, cy - R * 0.08, spec.get("star", "Star"), ha="center", va="top", fontsize=fs * 0.85, color="#ffd54f")
        for k, it in enumerate(items):
            r = R * (it["au"] / far) ** spec.get("power", 1.0)
            ax.add_patch(plt.Circle((cx, cy), r, fill=False, color=it.get("color", COL[k % len(COL)]), lw=3))
            a = math.radians(40 + k * 55)
            ax.add_patch(plt.Circle((cx + r * math.cos(a), cy + r * math.sin(a)), 9, color=it.get("color", COL[k % len(COL)])))
            ax.text(cx + r * math.cos(a) + 16, cy + r * math.sin(a) + 10, it["name"], fontsize=fs * 0.9,
                    color=it.get("color", COL[k % len(COL)]), weight="bold")
        ax.text(W / 2, H * 0.93, spec.get("title", ""), ha="center", fontsize=fs * 1.4, weight="bold", color="white")
        if spec.get("note"):
            ax.text(W / 2, H * 0.04, spec["note"], ha="center", fontsize=fs * 0.75, color="#b8b8c8")
    else:
        raise ValueError(spec["type"])
    fig.savefig(out, facecolor=fig.get_facecolor())
    plt.close(fig)
    return out, spec.get("credit", "")


# --------------------------------------------------------------------------
# resolve every scene's visual to a local file + credit
# --------------------------------------------------------------------------

GROW_FRAMES = 16
CLIP_CDN = {   # CC BY 4.0 archives; the credit line is given per clip in the script and shown on screen
    "esahubble": "https://cdn.esahubble.org/archives/videos/hd_1080p25_screen/{id}.mp4",
    "esawebb": "https://cdn.esawebb.org/archives/videos/hd_1080p25_screen/{id}.mp4",
    "eso": "https://cdn.eso.org/videos/hd_1080p25_screen/{id}.mp4",
}


def _download(url: str, dest: Path) -> Path:
    if not (dest.exists() and dest.stat().st_size > 50000):
        dest.write_bytes(_get(url, binary=True))
    return dest


def svs_clip(item: int, work: Path, want_w: int = 1920) -> tuple[Path, str, str]:
    """A NASA Scientific Visualization Studio movie (public domain), the size closest to 1080p."""
    d = json.loads(_get(f"https://svs.gsfc.nasa.gov/api/{item}"))
    movies = []
    for g in d.get("media_groups", []):
        for it in g.get("items", []):
            ins = it.get("instance") or it
            if ins.get("media_type") == "Movie" and ins.get("url"):
                ext = Path(urllib.parse.urlparse(ins["url"]).path).suffix.lower()
                movies.append((abs((ins.get("width") or 0) - want_w), ext != ".mp4", ins["url"]))
    if not movies:
        raise RuntimeError(f"SVS {item}: no movie")
    url = sorted(movies)[0][2].replace("http://", "https://")
    dest = work / f"svs_{item}{Path(urllib.parse.urlparse(url).path).suffix}"
    try:
        _download(url, dest)
    except Exception:
        _download(url.replace("https://", "http://"), dest)
    return dest, d.get("title", ""), f"https://svs.gsfc.nasa.gov/{item}"


def resolve_visual(v: dict, tag: str, work: Path, W: int, H: int, used: set, credits: list, i: int) -> None:
    k = v["kind"]
    if k == "shots":
        for j, shot in enumerate(v["shots"]):
            resolve_visual(shot, f"{tag}_{j}", work, W, H, used, credits, i)
    elif k == "anim":                          # drawn frame by frame in motion.py
        sp = v.setdefault("spec", {})
        if sp.get("type") == "scorecard" and sp.get("world"):      # every value on the card comes from the archive
            row = dict(find_planet(work, sp["world"]))
            for f in sp.get("ignore", []):     # e.g. a radius the archive estimates for a planet that never transits
                row[f] = None
            sp["score"] = earth_score(row)
            sp.setdefault("name", sp["world"])
        elif sp.get("type") == "league":
            sp["items"] = [{"name": w, "score": 100 if w.lower() == "earth" else
                            earth_score(find_planet(work, w))["total"]} for w in sp.get("worlds", [])]
    elif k == "clip":                          # moving footage from NASA SVS or ESA/Hubble, ESA/Webb, ESO
        try:
            if v.get("svs"):
                path, title, page = svs_clip(int(v["svs"]), work)
                v["credit"] = v.get("credit") or "NASA's Scientific Visualization Studio"
            else:
                url = v.get("url") or CLIP_CDN[v["site"]].format(id=v["id"])
                path = _download(url, work / f"clip_{v.get('id', tag)}.mp4")
                page = v.get("page", url)
                if not v.get("credit"):
                    raise RuntimeError("an ESA/ESO clip needs its credit line")
            v["path"], v["kind"] = str(path), "video"
            credits.append({"scene": i, "url": page, "credit": v["credit"]})
        except Exception as e:                 # source down: use the drawn stand-in the script gives
            if not v.get("fallback"):
                raise
            print(f"scene {i}: clip unavailable ({e}); using its fallback", flush=True)
            fb = v.pop("fallback")
            v.clear()
            v.update(fb)
            resolve_visual(v, tag, work, W, H, used, credits, i)
    elif k in ("photo", "video"):
        media = "image" if k == "photo" else "video"
        if v.get("nasa_id"):
            d = nasa_details(v["nasa_id"])
        else:
            d = pick(nasa_search(v["query"], media), v["query"], used) or pick(
                nasa_search(v.get("fallback", v["query"].split()[0]), media), v["query"], used)
            if d is None:
                raise RuntimeError(f"no NASA {media} for scene {i}: {v['query']}")
        used.add(d["nasa_id"])
        v["path"] = str(nasa_asset(d["nasa_id"], media, work / f"nasa_{re.sub(r'[^A-Za-z0-9_-]', '_', d['nasa_id'])}"))
        v["credit"] = v.get("credit") or _credit(d)
        if d.get("title") and re.search(r"(illustration|artist|concept|rendering)", d.get("title", "") + " " +
                                        d.get("description", "")[:300], re.I) and not v["credit"].startswith("Illustration"):
            v["credit"] = "Illustration: " + v["credit"]
        credits.append({"scene": i, "nasa_id": d["nasa_id"], "title": d.get("title", ""), "credit": v["credit"],
                        "url": f"https://images.nasa.gov/details/{d['nasa_id']}"})
        v["kind"] = "image" if k == "photo" else "video"
    elif k == "url_image":       # e.g. an ESA/Webb CC BY 4.0 picture, credit given in the script
        dest = work / f"img_{tag}{Path(urllib.parse.urlparse(v['url']).path).suffix or '.jpg'}"
        _download(v["url"], dest)
        v["path"], v["kind"] = str(dest), "image"
        credits.append({"scene": i, "url": v["url"], "credit": v["credit"]})
    elif k == "chart":
        def draw(out, kk=1.0, ylim=None):
            if "exo" in v:
                return chart_exo(v["exo"], work, out, W, H, v.get("title", ""), v, kk, ylim)
            return chart_values(v, out, W, H, kk, ylim)
        p, cred = draw(work / f"chart_{tag}.png")
        ylim = _LAST_YLIM[0]
        frames = []
        for j in range(GROW_FRAMES - 1):
            kk = 1 - (1 - (j + 1) / GROW_FRAMES) ** 3
            frames.append(str(draw(work / f"chart_{tag}_g{j:02d}.png", kk, ylim)[0]))
        v["path"], v["credit"], v["frames"] = str(p), v.get("credit", cred), frames + [str(p)]
    elif k == "diagram":
        p, cred = diagram(v, work / f"diagram_{tag}.png", W, H)
        v["path"], v["credit"], v["kind"] = str(p), cred, "map"
    elif k in ("stat", "title"):
        if k == "title" and v.get("nasa_id"):
            d = nasa_details(v["nasa_id"])
            v["path"] = str(nasa_asset(d["nasa_id"], "image", work / f"nasa_{d['nasa_id']}"))
            v["credit"] = _credit(d)
    else:
        raise ValueError(f"scene {i}: unknown visual {k}")


def resolve(scenes: list, work: Path, W: int, H: int) -> list:
    work.mkdir(parents=True, exist_ok=True)
    used: set = set()
    credits: list = []
    for i, sc in enumerate(scenes):
        resolve_visual(sc["visual"], f"{i:03d}{'v' if H > W else ''}", work, W, H, used, credits, i)
    return credits


def probe_seconds(path: str) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0
