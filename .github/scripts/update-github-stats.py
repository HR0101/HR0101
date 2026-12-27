#!/usr/bin/env python3
"""GitHubの公開データを取得し，惑星のSVGを描き直す．"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from render_planet_cards import (
    DayActivity,
    GitHubStats,
    LanguageShare,
    ProfileState,
    PullRequest,
    Release,
    Repository,
    WorkflowRuns,
    read_profile_state,
    write_planet_cards,
)
from render_stack_words import load_stack, write_stack_cards

GRAPHQL_URL = "https://api.github.com/graphql"
COMMIT_SEARCH_URL = "https://api.github.com/search/commits"
REPOSITORY_URL = "https://api.github.com/repos"
# 多すぎる同時接続はGitHubに止められるので，控えめにする
WORKFLOW_RUN_WORKERS = 6
SEARCH_PAGE_SIZE = 100
# 検索で取れるのは1000件まで
SEARCH_MAX_PAGES = 10
REQUEST_TIMEOUT_SECONDS = 30

MAX_ATTEMPTS = 4
RETRY_WAIT_SECONDS = 5
RETRYABLE_STATUS_CODES = frozenset({502, 503, 504})
JST = timezone(timedelta(hours=9))

# 公開リポジトリの分だけを数える．手元のトークンとActionsのトークンで件数がずれないようにするため
OVERVIEW_QUERY = """
query($login: String!, $issues: String!, $closedIssues: String!) {
  user(login: $login) {
    id
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
  }
  issues: search(query: $issues, type: ISSUE) {
    issueCount
  }
  closedIssues: search(query: $closedIssues, type: ISSUE) {
    issueCount
  }
}
"""

# 変更行数の集計は重いので，1回に取る件数を抑える
PULL_REQUESTS_QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    pullRequests(first: 50, after: $cursor, orderBy: {field: CREATED_AT, direction: ASC}) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        state
        mergedAt
        additions
        deletions
        changedFiles
        repository {
          isPrivate
        }
      }
    }
  }
}
"""

REPOSITORIES_QUERY = """
query($login: String!, $author: ID!, $cursor: String) {
  user(login: $login) {
    repositories(
      ownerAffiliations: OWNER
      isFork: false
      privacy: PUBLIC
      first: 25
      after: $cursor
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        id
        name
        createdAt
        primaryLanguage {
          name
        }
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
            }
          }
        }
        releases(first: 100, orderBy: {field: CREATED_AT, direction: DESC}) {
          totalCount
          nodes {
            publishedAt
          }
        }
        defaultBranchRef {
          target {
            ... on Commit {
              history(first: 100, author: {id: $author}) {
                pageInfo {
                  hasNextPage
                  endCursor
                }
                nodes {
                  authoredDate
                }
              }
            }
          }
        }
      }
    }
  }
}
"""

