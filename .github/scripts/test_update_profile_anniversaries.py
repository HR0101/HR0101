"""Unit tests for profile anniversaries, Bento SVG renderers, and stats aggregation."""

from __future__ import annotations

from datetime import date
import importlib.util
from pathlib import Path
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


PROFILE_RENDERER = _load_module("render_profile_card", SCRIPT_DIR / "render_profile_card.py")
STATS_RENDERER = _load_module("render_stats_card", SCRIPT_DIR / "render_stats_card.py")
UPDATER = _load_module(
    "update_profile_anniversaries", SCRIPT_DIR / "update-profile-anniversaries.py"
)
STATS_UPDATER = _load_module("update_github_stats", SCRIPT_DIR / "update-github-stats.py")

BASE_README = """<p>
  <a href="https://hr0101.dev/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/profile-card-dark.svg" />
      <img src="assets/profile-card-light.svg" alt="HR0101 — Chiba Institute of Technology — B3 (20yo)" width="840" />
    </picture>
  </a>
</p>
<!-- profile-anniversaries: age=20; school=3; school-year=2026 -->
"""


class UpdateProfileAnniversariesTests(unittest.TestCase):
    def test_no_change_before_birthday(self) -> None:
        result = UPDATER.update_readme_content(
            BASE_README,
            today=date(2026, 12, 31),
            mode="both",
        )
        self.assertEqual(result.content, BASE_README)
        self.assertFalse(result.state_changed)

    def test_birthday_updates_age_and_is_idempotent(self) -> None:
        first = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 1, 1),
            mode="both",
        )
        self.assertTrue(first.age_changed)
        self.assertFalse(first.school_changed)
        self.assertEqual(first.pr_title(), "chore: update profile card (20yo → 21yo)")
        self.assertIn(
            'alt="HR0101 — Chiba Institute of Technology — B3 (21yo)"',
            first.content,
        )
        self.assertIn(
            "<!-- profile-anniversaries: age=21; school=3; school-year=2026 -->",
            first.content,
        )

        second = UPDATER.update_readme_content(
            first.content,
            today=date(2027, 1, 1),
            mode="both",
        )
        self.assertEqual(second.content, first.content)
        self.assertFalse(second.state_changed)

    def test_april_first_advances_to_b4(self) -> None:
        jan_updated = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 1, 1),
            mode="both",
        )
        april_updated = UPDATER.update_readme_content(
            jan_updated.content,
            today=date(2027, 4, 1),
            mode="both",
        )
        self.assertTrue(april_updated.school_changed)
        self.assertEqual(april_updated.pr_title(), "chore: update profile card (B3 → B4)")
        self.assertIn(
            'alt="HR0101 — Chiba Institute of Technology — B4 (21yo)"',
            april_updated.content,
        )
        self.assertIn(
            "<!-- profile-anniversaries: age=21; school=4; school-year=2027 -->",
            april_updated.content,
        )

    def test_graduation_after_b4_switches_to_graduated(self) -> None:
        b4_readme = BASE_README.replace("B3 (20yo)", "B4 (22yo)").replace(
            "age=20; school=3; school-year=2026",
            "age=22; school=4; school-year=2027",
        )
        graduated = UPDATER.update_readme_content(
            b4_readme,
            today=date(2028, 4, 1),
            mode="both",
        )
        self.assertEqual(graduated.next_school, "graduated")
        self.assertEqual(graduated.pr_title(), "chore: update profile card (B4 → Graduated)")
        self.assertIn(
            'alt="HR0101 — Chiba Institute of Technology (22yo)"',
            graduated.content,
        )
        self.assertIn(
            "<!-- profile-anniversaries: age=22; school=graduated; school-year=2028 -->",
            graduated.content,
        )

        next_bday = UPDATER.update_readme_content(
            graduated.content,
            today=date(2029, 1, 1),
            mode="both",
        )
        self.assertIn(
            'alt="HR0101 — Chiba Institute of Technology (23yo)"',
            next_bday.content,
        )

    def test_mismatch_between_visible_and_state_raises(self) -> None:
        broken = BASE_README.replace("(20yo)", "(21yo)")
        with self.assertRaises(SystemExit):
            UPDATER.update_readme_content(broken, today=date(2027, 1, 1))

    def test_selective_mode_updates_only_requested_target(self) -> None:
        age_only = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 4, 1),
            mode="age",
        )
        self.assertIn("B3 (21yo)", age_only.content)
        self.assertIn("age=21; school=3; school-year=2026", age_only.content)

        school_only = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 4, 1),
            mode="school",
        )
        self.assertIn("B4 (20yo)", school_only.content)
        self.assertIn("age=20; school=4; school-year=2027", school_only.content)

    def test_profile_svg_uses_hr0101_only_and_follows_unslop_rules(self) -> None:
        for theme in ("light", "dark"):
            student_svg = PROFILE_RENDERER.render_profile_card(20, "3", theme)
            root = ET.fromstring(student_svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("HR0101", student_svg)
            self.assertNotIn("Ryuto", student_svg)
            self.assertIn("Stack", student_svg)
            self.assertIn("GitHub Actions", student_svg)
            self.assertIn("Academic year", student_svg)
            self.assertNotIn("feGaussianBlur", student_svg)
            self.assertNotIn("@keyframes", student_svg)
            self.assertNotIn('font-weight="800"', student_svg)

            grad_svg = PROFILE_RENDERER.render_profile_card(22, "graduated", theme)
            grad_root = ET.fromstring(grad_svg)
            self.assertTrue(grad_root.tag.endswith("svg"))
            self.assertNotIn("Academic year", grad_svg)
            self.assertNotIn("Ryuto", grad_svg)
            self.assertIn("Stack", grad_svg)
            self.assertIn("22", grad_svg)

    def test_stats_svg_and_language_aggregation(self) -> None:
        shares = STATS_UPDATER.aggregate_languages(
            {
                "Swift": 557,
                "TypeScript": 154,
                "Python": 148,
                "JavaScript": 52,
                "CSS": 46,
                "C++": 25,
                "HTML": 18,
            },
            {"Swift": "#F05138", "TypeScript": "#3178c6", "Python": "#3572A5"},
            top_n=5,
        )
        self.assertEqual(len(shares), 6)
        self.assertEqual(shares[0].name, "Swift")
        self.assertEqual(shares[-1].name, "Other")
        self.assertAlmostEqual(sum(s.percentage for s in shares), 100.0, places=1)

        stats = STATS_RENDERER.GitHubStats(
            username="HR0101",
            contributions_last_year=2515,
            merged_prs=538,
            public_repos=64,
            weekly_contributions=(34, 56, 5, 16, 5, 118, 78, 85, 87, 78, 57, 203, 60, 50, 451, 195),
            languages=shares,
        )
        for theme in ("light", "dark"):
            svg = STATS_RENDERER.render_stats_card(stats, theme)
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            self.assertIn("2,515", svg)
            self.assertIn("538", svg)
            self.assertIn("merged PRs", svg)
            self.assertIn("64 public repos", svg)
            self.assertIn("Languages", svg)
            self.assertIn("Activity", svg)
            self.assertIn("1 bar = 1 week", svg)
            self.assertIn("1 tile = 5%", svg)
            self.assertIn("Swift", svg)
            self.assertNotIn("@keyframes", svg)

    def test_github_output_writer_and_card_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            light_path, dark_path = PROFILE_RENDERER.write_profile_cards(21, "4", tmp_dir)
            self.assertTrue(light_path.exists())
            self.assertTrue(dark_path.exists())
            self.assertIn("4 of 4", light_path.read_text(encoding="utf-8"))

            output_file = tmp_dir / "github_output.txt"
            UPDATER._write_github_output(
                output_file,
                changed=True,
                pr_title="chore: update profile card (B3 → B4)",
                summary_markdown="- **Academic Year**: `B3` → `B4`",
            )
            text = output_file.read_text(encoding="utf-8")
            self.assertIn("changed=true", text)
            self.assertIn("pr_title=chore: update profile card (B3 → B4)", text)


if __name__ == "__main__":
    unittest.main()
