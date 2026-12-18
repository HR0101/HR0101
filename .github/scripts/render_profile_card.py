#!/usr/bin/env python3
"""Render Light and Dark LIN-worldview SVG profile cards for HR0101.

Visual language inspired by 成果報告_東京B_最終版.html (LIN theme):
monochrome light & shadow, razor hairlines, solid-vs-dashed meaning,
and lit-vs-outline unit tiles on a strict 4px grid.
"""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Literal

ThemeName = Literal["light", "dark"]

CARD_WIDTH = 840
TOP_CARD_HEIGHT = 324

SANS_FONT = (
    "'IBM Plex Sans JP', 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, "
    "'Hiragino Sans', 'Segoe UI', sans-serif"
)
MONO_FONT = (
    "'IBM Plex Mono', ui-monospace, 'SF Mono', SFMono-Regular, Menlo, monospace"
)

# Monochrome Apple glyph path (24x28 viewBox coordinates)
APPLE_PATH = (
    "M19.6 14.9c0-2.9 2.4-4.3 2.5-4.4-1.4-2-3.5-2.3-4.2-2.3-1.8-.2-3.5 1.1-4.4 1.1"
    "-.9 0-2.3-1-3.8-1-2 0-3.8 1.2-4.8 3-2.1 3.6-.5 8.9 1.5 11.8 1 1.4 2.1 3 3.7 2.9"
    " 1.5-.1 2.1-1 3.9-1 1.8 0 2.3 1 3.9.9 1.6 0 2.6-1.4 3.6-2.9 1.1-1.7 1.6-3.3 1.6-3.4"
    "-.1 0-3.5-1.3-3.5-4.7z"
    "M16.7 6.3c.8-1 1.4-2.4 1.2-3.8-1.2.1-2.6.8-3.4 1.8-.7.9-1.4 2.3-1.2 3.7 1.3.1 2.6-.7 3.4-1.7z"
)


@dataclass(frozen=True)
class LinPalette:
    outer_bg: str
    plate_bg: str
    plate_stroke: str
    plate_stroke_opacity: str
    rim_color: str
    rim_opacity: str
    hair_color: str
    hair_opacity: str
    dashed_stroke: str
    dashed_opacity: str
    ink: str
    secondary: str
    muted: str
    dim: str
    dot_fill: str
    lit_top: str
    lit_bottom: str
    mid_top: str
    mid_bottom: str
    tick_dim: str
    tick_lit_top: str
    tick_lit_bottom: str
    halo_color: str
    halo_opacity: str
    tag_bg: str
    tag_active_stroke: str


PALETTES: dict[ThemeName, LinPalette] = {
    "dark": LinPalette(
        outer_bg="#08090a",
        plate_bg="#0d0e11",
        plate_stroke="#ffffff",
        plate_stroke_opacity="0.14",
        rim_color="#ffffff",
        rim_opacity="0.52",
        hair_color="#ffffff",
        hair_opacity="0.11",
        dashed_stroke="#ffffff",
        dashed_opacity="0.24",
        ink="#f7f8f8",
        secondary="#c7ccd4",
        muted="#9a9fa8",
        dim="#6b7079",
        dot_fill="#4c515b",
        lit_top="#ffffff",
        lit_bottom="#b9ccff",
        mid_top="#6d7894",
        mid_bottom="#46506a",
        tick_dim="#424752",
        tick_lit_top="#f7f8f8",
        tick_lit_bottom="#95b1f5",
        halo_color="#dfe8ff",
        halo_opacity="0.09",
        tag_bg="#13151a",
        tag_active_stroke="#dfe8ff",
    ),
    "light": LinPalette(
        outer_bg="#f3f5f8",
        plate_bg="#ffffff",
        plate_stroke="#0a1020",
        plate_stroke_opacity="0.12",
        rim_color="#0a1020",
        rim_opacity="0.22",
        hair_color="#0a1020",
        hair_opacity="0.10",
        dashed_stroke="#0a1020",
        dashed_opacity="0.26",
        ink="#0b0e14",
        secondary="#374151",
        muted="#646d7a",
        dim="#8a92a0",
        dot_fill="#c7cdd6",
        lit_top="#0b0e14",
        lit_bottom="#2b4580",
        mid_top="#6b768c",
        mid_bottom="#939eb3",
        tick_dim="#cfd5df",
        tick_lit_top="#0b0e14",
        tick_lit_bottom="#3657a6",
        halo_color="#1d4ed8",
        halo_opacity="0.04",
        tag_bg="#f6f7f9",
        tag_active_stroke="#0b0e14",
    ),
}

