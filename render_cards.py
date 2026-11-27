#!/usr/bin/env python3
"""
render_cards.py — Animated SVG profile card renderer for prateekfx7
===================================================================
Generates a stack of editorial paper-and-ink SVG cards in cards/ for
a GitHub profile README.

Cards produced:
  1. hero.svg               – Name (Instrument Serif + SMIL blue shine), bio,
                              link, and row-by-row ASCII portrait
  2. graph.svg              – Brand-blue contribution heatmap ("Every day, in blue")
  3. stats.svg              – Last 12 months bar chart + streak, active days, busiest day
  4. tile-build.svg         – Blue world tile (linked at 32.5% width)
  5. tile-motion.svg        – Red world tile (linked at 32.5% width)
  6. tile-learn.svg         – Yellow world tile (linked at 32.5% width)
  7. coding-header.svg      – "What I'm coding" Instrument Serif section heading
  8. repo-*.svg             – Featured repository cards (linked at 32.5% width)

Environment:
  STATIC=1                  – Render final frame with all animations settled (for screenshots)

Reads:
  data/contributions.json   – Refreshed daily by GitHub Action
  data/portrait.txt         – ASCII portrait lines
"""

from __future__ import annotations
import base64
import html
import json
import os
import pathlib
import random
import subprocess
import textwrap
from collections import defaultdict
from datetime import datetime, timedelta

# ─── Brand & Paper Palette ──────────────────────────────────────────────────
PAPER       = "#f7f6f2"
PAPER_BORDER = "#e4e2da"
INK         = "#141413"
INK_BODY    = "#4a4944"
INK_MUTED   = "#6e6d68"
INK_SUBTLE  = "#9e9c95"
HAIRLINE    = "#e4e2da"

BLUE        = "#1447e6"
BLUE_LIGHT  = "#3b82f6"
RED         = "#e5392d"
YELLOW      = "#facc15"

HEAT_COLORS = ["#ebebe5", "#dbeafe", "#93c5fd", "#3b82f6", "#1447e6"]

STATIC      = os.environ.get("STATIC", "0") == "1"
ROOT        = pathlib.Path(__file__).parent
OUT_DIR     = ROOT / "cards"
FONT_DIR    = ROOT / "fonts"
DATA_DIR    = ROOT / "data"

SUBSET_CHARS = (
    "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
    "0123456789 .,;:!?'-&|/@#()[]{}+*=<>_%$·•—–…\"/↗→"
)


# ─── Font Subsetting & Embedding ────────────────────────────────────────────
def _subset_font(src: pathlib.Path, out: pathlib.Path, text: str) -> pathlib.Path:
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


def ensure_fonts() -> dict[str, dict[str, str]]:
    FONT_DIR.mkdir(exist_ok=True)
    specs = [
        {
            "key": "serif-regular",
            "family": "Instrument Serif",
            "weight": "400",
            "style": "normal",
            "file": "InstrumentSerif-Regular.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/instrument-serif@latest/latin-400-normal.ttf",
        },
        {
            "key": "serif-italic",
            "family": "Instrument Serif",
            "weight": "400",
            "style": "italic",
            "file": "InstrumentSerif-Italic.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/instrument-serif@latest/latin-400-italic.ttf",
        },
        {
            "key": "sans-regular",
            "family": "Inter",
            "weight": "400",
            "style": "normal",
            "file": "Inter-Regular.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/inter@latest/latin-400-normal.ttf",
        },
        {
            "key": "sans-medium",
            "family": "Inter",
            "weight": "500",
            "style": "normal",
            "file": "Inter-Medium.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/inter@latest/latin-500-normal.ttf",
        },
        {
            "key": "sans-bold",
            "family": "Inter",
            "weight": "700",
            "style": "normal",
            "file": "Inter-Bold.ttf",
            "url": "https://cdn.jsdelivr.net/fontsource/fonts/inter@latest/latin-700-normal.ttf",
        },
    ]

    result: dict[str, dict[str, str]] = {}
    for s in specs:
        ttf = FONT_DIR / s["file"]
        woff = FONT_DIR / s["file"].replace(".ttf", ".woff")
        if not ttf.exists():
            print(f"  ↓ Downloading {s['file']}...")
            subprocess.run(["curl", "-sL", "-o", str(ttf), s["url"]], check=True)
        if not woff.exists():
            print(f"  ✂ Subsetting {s['file']}...")
            _subset_font(ttf, woff, SUBSET_CHARS)
        result[s["key"]] = {
            "family": s["family"],
            "weight": s["weight"],
            "style": s["style"],
            "uri": _font_data_uri(woff),
        }
    return result


