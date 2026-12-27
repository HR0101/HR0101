#!/usr/bin/env python3
"""外部ツールが描いた下書きを点検して，assets/tools に置く．

下書きがない画像と，点検に通らない画像は，前回のものを残す．
"""

from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

MAX_BYTES = 3_000_000
# 画像の中から外部を読み込むものと，エラーを伝えるだけの画像は載せない
FORBIDDEN_IN_SVG = ("<script", "<!doctype", "<!entity", "<foreignobject", "something went wrong")
EXTERNAL_REFERENCE = re.compile(r"""(?:href|src)\s*=\s*["']\s*(?:https?:)?//|url\(\s*["']?(?:https?:)?//|@import""", re.I)

TOOL_IMAGES = ("trophies-light.svg", "trophies-dark.svg")


def check_svg(content: str) -> None:
    """READMEに載せてよいSVGかを確かめる．"""
    lowered = content.lower()
    for word in FORBIDDEN_IN_SVG:
        if word in lowered:
            raise ValueError(f"載せられない内容「{word}」があります")
    if EXTERNAL_REFERENCE.search(content):
        raise ValueError("外部を読み込んでいます")
    if not ET.fromstring(content).tag.endswith("svg"):
        raise ValueError("SVGではありません")


def read_draft(path: Path) -> bytes:
    data = path.read_bytes()
    if not 0 < len(data) <= MAX_BYTES:
        raise ValueError(f"大きさが {len(data):,} バイトです")
    return data


def prepare_svg(path: Path) -> bytes:
    data = read_draft(path)
    check_svg(data.decode("utf-8"))
    return data


def collect_images(draft_dir: Path, output_dir: Path) -> list[str]:
    """使える下書きだけを output_dir に置き，使えなかった画像の名前を返す．"""
    output_dir.mkdir(parents=True, exist_ok=True)
    skipped: list[str] = []
    for name in TOOL_IMAGES:
        try:
            data = prepare_svg(draft_dir / name)
        except (OSError, ValueError, ET.ParseError) as exc:
            print(f"::warning::{name} は更新しません: {exc}")
            skipped.append(name)
            continue
        (output_dir / name).write_bytes(data)
    return skipped


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("draft_dir", type=Path)
    parser.add_argument("--output-dir", type=Path, default=Path("assets/tools"))
    args = parser.parse_args()
    skipped = collect_images(args.draft_dir, args.output_dir)
    total = len(TOOL_IMAGES)
    print(f"{total - len(skipped)}/{total} 枚を更新しました")
    return 1 if len(skipped) == total else 0


if __name__ == "__main__":
    sys.exit(main())