# Tech stack items: (label, tag_width) cleanly spaced on 4px grid
TECH_STACK_ITEMS: tuple[tuple[str, int], ...] = (
    ("Swift", 56),
    ("iOS & macOS", 104),
    ("Xcode", 64),
    ("TypeScript", 92),
    ("JavaScript", 92),
    ("Python", 68),
    ("GitHub Actions", 120),
    ("Git", 44),
)


def _render_window_chrome(
    w: int,
    h: int,
    right_label: str,
    p: LinPalette,
    *,
    show_title_bar: bool = True,
) -> str:
    """Render the signature LIN window plate with subtle top rim light and 3 monochrome dots."""
    title_bar = ""
    if show_title_bar:
        title_bar = f"""
      <circle cx="24" cy="20" r="4" fill="{p.dot_fill}"/>
      <circle cx="38" cy="20" r="4" fill="{p.dot_fill}"/>
      <circle cx="52" cy="20" r="4" fill="{p.dot_fill}"/>
      <text x="{w - 24}" y="24" text-anchor="end" fill="{p.secondary}" font-family="{MONO_FONT}" font-size="11.5" font-weight="500">{escape(right_label)}</text>
      <line x1="1" y1="36" x2="{w - 1}" y2="36" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>"""

    return f"""
    <rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="16" fill="{p.plate_bg}" stroke="{p.plate_stroke}" stroke-opacity="{p.plate_stroke_opacity}" stroke-width="1"/>
    <!-- Subtle LIN white rim light along top edge -->
    <line x1="20" y1="1" x2="{w - 20}" y2="1" stroke="url(#rimLight)" stroke-width="1"/>{title_bar}"""


def _render_stack_footer(index_label: str, p: LinPalette) -> str:
    """Render the bottom hairline-separated Stack row (y=260..324)."""
    tags_svg: list[str] = []
    # 8 tags total width = 640 + 7*8 = 696px -> x=116..812 (exact right flush at 812!)
    cursor_x = 116
    for idx, (label, width) in enumerate(TECH_STACK_ITEMS):
        cx = cursor_x + width / 2
        if idx == 0:
            stroke = p.tag_active_stroke
            stroke_op = "0.42"
            text_fill = p.ink
            text_weight = "500"
        else:
            stroke = p.hair_color
            stroke_op = p.hair_opacity
            text_fill = p.muted
            text_weight = "400"

        tags_svg.append(
            f'<rect x="{cursor_x}" y="280" width="{width}" height="24" rx="4" '
            f'fill="{p.tag_bg}" stroke="{stroke}" stroke-opacity="{stroke_op}" stroke-width="1"/>'
        )
        tags_svg.append(
            f'<text x="{cx}" y="296" text-anchor="middle" fill="{text_fill}" '
            f'font-family="{MONO_FONT}" font-size="11" font-weight="{text_weight}">{escape(label)}</text>'
        )
        cursor_x += width + 8

    return f"""
    <line x1="28" y1="260" x2="812" y2="260" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
    <text x="28" y="296" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">{escape(index_label)}</text>
    <text x="52" y="296" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Stack</text>
    {"".join(tags_svg)}"""


