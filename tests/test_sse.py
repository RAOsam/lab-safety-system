"""SSE 编解码断言：上游分帧解析 + 下行帧格式。"""
from app.sse import STREAM_DONE, format_sse, parse_stream_line

_CHUNK = 'data: {"choices":[{"delta":{"content":"你好"}}]}'


def test_normal_chunk_is_extracted():
    assert parse_stream_line(_CHUNK) == "你好"


def test_done_sentinel_is_returned():
    assert parse_stream_line("data: [DONE]") is STREAM_DONE


def test_done_with_trailing_space_is_returned():
    assert parse_stream_line("data:[DONE]") is STREAM_DONE


def test_empty_and_non_data_lines_return_none():
    assert parse_stream_line("") is None
    assert parse_stream_line(None) is None
    assert parse_stream_line(": keep-alive") is None


def test_broken_json_does_not_raise():
    assert parse_stream_line("data: {not json}") is None


def test_chunk_without_content_returns_none():
    # 首帧通常只带 role，content 为空，不该往下游吐空帧
    assert parse_stream_line('data: {"choices":[{"delta":{"role":"assistant"}}]}') is None
    assert parse_stream_line('data: {"choices":[]}') is None


def test_bytes_input_is_decoded():
    assert parse_stream_line(_CHUNK.encode("utf-8")) == "你好"


def test_format_sse_keeps_chinese_readable():
    assert format_sse({"content": "抱歉"}) == 'data: {"content": "抱歉"}\n\n'
