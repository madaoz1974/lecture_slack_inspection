#!/usr/bin/env bash
# 改善の試行を 1 回分まわす: 判定するデータを作り直す → promptfoo で 3 回判定 → 集計を experiments/ に書く
# 使い方: ./run_trial.sh <番号 例: 001> <短い名前 例: multilingual> [dev|test|all] [プロバイダーのラベル]
# 例:     BEDROCK_VOTES=3 ./run_trial.sh 004 votes3 dev bedrock-lite
set -euo pipefail
cd "$(dirname "$0")"

num=${1:?番号を指定してください（例: 001）}
name=${2:?短い名前を指定してください（例: multilingual）}
split=${3:-dev}
provider=${4:-bedrock-lite}
case "$split" in dev|test|all) ;; *) echo "3 つ目は dev / test / all のどれか" >&2; exit 1 ;; esac

out="output/exp${num}_${name}_${split}.json"
rec_dir="../../docs/purchase_order/experiments"
rec="${rec_dir}/exp${num}_${name}_${split}"
mkdir -p "$rec_dir" output
split_args=()
[ "$split" = all ] || split_args=(--split-file splits/pjt04_split.json --split "$split")

PYTHON="${PROMPTFOO_PYTHON:-$PWD/../../.venv/bin/python}"
"$PYTHON" load_dataset.py datasets/eval_posts.csv ${split_args[@]+"${split_args[@]}"}

export PROMPTFOO_PYTHON="$PYTHON" PROMPTFOO_DISABLE_TELEMETRY=1
rc=0
npx promptfoo eval --filter-providers "$provider" --repeat 3 --no-cache -j "${CONCURRENCY:-2}" -o "$out" || rc=$?
# promptfoo は不合格（判定を間違えた投稿）が 1 件でもあると 100 で終わる。評価としては正常
if [ "$rc" -ne 0 ] && [ "$rc" -ne 100 ]; then exit "$rc"; fi

{
  echo "# EXP-${num} ${name}（${split}）"
  echo
  echo "- 日時: $(date '+%Y-%m-%d %H:%M')"
  echo "- コミット: $(git rev-parse --short HEAD)$(git diff --quiet HEAD -- ../../lambda ../promptfoo/harness.py || echo '（未コミットの変更あり）')"
  echo "- プロバイダー: ${provider}"
  echo "- 設定: $(env | grep '^BEDROCK_' | grep -v '_REGION=' | sort | tr '\n' ' ' || true)"
  echo
  "$PYTHON" summarize.py "$out" ${split_args[@]+"${split_args[@]}"} --csv "${rec}.csv"
} > "${rec}.md"

if [ "$split" = dev ]; then
  "$PYTHON" error_matrix.py "$out" "${split_args[@]}"
fi
echo "集計: ${rec}.md"
