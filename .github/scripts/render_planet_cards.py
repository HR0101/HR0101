#!/usr/bin/env python3
"""GitHubの活動を惑星と点で表すSVGを，ライトとダークで描く．

文字はフォントに依存しないよう，data/glyphs.json の輪郭で描く．
輪郭の元は Zen Kaku Gothic New（SIL Open Font License，data/OFL.txt）．
data/land-points.json は Natural Earth（パブリックドメイン）の陸地から作った点．
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import date, datetime
from functools import lru_cache
from html import escape
import json
import math
from pathlib import Path
import re
import statistics
from typing import Literal

ThemeName = Literal["light", "dark"]
FontName = Literal["black", "bold", "medium"]

DATA_DIR = Path(__file__).resolve().parent / "data"
THEMES: tuple[ThemeName, ...] = ("light", "dark")
UNITS_PER_EM = 1000

# 主役の画像（単位はすべてpx）
HERO_WIDTH = 846
HERO_HEIGHT = 590
PLANET_X = 520.0
PLANET_Y = 276.0
PLANET_RADIUS = 184.0
HALO_OUTER = 74.0
HALO_INNER = 58.0
LAND_DEPTH_STEPS = 8
LAND_MIN_RADIUS = 0.5
LAND_RADIUS_RANGE = 0.7
LAND_MIN_OPACITY = 0.22
LAND_OPACITY_RANGE = 0.6

# 惑星の輪．角度は右が0度，手前が90度
RING_RADIUS_X = 322.0
RING_RADIUS_Y = 92.0
RING_TILT_DEGREES = -10.0
RING_START_DEGREES = 352.0
RING_SWEEP_DEGREES = 322.0
RING_DOT_RADIUS = 2.25
RING_DOT_STEP = 5.6
RING_EMPTY_RADIUS = 1.05
RING_EMPTY_OPACITY = 0.45
RING_MIN_UNIT = 10
RING_FAR_SCALE = 0.78
RING_NEAR_SCALE = 0.22
RING_SCALE_STEPS = 6
RING_COLOR_STEPS = 24
RING_MAX_DOTS = 30

# 下に並ぶ画像
TILE_WIDTH = 420
TILE_HEIGHT = 240
TILE_FIELD_WIDTH = 410.0
TILE_FIELD_HEIGHT = 122.0
TILE_FIELD_TOP = 12.0
TILE_MAX_STEP = 26.0
GRID_DOT_RATIO = 0.35

TOP_LANGUAGES = 4
REPOSITORY_LANGUAGES = 2
# 言語は全幅の帯にし，1点を0.5%とする
LANGUAGES_HEIGHT = 256
LANGUAGE_DOTS = 200
LANGUAGE_ROWS = 5
LANGUAGE_LEFT = 8.0
LANGUAGE_TOP = 24.0
LANGUAGE_COLUMN_STEP = 21.2
LANGUAGE_ROW_STEP = 24.0
LANGUAGE_DOT_RADIUS = 7.4
LANGUAGE_MIN_GAP = 16.0

WEEKDAY_COLUMNS = 5
WEEKDAY_MAX_DOTS = 65
WEEKDAY_MIN_UNIT = 10
WEEKDAY_LEFT = 4.0
WEEKDAY_BOTTOM = 136.0
WEEKDAY_PILLAR_STEP = 60.0
WEEKDAY_COLUMN_STEP = 8.6
WEEKDAY_ROW_STEP = 8.4
WEEKDAY_DOT_RADIUS = 3.3
WEEKDAY_LABEL_OFFSET = WEEKDAY_COLUMN_STEP * (WEEKDAY_COLUMNS - 1) / 2

# 月ごとの活動量は，6か月ずつ2段に並べる
MONTHS_SHOWN = 12
MONTHS_PER_ROW = 6
MONTH_LEFT = 8.0
MONTH_CELL_WIDTH = 68.0
MONTH_ROW_HEIGHT = 118.0
MONTH_COLUMNS = 8
MONTH_MAX_DOTS = 48
MONTH_DOT_STEP = 6.6
MONTH_DOT_RADIUS = 2.6
MONTH_MIN_UNIT = 10
MONTH_BOTTOM = 48.0

# 時刻ごとのコミット
HOURS_PER_DAY = 24
HOUR_COLUMNS = 2
HOUR_MAX_DOTS = 24
HOUR_LEFT = 5.0
HOUR_BOTTOM = 112.0
HOUR_PILLAR_STEP = 17.2
HOUR_COLUMN_STEP = 7.4
HOUR_DOT_RADIUS = 2.9
HOUR_LABELS: tuple[int, ...] = (0, 6, 12, 18)

# 月ごとに増えた行と減った行．基準線から上が追加，下が削除
CODE_COLUMNS = 4
CODE_MAX_ADDED_DOTS = 48
CODE_MAX_DELETED_DOTS = 12
CODE_MIN_UNIT = 100
CODE_LEFT = 5.0
CODE_BASELINE = 98.0
CODE_PILLAR_STEP = 34.4
CODE_DOT_STEP = 7.6
CODE_DOT_RADIUS = 2.9
CODE_LABEL_EVERY = 3

# 月ごとのリリース
RELEASE_LEFT = 5.0
RELEASE_BOTTOM = 112.0
RELEASE_PILLAR_STEP = 34.4
RELEASE_COLUMNS = 2
RELEASE_DOT_STEP = 13.0
RELEASE_DOT_RADIUS = 5.2
RELEASE_MAX_DOTS = 18

GRID_MAX_DOTS = 1000

# 直近の日ごとの活動を結ぶ折れ線
TREND_DAYS = 30
TREND_LEFT = 8.0
TREND_WIDTH = 396.0
TREND_TOP = 20.0
TREND_BOTTOM = 126.0
TREND_LINE_WIDTH = 3.0
TREND_DOT_RADIUS = 4.2
TREND_AREA_OPACITY = 0.14

# 全幅で見せる連続日数．点は，上に並ぶ画像の右の列にそろえる
STREAK_HEIGHT = 224
STREAK_FIELD_TOP = 40.0
STREAK_FIELD_LEFT = 436.0
STREAK_MAX_STEP = 34.0

# 1年分の草が動いて，名前の形になる画像
NAME_GRAPH_HEIGHT = 140
NAME_GRAPH_TOP = 14.0
NAME_GRAPH_WEEKS = 53
NAME_GRAPH_STEP = HERO_WIDTH / NAME_GRAPH_WEEKS
NAME_GRAPH_CELL = 12.6
NAME_GRAPH_CORNER = 3.0
NAME_GRAPH_SECONDS = 12
# 左の週から順に動き出すまでの，最大の遅れ
NAME_GRAPH_DELAY_SECONDS = 0.9
NAME_GRAPH_LETTER_GAP = 2
# 文字の太さは2マス，高さは1週間の7マス
NAME_GRAPH_LETTERS: dict[str, tuple[str, ...]] = {
    "H": ("##...##", "##...##", "##...##", "#######", "##...##", "##...##", "##...##"),
    "R": ("######.", "##...##", "##...##", "######.", "##.##..", "##..##.", "##...##"),
    "0": (".#####.", "##...##", "##...##", "##...##", "##...##", "##...##", ".#####."),
    "1": ("..##..", "####..", "..##..", "..##..", "..##..", "..##..", "######"),
}
NAME_GRAPH_TEXT = "HR0101"

# GitHubの曜日は日曜が0．表示は月曜から始める
WEEKDAY_ORDER: tuple[int, ...] = (1, 2, 3, 4, 5, 6, 0)
WEEKDAY_NAMES = ("Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")

ROLE = "iOS & macOS developer"
SCHOOL_NAME = "Chiba Institute of Technology"
SCHOOL_NAME_LINES = ("Chiba Institute", "of Technology")
ORDINAL_SUFFIXES = {1: "st", 2: "nd", 3: "rd"}
GRADUATED = "graduated"

STATE_PATTERN = re.compile(
    r"^<!-- profile-anniversaries: "
    r"age=(?P<age>\d+); "
    r"school=(?P<school>\d+|graduated); "
    r"school-year=(?P<school_year>\d{4}) -->$",
    re.MULTILINE,
)


@dataclass(frozen=True)
class TextStyle:
    """文字の太さ，大きさ，左端，ベースラインの組．"""

    font: FontName
    size: float
    x: float
    y: float


# Hの縦線を左端にそろえるため，名前だけ少し左へ出す
HERO_NAME = TextStyle("black", 76, -3, 62)
HERO_PROFILE = TextStyle("medium", 30, 0, 108)
HERO_PROFILE_LINE_HEIGHT = 36.0
HERO_TOTAL = TextStyle("black", 116, -4, 524)
HERO_NUMBER = TextStyle("black", 64, 0, 524)
HERO_LABEL = TextStyle("medium", 30, 0, 578)
TILE_NUMBER = TextStyle("black", 46, 0, 188)
TILE_LABEL = TextStyle("medium", 20, 0, 220)
LANGUAGE_NUMBER = TextStyle("black", 58, 0, 198)
LANGUAGE_LABEL = TextStyle("medium", 32, 0, 240)
WEEKDAY_NUMBER = TextStyle("black", 25, 0, 188)
WEEKDAY_LABEL = TextStyle("bold", 20, 0, 220)
MONTH_NUMBER = TextStyle("black", 25, 0, 78)
MONTH_LABEL = TextStyle("medium", 18, 0, 102)
AXIS_LABEL = TextStyle("medium", 16, 0, 139)
STREAK_NUMBER = TextStyle("black", 190, -6, 160)
STREAK_LABEL = TextStyle("medium", 30, 0, 210)
STREAK_RECORD = TextStyle("medium", 30, STREAK_FIELD_LEFT, 210)

# 数字を置く列の左端と幅
HERO_COLUMNS: tuple[tuple[float, float], ...] = ((0, 280), (300, 160), (490, 200), (724, 122))
EVEN_COLUMNS: tuple[tuple[float, float], ...] = ((0, 120), (146, 120), (292, 118))
# 合計と，足すと合計になる3つの内訳
BREAKDOWN_COLUMNS: tuple[tuple[float, float], ...] = ((0, 92), (114, 92), (226, 82), (322, 90))
RELEASE_METRIC_COLUMNS: tuple[tuple[float, float], ...] = ((0, 104), (114, 100), (226, 180))
COMMIT_COLUMNS: tuple[tuple[float, float], ...] = ((0, 90), (104, 98), (214, 108), (334, 86))
WEEKDAY_NUMBER_WIDTH = 52.0
MONTH_NUMBER_WIDTH = 60.0
LABEL_DOT_RADIUS = 5.0
LABEL_DOT_SPACE = 17.0
LABEL_DOT_RISE = 7.0


@dataclass(frozen=True)
class Palette:
    ink: str
    muted: str
    land: str
    body_center: str
    body_edge: str
    blue: str
    violet: str
    orange: str
    dim: str
    halo_opacity: str


PALETTES: dict[ThemeName, Palette] = {
    "light": Palette(
        ink="#0b0f1a",
        muted="#59636e",
        land="#1c2b52",
        body_center="#ffffff",
        body_edge="#dbe6ff",
        blue="#1f5bff",
        violet="#9a6bff",
        orange="#ff7a3c",
        dim="#c9d1de",
        halo_opacity="0.62",
    ),
    "dark": Palette(
        ink="#ffffff",
        muted="#9aa3b2",
        land="#dbe6ff",
        body_center="#060a16",
        body_edge="#0c1f57",
        blue="#4a80ff",
        violet="#a884ff",
        orange="#ff8f52",
        dim="#2f394c",
        halo_opacity="0.85",
    ),
}


@dataclass(frozen=True)
class ProfileState:
    """READMEに記録されている年齢と学年．"""

    age: int
    school: str


@dataclass(frozen=True)
class DayActivity:
    day: date
    count: int


@dataclass(frozen=True)
class LanguageShare:
    name: str
    percentage: float


@dataclass(frozen=True)
class Repository:
    created_on: date
    language: str | None


@dataclass(frozen=True)
class Release:
    repository_id: str
    published_on: date


@dataclass(frozen=True)
class WorkflowRuns:
    """GitHub Actionsの実行回数．total には，中止やスキップも含む．"""

    total: int
    succeeded: int
    failed: int


@dataclass(frozen=True)
class PullRequest:
    """公開リポジトリへのPR．merged_on はマージしていなければ None．"""

    is_open: bool
    merged_on: date | None
    additions: int
    deletions: int
    changed_files: int


@dataclass(frozen=True)
class GitHubStats:
    contributions: int
    days: tuple[DayActivity, ...]
    commit_times: tuple[datetime, ...]
    pull_requests: tuple[PullRequest, ...]
    issues: int
    closed_issues: int
    languages: tuple[LanguageShare, ...]
    repositories: tuple[Repository, ...]
    outside_commit_times: tuple[datetime, ...]
    release_count: int
    releases: tuple[Release, ...]
    workflow_runs: WorkflowRuns


def read_profile_state(readme: str) -> ProfileState:
    """READMEの目印から年齢と学年を読む．"""
    match = STATE_PATTERN.search(readme)
    if not match:
        raise ValueError("READMEに profile-anniversaries の目印がありません")
    return ProfileState(age=int(match.group("age")), school=match.group("school"))


def describe_status(state: ProfileState) -> str:
    """学年と年齢を英語で書く．学年は1〜4だけなので，11th などの例外は考えない．"""
    if state.school == GRADUATED:
        return f"Graduated, age {state.age}"
    suffix = ORDINAL_SUFFIXES.get(int(state.school), "th")
    return f"{state.school}{suffix} year, age {state.age}"


def describe_profile(state: ProfileState) -> str:
    """所属，学年，年齢を1行にまとめる．"""
    return f"{SCHOOL_NAME}, {describe_status(state)}"


# ---- 文字と点の部品 ----


@lru_cache(maxsize=None)
def _load_glyphs() -> dict[str, dict[str, tuple[int, str]]]:
    return json.loads((DATA_DIR / "glyphs.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _load_land_points() -> list[tuple[float, float, float]]:
    return json.loads((DATA_DIR / "land-points.json").read_text(encoding="utf-8"))


def _glyph(font: FontName, char: str) -> tuple[int, str]:
    try:
        advance, path = _load_glyphs()[font][char]
    except KeyError as exc:
        raise ValueError(f"glyphs.json の {font} に「{char}」の輪郭がありません") from exc
    return advance, path


def _text_width(font: FontName, content: str, size: float) -> float:
    return sum(_glyph(font, char)[0] for char in content) * size / UNITS_PER_EM


def _text(content: str, style: TextStyle, fill: str) -> str:
    """文字列を輪郭のパスとして置く．"""
    glyphs: list[str] = []
    cursor = 0
    for char in content:
        advance, path = _glyph(style.font, char)
        if path:
            glyphs.append(f'<path transform="translate({cursor} 0)" d="{path}"/>')
        cursor += advance
    scale = style.size / UNITS_PER_EM
    return (
        f'<g fill="{fill}" transform="translate({style.x:.2f} {style.y:.2f}) scale({scale:.4f})">'
        f'{"".join(glyphs)}</g>'
    )


def _centered_text(content: str, center_x: float, style: TextStyle, fill: str) -> str:
    """文字列の中央を center_x に合わせて置く．"""
    left = center_x - _text_width(style.font, content, style.size) / 2
    return _text(content, replace(style, x=left), fill)


def _shrink_to_fit(content: str, style: TextStyle, max_width: float) -> TextStyle:
    """桁が増えても枠からはみ出さないよう，必要なときだけ文字を小さくする．"""
    natural_width = _text_width(style.font, content, style.size)
    if natural_width <= max_width:
        return style
    return replace(style, size=style.size * max_width / natural_width)


class DotBatch:
    """同じ色と大きさの点を1本のパスにまとめ，ファイルを小さくする．"""

    def __init__(self) -> None:
        self._groups: dict[tuple[str, str, str], list[str]] = defaultdict(list)

    def add(self, x: float, y: float, radius: float, color: str, opacity: float = 1.0) -> None:
        key = (color, f"{radius * 2:.2f}", f"{opacity:.2f}")
        self._groups[key].append(f"M{x:.1f} {y:.1f}h.01")

    def render(self) -> str:
        paths = [
            f'<path stroke="{color}" stroke-width="{width}" opacity="{opacity}" d="{"".join(points)}"/>'
            for (color, width, opacity), points in self._groups.items()
        ]
        return f'<g fill="none" stroke-linecap="round">{"".join(paths)}</g>'


def _mix(start: str, end: str, ratio: float) -> str:
    """2つの16進の色を混ぜる．"""
    channels = (
        round(int(start[i : i + 2], 16) * (1 - ratio) + int(end[i : i + 2], 16) * ratio)
        for i in (1, 3, 5)
    )
    return "#" + "".join(f"{value:02x}" for value in channels)


def _spectrum(p: Palette, ratio: float) -> str:
    """青，紫，橙の順に変わる色を返す．"""
    if ratio < 0.5:
        return _mix(p.blue, p.violet, ratio * 2)
    return _mix(p.violet, p.orange, ratio * 2 - 1)


def _quantize(ratio: float, steps: int) -> float:
    """0〜1の値を段階にそろえ，パスの種類を減らす．"""
    return round(ratio * (steps - 1)) / (steps - 1)


def _unit_per_dot(maximum: int, max_dots: int, smallest: int) -> int:
    """点が max_dots 個に収まるよう，1点あたりの件数を 1, 2, 5, 10… から選ぶ．"""
    scale = 1
    while True:
        for step in (1, 2, 5):
            unit = step * scale
            if unit >= smallest and math.ceil(maximum / unit) <= max_dots:
                return unit
        scale *= 10


def _fit_grid(count: int, max_step: float = TILE_MAX_STEP) -> tuple[int, float]:
    """点の間隔が最も広くなる行数と，その間隔を返す．"""
    count = max(count, 1)
    candidates = (
        (rows, min(TILE_FIELD_HEIGHT / rows, TILE_FIELD_WIDTH / math.ceil(count / rows), max_step))
        for rows in range(1, count + 1)
        if TILE_FIELD_HEIGHT / rows >= 1
    )
    return max(candidates, key=lambda item: item[1])


def _add_pillar(
    dots: DotBatch,
    count: int,
    *,
    left: float,
    start_y: float,
    columns: int,
    column_step: float,
    row_step: float,
    radius: float,
    color: str,
) -> None:
    """点を左から並べ，start_y から1段ずつ積む．row_step が負なら上へ，正なら下へ伸びる．"""
    for index in range(count):
        row, column = divmod(index, columns)
        dots.add(left + column * column_step, start_y + row * row_step, radius, color)


def _svg(width: int, height: int, title: str, body: str, defs: str = "") -> str:
    label = escape(title)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{label}">'
        f"<title>{label}</title><defs>{defs}</defs>{body}</svg>\n"
    )


@dataclass(frozen=True)
class Metric:
    """1つの数字と，その短い名前．dot を付けると凡例の点も描く．"""

    number: str
    label: str
    dot: str | None = None


def _render_metric(
    metric: Metric,
    column: tuple[float, float],
    number_style: TextStyle,
    label_style: TextStyle,
    p: Palette,
) -> str:
    """数字を大きく，名前をその下に小さく置く．"""
    left, max_width = column
    label_left = left
    legend = ""
    if metric.dot:
        dots = DotBatch()
        dots.add(left + LABEL_DOT_RADIUS, label_style.y - LABEL_DOT_RISE, LABEL_DOT_RADIUS, metric.dot)
        legend = dots.render()
        label_left += LABEL_DOT_SPACE
    number = _shrink_to_fit(metric.number, replace(number_style, x=left + number_style.x), max_width)
    label = _shrink_to_fit(metric.label, replace(label_style, x=label_left), max_width - (label_left - left))
    return _text(metric.number, number, p.ink) + legend + _text(metric.label, label, p.muted)


def _describe_metrics(metrics: Iterable[Metric]) -> str:
    """読み上げ用に，数字と名前を1行にまとめる．"""
    return ", ".join(f"{metric.label} {metric.number}" for metric in metrics)


# ---- 集計 ----


def count_active_days(days: tuple[DayActivity, ...]) -> int:
    return sum(activity.count > 0 for activity in days)


def find_longest_streak(days: tuple[DayActivity, ...]) -> int:
    """活動が続いた日数の最長を返す．"""
    longest = current = 0
    for activity in days:
        current = current + 1 if activity.count > 0 else 0
        longest = max(longest, current)
    return longest


def find_current_streak(days: tuple[DayActivity, ...]) -> int:
    """今も続いている日数を返す．今日の分がまだなくても，昨日まで続いていれば途切れたとはみなさない．"""
    past = days[:-1] if days and days[-1].count == 0 else days
    streak = 0
    for activity in reversed(past):
        if activity.count == 0:
            break
        streak += 1
    return streak


def format_success_rate(runs: WorkflowRuns) -> str:
    """成功と失敗だけを分母にした成功率．中止やスキップは，どちらにも数えない．"""
    finished = runs.succeeded + runs.failed
    return f"{runs.succeeded / finished * 100:.1f}%" if finished else "-"


def last_day(stats: GitHubStats) -> date:
    return stats.days[-1].day if stats.days else date.today()


def list_recent_months(today: date) -> tuple[tuple[int, int], ...]:
    """today の月で終わる12か月を，（年，月）で古い順に返す．"""
    latest = today.year * 12 + today.month - 1
    return tuple(
        (index // 12, index % 12 + 1) for index in range(latest - MONTHS_SHOWN + 1, latest + 1)
    )


def summarize_year(stats: GitHubStats) -> tuple[Metric, ...]:
    """主役の画像に載せる4つの数字を作る．"""
    busiest = max((activity.count for activity in stats.days), default=0)
    return (
        Metric(f"{stats.contributions:,}", "Contributions"),
        Metric(f"{count_active_days(stats.days):,}", "Active days"),
        Metric(f"{find_longest_streak(stats.days):,}", "Longest streak"),
        Metric(f"{busiest:,}", "Best day"),
    )


# ---- 惑星 ----


def _render_planet_defs(p: Palette) -> str:
    """惑星の塗りと，縁の光のグラデーションを定義する．"""
    x, y, r = PLANET_X, PLANET_Y, PLANET_RADIUS
    outer = r + HALO_OUTER
    inner_start = (r - HALO_INNER) / r
    edge = r / outer
    return (
        f'<radialGradient id="body" cx="{x + 34}" cy="{y + 30}" r="{r * 1.18:.1f}" gradientUnits="userSpaceOnUse">'
        f'<stop offset=".55" stop-color="{p.body_center}"/><stop offset="1" stop-color="{p.body_edge}"/></radialGradient>'
        f'<linearGradient id="rim" x1="{x + r * 0.3:.1f}" y1="{y - r}" x2="{x - r * 0.8:.1f}" y2="{y + r * 0.8:.1f}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{p.orange}" stop-opacity=".35"/><stop offset=".3" stop-color="{p.orange}"/>'
        f'<stop offset=".6" stop-color="{p.violet}"/><stop offset="1" stop-color="{p.blue}" stop-opacity=".8"/></linearGradient>'
        # 縁から外側へ消える光
        f'<radialGradient id="outerFade" cx="{x}" cy="{y}" r="{outer}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="{edge:.3f}" stop-color="#fff" stop-opacity=".8"/>'
        f'<stop offset="{edge + (1 - edge) * 0.3:.3f}" stop-color="#fff" stop-opacity=".34"/>'
        f'<stop offset="{edge + (1 - edge) * 0.62:.3f}" stop-color="#fff" stop-opacity=".09"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity="0"/></radialGradient>'
        # 縁から内側へ消える光
        f'<radialGradient id="innerFade" cx="{x}" cy="{y}" r="{r}" gradientUnits="userSpaceOnUse">'
        f'<stop offset="{inner_start:.3f}" stop-color="#fff" stop-opacity="0"/>'
        f'<stop offset="{inner_start + (1 - inner_start) * 0.6:.3f}" stop-color="#fff" stop-opacity=".16"/>'
        '<stop offset="1" stop-color="#fff" stop-opacity=".8"/></radialGradient>'
        f'<mask id="outer"><circle cx="{x}" cy="{y}" r="{outer}" fill="url(#outerFade)"/></mask>'
        f'<mask id="inner"><circle cx="{x}" cy="{y}" r="{r}" fill="url(#innerFade)"/></mask>'
    )


def _render_land(p: Palette) -> str:
    """陸地を点で描く．手前ほど大きく濃くする．"""
    dots = DotBatch()
    for unit_x, unit_y, depth in _load_land_points():
        level = _quantize(depth, LAND_DEPTH_STEPS)
        dots.add(
            PLANET_X + unit_x * PLANET_RADIUS,
            PLANET_Y + unit_y * PLANET_RADIUS,
            LAND_MIN_RADIUS + LAND_RADIUS_RANGE * level,
            p.land,
            LAND_MIN_OPACITY + LAND_OPACITY_RANGE * level,
        )
    return dots.render()


def _ring_position(progress: float) -> tuple[float, float, float]:
    """輪の上の位置と奥行きを返す．奥行きは -1 が最も奥，1 が最も手前．"""
    angle = math.radians(RING_START_DEGREES - progress * RING_SWEEP_DEGREES)
    tilt = math.radians(RING_TILT_DEGREES)
    flat_x = RING_RADIUS_X * math.cos(angle)
    flat_y = RING_RADIUS_Y * math.sin(angle)
    x = PLANET_X + flat_x * math.cos(tilt) - flat_y * math.sin(tilt)
    y = PLANET_Y + flat_x * math.sin(tilt) + flat_y * math.cos(tilt)
    return x, y, math.sin(angle)


def _render_ring(days: tuple[DayActivity, ...], unit: int, p: Palette) -> tuple[str, str]:
    """1日を1本の点の柱にして輪に並べ，惑星の奥と手前に分けて返す．"""
    back, front = DotBatch(), DotBatch()
    last_index = max(len(days) - 1, 1)
    for index, activity in enumerate(days):
        progress = index / last_index
        x, y, depth = _ring_position(progress)
        layer = back if depth < 0 else front
        scale = RING_FAR_SCALE + RING_NEAR_SCALE * (_quantize((depth + 1) / 2, RING_SCALE_STEPS) * 2 - 1)
        if activity.count <= 0:
            layer.add(x, y, RING_EMPTY_RADIUS * scale, p.muted, RING_EMPTY_OPACITY)
            continue
        color = _spectrum(p, _quantize(progress, RING_COLOR_STEPS))
        for level in range(math.ceil(activity.count / unit)):
            layer.add(x, y - level * RING_DOT_STEP * scale, RING_DOT_RADIUS * scale, color)
    return back.render(), front.render()


def render_hero(stats: GitHubStats, state: ProfileState, theme: ThemeName) -> str:
    """1年の活動を輪にした惑星を描く．"""
    p = PALETTES[theme]
    busiest = max((activity.count for activity in stats.days), default=0)
    unit = _unit_per_dot(busiest, RING_MAX_DOTS, smallest=RING_MIN_UNIT)
    back, front = _render_ring(stats.days, unit, p)
    profile_lines = ((ROLE, p.ink), *((line, p.muted) for line in (*SCHOOL_NAME_LINES, describe_status(state))))
    metrics = summarize_year(stats)
    number_styles = (HERO_TOTAL, HERO_NUMBER, HERO_NUMBER, HERO_NUMBER)
    circle = f'cx="{PLANET_X}" cy="{PLANET_Y}"'
    canvas = f'width="{HERO_WIDTH}" height="{HERO_HEIGHT}" fill="url(#rim)" opacity="{p.halo_opacity}"'
    body = "".join(
        (
            f'<rect {canvas} mask="url(#outer)"/>',
            back,
            f'<circle {circle} r="{PLANET_RADIUS}" fill="url(#body)"/>',
            f'<rect {canvas} mask="url(#inner)"/>',
            _render_land(p),
            f'<circle {circle} r="{PLANET_RADIUS}" fill="none" stroke="url(#rim)" stroke-width="2"/>',
            front,
            _text("HR0101", HERO_NAME, p.ink),
            *(
                _text(line, replace(HERO_PROFILE, y=HERO_PROFILE.y + index * HERO_PROFILE_LINE_HEIGHT), color)
                for index, (line, color) in enumerate(profile_lines)
            ),
            *(
                _render_metric(metric, column, style, HERO_LABEL, p)
                for metric, column, style in zip(metrics, HERO_COLUMNS, number_styles)
            ),
        )
    )
    title = f"HR0101, {ROLE}, {describe_profile(state)}. {_describe_metrics(metrics)}"
    return _svg(HERO_WIDTH, HERO_HEIGHT, title, body, _render_planet_defs(p))


# ---- 下に並ぶ画像 ----


def _render_metrics(
    metrics: tuple[Metric, ...],
    columns: tuple[tuple[float, float], ...],
    number_style: TextStyle,
    label_style: TextStyle,
    p: Palette,
) -> str:
    """数字を横に並べる．数字の大きさは，1枚の中で最も小さいものにそろえる．"""
    size = min(
        _shrink_to_fit(metric.number, number_style, max_width).size
        for metric, (_, max_width) in zip(metrics, columns)
    )
    return "".join(
        _render_metric(metric, column, replace(number_style, size=size), label_style, p)
        for metric, column in zip(metrics, columns)
    )


def _render_tile(
    metrics: tuple[Metric, ...],
    columns: tuple[tuple[float, float], ...],
    field: str,
    p: Palette,
) -> str:
    """点の図の下に数字を並べる．"""
    numbers = _render_metrics(metrics, columns, TILE_NUMBER, TILE_LABEL, p)
    return _svg(TILE_WIDTH, TILE_HEIGHT, _describe_metrics(metrics), field + numbers)


def _language_colors(stats: GitHubStats, p: Palette) -> dict[str, str]:
    """割合の多い順に，青，紫，橙，紫と橙の中間を割り当てる．"""
    names = (share.name for share in stats.languages[:TOP_LANGUAGES])
    return dict(zip(names, (p.blue, p.violet, p.orange, _spectrum(p, 0.75))))


def _spread_columns(metrics: tuple[Metric, ...]) -> tuple[tuple[float, float], ...]:
    """言語の列を，間隔がそろうように全幅へ広げる．名前が長くて入らないときは等分する．"""
    widths = [
        max(
            _text_width(LANGUAGE_NUMBER.font, metric.number, LANGUAGE_NUMBER.size),
            _text_width(LANGUAGE_LABEL.font, metric.label, LANGUAGE_LABEL.size) + LABEL_DOT_SPACE,
        )
        for metric in metrics
    ]
    gap = (HERO_WIDTH - sum(widths)) / max(len(widths) - 1, 1)
    if gap < LANGUAGE_MIN_GAP:
        pitch = (HERO_WIDTH + LANGUAGE_MIN_GAP) / len(widths)
        return tuple((index * pitch, pitch - LANGUAGE_MIN_GAP) for index in range(len(widths)))
    # 計算の誤差で文字が縮まないよう，幅は間隔の半分だけ広く取る
    return tuple((sum(widths[:index]) + index * gap, width + gap / 2) for index, width in enumerate(widths))


def summarize_languages(stats: GitHubStats, p: Palette) -> tuple[Metric, ...]:
    """上位の言語と「Other」の割合を，足すと100%になるように返す．"""
    colors = _language_colors(stats, p)
    top = [(share.name, round(share.percentage, 1)) for share in stats.languages[:TOP_LANGUAGES]]
    if not top:
        return (Metric("0", "Languages"),)
    metrics = tuple(Metric(f"{percentage:.1f}%", name, colors[name]) for name, percentage in top)
    if len(stats.languages) <= TOP_LANGUAGES:
        return metrics
    return (*metrics, Metric(f"{100 - sum(percentage for _, percentage in top):.1f}%", "Other", p.dim))


def render_languages(stats: GitHubStats, p: Palette) -> str:
    """全幅に並べた点の色で，言語の割合を表す．"""
    colors = _language_colors(stats, p)
    cells = [
        colors[share.name]
        for share in stats.languages[:TOP_LANGUAGES]
        for _ in range(round(share.percentage / 100 * LANGUAGE_DOTS))
    ]
    cells = (cells + [p.dim] * LANGUAGE_DOTS)[:LANGUAGE_DOTS]
    dots = DotBatch()
    for index, color in enumerate(cells):
        column, row = divmod(index, LANGUAGE_ROWS)
        dots.add(
            LANGUAGE_LEFT + column * LANGUAGE_COLUMN_STEP,
            LANGUAGE_TOP + row * LANGUAGE_ROW_STEP,
            LANGUAGE_DOT_RADIUS,
            color,
        )
    metrics = summarize_languages(stats, p)
    numbers = _render_metrics(metrics, _spread_columns(metrics), LANGUAGE_NUMBER, LANGUAGE_LABEL, p)
    return _svg(HERO_WIDTH, LANGUAGES_HEIGHT, _describe_metrics(metrics), dots.render() + numbers)


def render_weekdays(stats: GitHubStats, p: Palette) -> str:
    """曜日ごとの活動量を，点の柱と数字で表す．"""
    totals = dict.fromkeys(WEEKDAY_ORDER, 0)
    for activity in stats.days:
        totals[activity.day.isoweekday() % 7] += activity.count
    busiest = max(WEEKDAY_ORDER, key=lambda weekday: totals[weekday])
    unit = _unit_per_dot(totals[busiest], WEEKDAY_MAX_DOTS, smallest=WEEKDAY_MIN_UNIT)
    dots = DotBatch()
    labels: list[str] = []
    for position, weekday in enumerate(WEEKDAY_ORDER):
        left = WEEKDAY_LEFT + position * WEEKDAY_PILLAR_STEP
        is_busiest = weekday == busiest and totals[weekday] > 0
        _add_pillar(
            dots,
            math.ceil(totals[weekday] / unit),
            left=left,
            start_y=WEEKDAY_BOTTOM,
            columns=WEEKDAY_COLUMNS,
            column_step=WEEKDAY_COLUMN_STEP,
            row_step=-WEEKDAY_ROW_STEP,
            radius=WEEKDAY_DOT_RADIUS,
            color=p.orange if is_busiest else p.blue,
        )
        center = left + WEEKDAY_LABEL_OFFSET
        number = f"{totals[weekday]:,}"
        style = _shrink_to_fit(number, WEEKDAY_NUMBER, WEEKDAY_NUMBER_WIDTH)
        labels.append(_centered_text(number, center, style, p.ink))
        labels.append(_centered_text(WEEKDAY_NAMES[weekday], center, WEEKDAY_LABEL, p.muted))
    title = ", ".join(f"{WEEKDAY_NAMES[weekday]} {totals[weekday]:,}" for weekday in WEEKDAY_ORDER)
    return _svg(TILE_WIDTH, TILE_HEIGHT, title, dots.render() + "".join(labels))


def render_months(stats: GitHubStats, p: Palette) -> str:
    """直近12か月の活動量を，点の柱と数字で表す．"""
    by_month: Counter[tuple[int, int]] = Counter()
    for activity in stats.days:
        by_month[activity.day.year, activity.day.month] += activity.count
    months = list_recent_months(last_day(stats))
    busiest = max(by_month[month] for month in months)
    unit = _unit_per_dot(busiest, MONTH_MAX_DOTS, smallest=MONTH_MIN_UNIT)
    dots = DotBatch()
    labels: list[str] = []
    for index, month in enumerate(months):
        row, column = divmod(index, MONTHS_PER_ROW)
        left, top = MONTH_LEFT + column * MONTH_CELL_WIDTH, row * MONTH_ROW_HEIGHT
        total = by_month[month]
        _add_pillar(
            dots,
            math.ceil(total / unit),
            left=left,
            start_y=top + MONTH_BOTTOM,
            columns=MONTH_COLUMNS,
            column_step=MONTH_DOT_STEP,
            row_step=-MONTH_DOT_STEP,
            radius=MONTH_DOT_RADIUS,
            color=p.orange if total == busiest else p.blue,
        )
        center = left + MONTH_DOT_STEP * (MONTH_COLUMNS - 1) / 2
        number_style = _shrink_to_fit(f"{total:,}", MONTH_NUMBER, MONTH_NUMBER_WIDTH)
        labels.append(_centered_text(f"{total:,}", center, replace(number_style, y=top + MONTH_NUMBER.y), p.ink))
        labels.append(_centered_text(MONTH_NAMES[month[1] - 1], center, replace(MONTH_LABEL, y=top + MONTH_LABEL.y), p.muted))
    title = ", ".join(f"{MONTH_NAMES[month - 1]} {by_month[year, month]:,}" for year, month in months)
    return _svg(TILE_WIDTH, TILE_HEIGHT, title, dots.render() + "".join(labels))


def render_commits(stats: GitHubStats, p: Palette) -> str:
    """コミットした時刻を，0時から23時までの点の柱で表す．"""
    commit_times = stats.commit_times + stats.outside_commit_times
    by_hour = Counter(moment.hour for moment in commit_times)
    busiest = max(range(HOURS_PER_DAY), key=lambda hour: by_hour[hour])
    unit = _unit_per_dot(by_hour[busiest], HOUR_MAX_DOTS, smallest=1)
    dots = DotBatch()
    for hour in range(HOURS_PER_DAY):
        _add_pillar(
            dots,
            math.ceil(by_hour[hour] / unit),
            left=HOUR_LEFT + hour * HOUR_PILLAR_STEP,
            start_y=HOUR_BOTTOM,
            columns=HOUR_COLUMNS,
            column_step=HOUR_COLUMN_STEP,
            row_step=-WEEKDAY_ROW_STEP,
            radius=HOUR_DOT_RADIUS,
            color=p.orange if hour == busiest else p.blue,
        )
    axis = "".join(
        _text(f"{hour}:00", replace(AXIS_LABEL, x=HOUR_LEFT - HOUR_DOT_RADIUS + hour * HOUR_PILLAR_STEP), p.muted)
        for hour in HOUR_LABELS
    )
    metrics = (
        Metric(f"{len(commit_times):,}", "Commits"),
        Metric(f"{len(stats.commit_times):,}", "Own repos"),
        Metric(f"{len(stats.outside_commit_times):,}", "Other repos"),
    )
    if commit_times:
        metrics += (Metric(f"{busiest}:00", "Peak", p.orange),)
    return _render_tile(metrics, COMMIT_COLUMNS, dots.render() + axis, p)


def render_code_changes(stats: GitHubStats, p: Palette) -> str:
    """マージしたPRで増えた行を上へ，減った行を下へ，月ごとに積む．"""
    merged = [pull_request for pull_request in stats.pull_requests if pull_request.merged_on]
    added: Counter[tuple[int, int]] = Counter()
    deleted: Counter[tuple[int, int]] = Counter()
    for pull_request in merged:
        month = (pull_request.merged_on.year, pull_request.merged_on.month)
        added[month] += pull_request.additions
        deleted[month] += pull_request.deletions
    months = list_recent_months(last_day(stats))
    unit = max(
        _unit_per_dot(max(added[month] for month in months), CODE_MAX_ADDED_DOTS, CODE_MIN_UNIT),
        _unit_per_dot(max(deleted[month] for month in months), CODE_MAX_DELETED_DOTS, CODE_MIN_UNIT),
    )
    dots = DotBatch()
    axis: list[str] = []
    for index, month in enumerate(months):
        left = CODE_LEFT + index * CODE_PILLAR_STEP
        for total, direction, color in ((added[month], -1, p.blue), (deleted[month], 1, p.orange)):
            _add_pillar(
                dots,
                math.ceil(total / unit),
                left=left,
                start_y=CODE_BASELINE + direction * CODE_DOT_STEP / 2,
                columns=CODE_COLUMNS,
                column_step=CODE_DOT_STEP,
                row_step=direction * CODE_DOT_STEP,
                radius=CODE_DOT_RADIUS,
                color=color,
            )
        if index % CODE_LABEL_EVERY == 0:
            axis.append(_text(MONTH_NAMES[month[1] - 1], replace(AXIS_LABEL, x=left - CODE_DOT_RADIUS), p.muted))
    metrics = (
        Metric(f"{sum(pull_request.additions for pull_request in merged):,}", "Additions", p.blue),
        Metric(f"{sum(pull_request.deletions for pull_request in merged):,}", "Deletions", p.orange),
        Metric(f"{sum(pull_request.changed_files for pull_request in merged):,}", "Changed files"),
    )
    return _render_tile(metrics, EVEN_COLUMNS, dots.render() + "".join(axis), p)


def _render_grid(
    colors: list[str],
    left: float = 0.0,
    top: float = TILE_FIELD_TOP,
    max_step: float = TILE_MAX_STEP,
) -> str:
    """色の並びを，left と top から始まる枠いっぱいの点の格子にする．"""
    dots = DotBatch()
    rows, step = _fit_grid(len(colors), max_step)
    for index, color in enumerate(colors):
        column, row = divmod(index, rows)
        dots.add(left + step / 2 + column * step, top + step / 2 + row * step, step * GRID_DOT_RATIO, color)
    return dots.render()


def render_pull_requests(stats: GitHubStats, p: Palette) -> str:
    """作成したPRを点にして並べ，マージ，オープン，クローズの順に色を分ける．"""
    total = len(stats.pull_requests)
    merged = sum(pull_request.merged_on is not None for pull_request in stats.pull_requests)
    opened = sum(pull_request.is_open for pull_request in stats.pull_requests)
    closed = total - merged - opened
    unit = _unit_per_dot(total, GRID_MAX_DOTS, smallest=1)
    groups = ((merged, p.violet), (opened, p.blue), (closed, p.dim))
    colors = [color for count, color in groups for _ in range(math.ceil(count / unit))]
    metrics = (
        Metric(f"{total:,}", "PRs"),
        Metric(f"{merged:,}", "Merged", p.violet),
        Metric(f"{opened:,}", "Open", p.blue),
        Metric(f"{closed:,}", "Closed", p.dim),
    )
    return _render_tile(metrics, BREAKDOWN_COLUMNS, _render_grid(colors), p)


def render_issues(stats: GitHubStats, p: Palette) -> str:
    """作成したIssueを点にして並べ，クローズした分に色を付ける．"""
    unit = _unit_per_dot(stats.issues, GRID_MAX_DOTS, smallest=1)
    count = math.ceil(stats.issues / unit)
    closed = min(math.ceil(stats.closed_issues / unit), count)
    colors = [p.violet] * closed + [p.blue] * (count - closed)
    metrics = (
        Metric(f"{stats.issues:,}", "Issues"),
        Metric(f"{stats.closed_issues:,}", "Closed", p.violet),
        Metric(f"{stats.issues - stats.closed_issues:,}", "Open", p.blue),
    )
    return _render_tile(metrics, BREAKDOWN_COLUMNS, _render_grid(colors), p)


def render_repositories(stats: GitHubStats, p: Palette) -> str:
    """公開リポジトリを作成順に並べ，多い2つの言語とそれ以外に分ける．"""
    language_colors = _language_colors(stats, p)
    ordered = sorted(stats.repositories, key=lambda repository: repository.created_on)
    by_language = Counter(repository.language for repository in ordered if repository.language in language_colors)
    top = by_language.most_common(REPOSITORY_LANGUAGES)
    shown = {name: language_colors[name] for name, _ in top}
    colors = [shown.get(repository.language or "", p.dim) for repository in ordered]
    metrics = (
        Metric(f"{len(ordered):,}", "Repos"),
        *(Metric(f"{count:,}", name, shown[name]) for name, count in top),
        Metric(f"{len(ordered) - sum(count for _, count in top):,}", "Other", p.dim),
    )
    return _render_tile(metrics, BREAKDOWN_COLUMNS, _render_grid(colors), p)


def render_releases(stats: GitHubStats, p: Palette) -> str:
    """公開したリリースを，月ごとの点の柱で表す．"""
    months = list_recent_months(last_day(stats))
    by_month = Counter((release.published_on.year, release.published_on.month) for release in stats.releases)
    unit = _unit_per_dot(max(by_month[month] for month in months), RELEASE_MAX_DOTS, smallest=1)
    latest = max((release.published_on for release in stats.releases), default=None)
    dots = DotBatch()
    axis: list[str] = []
    for index, month in enumerate(months):
        left = RELEASE_LEFT + index * RELEASE_PILLAR_STEP
        is_latest = latest is not None and month == (latest.year, latest.month)
        _add_pillar(
            dots,
            math.ceil(by_month[month] / unit),
            left=left,
            start_y=RELEASE_BOTTOM,
            columns=RELEASE_COLUMNS,
            column_step=RELEASE_DOT_STEP,
            row_step=-RELEASE_DOT_STEP,
            radius=RELEASE_DOT_RADIUS,
            color=p.orange if is_latest else p.blue,
        )
        if index % CODE_LABEL_EVERY == 0:
            axis.append(_text(MONTH_NAMES[month[1] - 1], replace(AXIS_LABEL, x=left - RELEASE_DOT_RADIUS), p.muted))
    metrics = (
        Metric(f"{stats.release_count:,}", "Releases"),
        Metric(f"{len({release.repository_id for release in stats.releases}):,}", "Repos"),
    )
    if latest:
        metrics += (Metric(f"{MONTH_NAMES[latest.month - 1]} {latest.day}", "Latest", p.orange),)
    return _render_tile(metrics, RELEASE_METRIC_COLUMNS, dots.render() + "".join(axis), p)


def render_trend(stats: GitHubStats, p: Palette) -> str:
    """直近30日の活動量を，点を結んだ折れ線で表す．"""
    recent = stats.days[-TREND_DAYS:]
    total = sum(activity.count for activity in recent)
    busiest = max((activity.count for activity in recent), default=0)
    step = TREND_WIDTH / max(len(recent) - 1, 1)
    height = TREND_BOTTOM - TREND_TOP
    points = [
        (TREND_LEFT + index * step, TREND_BOTTOM - activity.count / max(busiest, 1) * height)
        for index, activity in enumerate(recent)
    ]
    dots = DotBatch()
    for (x, y), activity in zip(points, recent):
        is_busiest = activity.count == busiest and busiest > 0
        dots.add(x, y, TREND_DOT_RADIUS, p.orange if is_busiest else p.blue)
    line = "L".join(f"{x:.1f} {y:.1f}" for x, y in points)
    shape = ""
    if points:
        area = f"M{points[0][0]:.1f} {TREND_BOTTOM}L{line}L{points[-1][0]:.1f} {TREND_BOTTOM}Z"
        shape = (
            f'<path fill="{p.blue}" opacity="{TREND_AREA_OPACITY}" d="{area}"/>'
            f'<path fill="none" stroke="{p.blue}" stroke-width="{TREND_LINE_WIDTH}" '
            f'stroke-linejoin="round" d="M{line}"/>'
        )
    metrics = (
        Metric(f"{total:,}", f"Last {TREND_DAYS} days"),
        Metric(f"{busiest:,}", "Peak day", p.orange),
        Metric(f"{round(total / max(len(recent), 1)):,}", "Per day"),
    )
    return _render_tile(metrics, EVEN_COLUMNS, shape + dots.render(), p)


def render_workflow_runs(stats: GitHubStats, p: Palette) -> str:
    """GitHub Actionsの実行を点にして並べ，成功，失敗，それ以外の順に色を分ける．"""
    runs = stats.workflow_runs
    unit = _unit_per_dot(runs.total, GRID_MAX_DOTS, smallest=1)
    other = max(runs.total - runs.succeeded - runs.failed, 0)
    groups = ((runs.succeeded, p.blue), (runs.failed, p.orange), (other, p.dim))
    colors = [color for count, color in groups for _ in range(math.ceil(count / unit))]
    metrics = (
        Metric(f"{runs.total:,}", "Actions runs"),
        Metric(format_success_rate(runs), "Success rate", p.blue),
        Metric(f"{runs.failed:,}", "Failed", p.orange),
    )
    return _render_tile(metrics, EVEN_COLUMNS, _render_grid(colors), p)


def render_streak(stats: GitHubStats, p: Palette) -> str:
    """今の連続日数を大きく見せ，最長記録の日数だけ並べた点を，今の日数まで塗る．"""
    current = find_current_streak(stats.days)
    longest = find_longest_streak(stats.days)
    colors = [p.orange] * current + [p.dim] * (longest - current)
    label = Metric(f"{current:,}", "Current streak")
    record = f"Longest streak {longest:,}"
    number = _shrink_to_fit(label.number, STREAK_NUMBER, TILE_FIELD_WIDTH)
    body = (
        _text(label.number, number, p.ink)
        + _text(label.label, STREAK_LABEL, p.muted)
        + _render_grid(colors, STREAK_FIELD_LEFT, STREAK_FIELD_TOP, STREAK_MAX_STEP)
        + _text(record, STREAK_RECORD, p.muted)
    )
    return _svg(HERO_WIDTH, STREAK_HEIGHT, f"{_describe_metrics((label,))}, {record}", body)


Slot = tuple[int, int]


def _list_letter_slots() -> tuple[Slot, ...]:
    """名前を草のマス目に書いたときの，（週，曜日）の位置を左から順に返す．"""
    glyphs = [NAME_GRAPH_LETTERS[letter] for letter in NAME_GRAPH_TEXT]
    width = sum(len(glyph[0]) for glyph in glyphs) + NAME_GRAPH_LETTER_GAP * (len(glyphs) - 1)
    left = (NAME_GRAPH_WEEKS - width) // 2
    slots: list[Slot] = []
    for glyph in glyphs:
        slots += [
            (left + column, row)
            for row, line in enumerate(glyph)
            for column, mark in enumerate(line)
            if mark == "#"
        ]
        left += len(glyph[0]) + NAME_GRAPH_LETTER_GAP
    return tuple(sorted(slots))


def _place_days(days: tuple[DayActivity, ...]) -> dict[Slot, int]:
    """日曜始まりの草のマス目に，日ごとの件数を置く．"""
    if not days:
        return {}
    offset = days[0].day.isoweekday() % 7
    slots = (divmod((activity.day - days[0].day).days + offset, 7) for activity in days)
    return {slot: activity.count for slot, activity in zip(slots, days) if slot[0] < NAME_GRAPH_WEEKS}


def plan_name_moves(cells: dict[Slot, int]) -> tuple[dict[Slot, Slot], set[Slot]]:
    """草の移動先と，文字になる草を返す．

    活動が多い日から順に文字へ使う．押し出された草は，空いた場所へ移る．
    """
    letters = _list_letter_slots()
    if not set(letters) <= cells.keys():
        return {slot: slot for slot in cells}, set()
    chosen = set(sorted(cells, key=lambda slot: (-cells[slot], slot))[: len(letters)])
    moves = dict(zip(sorted(chosen), letters))
    background = cells.keys() - set(letters)
    rest = cells.keys() - chosen
    moves.update({slot: slot for slot in rest & background})
    moves.update(zip(sorted(rest - background), sorted(background - rest)))
    return moves, chosen


def _pick_grass_colors(cells: dict[Slot, int], p: Palette) -> dict[Slot, str]:
    """活動した日を，件数の四分位で4色に分ける．"""
    active = [count for count in cells.values() if count > 0]
    limits = statistics.quantiles(active, n=4) if len(active) > 1 else []
    levels = (_mix(p.blue, p.body_center, 0.5), p.blue, p.violet, p.orange)
    empty = _mix(p.dim, p.body_center, 0.5)
    return {
        slot: levels[sum(count > limit for limit in limits)] if count else empty for slot, count in cells.items()
    }


def _render_name_graph_style() -> str:
    """草の動き．動きを減らす設定の人には，いつもの草のまま見せる．"""
    return (
        "<style>@media (prefers-reduced-motion:no-preference){"
        f".m{{animation:move {NAME_GRAPH_SECONDS}s cubic-bezier(.6,0,.3,1) infinite}}"
        f".t{{animation:tint {NAME_GRAPH_SECONDS}s ease-in-out infinite}}"
        f".m.t{{animation:move {NAME_GRAPH_SECONDS}s cubic-bezier(.6,0,.3,1) infinite,"
        f"tint {NAME_GRAPH_SECONDS}s ease-in-out infinite}}}}"
        "@keyframes move{0%,10%{transform:none}32%,74%{transform:translate(var(--x),var(--y))}96%,to{transform:none}}"
        "@keyframes tint{0%,14%{fill:var(--a)}32%,74%{fill:var(--b)}92%,to{fill:var(--a)}}</style>"
    )


def render_name_graph(stats: GitHubStats, p: Palette) -> str:
    """1年分の草が動いて名前の形になり，また元の草に戻る．"""
    cells = _place_days(stats.days)
    moves, letters = plan_name_moves(cells)
    colors = _pick_grass_colors(cells, p)
    empty, faint = _mix(p.dim, p.body_center, 0.5), _mix(p.blue, p.body_center, 0.5)
    margin = (NAME_GRAPH_STEP - NAME_GRAPH_CELL) / 2
    rects: list[str] = []
    # 文字になる草を後に描き，ほかの草の上を通す
    for slot in sorted(cells, key=lambda item: (item in letters, item)):
        (week, weekday), (to_week, to_weekday) = slot, moves[slot]
        color = colors[slot]
        # 文字がはっきり読めるよう，形になっている間だけ，文字の薄い草を青に，周りの草を灰色にする
        formed = color
        if letters:
            formed = empty if slot not in letters else p.blue if color in (empty, faint) else color
        names, style = [], []
        if (week, weekday) != (to_week, to_weekday):
            names.append("m")
            style.append(f"--x:{(to_week - week) * NAME_GRAPH_STEP:.1f}px;--y:{(to_weekday - weekday) * NAME_GRAPH_STEP:.1f}px")
        if formed != color:
            names.append("t")
            style.append(f"--a:{color};--b:{formed}")
        motion = ""
        if names:
            delay = NAME_GRAPH_DELAY_SECONDS * to_week / NAME_GRAPH_WEEKS
            style.append(f"animation-delay:{delay:.2f}s")
            motion = f' class="{" ".join(names)}" style="{";".join(style)}"'
        x, y = margin + week * NAME_GRAPH_STEP, NAME_GRAPH_TOP + margin + weekday * NAME_GRAPH_STEP
        rects.append(f'<rect x="{x:.1f}" y="{y:.1f}" fill="{color}"{motion}/>')
    body = "".join(rects).replace(
        "<rect ", f'<rect width="{NAME_GRAPH_CELL}" height="{NAME_GRAPH_CELL}" rx="{NAME_GRAPH_CORNER}" '
    )
    title = f"A year of contributions rearranging into {NAME_GRAPH_TEXT}"
    return _svg(HERO_WIDTH, NAME_GRAPH_HEIGHT, title, body, _render_name_graph_style())


TILE_RENDERERS: dict[str, Callable[[GitHubStats, Palette], str]] = {
    "weekdays": render_weekdays,
    "months": render_months,
    "commits": render_commits,
    "pull-requests": render_pull_requests,
    "issues": render_issues,
    "code-changes": render_code_changes,
    "releases": render_releases,
    "languages": render_languages,
    "repositories": render_repositories,
    "trend": render_trend,
    "streak": render_streak,
    "name-graph": render_name_graph,
    "workflow-runs": render_workflow_runs,
}


def render_all(stats: GitHubStats, state: ProfileState) -> Iterable[tuple[str, str]]:
    """（ファイル名，SVG）を順に返す．"""
    for theme in THEMES:
        yield f"planet-{theme}.svg", render_hero(stats, state, theme)
        for name, render in TILE_RENDERERS.items():
            yield f"{name}-{theme}.svg", render(stats, PALETTES[theme])


def write_planet_cards(stats: GitHubStats, state: ProfileState, assets_dir: Path) -> list[Path]:
    """すべての画像を描いてから，まとめて assets_dir に書き出す．"""
    rendered = list(render_all(stats, state))
    assets_dir.mkdir(parents=True, exist_ok=True)
    paths: list[Path] = []
    for filename, content in rendered:
        path = assets_dir / filename
        path.write_text(content, encoding="utf-8")
        paths.append(path)
    return paths
