"""流式管线冒烟测试：上游增量 → SSE 帧 → 回写调用。

不联网。把 ApiClient 换成假客户端，验证接线本身：每一段增量都转发成
一帧 SSE，流结束时把拼好的完整答案交给回写。
"""
import anyio

import app.routers.qa as qa


class _FakeClient:
    def __init__(self, chunks=("你好", "，", "世界"), boom=False):
        self.chunks = chunks
        self.boom = boom

    async def generate_stream(self, prompt, max_new_tokens=4096):
        if self.boom:
            raise RuntimeError("上游 HTTP 500")
        for chunk in self.chunks:
            yield chunk


def _drive(monkeypatch, client):
    monkeypatch.setattr(qa, "ApiClient", lambda: client)
    written = []
    monkeypatch.setattr(
        qa, "_schedule_writeback", lambda rid, ans, hint=None: written.append((rid, ans, hint))
    )

    async def run():
        frames = []
        async for frame in qa._stream_and_persist("prompt", 7, "无"):
            frames.append(frame)
        return frames

    return anyio.run(run), written


def test_chunks_are_forwarded_as_sse_frames(monkeypatch):
    frames, written = _drive(monkeypatch, _FakeClient())

    assert frames == [
        'data: {"content": "你好"}\n\n',
        'data: {"content": "，"}\n\n',
        'data: {"content": "世界"}\n\n',
        "data: [DONE]\n\n",
    ]
    assert written == [(7, "你好，世界", "无")]


def test_stream_ends_with_explicit_terminator(monkeypatch):
    """结束必须有显式终止帧，前端不该靠"连接被关"判断。"""
    frames, _ = _drive(monkeypatch, _FakeClient(chunks=("只有一段",)))
    assert frames[-1] == "data: [DONE]\n\n"
    assert frames[0] == 'data: {"content": "只有一段"}\n\n'


def test_upstream_failure_yields_friendly_frame_and_still_writes_back(monkeypatch):
    frames, written = _drive(monkeypatch, _FakeClient(boom=True))

    assert frames == [
        'data: {"content": "抱歉，服务暂时不可用。"}\n\n',
        "data: [DONE]\n\n",
    ]
    # 空答案也要落库，否则记录永远停在「待分析」且 answer 为空串
    assert written == [(7, "", "无")]


def test_async_generator_is_used_not_threadpool_generator():
    """回归：同步 generator 会被 StreamingResponse 丢进线程池。"""
    import inspect

    assert inspect.isasyncgenfunction(qa._stream_and_persist)
