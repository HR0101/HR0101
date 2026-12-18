#!/usr/bin/env python3
"""Fetch HR0101 GitHub GraphQL stats and regenerate Light/Dark Bento stats SVGs."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_stats_card import GitHubStats, LanguageShare, write_stats_cards

GRAPHQL_URL = "https://api.github.com/graphql"

OVERVIEW_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      totalCount
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            contributionCount
          }
        }
      }
    }
    pullRequests(states: MERGED) {
      totalCount
    }
  }
}
"""

REPOS_LANGUAGES_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    repositories(
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      first: 100
      after: $cursor
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def _resolve_token() -> str:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    try:
        out = subprocess.check_output(
            ["gh", "auth", "token"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        if out:
            return out
    except (OSError, subprocess.CalledProcessError):
        pass
    raise SystemExit("GITHUB_TOKEN (or authenticated gh CLI) is required to fetch GitHub stats.")


def _graphql_request(query: str, variables: dict[str, object], token: str) -> dict[str, object]:
    payload = json.dumps({"query": query, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "HR0101-profile-stats",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"GitHub GraphQL API error ({exc.code}): {detail}") from exc

    if body.get("errors"):
        raise SystemExit(f"GitHub GraphQL errors: {body['errors']}")
    return body["data"]


def aggregate_languages(
    byte_totals: dict[str, int],
    color_map: dict[str, str],
    *,
    top_n: int = 5,
) -> tuple[LanguageShare, ...]:
    """Return top N languages plus an aggregated 'Other' bucket summing to 100%."""
    total_bytes = sum(v for v in byte_totals.values() if v > 0)
    if total_bytes <= 0:
        return ()

    sorted_langs = sorted(
        ((name, size) for name, size in byte_totals.items() if size > 0),
        key=lambda item: (-item[1], item[0]),
    )
    top_items = sorted_langs[:top_n]
    other_bytes = sum(size for _, size in sorted_langs[top_n:])

    shares: list[LanguageShare] = [
        LanguageShare(
            name=name,
            color=color_map.get(name) or "#8e8e93",
            percentage=round((size / total_bytes) * 100.0, 1),
        )
        for name, size in top_items
    ]
    if other_bytes > 0:
        remainder = max(0.1, round(100.0 - sum(s.percentage for s in shares), 1))
        shares.append(LanguageShare(name="Other", color="#8e8e93", percentage=remainder))

    return tuple(shares)


def fetch_github_stats(username: str, token: str) -> GitHubStats:
    """Fetch live public stats and language breakdown for `username`."""
    overview = _graphql_request(OVERVIEW_QUERY, {"login": username}, token)["user"]
    if not overview:
        raise SystemExit(f"GitHub user not found: {username}")

    public_repos = int(overview["repositories"]["totalCount"])
    merged_prs = int(overview["pullRequests"]["totalCount"])
    calendar = overview["contributionsCollection"]["contributionCalendar"]
    contributions_last_year = int(calendar["totalContributions"])
    weekly_totals = tuple(
        sum(int(day["contributionCount"]) for day in week["contributionDays"])
        for week in calendar["weeks"][-48:]
    )

    byte_totals: dict[str, int] = {}
    color_map: dict[str, str] = {}
    cursor: str | None = None
    while True:
        page = _graphql_request(
            REPOS_LANGUAGES_QUERY,
            {"login": username, "cursor": cursor},
            token,
        )["user"]["repositories"]
        for repo in page["nodes"]:
            for edge in repo["languages"]["edges"]:
                name = edge["node"]["name"]
                byte_totals[name] = byte_totals.get(name, 0) + int(edge["size"])
                if edge["node"].get("color"):
                    color_map[name] = edge["node"]["color"]
        if not page["pageInfo"]["hasNextPage"]:
            break
        cursor = page["pageInfo"]["endCursor"]

    languages = aggregate_languages(byte_totals, color_map, top_n=5)
    return GitHubStats(
        username=username,
        contributions_last_year=contributions_last_year,
        merged_prs=merged_prs,
        public_repos=public_repos,
        weekly_contributions=weekly_totals,
        languages=languages,
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", "HR0101"))
    parser.add_argument("--assets-dir", type=Path, default=Path("assets"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    token = _resolve_token()
    stats = fetch_github_stats(args.username, token)
    write_stats_cards(stats, args.assets_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
