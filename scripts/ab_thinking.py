"""思考开/关 对照实验：同一份 prompt，只改 enable_thinking。

要回答两件事：
1. 关掉思考，总时长能压到多少（目标 10 秒上下）
2. 答案质量差多少（脚本只存全文，判断得你自己看）

实验设计上有个坑必须避开：
    检索和 prompt 只做一次，两种模式吃**同一份** prompt。
否则你测到的是"两套不同 prompt 的差"，不是"思考开关的差"，结论无效。

用法：
    ..\\.venv\\Scripts\\python.exe scripts\\ab_thinking.py
    ..\\.venv\\Scripts\\python.exe scripts\\ab_thinking.py --questions 3
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# 必须切到 backend/ 再 import：config 里的 .env 路径、rag_engine 里的
# CHROMA_PERSIST_DIR=../data/vector_db、HF 缓存 ./.cache 全是相对 cwd 解析的。
# 不切的话检索会静默返回 0 条，测出来的是"空 prompt 的延迟"，不是真实链路。
os.chdir(ROOT / "backend")

from app.config import API_BASE_URL, API_KEY  # noqa: E402
from app.rag_engine import rag  # noqa: E402  会加载嵌入模型，约 15 秒
from app.routers.qa import (  # noqa: E402
    KNOWLEDGE_PROMPT_TEMPLATE,
    SERIOUS_SAFETY_PROMPT_TEMPLATE,
    is_knowledge_question,
)

MODEL = "qwen3.6-plus"
OUT = ROOT / "scripts" / "ab_thinking_result.json"

QUESTIONS = [
    "如何正确使用灭火器？",
    "化学品泄漏应急处理流程？",
    "气瓶存放有哪些安全要求？",
]

# 判断答案里有没有"该有的东西"，只是粗筛，真质量还得人眼看
EXPECT_MARKERS = ["步骤", "1.", "1、", "首先", "立即"]


def build_prompt(question: str) -> str:
    docs = rag.retrieve(question, top_k=5)
    context = "\n\n".join(docs) if docs else "无相关参考资料。"
    template = (
        KNOWLEDGE_PROMPT_TEMPLATE
        if is_knowledge_question(question)
        else SERIOUS_SAFETY_PROMPT_TEMPLATE
    )
    return template.format(question=question, context=context)


def run_once(prompt: str, thinking: bool) -> dict:
    payload = {
        "model": MODEL,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 4096,
        "temperature": 0.7,
        "top_p": 0.9,
        "stream": True,
        "enable_thinking": thinking,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }

    t0 = time.perf_counter()
    first_at = None
    frames = 0
    think_chars = 0
    parts = []

    try:
        with requests.post(
            f"{API_BASE_URL}/chat/completions",
            headers=headers,
            json=payload,
            stream=True,
            timeout=300,
        ) as r:
            if r.status_code >= 400:
                return {"thinking": thinking, "error": f"HTTP {r.status_code}: {r.text[:160]}"}

            for line in r.iter_lines():
                if not line:
                    continue
                text = line.decode("utf-8", errors="ignore")
                if not text.startswith("data: "):
                    continue
                body = text[6:].strip()
                if body == "[DONE]":
                    break
                try:
                    obj = json.loads(body)
                except json.JSONDecodeError:
                    continue

                choices = obj.get("choices") or [{}]
                delta = (choices[0] or {}).get("delta") or {}

                think = delta.get("reasoning_content")
                if think:
                    think_chars += len(think)

                content = delta.get("content")
                if content:
                    if first_at is None:
                        first_at = time.perf_counter()
                    parts.append(content)
                    frames += 1
    except Exception as e:
        return {"thinking": thinking, "error": str(e)[:160]}

    total = time.perf_counter() - t0
    answer = "".join(parts)
    return {
        "thinking": thinking,
        "ttfb": round(first_at - t0, 2) if first_at else None,
        "total": round(total, 2),
        "chars": len(answer),
        "frames": frames,
        "think_chars": think_chars,
        "has_steps": any(m in answer for m in EXPECT_MARKERS),
        "answer": answer,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--questions", type=int, default=2, help="用前几个问题，默认 2")
    parser.add_argument(
        "--modes", default="fast,think", help="逗号分隔：fast=关思考，think=开思考"
    )
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args()

    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    questions = QUESTIONS[: args.questions]

    print(f"模型 {MODEL}，{len(questions)} 个问题 × {len(modes)} 种模式\n")

    records = []
    for q in questions:
        prompt = build_prompt(q)
        print(f"[{q}] prompt {len(prompt)} 字，开始对照")
        for mode in modes:
            thinking = mode == "think"
            res = run_once(prompt, thinking)
            res["question"] = q
            records.append(res)
            if "error" in res:
                print(f"  {mode:<5} FAIL {res['error']}")
            else:
                print(
                    f"  {mode:<5} 首字 {res['ttfb']:>5}s  总 {res['total']:>6}s  "
                    f"{res['chars']:>5} 字  {res['frames']:>4} 帧  思考 {res['think_chars']:>5} 字"
                )
        print()

    print("-" * 78)
    print(f"{'模式':<6}{'首字':>7}{'总时长':>9}{'字数':>7}{'思考字数':>9}{'有步骤':>7}")
    for r in records:
        if "error" in r:
            continue
        print(
            f"{('think' if r['thinking'] else 'fast'):<6}"
            f"{r['ttfb']:>7.2f}{r['total']:>9.2f}{r['chars']:>7}"
            f"{r['think_chars']:>9}{str(r['has_steps']):>7}"
        )

    Path(args.out).write_text(
        json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(f"\n全文已写入 {args.out} —— 质量差异自己读 answer 字段")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
