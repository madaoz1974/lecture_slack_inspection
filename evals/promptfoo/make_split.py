#!/usr/bin/env python3
"""評価データを、シナリオ（scenario_id）単位で dev（改善の試行）と test（最後の確認）に分ける。

同じシナリオの対訳が両方に入らないようにする。警告すべきか（W/S）と難しさ（degree）で層に分け、
各層の中で乱数（種を固定）で振り分ける。言語混在（X〜）は件数が少ないので全部 test に入れる。
出力は ID の一覧だけ（本文を含まない）なので、リポジトリに置いてよい。

    python make_split.py datasets/eval_posts.csv            # → splits/pjt04_split.json
"""
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path

from load_dataset import _bool, read_rows

HERE = Path(__file__).resolve().parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dataset", type=Path)
    ap.add_argument("--dev-ratio", type=float, default=0.6)
    ap.add_argument("--seed", type=int, default=20261124)
    ap.add_argument("--output", type=Path, default=HERE / "splits" / "pjt04_split.json")
    a = ap.parse_args()

    first: dict[str, dict] = {}
    for r in read_rows(a.dataset):
        first.setdefault(r["scenario_id"], r)

    strata: dict[tuple[bool, str], list[str]] = defaultdict(list)
    mixed: list[str] = []
    for sc, r in first.items():
        if sc.startswith("X"):
            mixed.append(sc)
        else:
            strata[(_bool(r["is_violation"]), r.get("degree", ""))].append(sc)

    rng = random.Random(a.seed)
    dev: list[str] = []
    test: list[str] = []
    for key in sorted(strata):
        scs = sorted(strata[key])
        rng.shuffle(scs)
        k = round(len(scs) * a.dev_ratio)
        dev += scs[:k]
        test += scs[k:]
    test += mixed

    out = {"seed": a.seed, "dev_ratio": a.dev_ratio, "dev": sorted(dev), "test": sorted(test)}
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    w = lambda ids: sum(1 for s in ids if _bool(first[s]["is_violation"]))  # noqa: E731
    print(f"dev {len(dev)} シナリオ（警告すべき {w(dev)}）／ test {len(test)} シナリオ（警告すべき {w(test)}）→ {a.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
