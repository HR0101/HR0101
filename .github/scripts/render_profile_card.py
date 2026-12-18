#!/usr/bin/env python3
"""Render Light and Dark Apple-widget-style Bento SVG profile cards."""

from __future__ import annotations

from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Literal

ThemeName = Literal["light", "dark"]

CARD_WIDTH = 840
CARD_HEIGHT = 276

SANS_FONT = (
    "-apple-system, BlinkMacSystemFont, 'SF Pro Display', 'SF Pro Text', "
    "'Hiragino Sans', 'Hiragino Kaku Gothic ProN', 'Segoe UI', sans-serif"
)
MONO_FONT = (
    "ui-monospace, 'SF Mono', SFMono-Regular, Menlo, Monaco, Consolas, monospace"
)

# Clean minimal monochrome Apple silhouette path (24x28 viewBox coordinates)
APPLE_PATH = (
    "M19.6 14.9c0-2.9 2.4-4.3 2.5-4.4-1.4-2-3.5-2.3-4.2-2.3-1.8-.2-3.5 1.1-4.4 1.1"
    "-.9 0-2.3-1-3.8-1-2 0-3.8 1.2-4.8 3-2.1 3.6-.5 8.9 1.5 11.8 1 1.4 2.1 3 3.7 2.9"
    " 1.5-.1 2.1-1 3.9-1 1.8 0 2.3 1 3.9.9 1.6 0 2.6-1.4 3.6-2.9 1.1-1.7 1.6-3.3 1.6-3.4"
    "-.1 0-3.5-1.3-3.5-4.7z"
    "M16.7 6.3c.8-1 1.4-2.4 1.2-3.8-1.2.1-2.6.8-3.4 1.8-.7.9-1.4 2.3-1.2 3.7 1.3.1 2.6-.7 3.4-1.7z"
)


@dataclass(frozen=True)
class ThemePalette:
    shell_fill: str
    shell_stroke: str
    tile_fill: str
    tile_fill_alt: str
    tile_stroke: str
    tile_highlight: str
    ink: str
    body: str
    subtle: str
    muted: str
    accent: str
    accent_end: str
    accent_soft: str
    accent_border: str
    track: str
    status_green: str
    cal_header: str
    cal_body: str
    cal_border: str
    orb_one: str
    orb_two: str
    orb_three: str
    orb_opacity: float
    cta_fill: str
    cta_ink: str
    apple_fill: str
    pill_fill: str
    pill_stroke: str


PALETTES: dict[ThemeName, ThemePalette] = {
    "light": ThemePalette(
        shell_fill="#f5f5f7",
        shell_stroke="#d2d2d7",
        tile_fill="#ffffff",
        tile_fill_alt="#fbfbfd",
        tile_stroke="#e2e2e7",
        tile_highlight="#ffffff",
        ink="#1d1d1f",
        body="#333336",
        subtle="#6e6e73",
        muted="#86868b",
        accent="#0071e3",
        accent_end="#32ade6",
        accent_soft="rgba(0, 113, 227, 0.09)",
        accent_border="rgba(0, 113, 227, 0.22)",
        track="#e8e8ed",
        status_green="#28cd41",
        cal_header="#ff3b30",
        cal_body="#ffffff",
        cal_border="#dcdce2",
        orb_one="#0071e3",
        orb_two="#5ac8fa",
        orb_three="#af52de",
        orb_opacity=0.14,
        cta_fill="#0071e3",
        cta_ink="#ffffff",
        apple_fill="#1d1d1f",
        pill_fill="#f5f5f7",
        pill_stroke="#e2e2e7",
    ),
    "dark": ThemePalette(
        shell_fill="#111319",
        shell_stroke="#2c303a",
        tile_fill="#1b1e27",
        tile_fill_alt="#202430",
        tile_stroke="#313644",
        tile_highlight="rgba(255, 255, 255, 0.06)",
        ink="#f5f5f7",
        body="#e5e5ea",
        subtle="#a1a1a6",
        muted="#86868b",
        accent="#2997ff",
        accent_end="#64d2ff",
        accent_soft="rgba(41, 151, 255, 0.14)",
        accent_border="rgba(41, 151, 255, 0.30)",
        track="#2c303c",
        status_green="#30d158",
        cal_header="#ff453a",
        cal_body="#262936",
        cal_border="#3c4152",
        orb_one="#2997ff",
        orb_two="#64d2ff",
        orb_three="#bf5af2",
        orb_opacity=0.22,
        cta_fill="#2997ff",
        cta_ink="#ffffff",
        apple_fill="#f5f5f7",
        pill_fill="#252936",
        pill_stroke="#353a4a",
    ),
}


