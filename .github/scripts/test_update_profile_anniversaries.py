"""年齢と学年の更新，惑星のSVG，統計の集計を確かめるテスト．"""

from __future__ import annotations

import contextlib
from datetime import date, datetime, timedelta
from functools import lru_cache
import importlib.util
import io
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import xml.etree.ElementTree as ET

SCRIPT_DIR = Path(__file__).resolve().parent


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


RENDERER = _load_module("render_planet_cards", SCRIPT_DIR / "render_planet_cards.py")
UPDATER = _load_module(
    "update_profile_anniversaries", SCRIPT_DIR / "update-profile-anniversaries.py"
)
STACK_RENDERER = _load_module("render_stack_words", SCRIPT_DIR / "render_stack_words.py")
STACK_COUNTER = _load_module("count_tech_stack", SCRIPT_DIR / "count-tech-stack.py")
TOOL_COLLECTOR = _load_module("collect_tool_images", SCRIPT_DIR / "collect-tool-images.py")
STATS_UPDATER = _load_module("update_github_stats", SCRIPT_DIR / "update-github-stats.py")

BASE_README = """<p>
<a href="https://hr0101.dev/"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/planet-dark.svg" /><img align="top" src="assets/planet-light.svg" alt="HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, 3rd year, age 20. A year of GitHub contributions" width="846" /></picture></a>
</p>
<!-- profile-anniversaries: age=20; school=3; school-year=2026 -->
"""

SAMPLE_TODAY = date(2026, 12, 24)


def _make_stats(
    *,
    daily_count: int = 7,
    commits: int = 1600,
    outside_commits: int = 76,
    pull_requests: int = 600,
    issues: int = 310,
    repository_count: int = 64,
    releases: int = 51,
    workflow_runs: tuple[int, int, int] = (1786, 1488, 154),
    today: date = SAMPLE_TODAY,
    languages: tuple[tuple[str, float], ...] = (
        ("Swift", 57.67),
        ("TypeScript", 14.54),
        ("Python", 14.32),
        ("JavaScript", 5.07),
        ("CSS", 4.38),
        ("C++", 4.02),
    ),
):
    days = tuple(
        RENDERER.DayActivity(today - timedelta(days=offset), daily_count if offset % 3 else 0)
        for offset in range(364, -1, -1)
    )
    return RENDERER.GitHubStats(
        contributions=sum(activity.count for activity in days),
        days=days,
        commit_times=tuple(
            datetime(2026, 12, 24, 1 if index % 2 else index % 24) - timedelta(days=index % 500)
            for index in range(commits)
        ),
        pull_requests=tuple(
            RENDERER.PullRequest(
                is_open=index % 100 == 0,
                merged_on=SAMPLE_TODAY - timedelta(days=index % 500) if index % 50 else None,
                additions=daily_count * 100,
                deletions=daily_count * 20,
                changed_files=3,
            )
            for index in range(pull_requests)
        ),
        issues=issues,
        closed_issues=issues // 2,
        languages=tuple(RENDERER.LanguageShare(name, share) for name, share in languages),
        repositories=tuple(
            RENDERER.Repository(SAMPLE_TODAY - timedelta(days=index * 10), "Swift" if index % 2 else None)
            for index in range(repository_count)
        ),
        outside_commit_times=tuple(datetime(2025, 11, 1, 21) for _ in range(outside_commits)),
        release_count=releases,
        releases=tuple(
            RENDERER.Release(f"R{index % 9}", today - timedelta(days=1 + index * 5)) for index in range(releases)
        ),
        workflow_runs=RENDERER.WorkflowRuns(*workflow_runs),
    )


@lru_cache(maxsize=1)
def _render_saved_stack() -> dict[str, str]:
    """技術の画像は統計によって変わらないので，1回だけ描く．"""
    return STACK_RENDERER.render_stack(STACK_RENDERER.load_stack())


