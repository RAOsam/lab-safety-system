"""LLM 客户端契约断言。

不联网、不调真 API，只钉住"流式接口存在且是异步的、token 上限与
非流式一致"这两条——它们正是历史上出错的地方。
"""
import inspect

from app.llm_client import DEFAULT_MAX_NEW_TOKENS, ApiClient


def test_generate_stream_is_async_generator():
    """必须是 async generator。

    同步 generator 会被 StreamingResponse 丢进 FastAPI 线程池，
    并发几个流式请求就能把线程池吃光，连累普通接口。
    """
    assert inspect.isasyncgenfunction(ApiClient.generate_stream)


def test_stream_and_non_stream_take_the_same_max_tokens():
    stream_default = inspect.signature(ApiClient.generate_stream).parameters[
        "max_new_tokens"
    ].default
    sync_default = inspect.signature(ApiClient.generate).parameters[
        "max_new_tokens"
    ].default

    assert stream_default == sync_default == DEFAULT_MAX_NEW_TOKENS
    # 回归点：流式曾经写死 512，安全问答被砍成 300~400 字就断
    assert DEFAULT_MAX_NEW_TOKENS == 4096


def test_auth_headers_are_shared():
    client = ApiClient()
    headers = client._auth_headers()
    assert headers["Content-Type"] == "application/json"