def _render_left_identity(p: LinPalette, *, show_since: bool = True) -> str:
    """Render the left identity column (x=28..476, y=36..260)."""
    since_text = (
        f'<text x="476" y="232" text-anchor="end" fill="{p.muted}" font-family="{MONO_FONT}" '
        f'font-size="12" font-weight="400">Since 2006.01.01</text>'
        if show_since
        else ""
    )
    return f"""
    <g>
      <!-- Subtle monochrome backlight behind focal handle -->
      <ellipse cx="168" cy="120" rx="180" ry="64" fill="url(#softLight)"/>

      <text x="28" y="68" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">01</text>
      <text x="52" y="68" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Profile</text>

      <!-- Stark LIN headline -->
      <text x="28" y="132" fill="{p.ink}" font-family="{SANS_FONT}" font-size="52" font-weight="600" letter-spacing="-1.6">HR0101</text>

      <!-- Two-tone LIN subtitle (primary + muted) -->
      <text x="28" y="168" fill="{p.ink}" font-family="{SANS_FONT}" font-size="15" font-weight="500">iOS &amp; macOS developer<tspan dx="10" fill="{p.dim}" font-weight="400">·</tspan><tspan dx="10" fill="{p.muted}" font-weight="400">Chiba Institute of Technology</tspan></text>

      <!-- Quiet bottom meta -->
      <line x1="28" y1="204" x2="476" y2="204" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
      <text x="28" y="232" fill="{p.secondary}" font-family="{SANS_FONT}" font-size="13" font-weight="400">I love</text>
      <g transform="translate(66, 218) scale(0.56)">
        <path d="{APPLE_PATH}" fill="{p.secondary}"/>
      </g>
      {since_text}
    </g>"""


def _render_student_right_column(age: int, school_num: int, p: LinPalette) -> str:
    """Render Age (02) and Academic year (03) with LIN lit-vs-dashed tiles."""
    clamped = max(1, min(4, school_num))
    year_labels = {1: "Freshman", 2: "Sophomore", 3: "Junior", 4: "Senior"}
    year_caption = year_labels.get(clamped, f"Year {clamped}")

    # 4 LIN unit tiles across x=532..812 (width 280px: 4 * 64 + 3 * 8 = 280)
    tiles_svg: list[str] = []
    for idx in range(1, 5):
        tx = 532 + (idx - 1) * 72
        tcx = tx + 32
        if idx < clamped:
            # Completed year: mid-lit solid tile
            tiles_svg.append(
                f'<rect x="{tx}" y="212" width="64" height="12" rx="3" fill="url(#midTile)" '
                f'stroke="{p.hair_color}" stroke-opacity="0.16" stroke-width="1"/>'
            )
            lbl_fill = p.muted
            lbl_weight = "400"
        elif idx == clamped:
            # Current year: bright silver-white lit tile
            tiles_svg.append(
                f'<rect x="{tx}" y="212" width="64" height="12" rx="3" fill="url(#litTile)"/>'
            )
            lbl_fill = p.ink
            lbl_weight = "500"
        else:
            # Upcoming year: dashed outline tile (LIN future grammar)
            tiles_svg.append(
                f'<rect x="{tx}" y="212" width="64" height="12" rx="3" fill="none" '
                f'stroke="{p.dashed_stroke}" stroke-opacity="{p.dashed_opacity}" stroke-width="1" stroke-dasharray="3 3"/>'
            )
            lbl_fill = p.dim
            lbl_weight = "400"

        tiles_svg.append(
            f'<text x="{tcx}" y="242" text-anchor="middle" fill="{lbl_fill}" '
            f'font-family="{MONO_FONT}" font-size="11" font-weight="{lbl_weight}">B{idx}</text>'
        )

    return f"""
    <g>
      <!-- 02 Age -->
      <text x="532" y="68" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">02</text>
      <text x="556" y="68" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Age</text>
      <text x="812" y="68" text-anchor="end" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">Jan 1</text>

      <text x="532" y="124" fill="{p.ink}" font-family="{SANS_FONT}" font-size="44" font-weight="600" letter-spacing="-1.2">{age}<tspan dx="8" fill="{p.muted}" font-size="14" font-weight="400" letter-spacing="0">years</tspan></text>

      <line x1="532" y1="144" x2="812" y2="144" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>

      <!-- 03 Academic year -->
      <text x="532" y="168" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">03</text>
      <text x="556" y="168" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Academic year</text>
      <text x="812" y="168" text-anchor="end" fill="{p.muted}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">{clamped} of 4</text>

      <text x="532" y="200" fill="{p.ink}" font-family="{SANS_FONT}" font-size="24" font-weight="600" letter-spacing="-0.4">B{clamped}<tspan dx="8" fill="{p.muted}" font-size="13" font-weight="400" letter-spacing="0">{escape(year_caption)}</tspan></text>
      {"".join(tiles_svg)}
    </g>"""