def _render(stats, age: int = 20, school: str = "3") -> dict[str, str]:
    cards = dict(RENDERER.render_all(stats, RENDERER.ProfileState(age=age, school=school)))
    return {**cards, **_render_saved_stack()}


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
        self.assertEqual(first.pr_title(), "chore: update profile (20yo → 21yo)")
        self.assertIn(
            'alt="HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, 3rd year, age 21.',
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
        self.assertEqual(april_updated.pr_title(), "chore: update profile (B3 → B4)")
        self.assertIn(
            'alt="HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, 4th year, age 21.',
            april_updated.content,
        )
        self.assertIn(
            "<!-- profile-anniversaries: age=21; school=4; school-year=2027 -->",
            april_updated.content,
        )

    def test_graduation_after_b4_switches_to_graduated(self) -> None:
        b4_readme = BASE_README.replace("3rd year, age 20", "4th year, age 22").replace(
            "age=20; school=3; school-year=2026",
            "age=22; school=4; school-year=2027",
        )
        graduated = UPDATER.update_readme_content(
            b4_readme,
            today=date(2028, 4, 1),
            mode="both",
        )
        self.assertEqual(graduated.next_school, "graduated")
        self.assertEqual(graduated.pr_title(), "chore: update profile (B4 → Graduated)")
        self.assertIn(
            'alt="HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, Graduated, age 22.',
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
            'alt="HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, Graduated, age 23.',
            next_bday.content,
        )

    def test_mismatch_between_visible_and_state_raises(self) -> None:
        broken = BASE_README.replace("age 20.", "age 21.")
        with self.assertRaises(SystemExit):
            UPDATER.update_readme_content(broken, today=date(2027, 1, 1))

    def test_selective_mode_updates_only_requested_target(self) -> None:
        age_only = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 4, 1),
            mode="age",
        )
        self.assertIn("3rd year, age 21", age_only.content)
        self.assertIn("age=21; school=3; school-year=2026", age_only.content)

        school_only = UPDATER.update_readme_content(
            BASE_README,
            today=date(2027, 4, 1),
            mode="school",
        )
        self.assertIn("4th year, age 20", school_only.content)
        self.assertIn("age=20; school=4; school-year=2027", school_only.content)

    def test_repository_readme_matches_patterns(self) -> None:
        readme = (SCRIPT_DIR.parents[1] / "README.md").read_text(encoding="utf-8")
        state = RENDERER.read_profile_state(readme)
        result = UPDATER.update_readme_content(readme, today=date(2027, 1, 1), mode="age")
        self.assertGreaterEqual(result.next_age, 21)
        self.assertIn(RENDERER.describe_profile(state), readme)

    def test_all_svgs_are_valid_and_keep_profile_rules(self) -> None:
        for name, svg in _render(_make_stats()).items():
            with self.subTest(name=name):
                self.assertTrue(ET.fromstring(svg).tag.endswith("svg"))
                self.assertNotIn("Ryuto", svg)
                self.assertNotIn("2006", svg)
                self.assertNotIn("feGaussianBlur", svg)
                # 動くのは，名前の形になる草だけ
                self.assertEqual("@keyframes" in svg, name.startswith("name-graph-"))
                self.assertNotIn("<text", svg)

    def test_every_reference_in_svg_is_defined(self) -> None:
        for name, svg in _render(_make_stats()).items():
            with self.subTest(name=name):
                used = set(re.findall(r"url\(#(\w+)\)", svg))
                defined = set(re.findall(r'id="(\w+)"', svg))
                self.assertEqual(used, defined)

    def test_readme_images_are_the_rendered_files(self) -> None:
        readme = (SCRIPT_DIR.parents[1] / "README.md").read_text(encoding="utf-8")
        referenced = set(re.findall(r"assets/([\w-]+\.svg)", readme))
        self.assertEqual(referenced, set(_render(_make_stats())))

    def test_visible_text_is_english_only(self) -> None:
        readme = (SCRIPT_DIR.parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertTrue(readme.isascii())
        for school in ("1", "2", "3", "4", "graduated"):
            for name, svg in _render(_make_stats(), school=school).items():
                with self.subTest(name=name, school=school):
                    self.assertTrue(svg.isascii())

    def test_hero_title_follows_profile_state(self) -> None:
        stats = _make_stats()
        self.assertIn(
            "HR0101, iOS &amp; macOS developer, Chiba Institute of Technology, 3rd year, age 20",
            _render(stats)["planet-light.svg"],
        )
        graduated = _render(stats, 22, "graduated")["planet-light.svg"]
        self.assertIn("Chiba Institute of Technology, Graduated, age 22", graduated)

    def test_titles_show_numbers(self) -> None:
        svgs = _render(_make_stats())
        self.assertIn("Contributions 1,701, Active days 243, Longest streak 2, Best day 7", svgs["planet-light.svg"])
        self.assertIn(
            "Swift 57.7%, TypeScript 14.5%, Python 14.3%, JavaScript 5.1%, Other 8.4%", svgs["languages-light.svg"]
        )
        self.assertIn("PRs 600, Merged 588, Open 6, Closed 6", svgs["pull-requests-light.svg"])
        self.assertIn("Additions 411,600, Deletions 82,320, Changed files 1,764", svgs["code-changes-light.svg"])
        self.assertIn("Commits 1,676, Own repos 1,600, Other repos 76, Peak 1:00", svgs["commits-light.svg"])
        self.assertIn("Releases 51, Repos 9, Latest Dec 23", svgs["releases-light.svg"])
        self.assertIn("Issues 310, Closed 155, Open 155", svgs["issues-light.svg"])
        self.assertIn("Repos 64, Swift 32, Other 32", svgs["repositories-light.svg"])
        self.assertIn("Last 30 days 140, Peak day 7, Per day 5", svgs["trend-light.svg"])
        self.assertIn("Actions runs 1,786, Success rate 90.6%, Failed 154", svgs["workflow-runs-light.svg"])
        self.assertIn("Current streak 2, Longest streak 2", svgs["streak-light.svg"])

    def test_current_streak_waits_for_today(self) -> None:
        def streak(*counts: int) -> int:
            return RENDERER.find_current_streak(tuple(RENDERER.DayActivity(SAMPLE_TODAY, count) for count in counts))

        self.assertEqual([streak(), streak(0), streak(0, 3, 2), streak(5, 0, 1, 0), streak(4, 0, 0)], [0, 0, 2, 1, 0])

    def test_grass_spells_the_name_without_losing_a_day(self) -> None:
        letters = set(RENDERER._list_letter_slots())
        # 活動した日が，文字のマスより少ないとき，ほぼ同じとき，多いとき
        for active in (0, 40, len(letters), 365):
            with self.subTest(active=active):
                days = tuple(
                    RENDERER.DayActivity(SAMPLE_TODAY - timedelta(days=offset), int(offset < active))
                    for offset in range(364, -1, -1)
                )
                cells = RENDERER._place_days(days)
                moves, chosen = RENDERER.plan_name_moves(cells)
                self.assertEqual(moves.keys(), cells.keys())
                self.assertEqual(set(moves.values()), cells.keys())
                self.assertEqual({moves[slot] for slot in chosen}, letters)
                self.assertGreaterEqual(sum(cells[slot] for slot in chosen), min(active, len(letters)))

    def test_grass_stays_when_the_year_is_too_short(self) -> None:
        cells = RENDERER._place_days((RENDERER.DayActivity(SAMPLE_TODAY, 3),))
        self.assertEqual(RENDERER.plan_name_moves(cells), ({slot: slot for slot in cells}, set()))

    def test_workflow_runs_are_summed_by_result(self) -> None:
        counts = {
            ("app", None): 10,
            ("app", "success"): 7,
            ("app", "failure"): 2,
            ("site", None): 4,
            ("site", "success"): 4,
            ("site", "failure"): 0,
            ("empty", None): 0,
        }

        def send(req) -> dict[str, int]:
            url = STATS_UPDATER.urllib.parse.urlparse(req.full_url)
            status = STATS_UPDATER.urllib.parse.parse_qs(url.query).get("status", [None])[0]
            return {"total_count": counts[url.path.split("/")[3], status]}

        with mock.patch.object(STATS_UPDATER, "_send", side_effect=send):
            runs = STATS_UPDATER.fetch_workflow_runs("HR0101", ["app", "site", "empty"], "token")
        self.assertEqual((runs.total, runs.succeeded, runs.failed), (14, 11, 2))
        denied = urllib.error.HTTPError("https://example.com", 403, "Forbidden", {}, mock.MagicMock())
        denied.read = lambda: b"denied"
        with (
            mock.patch.object(STATS_UPDATER.urllib.request, "urlopen", side_effect=denied),
            self.assertRaises(SystemExit),
        ):
            STATS_UPDATER.fetch_workflow_runs("HR0101", ["app"], "token")

    def test_readme_tool_images_are_collected(self) -> None:
        readme = (SCRIPT_DIR.parents[1] / "README.md").read_text(encoding="utf-8")
        referenced = set(re.findall(r"assets/tools/([\w-]+\.\w+)", readme))
        self.assertEqual(referenced, set(TOOL_COLLECTOR.TOOL_IMAGES))

    def test_broken_tool_images_keep_the_previous_ones(self) -> None:
        good = '<svg xmlns="http://www.w3.org/2000/svg"><text>HR0101</text></svg>'
        with tempfile.TemporaryDirectory() as temporary:
            drafts, output = Path(temporary) / "drafts", Path(temporary) / "tools"
            drafts.mkdir()
            output.mkdir()
            for name, content in (("trophies-light.svg", good), ("trophies-dark.svg", "<svg")):
                (drafts / name).write_text(content, encoding="utf-8")
                (output / name).write_text("previous", encoding="utf-8")
            with contextlib.redirect_stdout(io.StringIO()):
                skipped = TOOL_COLLECTOR.collect_images(drafts, output)
            self.assertEqual(skipped, ["trophies-dark.svg"])
            self.assertEqual((output / "trophies-light.svg").read_text(encoding="utf-8"), good)
            self.assertEqual((output / "trophies-dark.svg").read_text(encoding="utf-8"), "previous")

    def test_months_end_with_current_month_and_cover_a_year(self) -> None:
        months = RENDERER.list_recent_months(date(2027, 2, 3))
        self.assertEqual((months[0], months[-1], len(months)), ((2026, 3), (2027, 2), 12))
        self.assertEqual(RENDERER.list_recent_months(date(2026, 12, 24))[0], (2026, 1))

    def test_every_month_can_be_the_latest_release(self) -> None:
        for month in range(1, 13):
            with self.subTest(month=month):
                name = RENDERER.MONTH_NAMES[month - 1]
                svg = _render(_make_stats(today=date(2027, month, 16)))["releases-light.svg"]
                self.assertIn(f"Latest {name} 15", svg)

    def test_outside_commits_follow_pages_and_retry_incomplete_results(self) -> None:
        item = {"commit": {"author": {"date": "2025-11-01T16:30:00Z"}}}
        full = {"incomplete_results": False, "items": [item] * STATS_UPDATER.SEARCH_PAGE_SIZE}
        partial = {"incomplete_results": True, "items": []}
        last = {"incomplete_results": False, "items": [item]}
        with (
            mock.patch.object(STATS_UPDATER, "_send", side_effect=[full, partial, last]) as send,
            mock.patch.object(STATS_UPDATER.time, "sleep"),
        ):
            times = STATS_UPDATER.fetch_outside_commit_times("HR0101", "token")
        self.assertEqual(send.call_count, 3)
        self.assertEqual(len(times), STATS_UPDATER.SEARCH_PAGE_SIZE + 1)
        self.assertEqual((times[0].day, times[0].hour), (2, 1))
        with (
            mock.patch.object(STATS_UPDATER, "_send", return_value=partial),
            mock.patch.object(STATS_UPDATER.time, "sleep"),
            self.assertRaises(SystemExit),
        ):
            STATS_UPDATER.fetch_outside_commit_times("HR0101", "token")

    def test_only_public_pull_requests_are_counted(self) -> None:
        node = {"state": "MERGED", "mergedAt": "2026-12-23T16:00:00Z", "additions": 5, "deletions": 2, "changedFiles": 1}
        parsed = STATS_UPDATER.parse_pull_requests(
            [{**node, "repository": {"isPrivate": private}} for private in (False, True)]
        )
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0].merged_on, date(2026, 12, 24))

    def test_commit_times_follow_every_page(self) -> None:
        def history(day: str, cursor: str | None) -> dict:
            page = {"hasNextPage": cursor is not None, "endCursor": cursor}
            return {"target": {"history": {"pageInfo": page, "nodes": [{"authoredDate": f"{day}T16:30:00Z"}]}}}

        repository = {"id": "R1", "defaultBranchRef": history("2026-12-01", "next")}
        second_page = {"node": {"defaultBranchRef": history("2026-12-02", None)}}
        with mock.patch.object(STATS_UPDATER, "_graphql_request", return_value=second_page) as request:
            times = STATS_UPDATER.fetch_commit_times(repository, "U1", "token")
        request.assert_called_once()
        self.assertEqual([(moment.day, moment.hour) for moment in times], [(2, 1), (3, 1)])
        self.assertEqual(STATS_UPDATER.fetch_commit_times({"id": "R2", "defaultBranchRef": None}, "U1", "token"), [])

    def test_temporary_server_errors_are_retried(self) -> None:
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = b'{"data": {}}'
        failure = urllib.error.HTTPError("https://example.com", 502, "Bad Gateway", {}, None)
        with (
            mock.patch.object(STATS_UPDATER.urllib.request, "urlopen", side_effect=[failure, response]) as urlopen,
            mock.patch.object(STATS_UPDATER.time, "sleep"),
        ):
            self.assertEqual(STATS_UPDATER._graphql_request("query", {}, "token"), {})
        self.assertEqual(urlopen.call_count, 2)

    def test_long_numbers_shrink_to_fit(self) -> None:
        style = RENDERER._shrink_to_fit("1,234,567", RENDERER.HERO_TOTAL, 350)
        self.assertLess(style.size, RENDERER.HERO_TOTAL.size)
        self.assertLessEqual(RENDERER._text_width(style.font, "1,234,567", style.size), 350.01)
        self.assertEqual(RENDERER._shrink_to_fit("12", RENDERER.HERO_TOTAL, 350), RENDERER.HERO_TOTAL)

    def test_dots_stay_inside_images_when_counts_grow(self) -> None:
        busy = _make_stats(
            daily_count=900,
            commits=30000,
            outside_commits=4000,
            pull_requests=5432,
            issues=54321,
            repository_count=700,
            releases=3000,
            workflow_runs=(98765, 87654, 1234),
        )
        for name, svg in _render(busy).items():
            _, _, width, height = map(float, re.search(r'viewBox="([^"]+)"', svg)[1].split())
            with self.subTest(name=name):
                for x, y in re.findall(r"M(-?[\d.]+) (-?[\d.]+)h\.01", svg):
                    self.assertTrue(0 <= float(x) <= width and 0 <= float(y) <= height, (x, y))

    def test_empty_account_still_renders(self) -> None:
        empty = _make_stats(
            daily_count=0,
            commits=0,
            outside_commits=0,
            pull_requests=0,
            issues=0,
            repository_count=0,
            releases=0,
            workflow_runs=(0, 0, 0),
            languages=(),
        )
        for svg in _render(empty).values():
            ET.fromstring(svg)

    def test_unknown_character_is_reported(self) -> None:
        with self.assertRaisesRegex(ValueError, "鬱"):
            RENDERER._text("鬱", RENDERER.TILE_LABEL, "#000000")

    def test_language_aggregation_is_ranked_and_sums_to_100(self) -> None:
        shares = STATS_UPDATER.aggregate_languages({"Python": 148, "Swift": 557, "CSS": 0, "C++": 25})
        self.assertEqual([share.name for share in shares], ["Swift", "Python", "C++"])
        self.assertAlmostEqual(sum(share.percentage for share in shares), 100.0)
        self.assertEqual(STATS_UPDATER.aggregate_languages({}), ())

    def test_shown_languages_add_up_to_100(self) -> None:
        palette = RENDERER.PALETTES["light"]
        for languages in (
            (("Swift", 100.0),),
            (("Swift", 40.0), ("Python", 30.0), ("CSS", 20.0), ("C", 10.0)),
            (("Swift", 33.34), ("Python", 22.22), ("CSS", 22.22), ("C", 11.11), ("C++", 11.11)),
        ):
            with self.subTest(languages=languages):
                metrics = RENDERER.summarize_languages(_make_stats(languages=languages), palette)
                self.assertAlmostEqual(sum(float(metric.number.rstrip("%")) for metric in metrics), 100.0)
                self.assertEqual(metrics[-1].label == "Other", len(languages) > RENDERER.TOP_LANGUAGES)

    def test_language_columns_never_overlap(self) -> None:
        for names in (("Swift",), ("Swift", "TypeScript", "Python", "JavaScript", "Other"), ("Jupyter Notebook",) * 5):
            with self.subTest(names=names):
                columns = RENDERER._spread_columns(tuple(RENDERER.Metric("57.7%", name) for name in names))
                self.assertLessEqual(columns[-1][0], RENDERER.HERO_WIDTH)
                for (left, width), (next_left, _) in zip(columns, columns[1:]):
                    self.assertLess(left + width, next_left)

    def test_stack_shows_the_five_most_used_in_each_category(self) -> None:
        stack = {
            "Apple": {"SwiftUI": 34, "Combine": 9, "AppKit": 8, "UIKit": 7, "Vision": 6, "MusicKit": 5},
            "Web": {"React": 10},
            "Backend & data": {},
            "Test & CI": {"XCTest": 1},
        }
        names = [word.name for word in STACK_RENDERER._select_words(stack)]
        self.assertEqual(names, ["SwiftUI", "React", "Combine", "AppKit", "UIKit", "Vision", "XCTest"])
        svg = STACK_RENDERER.render_stack(stack)["stack-dark.svg"]
        self.assertIn("<title>Apple: SwiftUI, Combine, AppKit, UIKit, Vision. Web: React. Test &amp; CI: XCTest</title>", svg)

    def test_stack_rows_keep_every_word_and_fit_the_width(self) -> None:
        empty = {"Apple": {}, "Web": {}, "Backend & data": {}, "Test & CI": {}}
        one = {**empty, "Web": {"Vite": 1}}
        long_names = {**empty, "Web": {f"A very long technology name {index}": 9 - index for index in range(5)}}
        for stack in (STACK_RENDERER.load_stack(), empty, one, long_names):
            words = STACK_RENDERER._select_words(stack)
            rows = STACK_RENDERER._break_rows(words)
            self.assertEqual(tuple(word for row in rows for word in row), words)
            for row in rows:
                size = STACK_RENDERER._fit_size(row)
                width = sum(RENDERER._text_width("black", word.name, size) for word in row)
                gaps = STACK_RENDERER.WORD_GAP * size * (len(row) - 1)
                self.assertLessEqual(width + gaps, RENDERER.HERO_WIDTH + 0.01)
            for svg in STACK_RENDERER.render_stack(stack).values():
                ET.fromstring(svg)

    def test_stack_legend_fits_the_width(self) -> None:
        names = list(STACK_RENDERER.load_stack())
        labels = sum(RENDERER._text_width("medium", name, STACK_RENDERER.LEGEND_SIZE) for name in names)
        swatches = (STACK_RENDERER.LEGEND_SWATCH + STACK_RENDERER.LEGEND_SWATCH_GAP) * len(names)
        gaps = STACK_RENDERER.LEGEND_ITEM_GAP * (len(names) - 1)
        self.assertLessEqual(labels + swatches + gaps, RENDERER.HERO_WIDTH)

    def test_technologies_are_counted_once_per_repository(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app, site, copied = (Path(tmp) / name for name in ("app", "site", "copied"))
            (app / ".github/workflows").mkdir(parents=True)
            (app / ".github/workflows/test.yml").write_text("on: push")
            (app / "A.swift").write_text("import SwiftUI\n@preconcurrency import Combine\n// import AppKit\n")
            (app / "B.swift").write_text("import SwiftUI\n")
            (app / "Real.swift").write_text("import Testing\n@Test func addsNumbers() {}\n")
            (app / "Template.swift").write_text("import XCTest\nfunc testExample() {}\nfunc testLaunch() {}\n")
            site.mkdir()
            (site / "package.json").write_text('{"dependencies": {"react": "19"}, "devDependencies": {"vite": "7"}}')
            (site / "api.py").write_text("from fastapi import FastAPI\n")
            (site / "compose.yaml").write_text("services: {}")
            (copied / "node_modules/x").mkdir(parents=True)
            (copied / "node_modules/x/package.json").write_text('{"dependencies": {"react": "19"}}')
            (copied / "package.json").write_text("broken")
            counts = STACK_COUNTER.count_technologies(
                [STACK_COUNTER.inspect_repository(root) for root in (app, site, copied)]
            )
        self.assertEqual(counts["Apple"], {"SwiftUI": 1, "Combine": 1})
        self.assertEqual(counts["Web"], {"React": 1, "Vite": 1})
        self.assertEqual(counts["Backend & data"], {"Docker": 1, "FastAPI": 1})
        self.assertEqual(counts["Test & CI"], {"GitHub Actions": 1, "Swift Testing": 1})

    def test_failed_download_stops_the_count(self) -> None:
        failure = STACK_COUNTER.subprocess.CalledProcessError(128, "git", stderr="not found")
        with (
            mock.patch.object(STACK_COUNTER.subprocess, "run", side_effect=failure),
            self.assertRaisesRegex(SystemExit, "sample"),
        ):
            STACK_COUNTER.clone_repository("HR0101", "sample", Path("unused"))

    def test_half_width_images_come_in_pairs(self) -> None:
        readme = (SCRIPT_DIR.parents[1] / "README.md").read_text(encoding="utf-8")
        self.assertEqual(readme.count('width="416"') % 2, 0)

    def test_unsafe_or_failed_svgs_are_rejected(self) -> None:
        for body in (
            "<script>1</script>",
            "<text>Something went wrong!</text>",
            '<image href="https://example.com/a.png"/>',
        ):
            with self.subTest(body=body), self.assertRaises(ValueError):
                TOOL_COLLECTOR.check_svg(f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>')

    def test_missing_state_marker_is_reported(self) -> None:
        with self.assertRaises(ValueError):
            RENDERER.read_profile_state("目印のないREADME")

    def test_github_output_writer_and_file_generation(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            state = RENDERER.ProfileState(age=21, school="4")
            paths = RENDERER.write_planet_cards(_make_stats(), state, tmp_dir)
            self.assertEqual(len(paths), 28)
            self.assertTrue(all(path.exists() for path in paths))

            output_file = tmp_dir / "github_output.txt"
            UPDATER._write_github_output(
                output_file,
                changed=True,
                pr_title="chore: update profile (B3 → B4)",
                summary_markdown="- **Academic Year**: `B3` → `B4`",
            )
            text = output_file.read_text(encoding="utf-8")
            self.assertIn("changed=true", text)
            self.assertIn("pr_title=chore: update profile (B3 → B4)", text)


if __name__ == "__main__":
    unittest.main()