def _font_css(fonts: dict[str, dict[str, str]], keys: list[str]) -> str:
    blocks = []
    for k in keys:
        f = fonts[k]
        blocks.append(
            f"@font-face {{ font-family: '{f['family']}'; "
            f"src: url('{f['uri']}') format('woff'); "
            f"font-weight: {f['weight']}; font-style: {f['style']}; }}"
        )
    return "\n".join(blocks)


def _base_css() -> str:
    if STATIC:
        return """
        @media (prefers-reduced-motion: reduce) {
          *, *::before, *::after { animation: none !important; transition: none !important; }
        }
        """
    return """
    @keyframes fadeRise {
      from { opacity: 0; transform: translateY(10px); }
      to   { opacity: 1; transform: translateY(0); }
    }
    @keyframes fadeIn {
      from { opacity: 0; }
      to   { opacity: 1; }
    }
    @keyframes growUp {
      from { transform: scaleY(0); opacity: 0.3; }
      to   { transform: scaleY(1); opacity: 1; }
    }
    @keyframes popIn {
      0%   { opacity: 0; transform: scale(0.5); }
      70%  { opacity: 1; transform: scale(1.12); }
      100% { opacity: 1; transform: scale(1); }
    }
    @keyframes dotPulse {
      0%, 100% { transform: scale(1); opacity: 1; }
      50%      { transform: scale(1.45); opacity: 0.55; }
    }
    @keyframes tileSwing {
      0%   { opacity: 0; transform: translateY(28px) rotate(2.5deg); }
      65%  { opacity: 1; transform: translateY(-4px) rotate(-0.6deg); }
      100% { opacity: 1; transform: translateY(0) rotate(0deg); }
    }
    @keyframes arrowNudge {
      0%, 75%, 100% { transform: translate(0, 0); }
      85%           { transform: translate(3px, -3px); }
    }
    @keyframes ringPulse {
      0%   { r: 8; opacity: 0.45; }
      100% { r: 42; opacity: 0; }
    }
    @keyframes shineSweep {
      0%, 60% { transform: translateX(-140%); }
      100%    { transform: translateX(220%); }
    }
    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.001s !important;
        animation-delay: 0s !important;
        animation-iteration-count: 1 !important;
        transition-duration: 0.001s !important;
      }
    }
    """


def _svg_wrap(
    width: int,
    height: int,
    fonts: dict[str, dict[str, str]],
    font_keys: list[str],
    body: str,
    extra_css: str = "",
    extra_defs: str = "",
    bg_fill: str = PAPER,
    border_fill: str = PAPER_BORDER,
    rx: int = 14,
) -> str:
    css = _font_css(fonts, font_keys) + "\n" + _base_css() + "\n" + extra_css
    bg_rect = (
        f'<rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" '
        f'rx="{rx}" fill="{bg_fill}" stroke="{border_fill}" stroke-width="1"/>'
        if bg_fill != "none" else ""
    )
    return textwrap.dedent(f"""\
        <svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">
          <defs>
            {extra_defs}
          </defs>
          <style>
            {css}
          </style>
          {bg_rect}
          {body}
        </svg>
    """)