def _render_graduated_right_column(age: int, p: LinPalette) -> str:
    """Render the expanded post-graduation Age column (Academic year omitted)."""
    return f"""
    <g>
      <ellipse cx="640" cy="156" rx="120" ry="52" fill="url(#softLight)"/>

      <text x="532" y="68" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">02</text>
      <text x="556" y="68" fill="{p.muted}" font-family="{SANS_FONT}" font-size="12" font-weight="500">Age</text>
      <text x="812" y="68" text-anchor="end" fill="{p.dim}" font-family="{MONO_FONT}" font-size="11.5" font-weight="400">Jan 1</text>

      <text x="532" y="172" fill="{p.ink}" font-family="{SANS_FONT}" font-size="64" font-weight="600" letter-spacing="-2">{age}<tspan dx="10" fill="{p.muted}" font-size="16" font-weight="400" letter-spacing="0">years</tspan></text>

      <line x1="532" y1="204" x2="812" y2="204" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
      <text x="532" y="232" fill="{p.muted}" font-family="{MONO_FONT}" font-size="12" font-weight="400">Born Jan 1, 2006</text>
    </g>"""


def render_profile_card(age: int, school: str, theme: ThemeName) -> str:
    """Return a standalone SVG string for the Top LIN profile window."""
    p = PALETTES[theme]
    if school == "graduated":
        title_text = f"HR0101 — Chiba Institute of Technology ({age}yo)"
        right_col = _render_graduated_right_column(age, p)
        footer = _render_stack_footer("03", p)
    else:
        school_num = int(school)
        title_text = f"HR0101 — Chiba Institute of Technology — B{school_num} ({age}yo)"
        right_col = _render_student_right_column(age, school_num, p)
        footer = _render_stack_footer("04", p)

    window = _render_window_chrome(CARD_WIDTH, TOP_CARD_HEIGHT, "hr0101.dev ↗", p)
    left_col = _render_left_identity(p, show_since=(school != "graduated"))

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}" height="{TOP_CARD_HEIGHT}" viewBox="0 0 {CARD_WIDTH} {TOP_CARD_HEIGHT}" role="img" aria-label="{escape(title_text)}">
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

  {window}
  {left_col}
  <!-- Signature LIN hairline vline -->
  <line x1="504" y1="56" x2="504" y2="240" stroke="{p.hair_color}" stroke-opacity="{p.hair_opacity}" stroke-width="1"/>
  {right_col}
  {footer}
</svg>
"""


def write_profile_cards(age: int, school: str, assets_dir: Path) -> tuple[Path, Path]:
    """Write Light and Dark Top profile SVG cards into `assets_dir`."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    light_path = assets_dir / "profile-card-light.svg"
    dark_path = assets_dir / "profile-card-dark.svg"
    light_path.write_text(render_profile_card(age, school, "light"), encoding="utf-8")
    dark_path.write_text(render_profile_card(age, school, "dark"), encoding="utf-8")
    return light_path, dark_path
