"""技術スタックを，技術の名前そのものを大きく組んだ1枚のSVGにする．

使っているリポジトリが多い順に並べ，分野ごとに色を分ける．どの行も左右の端をそろえる．
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from itertools import product
import json
from pathlib import Path

from render_planet_cards import (
    DATA_DIR,
    HERO_WIDTH,
    PALETTES,
    THEMES,
    Palette,
    TextStyle,
    ThemeName,
    _svg,
    _text,
    _text_width,
)

STACK_PATH = DATA_DIR / "tech-stack.json"
SHOWN_TECHNOLOGIES = 5  # 分野ごとに載せる数

# 技術名の組み方．余白と高さは，文字の大きさに対する比率
WORD_FONT = "black"
WORD_GAP = 0.30
WORDS_PER_ROW = 3.4
MAX_WORDS_PER_ROW = 5
MAX_WORD_SIZE = 110.0
ASCENT = 0.80
DESCENT = 0.17
ROW_GAP = 12.0
TOP_PADDING = 22.0
GROWTH_PENALTY = 3.0

# 分野の凡例
LEGEND_FONT = "medium"
LEGEND_SIZE = 34.0
LEGEND_TOP = 66.0
LEGEND_SWATCH = 24.0
LEGEND_SWATCH_RADIUS = 5
LEGEND_SWATCH_GAP = 10.0
LEGEND_ITEM_GAP = 34.0
BOTTOM_PADDING = 14.0


@dataclass(frozen=True)
class Word:
    """画像に載せる技術の名前と，その分野の番号．"""

    name: str
    category: int


def _category_colors(p: Palette) -> tuple[str, ...]:
    """分野の色を，tech-stack.json の並び順で返す．"""
    return p.blue, p.violet, p.orange, p.ink


def _select_words(stack: dict[str, dict[str, int]]) -> tuple[Word, ...]:
    """分野ごとに上位を選び，全体を使っているリポジトリが多い順に並べる．"""
    ranked = [
        (count, Word(name, category))
        for category, counts in enumerate(stack.values())
        for name, count in list(counts.items())[:SHOWN_TECHNOLOGIES]
    ]
    ranked.sort(key=lambda item: -item[0])
    return tuple(word for _, word in ranked)


def _fit_size(words: tuple[Word, ...]) -> float:
    """1行が画像の幅にちょうど収まる文字の大きさを返す．"""
    width = sum(_text_width(WORD_FONT, word.name, 1) for word in words) + WORD_GAP * (len(words) - 1)
    return min(MAX_WORD_SIZE, HERO_WIDTH / width)


@lru_cache(maxsize=8)
def _break_rows(words: tuple[Word, ...]) -> tuple[tuple[Word, ...], ...]:
    """下の行ほど文字が大きくならず，一番小さい行もできるだけ大きくなる改行を選ぶ．"""
    if not words:
        return ()
    row_count = max(1, round(len(words) / WORDS_PER_ROW))
    best_score, best_rows = float("-inf"), ()
    for lengths in product(range(1, MAX_WORDS_PER_ROW + 1), repeat=row_count):
        if sum(lengths) != len(words):
            continue
        starts = [sum(lengths[:row]) for row in range(row_count)]
        rows = tuple(words[start : start + length] for start, length in zip(starts, lengths))
        sizes = [_fit_size(row) for row in rows]
        growth = sum(max(0.0, lower - upper) for upper, lower in zip(sizes, sizes[1:]))
        score = min(sizes) - GROWTH_PENALTY * growth
        if score > best_score:
            best_score, best_rows = score, rows
    return best_rows


def _render_words(rows: tuple[tuple[Word, ...], ...], colors: tuple[str, ...]) -> tuple[str, float]:
    """技術名を上から組み，最後の行の下端の位置と一緒に返す．"""
    parts: list[str] = []
    bottom = TOP_PADDING
    for index, row in enumerate(rows):
        size = _fit_size(row)
        baseline = bottom + (ROW_GAP if index else 0) + size * ASCENT
        x = 0.0
        for word in row:
            parts.append(_text(word.name, TextStyle(WORD_FONT, size, x, baseline), colors[word.category]))
            x += (_text_width(WORD_FONT, word.name, 1) + WORD_GAP) * size
        bottom = baseline + size * DESCENT
    return "".join(parts), bottom


def _render_legend(categories: list[str], colors: tuple[str, ...], baseline: float) -> str:
    """分野の名前を，色の見本と一緒に横に並べる．"""
    parts: list[str] = []
    x = 0.0
    for name, color in zip(categories, colors):
        parts.append(
            f'<rect x="{x:.1f}" y="{baseline - LEGEND_SWATCH:.1f}" width="{LEGEND_SWATCH:g}" '
            f'height="{LEGEND_SWATCH:g}" rx="{LEGEND_SWATCH_RADIUS}" fill="{color}"/>'
        )
        x += LEGEND_SWATCH + LEGEND_SWATCH_GAP
        parts.append(_text(name, TextStyle(LEGEND_FONT, LEGEND_SIZE, x, baseline), color))
        x += _text_width(LEGEND_FONT, name, LEGEND_SIZE) + LEGEND_ITEM_GAP
    return "".join(parts)


def _describe(stack: dict[str, dict[str, int]]) -> str:
    """画像を見られない人のために，分野ごとの技術名を文字で残す．"""
    return ". ".join(
        f"{category}: {', '.join(list(counts)[:SHOWN_TECHNOLOGIES])}" for category, counts in stack.items() if counts
    )


def render_stack_card(stack: dict[str, dict[str, int]], theme: ThemeName) -> str:
    """技術名と凡例を1枚にまとめる．"""
    colors = _category_colors(PALETTES[theme])
    if len(stack) != len(colors):
        raise ValueError(f"技術の分野は {len(colors)} 個にしてください")
    words, bottom = _render_words(_break_rows(_select_words(stack)), colors)
    baseline = bottom + LEGEND_TOP
    height = round(baseline + BOTTOM_PADDING)
    return _svg(HERO_WIDTH, height, _describe(stack), words + _render_legend(list(stack), colors, baseline))


def load_stack(path: Path = STACK_PATH) -> dict[str, dict[str, int]]:
    """count-tech-stack.py が書き出した数を読む．"""
    return json.loads(path.read_text(encoding="utf-8"))


def render_stack(stack: dict[str, dict[str, int]]) -> dict[str, str]:
    """ファイル名とSVGの組を返す．"""
    return {f"stack-{theme}.svg": render_stack_card(stack, theme) for theme in THEMES}


def write_stack_cards(stack: dict[str, dict[str, int]], assets_dir: Path) -> list[Path]:
    """両方の配色を描いてから，まとめて assets_dir に書き出す．"""
    rendered = render_stack(stack)
    assets_dir.mkdir(parents=True, exist_ok=True)
    paths = [assets_dir / filename for filename in rendered]
    for path, content in zip(paths, rendered.values()):
        path.write_text(content, encoding="utf-8")
    return paths
