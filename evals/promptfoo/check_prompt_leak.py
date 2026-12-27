"""プロンプトに、評価データの投稿の本文が写っていないかを調べる（過学習・答えの漏れの防止）。

使い方（evals/promptfoo で）: python check_prompt_leak.py [--min-chars 16]
評価データの投稿と、連続 --min-chars 文字以上が一致するプロンプトの行を出す。見つかれば終了コード 1
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROMPTS = HERE.parent.parent / "lambda" / "app_inspect" / "services" / "data" / "prompts"
DATASETS = [HERE / "datasets" / "eval_posts.csv"]


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-chars", type=int, default=16)
    ap.add_argument("--extra", type=Path, nargs="*", default=[], help="ほかに調べるデータ（CSV、text 列）")
    a = ap.parse_args()
    n = a.min_chars

    grams: set[str] = set()
    for path in DATASETS + a.extra:
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            for row in csv.DictReader(f):
                t = norm(row.get("text", ""))
                grams.update(t[i:i + n] for i in range(max(0, len(t) - n + 1)))

    hits = 0
    for p in sorted(PROMPTS.glob("*.txt")):
        for no, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            t = norm(line)
            match = next((t[i:i + n] for i in range(max(0, len(t) - n + 1)) if t[i:i + n] in grams), None)
            if match:
                hits += 1
                print(f"{p.name}:{no}: 「{match}」が評価データと一致")
    print("一致なし" if not hits else f"{hits} 行が一致。投稿の言い回しを写していないか確かめ、一般的な表現に書き直す")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())
