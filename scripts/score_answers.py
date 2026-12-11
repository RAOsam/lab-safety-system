"""答案质量打分：格式 / 精确度 / 冗余度，全部由规则算出，不调 LLM。

为什么不直接用 LLM 当裁判：
    用同一个模型给同一批答案打分，天然偏向自己的文风，且不可复现。
    这里全部用可复现的规则算，分数可以被人重算校验。

三个维度（每项 0~5 分，规则写在下面，不做黑箱）：
    格式分  有无模板标记混入、Markdown、是否分点、段落是否成形
    精确度  每百字里出现多少个"带单位的数值"（15 分钟 / 2-3 米 / 119 / ≤5%）
    冗余度  重复句占比 + 空泛词密度（适当/尽量/注意/建议…），越低越好

注意：这三个维度衡量的是"表达质量"，不是"事实正确"。
      准确性必须人读，脚本只能把可疑点挑出来给你看。
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"

# 带单位的数值 = 可执行的量化信息。
# 必须同时认阿拉伯数字和中文数字：实测模型通篇写「零点四毫米」「百分之十九点五」
# 「二十四小时」，只认 \d 的话精确度会被算成 0，那是度量错误不是模型问题。
NUM = r"(?:\d+(?:\.\d+)?|[零一二三四五六七八九十百千两]+(?:点[零一二三四五六七八九]+)?)"
UNIT_PATTERN = re.compile(
    rf"{NUM}\s*(?:分钟|小时|秒|天|周|个月|年|次|米|厘米|毫米|℃|度|伏|千伏|兆帕|MPa|帕|%|升|毫升|克|千克|公斤|个|倍)"
    rf"|百分之[零一二三四五六七八九十百点]+"
)
# 空泛/模糊措辞，越多说明越不具体
HEDGES = ["适当", "尽量", "注意", "应该", "一般来说", "通常", "建议", "可以考虑", "必要时", "有关", "相应"]
HAZARD_MARKERS = ["隐患类型", "风险等级", "处置步骤", "预防建议"]


def sentences(text):
    return [s for s in re.split(r"[。！？\n]+", text) if s.strip()]


def score_one(text, kind="knowledge"):
    if not text:
        return {"fmt": 0, "precision": 0, "redundancy": 0, "numbers": 0, "hedges": 0, "dup": 0.0}

    chars = len(text)
    sents = sentences(text)
    n_sent = max(len(sents), 1)

    # --- 格式 ---
    fmt = 5
    has_md = "**" in text or bool(re.search(r"(?m)^#{1,6}\s", text))
    has_bullet = bool(re.search(r"(?m)^\s*[-*+·]\s|^\d+[.、]\s|\n\d+[.、]", text))
    has_hazard_fmt = any(m in text for m in HAZARD_MARKERS)

    if has_md:
        fmt -= 3
    if not has_bullet:
        fmt -= 1          # 纯大段文字不易读
    if kind == "hazard" and not has_hazard_fmt:
        fmt -= 2
    if kind == "knowledge" and has_hazard_fmt:
        fmt -= 1
    fmt = max(0, min(5, fmt))

    # --- 精确度：每百字的量化信息密度 ---
    nums = len(UNIT_PATTERN.findall(text))
    density = nums / max(chars / 100, 1)
    if density >= 1.2:
        precision = 5
    elif density >= 0.8:
        precision = 4
    elif density >= 0.5:
        precision = 3
    elif density >= 0.2:
        precision = 2
    else:
        precision = 1 if nums else 0

    # --- 冗余度：重复句 + 空泛词密度 + 长句占比 ---
    norm = [re.sub(r"\s+", "", s) for s in sents]
    dup = 1 - len(set(norm)) / n_sent if n_sent else 0.0
    hedge_hits = sum(text.count(h) for h in HEDGES)
    hedge_density = hedge_hits / max(chars / 100, 1)
    long_ratio = sum(1 for s in sents if len(s) >= 40) / n_sent

    redundancy = 5
    if dup > 0.15:
        redundancy -= 2
    elif dup > 0.05:
        redundancy -= 1
    if hedge_density > 2.0:
        redundancy -= 2
    elif hedge_density > 1.0:
        redundancy -= 1
    # 长句多 = 读起来费力，虽然没有重复，但"冗"在句子结构上
    if long_ratio > 0.6:
        redundancy -= 1
    redundancy = max(1, min(5, redundancy))

    return {
        "fmt": fmt,
        "precision": precision,
        "redundancy": redundancy,
        "numbers": nums,
        "hedges": hedge_hits,
        "dup": round(dup, 3),
        "long_ratio": round(long_ratio, 2),
        "chars": chars,
        "avg_sent": round(chars / n_sent, 1),
    }


def load(name):
    path = SCRIPTS / f"{name}.json"
    if not path.exists():
        print(f"[warn] 缺 {path}")
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def summarize(tag, records):
    rows = [r for r in records if "error" not in r]
    if not rows:
        return None
    scored = [(r, score_one(r.get("answer", ""), r.get("kind", "knowledge"))) for r in rows]
    n = len(scored)
    out = {
        "tag": tag,
        "n": n,
        "fmt": sum(s["fmt"] for _, s in scored) / n,
        "precision": sum(s["precision"] for _, s in scored) / n,
        "redundancy": sum(s["redundancy"] for _, s in scored) / n,
        "chars": sum(s["chars"] for _, s in scored) / n,
        "avg_sent": sum(s["avg_sent"] for _, s in scored) / n,
        "low_fmt": [r["id"] for r, s in scored if s["fmt"] <= 2],
        "low_precision": [r["id"] for r, s in scored if s["precision"] <= 2],
        "low_redundancy": [r["id"] for r, s in scored if s["redundancy"] <= 2],
    }
    return out


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="eval_qa_result_pre_prompt")
    parser.add_argument("--new", default="eval_qa_result")
    args = parser.parse_args()

    lines = ["# 答案质量打分（规则算出，非人工）", "",
             "三个维度都是 0~5 分，规则见 `scripts/score_answers.py` 顶部注释。", "",
             "> **这是表达质量的分数，不是事实正确性的分数。**",
             "> 准确性必须人读；脚本只能把格式差、不具体、啰嗦的条目挑出来。", ""]

    base = load(args.base)
    per_mode = {}
    summaries = []
    if base:
        s = summarize("旧 prompt / fast", base)
        summaries.append(s)
        per_mode["旧prompt/fast"] = s
    for mode in ("fast", "think"):
        rs = [r for r in load(args.new) if r["mode"] == mode]
        s = summarize(f"新 prompt / {mode}", rs)
        if s:
            summaries.append(s)
            per_mode[f"新prompt/{mode}"] = s

    lines += ["## 一、总分对比", "",
              "| 组 | 题数 | 格式 | 精确度 | 冗余控制 | 平均字数 | 句均字数 |",
              "|---|---|---|---|---|---|---|"]
    for s in summaries:
        lines.append(
            f"| {s['tag']} | {s['n']} | {s['fmt']:.1f} | {s['precision']:.1f} | "
            f"{s['redundancy']:.1f} | {s['chars']:.0f} | {s['avg_sent']:.0f} |"
        )

    lines += ["", "## 二、按题型拆开（关键）", "",
              "精确度的差异集中在哪类题上，决定要不要按题型分路。", "",
              "| 题型 | 模式 | 题数 | 格式 | 精确度 | 冗余控制 | 平均数值个数 |",
              "|---|---|---|---|---|---|---|"]
    buckets = {}
    for mode in ("fast", "think"):
        for r in load(args.new):
            if r["mode"] != mode or "error" in r:
                continue
            buckets.setdefault((r.get("kind", "knowledge"), mode), []).append(
                score_one(r.get("answer", ""), r.get("kind", "knowledge"))
            )
    for (kind, mode), ss in sorted(buckets.items()):
        n = len(ss)
        lines.append(
            f"| {kind} | {mode} | {n} | {sum(s['fmt'] for s in ss)/n:.1f} | "
            f"{sum(s['precision'] for s in ss)/n:.1f} | {sum(s['redundancy'] for s in ss)/n:.1f} | "
            f"{sum(s['numbers'] for s in ss)/n:.1f} |"
        )
        print(f"{kind:<10}{mode:<6} 格式 {sum(s['fmt'] for s in ss)/n:.1f}  "
              f"精确 {sum(s['precision'] for s in ss)/n:.1f}  "
              f"数值 {sum(s['numbers'] for s in ss)/n:.1f}")

    lines += ["", "## 三、需要看的条目", ""]
    for s in summaries:
        lines.append(f"**{s['tag']}**")
        if s["low_fmt"]:
            lines.append(f"- 格式 ≤2 分：{', '.join(s['low_fmt'])}")
        if s["low_precision"]:
            lines.append(f"- 精确度 ≤2 分（缺具体数值）：{', '.join(s['low_precision'])}")
        if s["low_redundancy"]:
            lines.append(f"- 冗余控制 ≤2 分（重复或空泛）：{', '.join(s['low_redundancy'])}")
        if not (s["low_fmt"] or s["low_precision"] or s["low_redundancy"]):
            lines.append("- 没有低于 3 分的条目")
        lines.append("")

    out = ROOT / "docs" / "qa_scorecard.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")

    for s in summaries:
        print(f"{s['tag']:<18} 格式 {s['fmt']:.1f}  精确度 {s['precision']:.1f}  "
              f"冗余 {s['redundancy']:.1f}  字数 {s['chars']:.0f}  句均 {s['avg_sent']:.0f}")
    print(f"\n写入 {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
