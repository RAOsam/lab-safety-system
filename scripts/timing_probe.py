"""延迟分段实测：客户端侧测端到端（ttfb / 总时长），服务端日志出分段。

先说清楚它测什么：
    ttfb  = 从发出请求到收到第一帧正文的时间（用户感知的"打字机什么时候开始"）
    total = 到流结束的总时长
    服务端日志 [timing] 里另有 retrieve / llm / stream.forward 分段

用法（后端已在 127.0.0.1:8001 起来）：
    ..\\.venv\\Scripts\\python.exe scripts\\timing_probe.py

脚本自己注册一个一次性账号拿 JWT——/api/qa/ask/stream 要鉴权，非流式不用。
"""
import json
import sys
import time
import uuid
from pathlib import Path

import requests

sys.stdout.reconfigure(encoding="utf-8")

BASE = "http://127.0.0.1:8001"
OUT = Path(__file__).resolve().parent / "timing_result.json"

QUESTIONS = [
    "如何正确使用灭火器？",          # 知识题：走 KNOWLEDGE 模板
    "发生化学品泄漏应该如何处理？",  # 知识题 + 危险词，验证分类不误判
]


def get_token() -> str:
    name = "probe_" + uuid.uuid4().hex[:8]
    password = "Probe#12345"
    r = requests.post(
        f"{BASE}/api/user/register",
        json={"username": name, "password": password},
        timeout=30,
    )
    r.raise_for_status()
    r = requests.post(
        f"{BASE}/api/user/login",
        json={"username": name, "password": password},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["access_token"]


def ask_sync(question: str) -> dict:
    t0 = time.perf_counter()
    try:
        r = requests.post(f"{BASE}/api/qa/ask", json={"question": question}, timeout=300)
        total = time.perf_counter() - t0
        r.raise_for_status()
        data = r.json()
        return {
            "mode": "sync",
            "question": question,
            "ttfb": None,
            "total": round(total, 2),
            "chars": len(data.get("answer", "")),
            "risk": data.get("risk_level"),
        }
    except Exception as e:
        return {"mode": "sync", "question": question, "error": str(e)[:160]}


def ask_stream(token: str, question: str) -> dict:
    t0 = time.perf_counter()
    ttfb = None
    chars = 0
    frames = 0
    try:
        with requests.post(
            f"{BASE}/api/qa/ask/stream",
            json={"question": question},
            headers={"Authorization": f"Bearer {token}"},
            stream=True,
            timeout=300,
        ) as r:
            r.raise_for_status()
            for raw in r.iter_lines():
                if not raw or not raw.startswith(b"data: "):
                    continue
                payload = raw[6:].decode("utf-8").strip()
                if payload == "[DONE]":
                    break
                try:
                    content = json.loads(payload).get("content", "")
                except json.JSONDecodeError:
                    continue
                if content and ttfb is None:
                    ttfb = time.perf_counter() - t0
                chars += len(content)
                frames += 1
        total = time.perf_counter() - t0
        return {
            "mode": "stream",
            "question": question,
            "ttfb": round(ttfb, 2) if ttfb is not None else None,
            "total": round(total, 2),
            "chars": chars,
            "frames": frames,
        }
    except Exception as e:
        return {"mode": "stream", "question": question, "error": str(e)[:160]}


def main() -> int:
    token = get_token()
    print(f"探针账号就绪，开始计时（共 {1 + len(QUESTIONS)} 次请求）\n")

    results = [ask_sync(QUESTIONS[0])]
    for q in QUESTIONS:
        results.append(ask_stream(token, q))

    print(f"\n{'mode':<7}{'ttfb':>8}{'total':>9}{'chars':>7}{'帧数':>6}   问题")
    print("-" * 78)
    for r in results:
        if "error" in r:
            print(f"{r['mode']:<7}{'FAIL':>8}{'-':>9}{'-':>7}{'-':>6}   {r['question']}")
            print(f"        {r['error']}")
            continue
        ttfb = "-" if r.get("ttfb") is None else f"{r['ttfb']:.2f}"
        frames = r.get("frames", "-")
        print(f"{r['mode']:<7}{ttfb:>8}{r['total']:>9.2f}{r['chars']:>7}{str(frames):>6}   {r['question']}")

    OUT.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n明细已写入 {OUT}")
    return 0 if all("error" not in r for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