# 100件を超えるリポジトリの，続きのコミット
COMMITS_QUERY = """
query($repository: ID!, $author: ID!, $cursor: String) {
  node(id: $repository) {
    ... on Repository {
      defaultBranchRef {
        target {
          ... on Commit {
            history(first: 100, after: $cursor, author: {id: $author}) {
              pageInfo {
                hasNextPage
                endCursor
              }
              nodes {
                authoredDate
              }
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


def _send(req: urllib.request.Request) -> dict[str, object]:
    """リクエストを送る．GitHub側の一時的な失敗は，間を空けてやり直す．"""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urllib.request.urlopen(req, timeout=REQUEST_TIMEOUT_SECONDS) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code not in RETRYABLE_STATUS_CODES or attempt == MAX_ATTEMPTS:
                detail = exc.read().decode("utf-8", errors="replace")
                raise SystemExit(f"GitHub API error ({exc.code}): {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            if attempt == MAX_ATTEMPTS:
                raise SystemExit(f"GitHub API に接続できません: {exc}") from exc
        time.sleep(RETRY_WAIT_SECONDS * attempt)
    raise AssertionError("ここには到達しない")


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
    body = _send(req)
    if body.get("errors"):
        raise SystemExit(f"GitHub GraphQL errors: {body['errors']}")
    return body["data"]


def aggregate_languages(byte_totals: dict[str, int]) -> tuple[LanguageShare, ...]:
    """言語ごとのバイト数を，多い順の割合（%）に直す．"""
    total_bytes = sum(size for size in byte_totals.values() if size > 0)
    ranked = sorted(
        ((name, size) for name, size in byte_totals.items() if size > 0),
        key=lambda item: (-item[1], item[0]),
    )
    return tuple(LanguageShare(name=name, percentage=size / total_bytes * 100) for name, size in ranked)


def fetch_user_nodes(
    connection: str,
    query: str,
    variables: dict[str, object],
    token: str,
) -> list[dict]:
    """user の下の一覧を，すべてのページから集める．"""
    nodes: list[dict] = []
    cursor: str | None = None
    while True:
        page = _graphql_request(query, {**variables, "cursor": cursor}, token)["user"][connection]
        nodes.extend(page["nodes"])
        if not page["pageInfo"]["hasNextPage"]:
            return nodes
        cursor = page["pageInfo"]["endCursor"]


def _parse_jst(timestamp: str) -> datetime:
    return datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(JST)


def fetch_commit_times(repository: dict, author_id: str, token: str) -> list[datetime]:
    """既定のブランチにある本人のコミットの時刻を，日本時間で集める．"""
    times: list[datetime] = []
    branch = repository["defaultBranchRef"]
    while branch:
        history = branch["target"]["history"]
        times.extend(_parse_jst(node["authoredDate"]) for node in history["nodes"])
        if not history["pageInfo"]["hasNextPage"]:
            break
        variables = {
            "repository": repository["id"],
            "author": author_id,
            "cursor": history["pageInfo"]["endCursor"],
        }
        branch = _graphql_request(COMMITS_QUERY, variables, token)["node"]["defaultBranchRef"]
    return times


def _search_commits(query: str, page: int, token: str) -> list[dict]:
    """コミットを検索する．GitHub側の都合で結果が欠けたときは，間を空けてやり直す．"""
    params = urllib.parse.urlencode({"q": query, "per_page": SEARCH_PAGE_SIZE, "page": page})
    for attempt in range(1, MAX_ATTEMPTS + 1):
        req = urllib.request.Request(
            f"{COMMIT_SEARCH_URL}?{params}",
            headers={
                "Authorization": f"Bearer {token}",
                "Accept": "application/vnd.github+json",
                "User-Agent": "HR0101-profile-stats",
            },
        )
        result = _send(req)
        if not result.get("incomplete_results"):
            return result["items"]
        time.sleep(RETRY_WAIT_SECONDS * attempt)
    raise SystemExit("GitHubのコミット検索が，途中までの結果しか返しません")


def _count_workflow_runs(username: str, repository: str, status: str | None, token: str) -> int:
    """1つのリポジトリで，指定した結果の実行回数を数える．status が None ならすべて数える．"""
    params = {"per_page": 1, **({"status": status} if status else {})}
    req = urllib.request.Request(
        f"{REPOSITORY_URL}/{username}/{repository}/actions/runs?{urllib.parse.urlencode(params)}",
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github+json",
            "User-Agent": "HR0101-profile-stats",
        },
    )
    return int(_send(req)["total_count"])


def fetch_workflow_runs(username: str, repositories: list[str], token: str) -> WorkflowRuns:
    """公開リポジトリのGitHub Actionsの実行回数を，結果ごとに合計する．"""

    def count(status: str | None, names: list[str]) -> list[int]:
        return list(pool.map(lambda name: _count_workflow_runs(username, name, status, token), names))

    with ThreadPoolExecutor(max_workers=WORKFLOW_RUN_WORKERS) as pool:
        totals = count(None, repositories)
        active = [name for name, total in zip(repositories, totals) if total > 0]
        return WorkflowRuns(
            total=sum(totals),
            succeeded=sum(count("success", active)),
            failed=sum(count("failure", active)),
        )


def fetch_outside_commit_times(username: str, token: str) -> tuple[datetime, ...]:
    """ほかの人の公開リポジトリにある，本人のコミットの時刻を日本時間で集める．"""
    query = f"author:{username} -user:{username} is:public"
    times: list[datetime] = []
    for page in range(1, SEARCH_MAX_PAGES + 1):
        items = _search_commits(query, page, token)
        times.extend(_parse_jst(item["commit"]["author"]["date"]) for item in items)
        if len(items) < SEARCH_PAGE_SIZE:
            break
    return tuple(times)


def parse_pull_requests(nodes: list[dict]) -> tuple[PullRequest, ...]:
    """公開リポジトリへのPRだけを取り出す．"""
    return tuple(
        PullRequest(
            is_open=node["state"] == "OPEN",
            merged_on=_parse_jst(node["mergedAt"]).date() if node["mergedAt"] else None,
            additions=int(node["additions"]),
            deletions=int(node["deletions"]),
            changed_files=int(node["changedFiles"]),
        )
        for node in nodes
        if not node["repository"]["isPrivate"]
    )


def count_language_bytes(nodes: list[dict]) -> dict[str, int]:
    """リポジトリ全体で，言語ごとのバイト数を合計する．"""
    totals: dict[str, int] = {}
    for node in nodes:
        for edge in node["languages"]["edges"]:
            name = edge["node"]["name"]
            totals[name] = totals.get(name, 0) + int(edge["size"])
    return totals


def fetch_github_stats(username: str, token: str) -> GitHubStats:
    """画像に必要な公開データをまとめて取得する．"""
    issues = f"author:{username} is:issue is:public"
    variables = {"login": username, "issues": issues, "closedIssues": f"{issues} is:closed"}
    overview = _graphql_request(OVERVIEW_QUERY, variables, token)
    user = overview["user"]
    if not user:
        raise SystemExit(f"GitHub user not found: {username}")

    calendar = user["contributionsCollection"]["contributionCalendar"]
    login = {"login": username}
    pull_requests = fetch_user_nodes("pullRequests", PULL_REQUESTS_QUERY, login, token)
    repositories = fetch_user_nodes(
        "repositories", REPOSITORIES_QUERY, {**login, "author": user["id"]}, token
    )
    return GitHubStats(
        contributions=int(calendar["totalContributions"]),
        days=tuple(
            DayActivity(day=date.fromisoformat(day["date"]), count=int(day["contributionCount"]))
            for week in calendar["weeks"]
            for day in week["contributionDays"]
        ),
        commit_times=tuple(
            moment for node in repositories for moment in fetch_commit_times(node, user["id"], token)
        ),
        pull_requests=parse_pull_requests(pull_requests),
        issues=int(overview["issues"]["issueCount"]),
        closed_issues=int(overview["closedIssues"]["issueCount"]),
        release_count=sum(int(node["releases"]["totalCount"]) for node in repositories),
        releases=tuple(
            Release(repository_id=node["id"], published_on=_parse_jst(release["publishedAt"]).date())
            for node in repositories
            for release in node["releases"]["nodes"]
            if release["publishedAt"]
        ),
        outside_commit_times=fetch_outside_commit_times(username, token),
        languages=aggregate_languages(count_language_bytes(repositories)),
        repositories=tuple(
            Repository(
                created_on=date.fromisoformat(node["createdAt"][:10]),
                language=(node["primaryLanguage"] or {}).get("name"),
            )
            for node in repositories
        ),
        workflow_runs=fetch_workflow_runs(username, [node["name"] for node in repositories], token),
    )


def load_profile_state(readme_path: Path) -> ProfileState:
    """READMEから年齢と学年を読む．"""
    try:
        return read_profile_state(readme_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise SystemExit(f"{readme_path} から年齢と学年を読めません: {exc}") from exc


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--username", default=os.environ.get("GITHUB_USERNAME", "HR0101"))
    parser.add_argument("--readme", type=Path, default=Path("README.md"))
    parser.add_argument("--assets-dir", type=Path, default=Path("assets"))
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    state = load_profile_state(args.readme)
    stack = load_stack()
    stats = fetch_github_stats(args.username, _resolve_token())
    write_planet_cards(stats, state, args.assets_dir)
    write_stack_cards(stack, args.assets_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
