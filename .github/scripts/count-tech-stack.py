#!/usr/bin/env python3
"""公開リポジトリのコードを読み，技術ごとに使っているリポジトリの数を数える．

コードは一時フォルダに取得して読むだけで，実行はしない．
結果は data/tech-stack.json に書き出し，画像は update-github-stats.py が描く．
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

OUTPUT_PATH = Path(__file__).resolve().parent / "data" / "tech-stack.json"
REPOSITORIES_URL = "https://api.github.com/users/{username}/repos?type=owner&per_page=100&page={page}"
REPOSITORIES_PER_PAGE = 100
REQUEST_TIMEOUT_SECONDS = 30
CLONE_TIMEOUT_SECONDS = 300
CLONE_WORKERS = 8
MAX_FILE_BYTES = 2_000_000
NAME_PATTERN = re.compile(r"[\w.-]+")

SKIPPED_DIRECTORIES = frozenset(
    {".git", "node_modules", "Pods", ".build", "DerivedData", "vendor", "dist", "build", ".venv", "venv"}
)
SWIFT_IMPORT = re.compile(r"^\s*(?:@\w+\s+)*import\s+(?:(?:struct|class|enum|func|protocol)\s+)?(\w+)", re.MULTILINE)
PYTHON_IMPORT = re.compile(r"^\s*(?:from|import)\s+(\w+)", re.MULTILINE)
XCTEST_FUNCTION = re.compile(r"func\s+(test\w*)\s*\(")
SWIFT_TESTING_FUNCTION = re.compile(r"@Test[^\n]*\n?[^\n]*?func\s+(`[^`]+`|\w+)")
# Xcodeが新しいプロジェクトに自動で入れるテスト．これだけなら，テストを書いたとは数えない
TEMPLATE_TESTS = frozenset(
    {"testExample", "testPerformanceExample", "testLaunch", "testLaunchPerformance", "example"}
)
TEST_FUNCTIONS = {"XCTest": XCTEST_FUNCTION, "Testing": SWIFT_TESTING_FUNCTION}


@dataclass(frozen=True)
class Technology:
    """技術の名前と，使っていると判断する目印．どれか1つでも見つかれば数える．"""

    name: str
    swift: tuple[str, ...] = ()
    npm: tuple[str, ...] = ()
    python: tuple[str, ...] = ()
    files: tuple[str, ...] = ()


# 数える技術の一覧．数が同じときは，先に書いた方を上に表示する
CATALOG: dict[str, tuple[Technology, ...]] = {
    "Apple": (
        Technology("SwiftUI", swift=("SwiftUI",)),
        Technology("Combine", swift=("Combine",)),
        Technology("AppKit", swift=("AppKit",)),
        Technology("AVFoundation", swift=("AVFoundation",)),
        Technology("UIKit", swift=("UIKit",)),
        Technology("SwiftData", swift=("SwiftData",)),
        Technology("WidgetKit", swift=("WidgetKit",)),
        Technology("ActivityKit", swift=("ActivityKit",)),
        Technology("Vision", swift=("Vision",)),
        Technology("MusicKit", swift=("MusicKit",)),
    ),
    "Web": (
        Technology("React", npm=("react",)),
        Technology("Next.js", npm=("next",)),
        Technology("Vite", npm=("vite",)),
        Technology("Zustand", npm=("zustand",)),
        Technology("Three.js", npm=("three",)),
        Technology("Tailwind CSS", npm=("tailwindcss",)),
        Technology("MapLibre", npm=("maplibre-gl",)),
        Technology("Express", npm=("express",)),
    ),
    "Backend & data": (
        Technology("Docker", files=("Dockerfile", "docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml")),
        Technology("FastAPI", python=("fastapi",)),
        Technology("Pydantic", python=("pydantic",)),
        Technology("OpenCV", python=("cv2",)),
        Technology("NumPy", python=("numpy",)),
        Technology("PyTorch", python=("torch",)),
    ),
    "Test & CI": (
        Technology("GitHub Actions", files=(".github/workflows",)),
        Technology("Swift Testing", swift=("Testing",)),
        Technology("XCTest", swift=("XCTest",)),
        Technology("ESLint", npm=("eslint",)),
        Technology("Vitest", npm=("vitest",)),
        Technology("pytest", python=("pytest",)),
        Technology("Playwright", npm=("playwright", "@playwright/test"), python=("playwright",)),
    ),
}


@dataclass
class Evidence:
    """1つのリポジトリで見つかった，読み込みの名前とファイル名．"""

    swift: set[str] = field(default_factory=set)
    npm: set[str] = field(default_factory=set)
    python: set[str] = field(default_factory=set)
    files: set[str] = field(default_factory=set)

    def shows(self, technology: Technology) -> bool:
        return any(
            found.intersection(wanted)
            for found, wanted in (
                (self.swift, technology.swift),
                (self.npm, technology.npm),
                (self.python, technology.python),
                (self.files, technology.files),
            )
        )


def _find_swift_modules(source: str) -> set[str]:
    """読み込んだモジュールを返す．テストは，ひな形以外の中身があるときだけ含める．"""
    modules = set(SWIFT_IMPORT.findall(source))
    for module, pattern in TEST_FUNCTIONS.items():
        if module in modules and not set(pattern.findall(source)) - TEMPLATE_TESTS:
            modules.discard(module)
    return modules


def _find_npm_packages(source: str) -> set[str]:
    try:
        manifest = json.loads(source)
    except json.JSONDecodeError:
        return set()
    if not isinstance(manifest, dict):
        return set()
    return {
        name for key in ("dependencies", "devDependencies") for name in (manifest.get(key) or {})
    }


def _iterate_files(root: Path) -> Iterable[Path]:
    """リンクをたどらず，外部のコードが入るフォルダを除いて，ファイルを返す．"""
    for directory, names, files in os.walk(root, followlinks=False):
        names[:] = [name for name in names if name not in SKIPPED_DIRECTORIES]
        for name in files:
            path = Path(directory) / name
            if not path.is_symlink():
                yield path


def inspect_repository(root: Path) -> Evidence:
    """1つのリポジトリのファイルを読み，技術の目印を集める．"""
    evidence = Evidence()
    for path in _iterate_files(root):
        evidence.files.add(path.name)
        if path.relative_to(root).parts[:2] == (".github", "workflows"):
            evidence.files.add(".github/workflows")
        is_source = path.suffix in {".swift", ".py"} or path.name == "package.json"
        if not is_source or path.stat().st_size > MAX_FILE_BYTES:
            continue
        source = path.read_text(encoding="utf-8", errors="ignore")
        if path.suffix == ".swift":
            evidence.swift |= _find_swift_modules(source)
        elif path.suffix == ".py":
            evidence.python |= set(PYTHON_IMPORT.findall(source))
        else:
            evidence.npm |= _find_npm_packages(source)
    return evidence


def count_technologies(evidences: list[Evidence]) -> dict[str, dict[str, int]]:
    """分野ごとに，1つ以上のリポジトリで使っている技術を，多い順に並べる．"""
    result: dict[str, dict[str, int]] = {}
    for category, technologies in CATALOG.items():
        counts = [
            (technology.name, sum(evidence.shows(technology) for evidence in evidences))
            for technology in technologies
        ]
        ranked = sorted(counts, key=lambda item: -item[1])
        result[category] = {name: count for name, count in ranked if count}
    return result


def fetch_repository_names(username: str) -> list[str]:
    """フォークを除いた公開リポジトリの名前を，すべてのページから集める．"""
    names: list[str] = []
    page = 1
    while True:
        request = urllib.request.Request(
            REPOSITORIES_URL.format(username=username, page=page),
            headers={"Accept": "application/vnd.github+json", "User-Agent": "profile-tech-stack"},
        )
        token = os.environ.get("GITHUB_TOKEN")
        if token:
            request.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                repositories = json.loads(response.read())
        except (urllib.error.URLError, TimeoutError) as exc:
            raise SystemExit(f"リポジトリの一覧を取得できません: {exc}") from exc
        names.extend(item["name"] for item in repositories if not item["fork"] and not item["private"])
        if len(repositories) < REPOSITORIES_PER_PAGE:
            return names
        page += 1


def clone_repository(username: str, name: str, parent: Path) -> Path:
    """最新の1コミットだけを取得する．失敗したら，少ない数を載せないよう全体を止める．"""
    target = parent / name
    command = ["git", "clone", "--quiet", "--depth", "1", "--no-tags", f"https://github.com/{username}/{name}.git", str(target)]
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_LFS_SKIP_SMUDGE": "1"}
    try:
        subprocess.run(
            command, check=True, capture_output=True, text=True, timeout=CLONE_TIMEOUT_SECONDS, env=environment
        )
    except subprocess.CalledProcessError as exc:
        raise SystemExit(f"{name} を取得できません: {exc.stderr.strip()}") from exc
    except subprocess.TimeoutExpired as exc:
        raise SystemExit(f"{name} の取得が時間内に終わりません") from exc
    return target


def survey_repositories(username: str) -> list[Evidence]:
    """すべての公開リポジトリを一時フォルダに取得し，技術の目印を集める．"""
    names = fetch_repository_names(username)
    if not names:
        raise SystemExit("公開リポジトリが見つかりません")
    with tempfile.TemporaryDirectory(prefix="tech-stack-") as directory:
        with ThreadPoolExecutor(max_workers=CLONE_WORKERS) as executor:
            roots = list(executor.map(lambda name: clone_repository(username, name, Path(directory)), names))
        return [inspect_repository(root) for root in roots]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", "HR0101"))
    parser.add_argument("--output", type=Path, default=OUTPUT_PATH)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if not NAME_PATTERN.fullmatch(args.username):
        raise SystemExit(f"ユーザー名が正しくありません: {args.username}")
    counts = count_technologies(survey_repositories(args.username))
    args.output.write_text(json.dumps(counts, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