# ─── Card 1: Hero ───────────────────────────────────────────────────────────
def render_hero(fonts: dict[str, dict[str, str]]) -> str:
    w, h = 840, 320
    portrait_path = DATA_DIR / "portrait.txt"
    portrait_lines = portrait_path.read_text().splitlines() if portrait_path.exists() else []

    # ASCII portrait rows (print in row by row, 18ms per row)
    portrait_svg = []
    if portrait_lines:
        start_y = 32
        row_step = 6.2
        for idx, line in enumerate(portrait_lines):
            if not line.strip():
                continue
            escaped = html.escape(line)
            y = start_y + idx * row_step
            if STATIC:
                portrait_svg.append(
                    f'<text x="515" y="{y:.1f}" xml:space="preserve" '
                    f'font-family="ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace" '
                    f'font-size="5.8" fill="#52514d">{escaped}</text>'
                )
            else:
                delay = 0.12 + idx * 0.018
                portrait_svg.append(
                    f'<text x="515" y="{y:.1f}" xml:space="preserve" opacity="0" '
                    f'font-family="ui-monospace,SFMono-Regular,Menlo,Monaco,Consolas,monospace" '
                    f'font-size="5.8" fill="#52514d">{escaped}'
                    f'<animate attributeName="opacity" from="0" to="1" '
                    f'begin="{delay:.3f}s" dur="0.08s" fill="freeze"/></text>'
                )

    # Blue shine gradient across last name using SMIL gradientTransform
    shine_def = f"""
    <linearGradient id="nameShine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{INK}"/>
      <stop offset="40%" stop-color="{INK}"/>
      <stop offset="50%" stop-color="{BLUE}"/>
      <stop offset="60%" stop-color="{INK}"/>
      <stop offset="100%" stop-color="{INK}"/>
      {'' if STATIC else '<animateTransform attributeName="gradientTransform" type="translate" from="-1 0" to="2 0" begin="1.2s" dur="4.5s" repeatCount="indefinite"/>'}
    </linearGradient>
    """

    anim_r1 = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.55s cubic-bezier(0.22,1,0.36,1) 0.12s forwards;"'
    anim_r2 = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.55s cubic-bezier(0.22,1,0.36,1) 0.26s forwards;"'
    anim_bio = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.5s ease-out 0.44s forwards;"'
    anim_dot = "" if STATIC else 'style="transform-box: fill-box; transform-origin: center; animation: dotPulse 2.4s ease-in-out infinite;"'

    body = f"""
      <!-- Status pill -->
      <circle cx="48" cy="40" r="3.5" fill="{BLUE}" {anim_dot}/>
      <text x="60" y="43.5" font-family="'Inter',sans-serif" font-size="10.5" font-weight="500"
            letter-spacing="1.8" fill="{INK_MUTED}">FRONTEND DEVELOPER &amp; VIDEO EDITOR</text>

      <!-- Display Name -->
      <g {anim_r1}>
        <text x="44" y="128" font-family="'Instrument Serif',serif" font-size="72" font-weight="400" fill="{INK}">Prateek</text>
      </g>
      <g {anim_r2}>
        <text x="44" y="196" font-family="'Instrument Serif',serif" font-size="72" font-weight="400" font-style="italic"
              fill="url(#nameShine)">Maurya</text>
      </g>

      <!-- Bio & Link -->
      <g {anim_bio}>
        <text x="46" y="236" font-family="'Inter',sans-serif" font-size="14" fill="{INK_BODY}">I craft modern web experiences, motion graphics,</text>
        <text x="46" y="256" font-family="'Inter',sans-serif" font-size="14" fill="{INK_BODY}">and visual stories from Bhopal, India.</text>
        <text x="46" y="286" font-family="'Inter',sans-serif" font-size="12.5" font-weight="500" fill="{INK}">prateekfx7.github.io <tspan fill="{BLUE}">↗</tspan></text>
      </g>

      <!-- ASCII Portrait -->
      {''.join(portrait_svg)}
    """

    return _svg_wrap(
        w, h, fonts,
        ["serif-regular", "serif-italic", "sans-regular", "sans-medium"],
        body, extra_defs=shine_def
    )


