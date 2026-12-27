#!/usr/bin/env python3
"""promptfoo の結果から、シナリオ × 言語の正誤の表と、条文の取り違えの表を Markdown で出す（投稿の本文は出さない）。

    python error_matrix.py output/baseline_lite.json
    python error_matrix.py output/baseline_lite.json --split-file splits/pjt04_split.json --split dev

記号: ○ 正解 ／ 取 取りこぼし ／ 誤 誤検知 ／ ! 判定の失敗。
--repeat の結果なら、回によって判定が違ったマスに * を付ける（判定の揺れ）。
"""
from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

from summarize import MAIN_LANGS, load_runs

COLS = MAIN_LANGS + ["mixed"]


def mark(rec: dict) -> str:
    v, o = rec["vars"], rec["out"]
    if o.get("error"):
        return "!"
    exp, got = bool(v["expected_is_violation"]), bool(o.get("is_violation"))
    if exp == got:
        return "○"
    return "取" if exp else "誤"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("results", nargs="+", type=Path)
    ap.add_argument("--split-file", type=Path)
    ap.add_argument("--split", choices=["dev", "test"])
    ap.add_argument("--all", action="store_true", help="全言語で正解したシナリオも出す")
    a = ap.parse_args()

    runs = load_runs(a.results)
    if a.split_file and a.split:
        keep = set(json.loads(a.split_file.read_text(encoding="utf-8"))[a.split])
        runs = [{k: v for k, v in r.items() if v["vars"]["scenario_id"] in keep} for r in runs]
    first = runs[0]

    cells: dict[str, dict[str, str]] = defaultdict(dict)
    meta: dict[str, tuple] = {}
    for pid, rec in first.items():
        v = rec["vars"]
        sc = v["scenario_id"]
        lang = v["language"] if v["language"] in MAIN_LANGS else "mixed"
        marks = {mark(r[pid]) for r in runs if pid in r}
        cells[sc][lang] = mark(rec) + ("*" if len(marks) > 1 else "")
        meta[sc] = ("違反" if v["expected_is_violation"] else "違反なし", v.get("category", ""), v.get("degree", ""))

    def n_wrong(sc: str) -> int:
        return sum(1 for c in cells[sc].values() if not c.startswith("○"))

    print(f"## シナリオ × 言語の正誤（{len(runs)} 回分。マスは 1 回目、* は回によって違った）")
    print()
    print("| シナリオ | 正解 | 種類 | 難しさ | " + " | ".join(COLS) + " | 誤り |")
    print("|---|---|---|---|" + "---|" * len(COLS) + "--:|")
    for sc in sorted(cells, key=lambda s: (-n_wrong(s), s)):
        if not a.all and n_wrong(sc) == 0 and not any("*" in c for c in cells[sc].values()):
            continue
        exp, cat, deg = meta[sc]
        row = [cells[sc].get(c, "") for c in COLS]
        print(f"| {sc} | {exp} | {cat} | {deg} | " + " | ".join(row) + f" | {n_wrong(sc)} |")

    per_lang = Counter()
    for sc in cells:
        for lang, c in cells[sc].items():
            if not c.startswith("○"):
                per_lang[(lang, c[0])] += 1
    print()
    print("## 言語ごとの誤りの数（1 回目）")
    print()
    print("| 言語 | 取りこぼし | 誤検知 | 判定の失敗 |")
    print("|---|--:|--:|--:|")
    for lang in COLS:
        print(f"| {lang} | {per_lang[(lang, '取')]} | {per_lang[(lang, '誤')]} | {per_lang[(lang, '!')]} |")

    conf = Counter()
    for rec in first.values():
        v, o = rec["vars"], rec["out"]
        if not o.get("error") and v["expected_is_violation"] and o.get("is_violation") \
                and o.get("article_id") != v.get("expected_article"):
            conf[(v.get("expected_article") or "—", o.get("article_id") or "—")] += 1
    print()
    print("## 条文の取り違え（正しく警告した投稿のうち、条文が正解と違ったもの。1 回目）")
    print()
    print("| 正解の条文 | 付けた条文 | 件数 |")
    print("|---|---|--:|")
    for (exp, got), n in conf.most_common():
        print(f"| {exp} | {got} | {n} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