def _render_calendar_widget(x: int, y: int, p: ThemePalette) -> str:
    """Render a miniature macOS Calendar icon showing JAN 1."""
    return f"""
    <g transform="translate({x}, {y})">
      <rect x="0" y="0" width="48" height="48" rx="12" fill="{p.cal_body}" stroke="{p.cal_border}" stroke-width="1"/>
      <path d="M0 12 A12 12 0 0 1 12 0 H36 A12 12 0 0 1 48 12 V16 H0 Z" fill="{p.cal_header}"/>
      <text x="24" y="11.5" text-anchor="middle" fill="#ffffff" font-family="{SANS_FONT}" font-size="8.5" font-weight="700" letter-spacing="0.8">JAN</text>
      <text x="24" y="38.5" text-anchor="middle" fill="{p.ink}" font-family="{SANS_FONT}" font-size="22" font-weight="700">1</text>
    </g>"""


def _render_university_icon(x: int, y: int, color: str) -> str:
    """Render a minimal academic cap icon."""
    return f"""
    <g transform="translate({x}, {y})" fill="none" stroke="{color}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">
      <path d="M1 5.5 L7.5 2.2 L14 5.5 L7.5 8.8 Z"/>
      <path d="M3.5 6.8 V10.2 C3.5 11.3 5.3 12.2 7.5 12.2 C9.7 12.2 11.5 11.3 11.5 10.2 V6.8"/>
      <path d="M13.5 6 V9.8"/>
    </g>"""


def _render_arrow_circle(cx: int, cy: int, r: int, p: ThemePalette) -> str:
    """Render an Apple-style circular external-link arrow badge."""
    return f"""
    <g>
      <circle cx="{cx}" cy="{cy}" r="{r}" fill="{p.cta_fill}"/>
      <g transform="translate({cx - 5}, {cy - 5})" fill="none" stroke="{p.cta_ink}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">
        <path d="M2 8 L8 2"/>
        <path d="M3.5 2 H8 V6.5"/>
      </g>
    </g>"""


def _render_hero_tile(
    x: int,
    y: int,
    w: int,
    h: int,
    p: ThemePalette,
    *,
    show_affiliation: bool = True,
) -> str:
    """Render the primary identity Bento tile with subtle animated aurora."""
    clip_id = "hero-clip"
    orb_cx_1 = x + w - 58
    orb_cy_1 = y + 34
    orb_cx_2 = x + w - 132
    orb_cy_2 = y + 72
    orb_cx_3 = x + w - 42
    orb_cy_3 = y + 114

    affiliation_block = ""
    if show_affiliation:
        affiliation_block = f"""
      {_render_university_icon(x + 22, y + 131, p.subtle)}
      <text x="{x + 43}" y="{y + 142}" fill="{p.subtle}" font-family="{SANS_FONT}" font-size="13" font-weight="500">Chiba Institute of Technology</text>"""

    return f"""
    <defs>
      <clipPath id="{clip_id}">
        <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18"/>
      </clipPath>
    </defs>
    <g>
      <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="18" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <g clip-path="url(#{clip_id})">
        <g class="orb-drift-a" opacity="{p.orb_opacity}">
          <circle cx="{orb_cx_1}" cy="{orb_cy_1}" r="88" fill="{p.orb_one}" filter="url(#auroraBlur)"/>
        </g>
        <g class="orb-drift-b" opacity="{p.orb_opacity * 0.9:.3f}">
          <circle cx="{orb_cx_2}" cy="{orb_cy_2}" r="66" fill="{p.orb_two}" filter="url(#auroraBlur)"/>
          <circle cx="{orb_cx_3}" cy="{orb_cy_3}" r="58" fill="{p.orb_three}" filter="url(#auroraBlur)"/>
        </g>
        <rect x="{x + 18}" y="{y + 1}" width="{w - 36}" height="1" fill="{p.tile_highlight}" opacity="0.75"/>
      </g>

      <!-- Live role pill -->
      <rect x="{x + 22}" y="{y + 20}" width="184" height="24" rx="12" fill="{p.pill_fill}" stroke="{p.pill_stroke}" stroke-width="1"/>
      <circle cx="{x + 35}" cy="{y + 32}" r="3.6" fill="{p.status_green}" class="pulse-dot"/>
      <text x="{x + 46}" y="{y + 36}" fill="{p.body}" font-family="{SANS_FONT}" font-size="11.5" font-weight="600">iOS &amp; macOS Developer</text>

      <!-- Display identity -->
      <text x="{x + 22}" y="{y + 88}" fill="{p.ink}" font-family="{SANS_FONT}" font-size="34" font-weight="700" letter-spacing="-0.8">Ryuto Hara</text>
      <text x="{x + 22}" y="{y + 112}" fill="{p.accent}" font-family="{MONO_FONT}" font-size="13.5" font-weight="600">@HR0101</text>{affiliation_block}
    </g>"""