# ─── Contribution Data Loader ───────────────────────────────────────────────
def load_contributions() -> list[dict]:
    p = DATA_DIR / "contributions.json"
    if p.exists():
        data = json.loads(p.read_text())
        if data.get("contributions"):
            return data["contributions"]
    # Realistic sample fallback for local preview before Action runs
    today = datetime.now()
    random.seed(42)
    days = []
    for i in range(365):
        d = today - timedelta(days=364 - i)
        c = random.choice([0, 0, 1, 2, 3, 5, 8, 12]) if d.weekday() < 5 else random.choice([0, 0, 1, 3])
        days.append({"date": d.strftime("%Y-%m-%d"), "count": c})
    return days


# ─── Card 2: Blue Contribution Graph ────────────────────────────────────────
def render_graph(fonts: dict[str, dict[str, str]]) -> str:
    w, h = 840, 210
    days = load_contributions()
    max_c = max((d["count"] for d in days), default=1) or 1

    def heat_color(c: int) -> str:
        if c == 0:
            return HEAT_COLORS[0]
        r = c / max_c
        if r < 0.25:
            return HEAT_COLORS[1]
        if r < 0.50:
            return HEAT_COLORS[2]
        if r < 0.75:
            return HEAT_COLORS[3]
        return HEAT_COLORS[4]

    # Align to Sunday-start weeks (53 cols x 7 rows)
    if days:
        first_dt = datetime.strptime(days[0]["date"], "%Y-%m-%d")
        pad = [{"date": "", "count": 0}] * ((first_dt.weekday() + 1) % 7)
        grid_days = pad + days
    else:
        grid_days = []

    cell = 11.2
    gap = 3.2
    step = cell + gap
    start_x = 44
    start_y = 72

    squares = []
    month_positions: list[tuple[int, str]] = []
    seen_months: set[str] = set()

    for idx, d in enumerate(grid_days):
        week = idx // 7
        dow = idx % 7
        if week >= 53:
            break
        x = start_x + week * step
        y = start_y + dow * step
        color = heat_color(d["count"])

        if d["date"] and dow == 0:
            ym = d["date"][:7]
            if ym not in seen_months:
                seen_months.add(ym)
                m_name = datetime.strptime(d["date"], "%Y-%m-%d").strftime("%b")
                month_positions.append((week, m_name))

        if STATIC:
            squares.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{color}"/>'
            )
        else:
            delay = 0.60 + week * 0.016 + dow * 0.004
            squares.append(
                f'<rect x="{x:.1f}" y="{y:.1f}" width="{cell}" height="{cell}" rx="2.5" fill="{color}" opacity="0">'
                f'<animate attributeName="opacity" from="0" to="1" begin="{delay:.3f}s" dur="0.18s" fill="freeze"/>'
                f'</rect>'
            )

    # Month labels (skip if too close)
    month_els = []
    last_x = -100.0
    for week, m_name in month_positions:
        mx = start_x + week * step
        if mx - last_x >= 36:
            month_els.append(
                f'<text x="{mx:.1f}" y="{start_y + 7 * step + 14}" '
                f'font-family="\'Inter\',sans-serif" font-size="10" fill="{INK_SUBTLE}">{m_name}</text>'
            )
            last_x = mx

    # Legend
    lx = w - 165
    ly = start_y + 7 * step + 4
    legend = [f'<text x="{lx - 26}" y="{ly + 9}" font-family="\'Inter\',sans-serif" font-size="10" fill="{INK_SUBTLE}">less</text>']
    for i, hc in enumerate(HEAT_COLORS):
        legend.append(f'<rect x="{lx + i * 14}" y="{ly}" width="10" height="10" rx="2" fill="{hc}"/>')
    legend.append(f'<text x="{lx + 75}" y="{ly + 9}" font-family="\'Inter\',sans-serif" font-size="10" fill="{INK_SUBTLE}">more</text>')

    anim_hdr = "" if STATIC else 'style="opacity:0; animation: fadeIn 0.45s ease-out 0.52s forwards;"'

    body = f"""
      <g {anim_hdr}>
        <text x="44" y="46" font-family="'Instrument Serif',serif" font-size="28" fill="{INK}">
          Every day, <tspan font-style="italic" fill="{BLUE}">in blue</tspan>
        </text>
        <text x="{w - 44}" y="42" text-anchor="end" font-family="'Inter',sans-serif" font-size="10"
              font-weight="500" letter-spacing="1.6" fill="{INK_SUBTLE}">REFRESHED DAILY</text>
      </g>
      {''.join(squares)}
      {''.join(month_els)}
      {''.join(legend)}
    """

    return _svg_wrap(
        w, h, fonts,
        ["serif-regular", "serif-italic", "sans-regular", "sans-medium"],
        body
    )


