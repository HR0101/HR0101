#!/usr/bin/env python3
"""Render Light and Dark LIN-worldview SVG GitHub stats cards for HR0101.

Inspired by 成果報告_東京B_最終版.html (LIN theme):
vertical unit-tick timeline (slide 3), lit-vs-outline unit tiles (slide 14),
and hairline-ruled monochrome tables (slides 5 & 14).
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_profile_card import (
    CARD_WIDTH,
    MONO_FONT,
    PALETTES,
    SANS_FONT,
    LinPalette,
    ThemeName,
)

STATS_CARD_HEIGHT = 276


@dataclass(frozen=True)
class LanguageShare:
    name: str
    color: str
    percentage: float


@dataclass(frozen=True)
class GitHubStats:
    username: str
    contributions_last_year: int
    merged_prs: int
    public_repos: int
    weekly_contributions: tuple[int, ...]
    languages: tuple[LanguageShare, ...]


def _render_activity_column(stats: GitHubStats, p: LinPalette) -> str:
    """Render the left 48-week vertical tick comb (x=28..516, y=24..252)."""
    num_bars = 48
    weeks = list(stats.weekly_contributions[-num_bars:])
    if len(weeks) < num_bars:
        weeks = [0] * (num_bars - len(weeks)) + weeks

    max_week = max(weeks) if weeks else 0
    scale_max = max(max_week, 1)

    plot_left = 28.0
    plot_w = 488.0
    plot_top = 116.0
    plot_bottom = 220.0
    plot_h = plot_bottom - plot_top  # 104px

    bar_w = 4.6
    step = (plot_w - bar_w) / (num_bars - 1)
    lit_start = num_bars - 12  # Latest 12 weeks illuminated in LIN silver-white

    peak_idx = max(range(num_bars), key=lambda i: weeks[i])
    bars_svg: list[str] = []
    peak_x = plot_left
    peak_y = plot_bottom

    for idx, count in enumerate(weeks):
        bx = round(plot_left + idx * step, 1)
        is_lit = idx >= lit_start
        if count <= 0:
            bh = 4.0
            fill = p.tick_dim
            opacity = "0.45"
        else:
            bh = max(6.0, round((count / scale_max) * plot_h, 1))
            fill = "url(#litTick)" if is_lit else p.tick_dim
            opacity = "1" if is_lit else "0.85"

        by = round(plot_bottom - bh, 1)
        if idx == peak_idx:
            peak_x = bx + bar_w / 2
            peak_y = by
        bars_svg.append(
            f'<rect x="{bx}" y="{by}" width="{bar_w}" height="{bh}" rx="1.5" fill="{fill}" opacity="{opacity}"/>'
        )

    peak_callout = ""
    if max_week > 0:
        anchor = "end" if peak_x > 460 else "middle"
        lx = peak_x - 8 if anchor == "end" else peak_x
        ly = max(plot_top + 6, peak_y + 2)
        peak_callout = (
            f'<text x="{lx:.1f}" y="{ly:.1f}" text-anchor="{anchor}" '
            f'fill="{p.muted}" font-family="{MONO_FONT}" font-size="10.5" font-weight="400">Peak {max_week:,}/wk</text>'
        )

    return f"""
    <g>
      <!-- Subtle monochrome light behind lead numeral -->
      <ellipse cx="104" cy="72" rx="116" ry="44" fill="url(#softLight)"/>

      <!-- Header -->
      <text x="28" y="34" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">01</text>
      <text x="52" y="34" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Activity</text>
      <text x="516" y="34" text-anchor="end" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">Last 12 months</text>

      <!-- Stark LIN numbers -->
      <text x="28" y="84" fill="{p.ink}" font-family="{SANS_FONT}" font-size="44" font-weight="600" letter-spacing="-1.2">{stats.contributions_last_year:,}<tspan dx="8" fill="{p.muted}" font-size="13.5" font-weight="400" letter-spacing="0">contributions</tspan></text>
      <text x="516" y="84" text-anchor="end" fill="{p.secondary}" font-family="{MONO_FONT}" font-size="14" font-weight="500">{stats.merged_prs:,}<tspan dx="5" fill="{p.muted}" font-size="11.5" font-weight="400">merged PRs</tspan></text>

      <!-- 48-week vertical tick comb (LIN slide-3 signature) -->
      <line x1="28" y1="{plot_bottom:.0f}" x2="516" y2="{plot_bottom:.0f}" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
      {"".join(bars_svg)}
      {peak_callout}

      <!-- Bottom caption -->
      <text x="28" y="248" fill="{p.dim}" font-family="{MONO_FONT}" font-size="10.5" font-weight="400">12 months ago</text>
      <text x="272" y="248" text-anchor="middle" fill="{p.muted}" font-family="{MONO_FONT}" font-size="10.5" font-weight="400">1 bar = 1 week</text>
      <text x="516" y="248" text-anchor="end" fill="{p.ink}" font-family="{MONO_FONT}" font-size="10.5" font-weight="500">Recent 12w</text>
    </g>"""


def _render_languages_column(stats: GitHubStats, p: LinPalette) -> str:
    """Render the right 20-tile unit matrix & hairline-ruled table (x=572..812)."""
    langs = list(stats.languages[:6])

    # Allocate 20 monochrome tiles (1 tile = 5%) across Tier 1 (#1), Tier 2 (#2-#3), Tier 3 (rest)
    total_tiles = 20
    if langs:
        tier1_pct = langs[0].percentage
        tier2_pct = sum(lang.percentage for lang in langs[1:3])
        tier1_tiles = max(1, min(total_tiles, round(tier1_pct / 5.0)))
        tier2_tiles = max(0, min(total_tiles - tier1_tiles, round(tier2_pct / 5.0)))
    else:
        tier1_tiles = 0
        tier2_tiles = 0

    tiles_svg: list[str] = []
    for i in range(total_tiles):
        tx = 572 + i * 12  # 10px tile + 2px gap -> 572..810
        if i < tier1_tiles:
            tiles_svg.append(
                f'<rect x="{tx}" y="52" width="10" height="10" rx="2" fill="url(#litTile)"/>'
            )
        elif i < tier1_tiles + tier2_tiles:
            tiles_svg.append(
                f'<rect x="{tx}" y="52" width="10" height="10" rx="2" fill="url(#midTile)"/>'
            )
        else:
            tiles_svg.append(
                f'<rect x="{tx}" y="52" width="10" height="10" rx="2" fill="none" '
                f'stroke="{p.hair_color}" stroke-opacity="0.22" stroke-width="1"/>'
            )

    # Hairline-ruled 6-row table (y=76..220, 24px step)
    rows_svg: list[str] = []
    for idx, lang in enumerate(langs):
        row_top = 76 + idx * 24
        text_y = row_top + 16
        swatch_y = row_top + 8
        rows_svg.append(
            f'<line x1="572" y1="{row_top}" x2="812" y2="{row_top}" '
            f'stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>'
        )
        if idx == 0:
            swatch = f'<rect x="572" y="{swatch_y}" width="8" height="8" rx="1.5" fill="url(#litTile)"/>'
            name_fill = p.ink
            name_weight = "500"
            pct_fill = p.ink
        elif idx in (1, 2):
            swatch = f'<rect x="572" y="{swatch_y}" width="8" height="8" rx="1.5" fill="url(#midTile)"/>'
            name_fill = p.secondary
            name_weight = "400"
            pct_fill = p.secondary
        else:
            swatch = (
                f'<rect x="572" y="{swatch_y}" width="8" height="8" rx="1.5" fill="none" '
                f'stroke="{p.hair_color}" stroke-opacity="0.28" stroke-width="1"/>'
            )
            name_fill = p.muted
            name_weight = "400"
            pct_fill = p.muted

        rows_svg.append(swatch)
        rows_svg.append(
            f'<text x="588" y="{text_y}" fill="{name_fill}" font-family="{SANS_FONT}" '
            f'font-size="12.5" font-weight="{name_weight}">{escape(lang.name)}</text>'
        )
        rows_svg.append(
            f'<text x="812" y="{text_y}" text-anchor="end" fill="{pct_fill}" '
            f'font-family="{MONO_FONT}" font-size="11.5" font-weight="400">{lang.percentage:.1f}%</text>'
        )

    return f"""
    <g>
      <!-- Header -->
      <text x="572" y="34" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">02</text>
      <text x="596" y="34" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Languages</text>
      <text x="812" y="34" text-anchor="end" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">{stats.public_repos:,} public repos</text>

      <!-- 20-tile monochrome unit matrix (1 tile = 5%, LIN slide-14 signature) -->
      {"".join(tiles_svg)}

      <!-- Hairline-ruled ranked table -->
      {"".join(rows_svg)}
      <line x1="572" y1="220" x2="812" y2="220" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>

      <!-- Footer -->
      <text x="572" y="248" fill="{p.secondary}" font-family="{MONO_FONT}" font-size="11" font-weight="400">github.com/{escape(stats.username)} ↗</text>
      <text x="812" y="248" text-anchor="end" fill="{p.dim}" font-family="{MONO_FONT}" font-size="10.5" font-weight="400">1 tile = 5%</text>
    </g>"""


def render_stats_card(stats: GitHubStats, theme: ThemeName) -> str:
    """Return a standalone SVG string for the Bottom LIN GitHub stats window."""
    p = PALETTES[theme]
    top_lang = stats.languages[0].name if stats.languages else "Code"
    title_text = (
        f"{stats.username} GitHub Activity — "
        f"{stats.contributions_last_year:,} contributions, "
        f"{stats.merged_prs:,} merged PRs, "
        f"{stats.public_repos:,} public repos ({top_lang})"
    )

    activity_col = _render_activity_column(stats, p)
    languages_col = _render_languages_column(stats, p)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}" height="{STATS_CARD_HEIGHT}" viewBox="0 0 {CARD_WIDTH} {STATS_CARD_HEIGHT}" role="img" aria-label="{escape(title_text)}">
  <title>{escape(title_text)}</title>
  <defs>
    <linearGradient id="rimLight" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{p.rim_color}" stop-opacity="0"/>
      <stop offset="50%" stop-color="{p.rim_color}" stop-opacity="{p.rim_opacity}"/>
      <stop offset="100%" stop-color="{p.rim_color}" stop-opacity="0"/>
    </linearGradient>
    <radialGradient id="softLight" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="{p.halo_color}" stop-opacity="{p.halo_opacity}"/>
      <stop offset="100%" stop-color="{p.halo_color}" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="litTick" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{p.tick_lit_top}"/>
      <stop offset="100%" stop-color="{p.tick_lit_bottom}"/>
    </linearGradient>
    <linearGradient id="litTile" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{p.lit_top}"/>
      <stop offset="100%" stop-color="{p.lit_bottom}"/>
    </linearGradient>
    <linearGradient id="midTile" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{p.mid_top}"/>
      <stop offset="100%" stop-color="{p.mid_bottom}"/>
    </linearGradient>
  </defs>
  <style>
    text {{ font-variant-numeric: tabular-nums; }}
  </style>

  <!-- Outer LIN window plate -->
  <rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{STATS_CARD_HEIGHT - 1}" rx="16" fill="{p.plate_bg}" stroke="{p.plate_stroke}" stroke-opacity="{p.plate_stroke_opacity}" stroke-width="1"/>
  <line x1="20" y1="1" x2="{CARD_WIDTH - 20}" y2="1" stroke="url(#rimLight)" stroke-width="1"/>

  {activity_col}
  <!-- Signature LIN hairline vline -->
  <line x1="544" y1="24" x2="544" y2="252" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
  {languages_col}
</svg>
"""


def write_stats_cards(stats: GitHubStats, assets_dir: Path) -> tuple[Path, Path]:
    """Write Light and Dark Bottom GitHub stats SVG cards into `assets_dir`."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    light_path = assets_dir / "stats-card-light.svg"
    dark_path = assets_dir / "stats-card-dark.svg"
    light_path.write_text(render_stats_card(stats, "light"), encoding="utf-8")
    dark_path.write_text(render_stats_card(stats, "dark"), encoding="utf-8")
    return light_path, dark_path
