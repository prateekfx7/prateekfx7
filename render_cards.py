#!/usr/bin/env python3
"""
render_cards.py – Animated SVG profile card renderer for prateekfx7
====================================================================
Generates a stack of SVG cards in cards/ that form a GitHub profile README.

Cards produced:
  1. hero.svg          – Name, tagline, optional base64 portrait
  2. tiles.svg         – Three linked skill/tool tiles in a row
  3. stats.svg         – Contribution chart + streak / active days / busiest day
  4. repo-*.svg        – One card per featured repository
  5. graph.svg         – Contribution heatmap in brand colour

Environment:
  STATIC=1             – Render the final-frame (no animation) for screenshots
  PORTRAIT=path.png    – Optional portrait image to embed in hero

Reads: data/contributions.json  (refreshed daily by GitHub Action)
Fonts: Space Grotesk (headings), Inter (body) – subset & embedded as WOFF base64
"""

from __future__ import annotations
import base64, json, math, os, pathlib, subprocess, sys, textwrap, shutil
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Any

# ─── Brand Tokens ───────────────────────────────────────────────────────────
BG         = "#0a0a0a"
BG_CARD    = "#111111"
ACCENT     = "#00f0ff"       # electric cyan
ACCENT2    = "#8b5cf6"       # purple
TEXT       = "#ffffff"
TEXT_DIM   = "#9ca3af"
BORDER     = "rgba(0,240,255,0.15)"
GLOW       = "rgba(0,240,255,0.08)"

CARD_W     = 840
CARD_R     = 16              # border-radius
STATIC     = os.environ.get("STATIC", "0") == "1"
PORTRAIT   = os.environ.get("PORTRAIT", "")
OUT_DIR    = pathlib.Path(__file__).parent / "cards"

# ─── Font handling ──────────────────────────────────────────────────────────
FONT_DIR   = pathlib.Path(__file__).parent / "fonts"

# Characters we need for all cards
SUBSET_CHARS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    "0123456789 .,;:!?'-&|/@#()[]{}+*=<>_%$·•—–…\""
)