# ─── Card 3: Monthly Activity & Streak ──────────────────────────────────────
def render_stats(fonts: dict[str, dict[str, str]]) -> str:
    w, h = 840, 310
    days = load_contributions()

    monthly: dict[str, int] = defaultdict(int)
    total = 0
    active_days = 0
    cur_streak = 0
    max_streak = 0
    busiest_count = 0

    for d in days:
        c = d["count"]
        total += c
        monthly[d["date"][:7]] += c
        if c > 0:
            active_days += 1
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
            busiest_count = max(busiest_count, c)
        else:
            cur_streak = 0

    months = sorted(monthly.keys())[-12:] or ["2026-01"]
    values = [monthly[m] for m in months]
    max_val = max(values) if values else 1
    best_idx = values.index(max_val)

    # Bar chart geometry (left 2/3)
    chart_x = 44
    chart_y = 148
    chart_w = 490
    chart_h = 110
    n = len(months)
    slot_w = chart_w / n
    bar_w = slot_w * 0.72

    bars = []
    for i, (m, v) in enumerate(zip(months, values)):
        bh = max(6.0, (v / max_val) * chart_h) if max_val else 6.0
        bx = chart_x + i * slot_w + (slot_w - bar_w) / 2
        by = chart_y + chart_h - bh
        is_best = (i == best_idx and v > 0)
        is_last = (i == n - 1 and not is_best)
        fill = BLUE if is_best else ("#d4d2ca" if is_last else INK)
        m_abbr = datetime.strptime(m + "-01", "%Y-%m-%d").strftime("%b")

        if STATIC:
            bars.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{fill}"/>'
            )
        else:
            delay = 1.25 + i * 0.045
            bars.append(
                f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bar_w:.1f}" height="{bh:.1f}" rx="4" fill="{fill}" '
                f'style="transform-box: fill-box; transform-origin: bottom; opacity:0; '
                f'animation: growUp 0.55s cubic-bezier(0.22,1,0.36,1) {delay:.3f}s forwards;"/>'
            )

        if is_best:
            pop_style = "" if STATIC else f'style="transform-box: fill-box; transform-origin: center; opacity:0; animation: popIn 0.4s ease-out {1.25 + n * 0.045 + 0.15:.3f}s forwards;"'
            bars.append(
                f'<text x="{bx + bar_w / 2:.1f}" y="{by - 8:.1f}" text-anchor="middle" '
                f'font-family="\'Inter\',sans-serif" font-size="10.5" font-weight="700" fill="{BLUE}" {pop_style}>{v:,}</text>'
            )

        bars.append(
            f'<text x="{bx + bar_w / 2:.1f}" y="{chart_y + chart_h + 18}" text-anchor="middle" '
            f'font-family="\'Inter\',sans-serif" font-size="10" fill="{INK_SUBTLE}">{m_abbr}</text>'
        )

    # Right-column metrics
    rx_col = 595
    total_days = len(days) or 365
    anim_hdr = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.5s ease-out 1.15s forwards;"'
    anim_m1 = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.5s ease-out 1.35s forwards;"'
    anim_m2 = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.5s ease-out 1.48s forwards;"'
    anim_m3 = "" if STATIC else 'style="opacity:0; animation: fadeRise 0.5s ease-out 1.60s forwards;"'

    body = f"""
      <!-- Left header -->
      <g {anim_hdr}>
        <text x="44" y="44" font-family="'Inter',sans-serif" font-size="10" font-weight="500"
              letter-spacing="1.6" fill="{INK_SUBTLE}">THE LAST 12 MONTHS ON GITHUB</text>
        <text x="44" y="96" font-family="'Instrument Serif',serif" font-size="44" fill="{INK}">
          {total:,} <tspan font-style="italic">contributions</tspan>
        </text>
      </g>

      <!-- Bars -->
      {''.join(bars)}

      <!-- Right stats stack -->
      <g {anim_m1}>
        <text x="{rx_col}" y="76" font-family="'Instrument Serif',serif" font-size="36" fill="{INK}">
          {max_streak} <tspan font-style="italic" font-size="32">days</tspan>
        </text>
        <text x="{rx_col}" y="96" font-family="'Inter',sans-serif" font-size="11.5" fill="{INK_MUTED}">current streak, and the longest</text>
        <line x1="{rx_col}" y1="114" x2="{w - 44}" y2="114" stroke="{HAIRLINE}" stroke-width="1"/>
      </g>

      <g {anim_m2}>
        <text x="{rx_col}" y="156" font-family="'Instrument Serif',serif" font-size="36" fill="{INK}">
          {active_days} <tspan fill="{INK_SUBTLE}" font-size="30">/ {total_days}</tspan>
        </text>
        <text x="{rx_col}" y="176" font-family="'Inter',sans-serif" font-size="11.5" fill="{INK_MUTED}">days with a commit</text>
        <line x1="{rx_col}" y1="194" x2="{w - 44}" y2="194" stroke="{HAIRLINE}" stroke-width="1"/>
      </g>

      <g {anim_m3}>
        <text x="{rx_col}" y="236" font-family="'Instrument Serif',serif" font-size="36" fill="{INK}">{busiest_count}</text>
        <text x="{rx_col}" y="256" font-family="'Inter',sans-serif" font-size="11.5" fill="{INK_MUTED}">on the busiest day</text>
      </g>
    """

    return _svg_wrap(
        w, h, fonts,
        ["serif-regular", "serif-italic", "sans-regular", "sans-medium", "sans-bold"],
        body
    )


