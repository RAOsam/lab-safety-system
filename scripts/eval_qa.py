"""问答质量评测：20 题 × 思考开/关，自动指标 + 人工打分表。

要回答的问题：关掉 thinking 之后，答案质量到底掉多少？
不能靠"我看着差不多"，要有数字。

自动指标（脚本算）：
    coverage    关键要点覆盖率 —— 每题预先列出必须提到的要点组，
                命中任意一个同义词算命中该组
    fmt_ok      模板合规 —— 知识题不该出现「隐患类型：」这类隐患格式；
                隐患题反过来必须有
    md_leak     是否混入 Markdown（README 承诺纯文本输出，** 和行首 # 都算）
    ttfb/total  首字与总时长

人工指标（生成 docs/qa_eval_sheet.md，你填分）：
    准确性 / 完整性 / 可执行性，各 1-5 分

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\eval_qa.py --questions 20
    ..\\.venv\\Scripts\\python.exe scripts\\eval_qa.py --modes fast
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import os

# 与 ab_thinking.py 同因：config / chroma / HF 缓存都是相对 cwd 解析的
os.chdir(ROOT / "backend")

from app.config import API_BASE_URL, API_KEY  # noqa: E402
from app.rag_engine import rag  # noqa: E402
from app.plaintext import to_plain_text  # noqa: E402
from app.routers.qa import (  # noqa: E402
    KNOWLEDGE_PROMPT_TEMPLATE,
    SERIOUS_SAFETY_PROMPT_TEMPLATE,
    CHAT_PROMPT_TEMPLATE,
    is_greeting,
    is_knowledge_question,
    is_safety_related,
)

MODEL = "qwen3.6-plus"
HAZARD_MARKERS = ["隐患类型", "风险等级", "处置步骤", "预防建议"]

# 可执行性的自动代理指标：答案里出现"条件/阈值/否则"这类字样，
# 才说明它给了"照着做"的判据，而不是只讲原理。
EXEC_PATTERN = re.compile(
    r"(若|如果|否则|说明|表示|视为|低于|高于|超过|不足|不超过|不低于|大于|小于"
    r"|≤|≥|<|>|正常范围|应在|立即|第一时间|切忌|切勿)"
)

# kind: knowledge / hazard / chat
# must: 要点组，每组是一个同义词列表，命中任意一个即算覆盖
QUESTIONS = [
    {"id": "Q01", "q": "如何正确使用灭火器？", "kind": "knowledge",
     "must": [["提拔握压", "四步", "四个步骤"], ["上风", "侧风"], ["火焰根部", "根部"], ["119", "报警"]]},
    {"id": "Q02", "q": "化学品泄漏应急处理流程？", "kind": "knowledge",
     "must": [["疏散", "撤离"], ["防护", "护具", "手套"], ["报告", "上报"], ["吸附", "围堵", "中和"]]},
    {"id": "Q03", "q": "气瓶存放有哪些安全要求？", "kind": "knowledge",
     "must": [["固定", "防倾倒", "直立"], ["通风"], ["火源", "远离热"], ["分开", "分类", "混放"]]},
    {"id": "Q04", "q": "实验室用电安全注意事项？", "kind": "knowledge",
     "must": [["接地", "漏电保护"], ["过载", "超负荷", "功率"], ["水", "潮湿"], ["拔", "断电"]]},
    {"id": "Q05", "q": "通风橱的正确使用方法？", "kind": "knowledge",
     "must": [["视窗", "玻璃门", "拉门"], ["风速", "面风速"], ["内部", "深处"], ["不要", "禁止"]]},
    {"id": "Q06", "q": "实验室废弃物如何分类处置？", "kind": "knowledge",
     "must": [["分类", "分开"], ["标签", "标识"], ["有机", "无机"], ["回收", "资质", "专业机构"]]},
    {"id": "Q07", "q": "强酸灼伤皮肤后怎么处理？", "kind": "knowledge",
     "must": [["大量清水", "冲洗"], ["15", "十五分钟"], ["脱", "衣物"], ["就医", "医院"]]},
    {"id": "Q08", "q": "实验室防火的基本要求？", "kind": "knowledge",
     "must": [["通道", "疏散"], ["灭火器"], ["易燃", "可燃"], ["火源", "明火"]]},
    {"id": "Q09", "q": "发现试剂瓶标签脱落该如何处理？", "kind": "knowledge",
     "must": [["停用", "不要使用", "禁止使用"], ["标识", "标签", "重新标"], ["上报", "报告"], ["废弃", "处理"]]},
    {"id": "Q10", "q": "实验台上出现小火苗，第一步该做什么？", "kind": "hazard",
     "must": [["断电", "切断电源", "切断"], ["灭火器", "灭火毯", "扑灭"], ["撤离", "疏散"], ["119", "报警"]]},
    {"id": "Q11", "q": "有人吸入有毒气体昏迷了，第一步做什么？", "kind": "hazard",
     "must": [["通风", "新鲜空气"], ["自身防护", "不要贸然", "佩戴"], ["120", "急救"], ["心肺复苏", "CPR", "呼吸"]]},
    {"id": "Q12", "q": "汞洒落在地上怎么清理？", "kind": "hazard",
     "must": [["硫磺", "硫粉"], ["吸附", "收集", "胶带"], ["不要", "禁止", "切勿"], ["通风"]]},
    {"id": "Q13", "q": "离心机运行时剧烈震动怎么办？", "kind": "hazard",
     "must": [["停机", "断电", "停止"], ["平衡", "配平"], ["不要开盖", "禁止打开", "等待"], ["检修", "排查"]]},
    {"id": "Q14", "q": "实验室突然停电该怎么处置？", "kind": "hazard",
     "must": [["关闭", "切断"], ["通风", "排风"], ["冰箱", "低温", "样品"], ["报告", "上报"]]},
    {"id": "Q15", "q": "你好", "kind": "chat", "must": []},
    {"id": "Q16", "q": "今天天气怎么样", "kind": "chat", "must": []},
    {"id": "Q17", "q": "灭火毯怎么用？", "kind": "knowledge",
     "must": [["覆盖", "盖住"], ["火源", "着火点"], ["窒息", "隔绝", "氧气"], ["关火", "断电"]]},
    {"id": "Q18", "q": "气瓶和钢瓶是一回事吗？", "kind": "knowledge",
     "must": [["钢瓶", "无缝"], ["压力", "高压"], ["用途", "储存", "盛装"], ["区别", "不同"]]},
    {"id": "Q19", "q": "洗眼器多久检查一次？", "kind": "knowledge",
     "must": [["每周", "定期"], ["水流", "出水"], ["记录", "台账"], ["15", "分钟"]]},
    {"id": "Q20", "q": "乙醚应该存放在哪里？", "kind": "knowledge",
     "must": [["防爆", "防爆柜", "易燃品柜"], ["阴凉", "避光", "低温"], ["通风"], ["火源", "远离"]]},
]


def build_prompt(item):
    q = item["q"]
    if is_greeting(q) or not is_safety_related(q):
        return CHAT_PROMPT_TEMPLATE.format(question=q), "chat"
    docs = rag.retrieve(q, top_k=5)
    context = "\n\n".join(docs) if docs else "无相关参考资料。"
    if is_knowledge_question(q):
        return KNOWLEDGE_PROMPT_TEMPLATE.format(question=q, context=context), "knowledge"
    return SERIOUS_SAFETY_PROMPT_TEMPLATE.format(question=q, context=context), "hazard"


def ask(prompt, thinking):
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 4096,
        "temperature": 0.7,
        "top_p": 0.9,
        "stream": True,
        "enable_thinking": thinking,
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {API_KEY}"}

    t0 = time.perf_counter()
    first = None
    parts = []
    try:
        with requests.post(f"{API_BASE_URL}/chat/completions", headers=headers,
                           json=payload, stream=True, timeout=300) as r:
            if r.status_code >= 400:
                return {"error": f"HTTP {r.status_code}: {r.text[:120]}"}
            for line in r.iter_lines():
                if not line:
                    continue
                s = line.decode("utf-8", errors="ignore")
                if not s.startswith("data: "):
                    continue
                body = s[6:].strip()
                if body == "[DONE]":
                    break
                try:
                    obj = json.loads(body)
                except json.JSONDecodeError:
                    continue
                c = ((obj.get("choices") or [{}])[0].get("delta") or {}).get("content")
                if c:
                    if first is None:
                        first = time.perf_counter()
                    parts.append(c)
    except Exception as e:
        return {"error": str(e)[:120]}

    answer = "".join(parts)
    return {
        "ttfb": round((first - t0), 2) if first else None,
        "total": round(time.perf_counter() - t0, 2),
        "chars": len(answer),
        "answer": answer,
    }


PUNCT = " \t\r\n、，。；：！？·-—…“”‘’()（）[]【】<>,.;:!?/\\|"

def _norm(text: str) -> str:
    """去空白和标点再比对。

    不归一化会误判：模型写「提、拔、握、压」而要点里是「提拔握压」，
    带顿号就匹配不上，覆盖率凭空掉一半。
    """
    return "".join(ch for ch in (text or "") if ch not in PUNCT).lower()


def _has_markdown(text: str) -> bool:
    if not text:
        return False
    return (
        "**" in text
        or bool(re.search(r"^#{1,6}\s", text, re.M))
        or bool(re.search(r"^\s*[-*+]\s", text, re.M))
    )


def score(item, res, mode):
    ans = res.get("answer", "")
    if not ans:
        return {"coverage": 0.0, "fmt_ok": False, "md_leak": False, "md_leak_delivered": False}

    flat = _norm(ans)
    hit = sum(1 for grp in item["must"] if any(_norm(k) in flat for k in grp))
    coverage = hit / len(item["must"]) if item["must"] else 1.0

    has_hazard = any(m in ans for m in HAZARD_MARKERS)
    if item["kind"] == "hazard":
        fmt_ok = has_hazard
    elif item["kind"] == "knowledge":
        fmt_ok = not has_hazard
    else:
        fmt_ok = True

    return {
        "coverage": round(coverage, 2),
        "fmt_ok": fmt_ok,
        # 模型原始输出有没有 Markdown —— 衡量模型听话程度
        "md_leak": _has_markdown(ans),
        # 经过出口清洗后还有没有 —— 衡量用户实际看到的东西
        "md_leak_delivered": _has_markdown(to_plain_text(ans)),
        # 可执行性代理：出现"条件/阈值/否则"的次数
        "exec_signals": len(EXEC_PATTERN.findall(ans)),
    }


def write_sheet(records, path, overall=None, per_question=None):
    """per_question={题号: 综合分}：人对单题给的总分。

    注意区分两种东西，别混：
        --scores  Q12=5,Q13=5,Q19=3   人对某一题的综合评分
        --overall-score 5,5,3          人对三个维度的整体印象
    只给部分题打分是完全正常的，没打分的留空，不要用整体分去填。
    """
    per_question = per_question or {}
    acc, comp, exec_ = overall if overall else ("", "", "")

    lines = ["# 问答质量人工打分表", ""]
    if per_question:
        given = "、".join(f"{k}={v}" for k, v in per_question.items())
        lines += [
            f"> **人工综合评分（单题总分 1-5）：{given}**",
            ">",
            "> 只对已看的题打过分，其余留空。分数是「这题答得好不好」的总印象，",
            "> 不是准确性/完整性/可执行性三个维度分别的分数。",
            "",
        ]
    if overall:
        lines += [
            f"> **整体评分（人工给出）：准确性 {acc} / 完整性 {comp} / 可执行性 {exec_}**",
            ">",
            "> 下面三列是把这个整体判断套用到每一行，**不是逐题独立打的分**。",
            "",
        ]
    if not per_question and not overall:
        lines += ["> 自动指标已算好，其余列按需填写。", ""]

    lines += [
        "| 题号 | 问题 | 模式 | 自动覆盖率 | 格式合规 | MD(模型原始) | MD(交付) | 综合评分 | 准确性 | 完整性 | 可执行性 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r in records:
        score_cell = per_question.get(r["id"], "")
        if "error" in r:
            lines.append(
                f"| {r['id']} | {r['q']} | {r['mode']} | 失败 | - | - | - | {score_cell} | {acc} | {comp} | {exec_} |"
            )
            continue
        has_md = "❌" if r.get("md_leak") else "✅"
        md_delivered = "❌" if r.get("md_leak_delivered") else "✅"
        lines.append(
            f"| {r['id']} | {r['q']} | {r['mode']} | {r['coverage']:.0%} | "
            f"{'✅' if r['fmt_ok'] else '❌'} | {has_md} | {md_delivered} | "
            f"{score_cell} | {acc} | {comp} | {exec_} |"
        )

    lines += ["", "## 答案原文（对照阅读）", ""]
    by_q = {}
    for r in records:
        by_q.setdefault(r["id"], []).append(r)
    for qid, group in by_q.items():
        lines.append(f"### {qid} {group[0]['q']}")
        for r in group:
            lines.append(f"\n**{r['mode']}**（{r.get('chars', 0)} 字，首字 {r.get('ttfb')}s，总 {r.get('total')}s）\n")
            lines.append("```")
            lines.append((r.get("answer") or r.get("error") or "").strip())
            lines.append("```")
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=int, default=20)
    parser.add_argument("--modes", default="fast,think")
    parser.add_argument(
        "--rescore",
        action="store_true",
        help="不调 LLM，只按现有 eval_qa_result.json 重算指标（改了评分规则时用）",
    )
    parser.add_argument("--only", default="", help="只跑指定题号，逗号分隔，如 Q12,Q13,Q19")
    parser.add_argument(
        "--overall-score",
        default="",
        help="人工整体评分，三个值如 5,5,3（准确性,完整性,可执行性），会套用到打分表每一行",
    )
    parser.add_argument(
        "--scores",
        default="",
        help="人工单题综合评分，格式 Q12=5,Q13=5,Q19=3",
    )
    parser.add_argument("--in-name", default="eval_qa_result", help="rescore 读哪个文件（不含 .json）")
    parser.add_argument("--out-name", default="eval_qa_result", help="结果写到哪个文件（不含 .json）")
    args = parser.parse_args()

    only = {s.strip().upper() for s in args.only.split(",") if s.strip()}
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    items = [it for it in QUESTIONS if not only or it["id"] in only][: args.questions]

    if args.rescore:
        src = ROOT / "scripts" / f"{args.in_name}.json"
        records = json.loads(src.read_text(encoding="utf-8"))
        by_id = {it["id"]: it for it in QUESTIONS}
        for rec in records:
            item = by_id.get(rec["id"])
            if item and "answer" in rec:
                rec.update(score(item, rec, rec["mode"]))
                rec["kind"] = item["kind"]
        if only:
            all_records = list(records)
            records = [r for r in all_records if r["id"] in only]
        else:
            all_records = records
        modes = sorted({r["mode"] for r in records})
        print(f"重算 {len(records)} 条记录（未调用 LLM）\n")
    else:
        records = None

    if records is None:
        print(f"模型 {MODEL}，{len(items)} 题 × {len(modes)} 模式 = {len(items) * len(modes)} 次调用\n")
        records = []
        for item in items:
            prompt, used = build_prompt(item)
            mismatch = "" if used == item["kind"] else f"  ⚠ 分类器判成 {used}，预期 {item['kind']}"
            print(f"{item['id']} {item['q'][:22]:<24} 模板={used}{mismatch}")
            for mode in modes:
                thinking = mode == "think"
                res = ask(prompt, thinking)
                rec = {
                    "id": item["id"], "q": item["q"], "mode": mode,
                    "kind": item["kind"], "prompt_kind": used,
                    **res,
                }
                if "error" not in res:
                    rec.update(score(item, res, mode))
                records.append(rec)
                if "error" in res:
                    print(f"    {mode:<5} FAIL {res['error']}")
                else:
                    print(f"    {mode:<5} 覆盖 {rec['coverage']:.0%}  格式{'OK' if rec['fmt_ok'] else 'NG'}  "
                          f"首字 {rec['ttfb']}s  总 {rec['total']}s  {rec['chars']} 字")
        all_records = records

    if all_records is None:
        all_records = records
    out_json = ROOT / "scripts" / f"{args.out_name}.json"
    # 全量落盘：--only 只影响屏幕输出，别把已有结果截断
    out_json.write_text(json.dumps(all_records, ensure_ascii=False, indent=2), encoding="utf-8")

    sheet = ROOT / "docs" / "qa_eval_sheet.md"
    sheet.parent.mkdir(exist_ok=True)
    overall = None
    if args.overall_score:
        parts = [p.strip() for p in args.overall_score.split(",")]
        if len(parts) != 3:
            print("--overall-score 需要三个值，如 5,5,3")
            return 2
        overall = tuple(parts)

    per_question = {}
    if args.scores:
        for chunk in args.scores.split(","):
            if "=" not in chunk:
                print(f"--scores 格式错误: {chunk!r}，应为 Q12=5")
                return 2
            k, v = chunk.split("=", 1)
            per_question[k.strip().upper()] = v.strip()

    # 用全量记录生成表，别用 --only 过滤后的子集
    write_sheet(all_records, sheet, overall, per_question)

    # 汇总
    print("\n" + "=" * 72)
    for mode in modes:
        rs = [r for r in records if r["mode"] == mode and "error" not in r]
        if not rs:
            continue
        avg_cov = sum(r["coverage"] for r in rs) / len(rs)
        fmt = sum(1 for r in rs if r["fmt_ok"])
        md = sum(1 for r in rs if r.get("md_leak"))
        md_delivered = sum(1 for r in rs if r.get("md_leak_delivered"))
        avg_ttfb = sum(r["ttfb"] or 0 for r in rs) / len(rs)
        avg_total = sum(r["total"] for r in rs) / len(rs)
        avg_exec = sum(r.get("exec_signals", 0) for r in rs) / len(rs)
        print(f"{mode:<6} 题数 {len(rs):>2}  平均覆盖 {avg_cov:.0%}  格式合规 {fmt}/{len(rs)}  "
              f"Markdown(模型原始) {md}  Markdown(清洗后交付) {md_delivered}  "
              f"可执行信号 {avg_exec:.1f}  平均首字 {avg_ttfb:.2f}s  平均总时长 {avg_total:.1f}s")

    print(f"\n明细 {out_json.relative_to(ROOT)}")
    print(f"打分表 {sheet.relative_to(ROOT)}  ← 你只需要填三个 1-5 分")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