def _subset_font(src: pathlib.Path, out: pathlib.Path, text: str) -> pathlib.Path:
    """Subset a TTF/OTF font to WOFF using pyftsubset."""
    cmd = [
        "pyftsubset", str(src),
        f"--text={text}",
        "--flavor=woff",
        f"--output-file={out}",
        "--layout-features=kern,liga,calt",
        "--no-hinting",
        "--desubroutinize",
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return out


def _font_data_uri(woff_path: pathlib.Path) -> str:
    b64 = base64.b64encode(woff_path.read_bytes()).decode()
    return f"data:font/woff;base64,{b64}"


def ensure_fonts() -> dict[str, str]:
    """
    Download fonts if missing, subset them, return {name: data-uri}.
    """
    FONT_DIR.mkdir(exist_ok=True)
    fonts_info = {
        "Space Grotesk": {
            "file": "SpaceGrotesk-Bold.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/space-grotesk@latest/latin-700-normal.ttf",
            "weight": "700",
        },
        "Inter": {
            "file": "Inter-Regular.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/inter@latest/latin-400-normal.ttf",
            "weight": "400",
        },
    }
    result = {}
    for name, info in fonts_info.items():
        ttf = FONT_DIR / info["file"]
        woff = FONT_DIR / info["file"].replace(".ttf", ".woff")
        if not ttf.exists():
            print(f"  ↓ Downloading {name}...")
            subprocess.run(
                ["curl", "-sL", "-o", str(ttf), info["url"]],
                check=True,
            )
        if not woff.exists():
            print(f"  ✂ Subsetting {name}...")
            _subset_font(ttf, woff, SUBSET_CHARS)
        result[name] = _font_data_uri(woff)
    return result


# ─── SVG Primitives ────────────────────────────────────────────────────────
def _reduced_motion_css() -> str:
    """CSS block that disables all animations under prefers-reduced-motion."""
    return textwrap.dedent("""\
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after {
            animation-duration: 0.001s !important;
            animation-delay: 0s !important;
            animation-iteration-count: 1 !important;
            transition-duration: 0.001s !important;
          }
        }
    """)


def _font_face_css(fonts: dict[str, str]) -> str:
    blocks = []
    weights = {"Space Grotesk": "700", "Inter": "400"}
    for name, uri in fonts.items():
        blocks.append(textwrap.dedent(f"""\
            @font-face {{
              font-family: '{name}';
              src: url('{uri}') format('woff');
              font-weight: {weights.get(name, '400')};
              font-style: normal;
            }}
        """))
    return "\n".join(blocks)


def _card_shell(
    inner: str,
    width: int,
    height: int,
    fonts: dict[str, str],
    extra_css: str = "",
    extra_defs: str = "",
    delay_base: float = 0.0,
) -> str:
    """Wrap content in a full SVG card with background, fonts, and animation base."""
    css = _font_face_css(fonts) + "\n" + _reduced_motion_css()
    if extra_css:
        css += "\n" + extra_css

    return textwrap.dedent(f"""\
        <svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
             width="{width}" height="{height}" viewBox="0 0 {width} {height}">
          <defs>
            <linearGradient id="accentGrad" x1="0%" y1="0%" x2="100%" y2="100%">
              <stop offset="0%" stop-color="{ACCENT}"/>
              <stop offset="100%" stop-color="{ACCENT2}"/>
            </linearGradient>
            {extra_defs}
          </defs>
          <style>
            {css}
          </style>
          <rect width="{width}" height="{height}" rx="{CARD_R}" fill="{BG_CARD}"
                stroke="{ACCENT}" stroke-opacity="0.15" stroke-width="1"/>
          {inner}
        </svg>
    """)


def _fade_in(el_id: str, delay: float, dur: float = 0.6) -> str:
    """SMIL animate for fade-in. Respects STATIC mode."""
    if STATIC:
        return ""
    return (
        f'<animate xlink:href="#{el_id}" attributeName="opacity" '
        f'from="0" to="1" begin="{delay:.2f}s" dur="{dur:.1f}s" '
        f'fill="freeze"/>'
    )

def _slide_up(el_id: str, delay: float, offset: int = 20, dur: float = 0.5) -> str:
    """SMIL animate for slide-up entrance."""
    if STATIC:
        return ""
    return (
        f'<animateTransform xlink:href="#{el_id}" attributeName="transform" '
        f'type="translate" from="0 {offset}" to="0 0" '
        f'begin="{delay:.2f}s" dur="{dur:.1f}s" fill="freeze"/>'
    )


# ─── Card 1: Hero ──────────────────────────────────────────────────────────
def render_hero(fonts: dict[str, str]) -> str:
    h = 220
    portrait_block = ""
    text_x = 60

    if PORTRAIT and os.path.isfile(PORTRAIT):
        img_b64 = base64.b64encode(pathlib.Path(PORTRAIT).read_bytes()).decode()
        ext = pathlib.Path(PORTRAIT).suffix.lstrip(".")
        mime = f"image/{ext}" if ext != "jpg" else "image/jpeg"
        portrait_block = (
            f'<g id="portrait" opacity="{0 if not STATIC else 1}">'
            f'<clipPath id="circClip"><circle cx="720" cy="110" r="65"/></clipPath>'
            f'<image href="data:{mime};base64,{img_b64}" '
            f'x="655" y="45" width="130" height="130" clip-path="url(#circClip)"/>'
            f'<circle cx="720" cy="110" r="65" fill="none" stroke="url(#accentGrad)" stroke-width="2"/>'
            f'</g>'
        )
        text_x = 60

    init_opacity = "1" if STATIC else "0"

    # Animated gradient line
    gradient_line = (
        f'<rect id="gradLine" x="60" y="145" width="120" height="3" rx="1.5" '
        f'fill="url(#accentGrad)" opacity="{init_opacity}"/>'
    )

    inner = f"""\
      <g id="heroName" opacity="{init_opacity}">
        <text x="{text_x}" y="75" font-family="'Space Grotesk',sans-serif"
              font-size="38" font-weight="700" fill="{TEXT}">
          Prateek Maurya
        </text>
      </g>
      <g id="heroTag" opacity="{init_opacity}">
        <text x="{text_x}" y="115" font-family="'Inter',sans-serif"
              font-size="18" fill="{ACCENT}">
          Frontend Developer  ·  Video Editor  ·  Motion Designer
        </text>
      </g>
      <g id="heroSub" opacity="{init_opacity}">
        <text x="{text_x}" y="175" font-family="'Inter',sans-serif"
              font-size="14" fill="{TEXT_DIM}">
          Crafting beautiful web experiences &amp; stunning visual content from Bhopal, India
        </text>
        <text x="{text_x}" y="198" font-family="'Inter',sans-serif"
              font-size="13" fill="{TEXT_DIM}">
          prateekmaurya.work@gmail.com  ·  prateekfx7.github.io
        </text>
      </g>
      {gradient_line}
      {portrait_block}
    """

    anims = "\n".join([
        _fade_in("heroName", 0.2),
        _slide_up("heroName", 0.2),
        _fade_in("heroTag", 0.5),
        _slide_up("heroTag", 0.5),
        _fade_in("gradLine", 0.7),
        _fade_in("heroSub", 0.9),
        _slide_up("heroSub", 0.9, 15),
    ])
    if portrait_block:
        anims += "\n" + _fade_in("portrait", 1.1)

    return _card_shell(inner + anims, CARD_W, h, fonts, extra_css=textwrap.dedent("""\
        @keyframes shimmer {
          0%   { stop-color: """ + ACCENT + """; }
          50%  { stop-color: """ + ACCENT2 + """; }
          100% { stop-color: """ + ACCENT + """; }
        }
    """))


# ─── Card 2: Tiles (3 linked skill groups) ─────────────────────────────────
def render_tiles(fonts: dict[str, str]) -> str:
    h = 180
    tile_w = 240
    gap = 30
    start_x = (CARD_W - 3 * tile_w - 2 * gap) // 2

    tiles = [
        ("⚡ Frontend", "HTML · CSS · JS\nReact · Webflow", ACCENT),
        ("🎨 Design", "Figma · Photoshop\nAfter Effects", ACCENT2),
        ("🛠 Tools", "Git · Python\nVS Code · Blender", "#10b981"),
    ]
    init_opacity = "1" if STATIC else "0"

    inner_parts = []
    anim_parts = []
    for i, (title, desc, color) in enumerate(tiles):
        x = start_x + i * (tile_w + gap)
        tid = f"tile{i}"
        lines = desc.split("\n")
        desc_lines = "".join(
            f'<tspan x="{x + tile_w // 2}" dy="22">{ln}</tspan>'
            for ln in lines
        )
        inner_parts.append(f"""\
          <g id="{tid}" opacity="{init_opacity}">
            <rect x="{x}" y="25" width="{tile_w}" height="130" rx="12"
                  fill="{BG}" stroke="{color}" stroke-opacity="0.3" stroke-width="1"/>
            <text x="{x + tile_w // 2}" y="70" text-anchor="middle"
                  font-family="'Space Grotesk',sans-serif" font-size="18"
                  font-weight="700" fill="{color}">{title}</text>
            <text x="{x + tile_w // 2}" y="85" text-anchor="middle"
                  font-family="'Inter',sans-serif" font-size="13" fill="{TEXT_DIM}">
              {desc_lines}
            </text>
          </g>
        """)
        delay = 0.3 + i * 0.2
        anim_parts.append(_fade_in(tid, delay))
        anim_parts.append(_slide_up(tid, delay, 25))

    inner = "\n".join(inner_parts) + "\n".join(anim_parts)
    return _card_shell(inner, CARD_W, h, fonts)


# ─── Card 3: Stats (contribution chart) ────────────────────────────────────
def _load_contributions() -> dict:
    p = pathlib.Path(__file__).parent / "data" / "contributions.json"
    if p.exists():
        data = json.loads(p.read_text())
        if data.get("contributions"):
            return data
    # Generate sample data for local dev
    print("  ⚠ No contributions.json found — using sample data")
    today = datetime.now()
    days = []
    import random
    random.seed(42)
    for i in range(365):
        d = today - timedelta(days=364 - i)
        days.append({
            "date": d.strftime("%Y-%m-%d"),
            "count": random.choice([0, 0, 0, 1, 2, 3, 5, 8]) if d.weekday() < 5
                     else random.choice([0, 0, 1, 2]),
        })
    return {"contributions": days}


def render_stats(fonts: dict[str, str]) -> str:
    data = _load_contributions()
    days = data.get("contributions", [])

    # Aggregate monthly
    monthly: dict[str, int] = defaultdict(int)
    total = 0
    streak = 0
    max_streak = 0
    cur_streak = 0
    busiest_day = ""
    busiest_count = 0
    active_days = 0

    for d in days:
        c = d["count"]
        total += c
        m = d["date"][:7]  # YYYY-MM
        monthly[m] += c
        if c > 0:
            active_days += 1
            cur_streak += 1
            if cur_streak > max_streak:
                max_streak = cur_streak
            if c > busiest_count:
                busiest_count = c
                busiest_day = d["date"]
        else:
            cur_streak = 0

    months = sorted(monthly.keys())[-12:]  # last 12 months
    values = [monthly[m] for m in months]
    max_val = max(values) if values else 1

    h = 280
    chart_x, chart_y = 60, 90
    chart_w, chart_h = CARD_W - 120, 130
    n_months = max(len(months), 1)
    bar_w = chart_w / n_months * 0.6
    gap = chart_w / n_months * 0.4
    init_opacity = "1" if STATIC else "0"

    # Stat badges
    stats = [
        ("Total", str(total)),
        ("Streak", f"{max_streak}d"),
        ("Active", f"{active_days}d"),
        ("Busiest", busiest_day[5:] if busiest_day else "—"),
    ]
    stat_parts = []
    for i, (label, val) in enumerate(stats):
        sx = 60 + i * 185
        stat_parts.append(f"""\
          <g id="stat{i}" opacity="{init_opacity}">
            <text x="{sx}" y="55" font-family="'Space Grotesk',sans-serif"
                  font-size="22" font-weight="700" fill="{ACCENT}">{val}</text>
            <text x="{sx}" y="72" font-family="'Inter',sans-serif"
                  font-size="12" fill="{TEXT_DIM}">{label}</text>
          </g>
        """)

    # Bars
    bar_parts = []
    anim_parts = []
    for i, (m, v) in enumerate(zip(months, values)):
        bh = max(4, (v / max_val) * chart_h) if max_val else 4
        bx = chart_x + i * (bar_w + gap) + gap / 2
        by = chart_y + chart_h - bh
        bid = f"bar{i}"
        label = m[5:]  # MM
        bar_parts.append(f"""\
          <g id="{bid}" opacity="{init_opacity}">
            <rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}"
                  rx="3" fill="url(#accentGrad)"/>
            <text x="{bx + bar_w / 2:.1f}" y="{chart_y + chart_h + 18}"
                  text-anchor="middle" font-family="'Inter',sans-serif"
                  font-size="10" fill="{TEXT_DIM}">{label}</text>
          </g>
        """)
        delay = 0.3 + i * 0.08
        anim_parts.append(_fade_in(bid, delay))

    for i in range(len(stats)):
        anim_parts.append(_fade_in(f"stat{i}", 0.1 + i * 0.15))

    inner = (
        f'<text x="60" y="30" font-family="\'Space Grotesk\',sans-serif" '
        f'font-size="14" font-weight="700" fill="{TEXT_DIM}">CONTRIBUTIONS</text>\n'
        + "\n".join(stat_parts)
        + "\n".join(bar_parts)
        + "\n".join(anim_parts)
    )
    return _card_shell(inner, CARD_W, h, fonts)


# ─── Card 4: Repo cards ────────────────────────────────────────────────────
FEATURED_REPOS = [
    {
        "name": "portflio-prateekfx",
        "desc": "My personal portfolio — built with HTML, CSS, and JavaScript. Showcases projects, skills, and contact info.",
        "lang": "HTML",
        "lang_color": "#e34c26",
        "stars": 0,
        "url": "https://github.com/prateekfx7/portflio-prateekfx",
    },
    {
        "name": "calculator-prateekfx",
        "desc": "A clean, responsive calculator app built with vanilla JavaScript.",
        "lang": "JavaScript",
        "lang_color": "#f1e05a",
        "stars": 0,
        "url": "https://github.com/prateekfx7/calculator-prateekfx",
    },
    {
        "name": "weather-app",
        "desc": "Real-time weather app using a public API — search any city for current conditions.",
        "lang": "JavaScript",
        "lang_color": "#f1e05a",
        "stars": 0,
        "url": "https://github.com/prateekfx7/weather-app",
    },
    {
        "name": "To-do-list-",
        "desc": "Task manager with add, complete, and delete functionality. Clean minimal UI.",
        "lang": "JavaScript",
        "lang_color": "#f1e05a",
        "stars": 0,
        "url": "https://github.com/prateekfx7/To-do-list-",
    },
    {
        "name": "Passwordgenerator",
        "desc": "Secure random password generator with customisable length and character sets.",
        "lang": "JavaScript",
        "lang_color": "#f1e05a",
        "stars": 0,
        "url": "https://github.com/prateekfx7/Passwordgenerator",
    },
]


def render_repo(repo: dict, fonts: dict[str, str], card_index: int) -> str:
    h = 140
    init_opacity = "1" if STATIC else "0"

    # Repo icon (book)
    repo_icon = (
        '<path d="M4 2h12a2 2 0 012 2v12a2 2 0 01-2 2H6a2 2 0 01-2-2V4a2 2 0 012-2z'
        'M6 2v20M12 10H8" fill="none" stroke="' + TEXT_DIM + '" stroke-width="1.5" '
        'stroke-linecap="round" stroke-linejoin="round"/>'
    )

    # Star icon
    star_icon = (
        '<path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25'
        'L7 14.14 2 9.27l6.91-1.01L12 2z" fill="none" stroke="' + TEXT_DIM + '" '
        'stroke-width="1.5" stroke-linejoin="round"/>'
    )

    inner = f"""\
      <g id="repoCard{card_index}" opacity="{init_opacity}">
        <!-- repo icon + name -->
        <svg x="55" y="28" width="20" height="20" viewBox="0 0 24 24">{repo_icon}</svg>
        <text x="82" y="45" font-family="'Space Grotesk',sans-serif"
              font-size="18" font-weight="700" fill="{ACCENT}">
          {repo['name']}
        </text>

        <!-- description -->
        <text x="60" y="78" font-family="'Inter',sans-serif"
              font-size="13" fill="{TEXT_DIM}">
          {repo['desc'][:90]}
        </text>

        <!-- language dot + label -->
        <circle cx="68" cy="112" r="6" fill="{repo['lang_color']}"/>
        <text x="80" y="116" font-family="'Inter',sans-serif"
              font-size="12" fill="{TEXT_DIM}">{repo['lang']}</text>

        <!-- stars -->
        <svg x="160" y="102" width="16" height="16" viewBox="0 0 24 24">{star_icon}</svg>
        <text x="182" y="116" font-family="'Inter',sans-serif"
              font-size="12" fill="{TEXT_DIM}">{repo['stars']}</text>
      </g>
    """

    anims = _fade_in(f"repoCard{card_index}", 0.3) + "\n" + _slide_up(f"repoCard{card_index}", 0.3, 20)
    return _card_shell(inner + anims, CARD_W, h, fonts)


# ─── Card 5: Contribution graph (heatmap) ──────────────────────────────────
def render_graph(fonts: dict[str, str]) -> str:
    data = _load_contributions()
    days = data.get("contributions", [])

    h = 200
    cell = 12
    gap_cell = 3
    start_x = 60
    start_y = 55
    init_opacity = "1" if STATIC else "0"

    # Find max for intensity
    max_c = max((d["count"] for d in days), default=1) or 1

    def intensity(c: int) -> str:
        if c == 0:
            return "#161b22"
        ratio = c / max_c
        if ratio < 0.25:
            return "#0e3a3f"
        elif ratio < 0.5:
            return "#0a6c6e"
        elif ratio < 0.75:
            return "#00a0a5"
        else:
            return ACCENT

    # Build grid — 53 weeks × 7 days
    # Pad to align with weekdays
    if days:
        first = datetime.strptime(days[0]["date"], "%Y-%m-%d")
        dow = first.weekday()  # Mon=0
        # GitHub starts on Sunday
        dow_sun = (dow + 1) % 7
        pad = [{"date": "", "count": 0}] * dow_sun
        all_days = pad + days
    else:
        all_days = days

    rects = []
    for idx, d in enumerate(all_days):
        week = idx // 7
        day = idx % 7
        x = start_x + week * (cell + gap_cell)
        y = start_y + day * (cell + gap_cell)
        color = intensity(d["count"])
        rid = f"gc{idx}"
        delay = 0.1 + (idx * 0.003) if not STATIC else 0
        opacity = init_opacity

        rects.append(
            f'<rect id="{rid}" x="{x}" y="{y}" width="{cell}" height="{cell}" '
            f'rx="2" fill="{color}" opacity="{opacity}">'
        )
        if not STATIC:
            rects.append(
                f'  <animate attributeName="opacity" from="0" to="1" '
                f'begin="{delay:.3f}s" dur="0.3s" fill="freeze"/>'
            )
        rects.append('</rect>')

    # Day labels
    day_labels = ["", "Mon", "", "Wed", "", "Fri", ""]
    label_els = []
    for i, lbl in enumerate(day_labels):
        if lbl:
            y = start_y + i * (cell + gap_cell) + cell - 2
            label_els.append(
                f'<text x="40" y="{y}" text-anchor="end" '
                f'font-family="\'Inter\',sans-serif" font-size="10" '
                f'fill="{TEXT_DIM}">{lbl}</text>'
            )

    inner = (
        f'<text x="60" y="35" font-family="\'Space Grotesk\',sans-serif" '
        f'font-size="14" font-weight="700" fill="{TEXT_DIM}">CONTRIBUTION GRAPH</text>\n'
        + "\n".join(label_els)
        + "\n".join(rects)
    )

    # Legend
    legend_x = CARD_W - 200
    legend_y = h - 25
    legend_colors = ["#161b22", "#0e3a3f", "#0a6c6e", "#00a0a5", ACCENT]
    legend = f'<text x="{legend_x - 35}" y="{legend_y + 10}" font-family="\'Inter\',sans-serif" font-size="10" fill="{TEXT_DIM}">Less</text>'
    for i, lc in enumerate(legend_colors):
        lx = legend_x + i * (cell + 3)
        legend += f'<rect x="{lx}" y="{legend_y}" width="{cell}" height="{cell}" rx="2" fill="{lc}"/>'
    legend += f'<text x="{legend_x + len(legend_colors) * (cell + 3) + 5}" y="{legend_y + 10}" font-family="\'Inter\',sans-serif" font-size="10" fill="{TEXT_DIM}">More</text>'

    return _card_shell(inner + legend, CARD_W, h, fonts)


# ─── Main ───────────────────────────────────────────────────────────────────
def main():
    print("🎨 Rendering SVG cards...")
    if STATIC:
        print("   Mode: STATIC (final frame, no animations)")
    else:
        print("   Mode: ANIMATED")

    OUT_DIR.mkdir(exist_ok=True)

    fonts = ensure_fonts()
    print("  ✓ Fonts ready\n")

    # 1) Hero
    print("  → hero.svg")
    (OUT_DIR / "hero.svg").write_text(render_hero(fonts))

    # 2) Tiles
    print("  → tiles.svg")
    (OUT_DIR / "tiles.svg").write_text(render_tiles(fonts))

    # 3) Stats
    print("  → stats.svg")
    (OUT_DIR / "stats.svg").write_text(render_stats(fonts))

    # 4) Repo cards
    for i, repo in enumerate(FEATURED_REPOS):
        fname = f"repo-{repo['name'].lower()}.svg"
        print(f"  → {fname}")
        (OUT_DIR / fname).write_text(render_repo(repo, fonts, i))

    # 5) Contribution graph
    print("  → graph.svg")
    (OUT_DIR / "graph.svg").write_text(render_graph(fonts))

    print(f"\n✅ All cards written to {OUT_DIR}/")
    print("   Set STATIC=1 to render screenshot-ready final frames.")


if __name__ == "__main__":
    main()