def _render_student_tiles(age: int, school_num: int, p: ThemePalette) -> str:
    """Render the Bento layout for enrolled university years (B1-B4)."""
    # Left column (x=16, w=470): Hero (h=172) + Craft (w=229, h=60) + Portfolio (w=229, h=60)
    # Right column (x=498, w=326): Age (h=110) + Academic Year Progress (h=122)
    hero = _render_hero_tile(16, 16, 470, 172, p, show_affiliation=True)

    craft_tile = f"""
    <g>
      <rect x="16" y="200" width="229" height="60" rx="16" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="38" y="222" fill="{p.muted}" font-family="{SANS_FONT}" font-size="9.5" font-weight="600" letter-spacing="1.1">PASSION</text>
      <text x="38" y="245" fill="{p.ink}" font-family="{SANS_FONT}" font-size="16" font-weight="600" letter-spacing="-0.2">I love</text>
      <g transform="translate(89, 226) scale(0.76)">
        <path d="{APPLE_PATH}" fill="{p.apple_fill}"/>
      </g>
      <rect x="169" y="218" width="54" height="24" rx="12" fill="{p.accent_soft}" stroke="{p.accent_border}" stroke-width="1"/>
      <text x="196" y="234" text-anchor="middle" fill="{p.accent}" font-family="{MONO_FONT}" font-size="11" font-weight="600">Swift</text>
    </g>"""

    portfolio_tile = f"""
    <g>
      <rect x="257" y="200" width="229" height="60" rx="16" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="279" y="222" fill="{p.muted}" font-family="{SANS_FONT}" font-size="9.5" font-weight="600" letter-spacing="1.1">PORTFOLIO</text>
      <text x="279" y="245" fill="{p.accent}" font-family="{SANS_FONT}" font-size="16" font-weight="600" letter-spacing="-0.2">hr0101.dev</text>
      {_render_arrow_circle(456, 230, 15, p)}
    </g>"""

    age_tile = f"""
    <g>
      <rect x="498" y="16" width="326" height="110" rx="18" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="520" y="42" fill="{p.muted}" font-family="{SANS_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.2">AGE</text>
      <text x="520" y="93" fill="{p.ink}" font-family="{SANS_FONT}" font-size="44" font-weight="700" letter-spacing="-1.6">{age}<tspan dx="5" fill="{p.subtle}" font-size="18" font-weight="600" letter-spacing="0">yo</tspan></text>
      <text x="520" y="112" fill="{p.muted}" font-family="{MONO_FONT}" font-size="10.5" font-weight="500">Since 2006.01.01</text>
      {_render_calendar_widget(754, 46, p)}
    </g>"""

    # 4-segment Apple widget progress bar (x=520..802 -> width 282, 4 segments of 66px + 6px gap)
    clamped = max(1, min(4, school_num))
    segments_svg: list[str] = []
    for idx in range(1, 5):
        seg_x = 520 + (idx - 1) * 72
        seg_cx = seg_x + 33
        if idx < clamped:
            bar_fill = p.accent
            bar_class = ""
            label_fill = p.subtle
            label_weight = "600"
        elif idx == clamped:
            bar_fill = "url(#activeBarGrad)"
            bar_class = ' class="active-bar"'
            label_fill = p.accent
            label_weight = "700"
        else:
            bar_fill = p.track
            bar_class = ""
            label_fill = p.muted
            label_weight = "500"

        segments_svg.append(
            f'<rect x="{seg_x}" y="220" width="66" height="8" rx="4" fill="{bar_fill}"{bar_class}/>'
        )
        segments_svg.append(
            f'<text x="{seg_cx}" y="245" text-anchor="middle" fill="{label_fill}" '
            f'font-family="{MONO_FONT}" font-size="11" font-weight="{label_weight}">B{idx}</text>'
        )

    year_labels = {1: "Freshman", 2: "Sophomore", 3: "Junior", 4: "Senior"}
    year_caption = year_labels.get(clamped, f"Year {clamped}")

    grade_tile = f"""
    <g>
      <rect x="498" y="138" width="326" height="122" rx="18" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="520" y="164" fill="{p.muted}" font-family="{SANS_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.2">ACADEMIC YEAR</text>
      <text x="802" y="164" text-anchor="end" fill="{p.accent}" font-family="{MONO_FONT}" font-size="12" font-weight="700">{clamped} / 4</text>
      <text x="520" y="203" fill="{p.ink}" font-family="{SANS_FONT}" font-size="32" font-weight="700" letter-spacing="-1">B{clamped}<tspan dx="10" fill="{p.subtle}" font-size="13.5" font-weight="500" letter-spacing="0">Undergraduate · {escape(year_caption)}</tspan></text>
      {"".join(segments_svg)}
    </g>"""

    return "\n".join([hero, craft_tile, portfolio_tile, age_tile, grade_tile])


