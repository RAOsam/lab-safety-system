"""SSE(Server-Sent Events) 编解码工具。

纯函数，无第三方重依赖，方便单测。
上游 OpenAI 兼容接口按 `data: {json}` 逐块返回，以 `data: [DONE]` 结束。
"""
import json


class _StreamDone:
    """哨兵：表示上游已发送 [DONE]，流结束。用 `is STREAM_DONE` 比较。"""

    __slots__ = ()

    def __repr__(self):
        return "<STREAM_DONE>"


STREAM_DONE = _StreamDone()


def parse_stream_line(raw):
    """解析上游一行 SSE 数据。

    返回：
        正文片段 str   —— 拿到一个非空 content
        STREAM_DONE    —— 收到 [DONE]
        None           —— 空行 / 心跳注释 / 非数据行 / JSON 坏 / 无 content
    """
    if raw is None:
        return None
    if isinstance(raw, bytes):
        try:
            raw = raw.decode("utf-8")
        except UnicodeDecodeError:
            return None

    line = raw.strip()
    if not line or not line.startswith("data:"):
        return None

    payload = line[5:].strip()
    if payload == "[DONE]":
        return STREAM_DONE

    try:
        obj = json.loads(payload)
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None

    choices = obj.get("choices") or []
    if not choices:
        return None

    first = choices[0] or {}
    delta = first.get("delta") or {}
    content = delta.get("content") or ""
    return content or None


def format_sse(data) -> str:
    """把一个 dict 编码成一帧 SSE 下行数据。"""
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"
