"""2 つの評価の結果を、3 回の平均で並べて比べ、改善の採用の基準を満たすかを示す。

使い方（evals/promptfoo で）:
    # ベースラインと試行を dev で比べる
    python compare_runs.py output/baseline_lite.json output/exp001_multilingual_dev.json \
        --split-file splits/pjt04_split.json --split dev
    # 比べる値だけを JSON に保存する（本文を含まないので commit できる。CI の比較に使う）
    python compare_runs.py output/baseline_lite.json --split-file splits/pjt04_split.json --split dev \
        --save-metrics ../../docs/purchase_order/experiments/metrics_baseline_lite_dev.json
    # 保存した値と比べる
    python compare_runs.py ../../docs/purchase_order/experiments/metrics_baseline_lite_dev.json output/new.json

    # CI: 悪くなっていないかだけを見る（改善は求めない）
    python compare_runs.py ../../docs/purchase_order/experiments/metrics_ci_smoke.json output/ci.json --regression

判定の失敗は取りこぼしに数える（安全側）。終了コード: 0 = 基準を満たす、1 = 満たさない
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from summarize import MAIN_LANGS, confusion, load_runs  # noqa: E402

TAIL = ["mixed", "全体"]


def ordered_keys(keys) -> list[str]:
    """主な 6 言語 → それ以外の言語 (自作データの言語など) → mixed → 全体 の順"""
    keys = set(keys)
    rest = sorted(k for k in keys if k not in MAIN_LANGS and k not in TAIL)
    return [k for k in MAIN_LANGS if k in keys] + rest + [k for k in TAIL if k in keys]


def _mean(xs) -> float:
    xs = list(xs)
    return round(statistics.mean(xs), 4) if xs else 0.0


def metrics_of(path: Path, keep: set[str] | None, split: str) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    if data.get("kind") == "metrics":
        return data
    runs = load_runs([path])
    if keep is not None:
        runs = [{k: v for k, v in r.items() if v["vars"]["scenario_id"] in keep} for r in runs]
    stats = [confusion(r) for r in runs]
    langs = {}
    for key in ordered_keys(k for st in stats for k in st):
        ss = [s[key] for s in stats if key in s]
        if not ss:
            continue
        pos = ss[0]["tp"] + ss[0]["fn"] + ss[0]["err_pos"]
        langs[key] = {
            "n": ss[0]["n"],
            "pos": pos,
            "fn": _mean(s["fn"] + s["err_pos"] for s in ss),
            "fp": _mean(s["fp"] for s in ss),
            "err": _mean(s["err"] for s in ss),
            "recall": _mean(s["tp"] / pos if pos else 0.0 for s in ss),
            "precision": _mean(s["tp"] / (s["tp"] + s["fp"]) if s["tp"] + s["fp"] else 0.0 for s in ss),
        }
    outs = [rec["out"] for r in runs for rec in r.values()]
    lat = sorted(o["latency_sec"] for o in outs if o.get("latency_sec") is not None)
    ids = set().union(*(r.keys() for r in runs)) if runs else set()
    stable = sum(
        1 for i in ids
        if len({(bool(r[i]["out"].get("is_violation")), bool(r[i]["out"].get("error"))) for r in runs if i in r}) == 1
    )
    return {
        "kind": "metrics",
        "source": path.name,
        "split": split,
        "runs": len(runs),
        "langs": langs,
        "cost_per_post": _mean(o.get("cost_usd") or 0.0 for o in outs),
        "latency_p95": lat[int(0.95 * (len(lat) - 1))] if lat else None,
        "stability": round(stable / len(ids), 4) if ids else None,
    }


def checks(base: dict, new: dict, max_cost: float, max_p95: float, min_stability: float,
           regression: bool = False) -> list[tuple[str, bool, str]]:
    b, n = base["langs"]["全体"], new["langs"]["全体"]
    out = [("取りこぼしが増えない（全体）", n["fn"] <= b["fn"], f"{b['fn']:.1f} → {n['fn']:.1f}")]
    if not regression:
        out.append(("取りこぼしか誤検知が減る（全体）", n["fn"] < b["fn"] or n["fp"] < b["fp"],
                    f"取りこぼし {b['fn']:.1f} → {n['fn']:.1f}、誤検知 {b['fp']:.1f} → {n['fp']:.1f}"))
    worse = []
    for key, nl in new["langs"].items():
        bl = base["langs"].get(key)
        if key == "全体" or not bl or not nl["pos"]:
            continue
        if nl["recall"] < bl["recall"] - 1 / nl["pos"] - 1e-9:
            worse.append(f"{key} {bl['recall']:.3f} → {nl['recall']:.3f}")
    out.append(("どの言語も再現率が 1 件分を超えて下がらない", not worse, "、".join(worse) or "OK"))
    out.append(("費用が上限以下", new["cost_per_post"] <= max_cost, f"${new['cost_per_post']:.7f} / 投稿（上限 ${max_cost}）"))
    p95 = new["latency_p95"]
    out.append(("判定時間 p95 が上限以下", p95 is not None and p95 <= max_p95, f"{p95} 秒（上限 {max_p95}）"))
    st = new["stability"]
    out.append(("3 回の判定の一致率", st is not None and (new["runs"] < 2 or st >= min_stability),
                f"{st}（下限 {min_stability}、{new['runs']} 回）"))
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path, help="基準（promptfoo の結果の JSON か、--save-metrics で保存した JSON）")
    ap.add_argument("new", type=Path, nargs="?", help="比べる結果")
    ap.add_argument("--split-file", type=Path)
    ap.add_argument("--split", choices=["dev", "test"])
    ap.add_argument("--save-metrics", type=Path, help="base の値を JSON に保存して終わる")
    ap.add_argument("--max-cost", type=float, default=0.000475)
    ap.add_argument("--max-p95", type=float, default=10.0)
    ap.add_argument("--min-stability", type=float, default=0.95)
    ap.add_argument("--regression", action="store_true", help="悪くなっていないかだけを見る（改善は求めない。CI 用）")
    a = ap.parse_args()

    keep = None
    if a.split_file and a.split:
        keep = set(json.loads(a.split_file.read_text(encoding="utf-8"))[a.split])
    split = a.split or "all"
    base = metrics_of(a.base, keep, split)

    if a.save_metrics:
        a.save_metrics.parent.mkdir(parents=True, exist_ok=True)
        a.save_metrics.write_text(json.dumps(base, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"保存: {a.save_metrics}")
        return 0
    if not a.new:
        ap.error("比べる結果（new）を指定してください")

    new = metrics_of(a.new, keep, split)
    if base["split"] != new["split"]:
        print(f"⚠️ 分割が違う: 基準 {base['split']} / 比べる結果 {new['split']}")

    print(f"基準: {base['source']}（{base['runs']} 回）／ 比べる結果: {new['source']}（{new['runs']} 回）／ 分割: {split}")
    print()
    print("| 言語 | 件数 | 取りこぼし | 誤検知 | 再現率 | 適合率 |")
    print("|---|--:|---|---|---|---|")
    for key in ordered_keys(list(base["langs"]) + list(new["langs"])):
        bl, nl = base["langs"].get(key), new["langs"].get(key)
        if not bl or not nl:
            continue
        print(f"| {key} | {nl['n']} | {bl['fn']:.1f} → {nl['fn']:.1f} | {bl['fp']:.1f} → {nl['fp']:.1f} | "
              f"{bl['recall']:.3f} → {nl['recall']:.3f} | {bl['precision']:.3f} → {nl['precision']:.3f} |")
    print()
    results = checks(base, new, a.max_cost, a.max_p95, a.min_stability, a.regression)
    for name, ok, detail in results:
        print(f"- {'✅' if ok else '❌'} {name}: {detail}")
    ok_all = all(ok for _, ok, _ in results)
    print()
    if a.regression:
        print("→ 悪くなっていない" if ok_all else "→ 悪くなっている（上の ❌ を確かめる）")
    else:
        print("→ 採用の基準を満たす" if ok_all else "→ 採用の基準を満たさない")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