def _render_graduated_tiles(age: int, p: ThemePalette) -> str:
    """Render the expanded post-graduation Bento layout without the grade tile."""
    # Left column (x=16, w=512): Expanded Hero (h=172) + Wide Craft Bar (h=60)
    # Right column (x=540, w=284): Spacious Age (h=122) + Prominent Portfolio (h=110)
    hero = _render_hero_tile(16, 16, 512, 172, p, show_affiliation=True)

    craft_bar = f"""
    <g>
      <rect x="16" y="200" width="512" height="60" rx="16" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="38" y="222" fill="{p.muted}" font-family="{SANS_FONT}" font-size="9.5" font-weight="600" letter-spacing="1.1">CRAFT</text>
      <text x="38" y="245" fill="{p.ink}" font-family="{SANS_FONT}" font-size="16" font-weight="600" letter-spacing="-0.2">I love</text>
      <g transform="translate(89, 226) scale(0.76)">
        <path d="{APPLE_PATH}" fill="{p.apple_fill}"/>
      </g>
      <rect x="290" y="218" width="60" height="24" rx="12" fill="{p.accent_soft}" stroke="{p.accent_border}" stroke-width="1"/>
      <text x="320" y="234" text-anchor="middle" fill="{p.accent}" font-family="{MONO_FONT}" font-size="11" font-weight="600">Swift</text>
      <rect x="358" y="218" width="64" height="24" rx="12" fill="{p.pill_fill}" stroke="{p.pill_stroke}" stroke-width="1"/>
      <text x="390" y="234" text-anchor="middle" fill="{p.body}" font-family="{MONO_FONT}" font-size="11" font-weight="600">iOS</text>
      <rect x="430" y="218" width="76" height="24" rx="12" fill="{p.pill_fill}" stroke="{p.pill_stroke}" stroke-width="1"/>
      <text x="468" y="234" text-anchor="middle" fill="{p.body}" font-family="{MONO_FONT}" font-size="11" font-weight="600">macOS</text>
    </g>"""

    age_tile = f"""
    <g>
      <rect x="540" y="16" width="284" height="122" rx="18" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="562" y="42" fill="{p.muted}" font-family="{SANS_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.2">AGE</text>
      <text x="562" y="99" fill="{p.ink}" font-family="{SANS_FONT}" font-size="46" font-weight="700" letter-spacing="-1.6">{age}<tspan dx="5" fill="{p.subtle}" font-size="18" font-weight="600" letter-spacing="0">yo</tspan></text>
      <text x="562" y="121" fill="{p.muted}" font-family="{MONO_FONT}" font-size="11" font-weight="500">Since 2006.01.01</text>
      {_render_calendar_widget(754, 52, p)}
    </g>"""

    portfolio_tile = f"""
    <g>
      <rect x="540" y="150" width="284" height="110" rx="18" fill="url(#tileGrad)" stroke="{p.tile_stroke}" stroke-width="1"/>
      <text x="562" y="176" fill="{p.muted}" font-family="{SANS_FONT}" font-size="10.5" font-weight="600" letter-spacing="1.2">PORTFOLIO</text>
      <text x="562" y="214" fill="{p.accent}" font-family="{SANS_FONT}" font-size="22" font-weight="700" letter-spacing="-0.4">hr0101.dev</text>
      <text x="562" y="238" fill="{p.subtle}" font-family="{SANS_FONT}" font-size="12.5" font-weight="500">iOS &amp; macOS App Works</text>
      {_render_arrow_circle(784, 206, 18, p)}
    </g>"""

    return "\n".join([hero, craft_bar, age_tile, portfolio_tile])