# ─── Card 4: Three World Tiles ──────────────────────────────────────────────
def render_tile(
    fonts: dict[str, dict[str, str]],
    *,
    label: str,
    count_frames: list[str],
    final_text: str,
    desc_lines: list[str],
    bg: str,
    fg: str,
    fg_muted: str,
    delay: float,
    uid: str,
) -> str:
    w, h = 270, 230

    # SMIL <set> count-up animation across frames
    if STATIC or len(count_frames) <= 1:
        stat_el = (
            f'<text x="24" y="122" font-family="\'Instrument Serif\',serif" '
            f'font-size="40" font-style="italic" fill="{fg}">{html.escape(final_text)}</text>'
        )
    else:
        frame_dur = 0.042
        start = delay + 0.28
        parts = []
        for idx, txt in enumerate(count_frames):
            t0 = start + idx * frame_dur
            is_last = (idx == len(count_frames) - 1)
            set_end = "" if is_last else f'dur="{frame_dur:.3f}s"'
            parts.append(
                f'<text x="24" y="122" font-family="\'Instrument Serif\',serif" '
                f'font-size="40" font-style="italic" fill="{fg}" visibility="hidden">'
                f'{html.escape(txt)}'
                f'<set attributeName="visibility" to="visible" begin="{t0:.3f}s" {set_end}/>'
                f'</text>'
            )
        stat_el = "".join(parts)

    desc_svg = "".join(
        f'<text x="24" y="{158 + i * 18}" font-family="\'Inter\',sans-serif" '
        f'font-size="12" fill="{fg_muted}">{html.escape(ln)}</text>'
        for i, ln in enumerate(desc_lines)
    )

    swing_style = "" if STATIC else (
        f'style="transform-box: fill-box; transform-origin: bottom center; '
        f'opacity:0; animation: tileSwing 0.65s cubic-bezier(0.22,1,0.36,1) {delay:.2f}s forwards;"'
    )
    arrow_style = "" if STATIC else (
        f'style="animation: arrowNudge 3.2s ease-in-out {delay + 1.0:.2f}s infinite;"'
    )
    ring_style = "" if STATIC else (
        f'style="animation: ringPulse 2.8s ease-out {delay + 0.5:.2f}s infinite;"'
    )
    shine_style = "" if STATIC else (
        f'style="animation: shineSweep 5.5s ease-in-out {delay + 1.4:.2f}s infinite;"'
    )

    shine_def = f"""
      <clipPath id="clip-{uid}">
        <rect x="0" y="0" width="{w}" height="{h}" rx="14"/>
      </clipPath>
      <linearGradient id="shine-{uid}" x1="0%" y1="0%" x2="100%" y2="0%">
        <stop offset="0%" stop-color="#ffffff" stop-opacity="0"/>
        <stop offset="50%" stop-color="#ffffff" stop-opacity="0.18"/>
        <stop offset="100%" stop-color="#ffffff" stop-opacity="0"/>
      </linearGradient>
    """

    body = f"""
      <g {swing_style} clip-path="url(#clip-{uid})">
        <rect x="0" y="0" width="{w}" height="{h}" rx="14" fill="{bg}"/>

        <!-- Corner pulse ring -->
        {'' if STATIC else f'<circle cx="{w - 28}" cy="34" r="8" fill="none" stroke="{fg}" stroke-width="1.2" opacity="0" {ring_style}/>'}

        <!-- Header & nudging arrow -->
        <text x="24" y="38" font-family="'Inter',sans-serif" font-size="11" font-weight="500"
              letter-spacing="1.6" fill="{fg_muted}">{html.escape(label)}</text>
        <text x="{w - 24}" y="39" text-anchor="end" font-family="'Inter',sans-serif" font-size="14"
              fill="{fg}" {arrow_style}>→</text>

        <!-- Big serif italic stat -->
        {stat_el}

        <!-- Description -->
        {desc_svg}

        <!-- Diagonal shine sweep -->
        {'' if STATIC else f'<rect x="-60" y="-40" width="90" height="{h + 80}" fill="url(#shine-{uid})" transform="skewX(-20)" {shine_style}/>'}
      </g>
    """

    return _svg_wrap(
        w, h, fonts,
        ["serif-italic", "sans-regular", "sans-medium"],
        body, extra_defs=shine_def, bg_fill="none"
    )


