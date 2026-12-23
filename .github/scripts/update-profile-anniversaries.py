#!/usr/bin/env python3
"""READMEに書かれた年齢と学年を，誕生日と4月1日に合わせて更新する．

画像は update-github-stats.py が，READMEの値を読んで描き直す．
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date, datetime
import os
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_planet_cards import GRADUATED, SCHOOL_NAME, STATE_PATTERN, ProfileState, describe_profile

BIRTH_DATE = date(2006, 1, 1)
TIMEZONE = ZoneInfo("Asia/Tokyo")

# 主役の画像の代替テキストに入れた，所属と年齢の部分
ALT_PATTERN = re.compile(
    r'(?P<before>alt="HR0101, (?:[^",]+, )?)'
    rf"{SCHOOL_NAME}, (?:(?P<school>\d+)(?:st|nd|rd|th) year|Graduated), age (?P<age>\d+)"
    r"(?P<after>\.)"
)


@dataclass(frozen=True)
class UpdateResult:
    content: str
    prev_age: int
    next_age: int
    prev_school: str
    next_school: str
    prev_school_year: int
    next_school_year: int

    @property
    def age_changed(self) -> bool:
        return self.next_age != self.prev_age

    @property
    def school_changed(self) -> bool:
        return self.next_school != self.prev_school

    @property
    def state_changed(self) -> bool:
        return self.age_changed or self.school_changed

    def pr_title(self) -> str:
        tokens: list[str] = []
        if self.age_changed:
            tokens.append(f"{self.prev_age}yo → {self.next_age}yo")
        if self.school_changed:
            prev_label = "Graduated" if self.prev_school == GRADUATED else f"B{self.prev_school}"
            next_label = "Graduated" if self.next_school == GRADUATED else f"B{self.next_school}"
            tokens.append(f"{prev_label} → {next_label}")
        if not tokens:
            return "chore: refresh profile"
        return f"chore: update profile ({', '.join(tokens)})"

    def summary_markdown(self) -> str:
        lines: list[str] = []
        if self.age_changed:
            lines.append(f"- **Age**: `{self.prev_age}yo` → `{self.next_age}yo`")
        if self.school_changed:
            prev_label = "Graduated" if self.prev_school == GRADUATED else f"B{self.prev_school}"
            if self.next_school == GRADUATED:
                lines.append(
                    f"- **Academic Year**: `{prev_label}` → **Graduated**（表示は「Graduated」に変わります）"
                )
            else:
                lines.append(f"- **Academic Year**: `{prev_label}` → `B{self.next_school}`")
        if not lines:
            lines.append("- 年齢と学年に変更はありません")
        return "\n".join(lines)


def calculate_age(today: date, birth_date: date = BIRTH_DATE) -> int:
    """Return age in years on `today` for `birth_date`."""
    age = today.year - birth_date.year
    if (today.month, today.day) < (birth_date.month, birth_date.day):
        age -= 1
    return age


def update_readme_content(
    content: str,
    today: date,
    mode: str = "both",
) -> UpdateResult:
    """Compute updated README content and state transitions."""
    if mode not in {"both", "age", "school"}:
        raise ValueError(f"Unsupported mode: {mode}")

    alt_match = ALT_PATTERN.search(content)
    if not alt_match:
        raise SystemExit("Could not find profile alt text in README.md")

    state_match = STATE_PATTERN.search(content)
    if not state_match:
        raise SystemExit("Could not find profile-anniversaries state marker in README.md")

    visible_age = int(alt_match.group("age"))
    visible_school = alt_match.group("school") or GRADUATED

    state_age = int(state_match.group("age"))
    state_school = state_match.group("school")
    school_year = int(state_match.group("school_year"))

    if (visible_age, visible_school) != (state_age, state_school):
        raise SystemExit(
            "Visible profile values do not match the anniversary state marker: "
            f"visible=({visible_age}, {visible_school}), "
            f"state=({state_age}, {state_school})"
        )

    next_age = state_age
    if mode in {"both", "age"}:
        next_age = max(state_age, calculate_age(today))

    next_school = state_school
    next_school_year = school_year
    if (
        mode in {"both", "school"}
        and state_school != GRADUATED
        and today >= date(today.year, 4, 1)
    ):
        school_delta = max(0, today.year - school_year)
        if school_delta > 0:
            next_school_num = int(state_school) + school_delta
            next_school_year = school_year + school_delta
            next_school = GRADUATED if next_school_num > 4 else str(next_school_num)

    next_profile = describe_profile(ProfileState(age=next_age, school=next_school))
    next_alt = f"{alt_match.group('before')}{next_profile}{alt_match.group('after')}"

    next_state = (
        "<!-- profile-anniversaries: "
        f"age={next_age}; "
        f"school={next_school}; "
        f"school-year={next_school_year} -->"
    )

    updated = ALT_PATTERN.sub(next_alt, content, count=1)
    updated = STATE_PATTERN.sub(next_state, updated, count=1)

    return UpdateResult(
        content=updated,
        prev_age=state_age,
        next_age=next_age,
        prev_school=state_school,
        next_school=next_school,
        prev_school_year=school_year,
        next_school_year=next_school_year,
    )


def _write_github_output(
    output_path: Path,
    *,
    changed: bool,
    pr_title: str,
    summary_markdown: str,
) -> None:
    delimiter = "PROFILE_SUMMARY_EOF"
    with output_path.open("a", encoding="utf-8") as fh:
        fh.write(f"changed={'true' if changed else 'false'}\n")
        fh.write(f"pr_title={pr_title}\n")
        fh.write(f"summary_markdown<<{delimiter}\n{summary_markdown}\n{delimiter}\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument(
        "--mode",
        choices=("both", "age", "school"),
        default=os.environ.get("UPDATE_MODE", "both"),
    )
    parser.add_argument(
        "--date",
        type=date.fromisoformat,
        default=None,
        help="Override current JST date (YYYY-MM-DD) for testing.",
    )
    parser.add_argument(
        "--github-output",
        type=Path,
        default=Path(os.environ["GITHUB_OUTPUT"]) if os.environ.get("GITHUB_OUTPUT") else None,
        help="Optional path to append GitHub Actions step outputs.",
    )
    parser.add_argument("--dry-run", action="store_true")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    today = args.date or datetime.now(TIMEZONE).date()
    original = args.readme.read_text(encoding="utf-8")
    result = update_readme_content(original, today=today, mode=args.mode)

    changed = result.content != original
    if changed and not args.dry_run:
        args.readme.write_text(result.content, encoding="utf-8")

    if args.github_output:
        _write_github_output(
            args.github_output,
            changed=changed,
            pr_title=result.pr_title(),
            summary_markdown=result.summary_markdown(),
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