def render_profile_card(age: int, school: str, theme: ThemeName) -> str:
    """Return a standalone SVG string for the given age, school state, and theme."""
    p = PALETTES[theme]
    if school == "graduated":
        title_text = f"Ryuto Hara (@HR0101) — Chiba Institute of Technology ({age}yo)"
        body_tiles = _render_graduated_tiles(age, p)
    else:
        school_num = int(school)
        title_text = f"Ryuto Hara (@HR0101) — Chiba Institute of Technology — B{school_num} ({age}yo)"
        body_tiles = _render_student_tiles(age, school_num, p)

    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_WIDTH}" height="{CARD_HEIGHT}" viewBox="0 0 {CARD_WIDTH} {CARD_HEIGHT}" role="img" aria-label="{escape(title_text)}">
  <title>{escape(title_text)}</title>
  <defs>
    <linearGradient id="tileGrad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{p.tile_fill}"/>
      <stop offset="100%" stop-color="{p.tile_fill_alt}"/>
    </linearGradient>
    <linearGradient id="activeBarGrad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{p.accent}"/>
      <stop offset="100%" stop-color="{p.accent_end}"/>
    </linearGradient>
    <filter id="auroraBlur" x="-60%" y="-60%" width="220%" height="220%">
      <feGaussianBlur stdDeviation="28"/>
    </filter>
  </defs>
  <style>
    @keyframes driftA {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(-12px, 8px) scale(1.06); }}
    }}
    @keyframes driftB {{
      0%, 100% {{ transform: translate(0px, 0px) scale(1); }}
      50% {{ transform: translate(10px, -10px) scale(1.05); }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.45; }}
    }}
    @keyframes pulseBar {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.78; }}
    }}
    .orb-drift-a {{
      animation: driftA 11s ease-in-out infinite;
      transform-box: fill-box;
      transform-origin: center;
    }}
    .orb-drift-b {{
      animation: driftB 14s ease-in-out infinite;
      transform-box: fill-box;
      transform-origin: center;
    }}
    .pulse-dot {{
      animation: pulseDot 3.2s ease-in-out infinite;
    }}
    .active-bar {{
      animation: pulseBar 3.6s ease-in-out infinite;
    }}
    @media (prefers-reduced-motion: reduce) {{
      .orb-drift-a, .orb-drift-b, .pulse-dot, .active-bar {{
        animation: none;
      }}
    }}
  </style>

  <!-- Outer Bento shell -->
  <rect x="0.5" y="0.5" width="{CARD_WIDTH - 1}" height="{CARD_HEIGHT - 1}" rx="24" fill="{p.shell_fill}" stroke="{p.shell_stroke}" stroke-width="1"/>
  {body_tiles}
</svg>
"""


def write_profile_cards(age: int, school: str, assets_dir: Path) -> tuple[Path, Path]:
    """Write Light and Dark SVG profile cards into `assets_dir`."""
    assets_dir.mkdir(parents=True, exist_ok=True)
    light_path = assets_dir / "profile-card-light.svg"
    dark_path = assets_dir / "profile-card-dark.svg"
    light_path.write_text(render_profile_card(age, school, "light"), encoding="utf-8")
    dark_path.write_text(render_profile_card(age, school, "dark"), encoding="utf-8")
    return light_path, dark_path
