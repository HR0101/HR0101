#!/usr/bin/env bash
# 外部ツールで画像を描き，下書きとして DRAFT_DIR に集める．
# 使い方: draw-tool-images.sh TOOLS_DIR DRAFT_DIR
# 1つのツールが失敗しても，ほかの画像は描き続ける．足りない画像は，前回のものがそのまま残る．
set -uo pipefail

if [ "$#" -ne 2 ]; then
  echo "使い方: $0 TOOLS_DIR DRAFT_DIR" >&2
  exit 2
fi
: "${GITHUB_TOKEN:?GITHUB_TOKEN が必要です}"

readonly LOGIN="${GITHUB_USERNAME:-HR0101}"
readonly TOOL_TIMEOUT_SECONDS=240

mkdir -p "$2"
tools="$(cd "$1" && pwd)"
drafts="$(cd "$2" && pwd)"
work_dir="$(mktemp -d)"
trap 'rm -rf "$work_dir"' EXIT

draw_trophies_theme() {
  GITHUB_TOKEN1="$GITHUB_TOKEN" deno run --allow-net --allow-env --allow-read --allow-write \
    "$tools/trophy/render_svg.ts" "$LOGIN" "$drafts/trophies-$1.svg" "$2"
}

draw_trophies() {
  draw_trophies_theme light flat && draw_trophies_theme dark algolia
}

run_tool() {
  # タイムアウトはワークフロー側にもあるが，1つのツールで全体を止めないようにする
  local name="$1" pid watcher
  "draw_$name" >"$work_dir/$name.log" 2>&1 &
  pid=$!
  (sleep "$TOOL_TIMEOUT_SECONDS" && kill "$pid") >/dev/null 2>&1 &
  watcher=$!
  if wait "$pid"; then
    echo "描けました: $name"
  else
    echo "::warning::$name の画像を描けませんでした．前回の画像を残します"
    tail -n 15 "$work_dir/$name.log" >&2
  fi
  kill "$watcher" 2>/dev/null
}

for tool in trophies; do
  run_tool "$tool" &
done
wait