# ─── Card 5: "What I'm coding" Header & Repo Cards ──────────────────────────
def render_coding_header(fonts: dict[str, dict[str, str]]) -> str:
    w, h = 840, 44
    anim = "" if STATIC else 'style="opacity:0; animation: fadeIn 0.5s ease-out 2.15s forwards;"'
    extra_css = f"""
      .coding-title {{ fill: {INK}; }}
      @media (prefers-color-scheme: dark) {{
        .coding-title {{ fill: #f4f3ef; }}
      }}
    """
    body = f"""
      <g {anim}>
        <text x="2" y="32" class="coding-title" font-family="'Instrument Serif',serif" font-size="30">
          What I'm <tspan font-style="italic">coding</tspan>
        </text>
      </g>
    """
    return _svg_wrap(
        w, h, fonts,
        ["serif-regular", "serif-italic"],
        body, extra_css=extra_css, bg_fill="none"
    )


def render_repo_card(
    fonts: dict[str, dict[str, str]],
    *,
    name: str,
    desc_lines: list[str],
    lang: str,
    meta: str,
    dot_color: str,
    delay: float,
) -> str:
    w, h = 270, 170
    anim = "" if STATIC else f'style="opacity:0; animation: fadeRise 0.5s cubic-bezier(0.22,1,0.36,1) {delay:.2f}s forwards;"'

    desc_svg = "".join(
        f'<text x="22" y="{74 + i * 17}" font-family="\'Inter\',sans-serif" '
        f'font-size="11.5" fill="{INK_BODY}">{html.escape(ln)}</text>'
        for i, ln in enumerate(desc_lines)
    )

    body = f"""
      <g {anim}>
        <circle cx="26" cy="36" r="3.5" fill="{dot_color}"/>
        <text x="37" y="40" font-family="'Inter',sans-serif" font-size="13.5" font-weight="700"
              fill="{INK}">{html.escape(name)}</text>
        {desc_svg}
        <text x="22" y="144" font-family="'Inter',sans-serif" font-size="11"
              fill="{INK_SUBTLE}">{html.escape(lang)} · {html.escape(meta)}</text>
      </g>
    """
    return _svg_wrap(
        w, h, fonts,
        ["sans-regular", "sans-bold"],
        body, rx=12
    )


