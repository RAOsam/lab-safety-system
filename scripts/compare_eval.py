"""对比两份评测结果：改 prompt 前后、以及同一批数据里的 fast vs think。

为什么要单独一个脚本：
    改 prompt 前只有 fast 的 20 条，改完有 fast + think 的 40 条。
    直接看两边的"平均值"会把不同题集、不同模式混在一起比，结论是假的。
    这里只在「同题 + 同模式」这一对上做前后对比，其余交给 A/B 汇总。

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\compare_eval.py `
        --base eval_qa_result_pre_prompt --new eval_qa_result `
        --only Q01,Q02,Q12,Q13,Q19
"""
import argparse
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"


def load(name):
    path = SCRIPTS / f"{name}.json"
    if not path.exists():
        print(f"[warn] 找不到 {path}")
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def index(records):
    return {(r["id"], r["mode"]): r for r in records if "error" not in r}


def fmt_delta(old, new, unit=""):
    if old is None or new is None:
        return "-"
    d = new - old
    arrow = "↑" if d > 0 else ("↓" if d < 0 else "=")
    return f"{old:.2f} → {new:.2f} {arrow}{abs(d):.2f}{unit}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="eval_qa_result_pre_prompt")
    parser.add_argument("--new", default="eval_qa_result")
    parser.add_argument("--only", default="Q01,Q02,Q12,Q13,Q19")
    parser.add_argument("--out", default="eval_compare.md")
    args = parser.parse_args()

    base = index(load(args.base))
    new = index(load(args.new))
    ids = [s.strip().upper() for s in args.only.split(",") if s.strip()]

    lines = ["# 评测对比", ""]
    lines += ["## 一、改 prompt 前后（同题同模式）", ""]
    lines += [
        "| 题号 | 模式 | 字数 | 要点覆盖 | 可执行信号 | 格式合规 |",
        "|---|---|---|---|---|---|",
    ]

    shown = 0
    for qid in ids:
        for mode in ("fast", "think"):
            b, n = base.get((qid, mode)), new.get((qid, mode))
            if not b and not n:
                continue
            if not b or not n:
                side = "只在改动前" if b else "只在改动后"
                lines.append(f"| {qid} | {mode} | {side} | - | - | - |")
                continue
            shown += 1
            lines.append(
                f"| {qid} | {mode} | {fmt_delta(b['chars'], n['chars'], '字')} | "
                f"{fmt_delta(b['coverage'], n['coverage'])} | "
                f"{fmt_delta(b.get('exec_signals', 0), n.get('exec_signals', 0))} | "
                f"{'✅' if b.get('fmt_ok') else '❌'} → {'✅' if n.get('fmt_ok') else '❌'} |"
            )

    print(f"改 prompt 前后可比条目: {shown}")
    for line in lines[4:]:
        print(line)

    # A/B 汇总（只看新数据）
    rows = list(new.values())
    modes = sorted({r["mode"] for r in rows})
    lines += ["", "## 二、同一批数据里的 fast vs think", ""]
    lines += [
        "| 模式 | 题数 | 平均要点覆盖 | 平均可执行信号 | 格式合规 | MD(原始) | 平均首字 | 平均总时长 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    print("\nA/B（新数据）")
    for mode in modes:
        rs = [r for r in rows if r["mode"] == mode]
        if not rs:
            continue
        cov = sum(r["coverage"] for r in rs) / len(rs)
        ex = sum(r.get("exec_signals", 0) for r in rs) / len(rs)
        fok = sum(1 for r in rs if r["fmt_ok"])
        md = sum(1 for r in rs if r.get("md_leak"))
        ttfb = sum(r["ttfb"] or 0 for r in rs) / len(rs)
        total = sum(r["total"] for r in rs) / len(rs)
        row = (f"| {mode} | {len(rs)} | {cov:.0%} | {ex:.1f} | {fok}/{len(rs)} | "
               f"{md} | {ttfb:.2f}s | {total:.1f}s |")
        lines.append(row)
        print(row)

    out = ROOT / "docs" / args.out
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n对照表写入 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