# ─── Main ───────────────────────────────────────────────────────────────────
def main() -> None:
    print("🎨 Rendering editorial SVG cards...")
    print(f"   Mode: {'STATIC (final frame)' if STATIC else 'ANIMATED'}")
    OUT_DIR.mkdir(exist_ok=True)
    fonts = ensure_fonts()

    # 1. Hero
    (OUT_DIR / "hero.svg").write_text(render_hero(fonts))
    print("  ✓ hero.svg")

    # 2. Blue Contribution Graph
    (OUT_DIR / "graph.svg").write_text(render_graph(fonts))
    print("  ✓ graph.svg")

    # 3. Monthly Activity & Streak
    (OUT_DIR / "stats.svg").write_text(render_stats(fonts))
    print("  ✓ stats.svg")

    # 4. Three World Tiles
    (OUT_DIR / "tile-build.svg").write_text(render_tile(
        fonts,
        label="BUILD",
        count_frames=["0 projects", "1 projects", "2 projects", "3 projects", "4 projects", "5+ projects"],
        final_text="5+ projects",
        desc_lines=["Web apps, tools & interactive", "experiments built with JS & React."],
        bg=BLUE, fg="#ffffff", fg_muted="rgba(255,255,255,0.82)",
        delay=1.65, uid="build",
    ))
    (OUT_DIR / "tile-motion.svg").write_text(render_tile(
        fonts,
        label="MOTION",
        count_frames=["1 tool", "2 tools", "3 tools", "Video & FX"],
        final_text="Video & FX",
        desc_lines=["Motion graphics, After Effects,", "Premiere Pro & visual editing."],
        bg=RED, fg="#ffffff", fg_muted="rgba(255,255,255,0.84)",
        delay=1.82, uid="motion",
    ))
    (OUT_DIR / "tile-learn.svg").write_text(render_tile(
        fonts,
        label="STACK",
        count_frames=["1 skill", "2 skills", "4 skills", "6 skills", "7 skills", "8+ skills"],
        final_text="8+ skills",
        desc_lines=["React, Python, Django, Blender,", "and UI/UX design in Figma."],
        bg=YELLOW, fg=INK, fg_muted="#4a4210",
        delay=1.98, uid="learn",
    ))
    print("  ✓ tile-build.svg, tile-motion.svg, tile-learn.svg")

    # 5. "What I'm coding" header + 3 Repo cards
    (OUT_DIR / "coding-header.svg").write_text(render_coding_header(fonts))
    repos = [
        {
            "file": "repo-portflio-prateekfx.svg",
            "name": "portflio-prateekfx",
            "desc": ["Personal portfolio site showcasing", "web projects, motion work,", "and interactive UI."],
            "lang": "HTML",
            "meta": "live",
            "dot": BLUE,
            "delay": 2.25,
        },
        {
            "file": "repo-calculator-prateekfx.svg",
            "name": "calculator-prateekfx",
            "desc": ["Clean, responsive calculator", "built with vanilla JavaScript", "and modern CSS."],
            "lang": "JavaScript",
            "meta": "web app",
            "dot": RED,
            "delay": 2.40,
        },
        {
            "file": "repo-weather-app.svg",
            "name": "weather-app",
            "desc": ["Real-time weather dashboard", "powered by public APIs for", "any city worldwide."],
            "lang": "JavaScript",
            "meta": "api",
            "dot": YELLOW,
            "delay": 2.55,
        },
    ]
    for r in repos:
        (OUT_DIR / r["file"]).write_text(render_repo_card(
            fonts,
            name=r["name"],
            desc_lines=r["desc"],
            lang=r["lang"],
            meta=r["meta"],
            dot_color=r["dot"],
            delay=r["delay"],
        ))
        print(f"  ✓ {r['file']}")

    print(f"\n✅ All cards written to {OUT_DIR}/")


if __name__ == "__main__":
    main()
