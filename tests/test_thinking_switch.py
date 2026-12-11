"""思考开关（enable_thinking）契约断言。

背景：开着思考时，上游 31~54 秒只下发 reasoning_content，delta.content
恒为空，用户看到的是空白屏。实测关掉之后首字 0.9~1.0 秒，答案正文只差
2~5% 字数（scripts/ab_thinking_result.json）。

这里锁三件事：
1. 环境变量解析正确；
2. 客户端默认跟随配置；
3. 请求体里确实带上了这个键，且流式/非流式一致。
"""
from app import config
from app.llm_client import DEFAULT_MAX_NEW_TOKENS, ApiClient


def test_env_bool_parsing(monkeypatch):
    for raw in ("1", "true", "TRUE", "yes", "on"):
        monkeypatch.setenv("LLM_ENABLE_THINKING", raw)
        assert config._env_bool("LLM_ENABLE_THINKING", False) is True, raw

    for raw in ("0", "false", "no", "off", ""):
        monkeypatch.setenv("LLM_ENABLE_THINKING", raw)
        assert config._env_bool("LLM_ENABLE_THINKING", True) is False, raw

    monkeypatch.delenv("LLM_ENABLE_THINKING")
    assert config._env_bool("LLM_ENABLE_THINKING", True) is True


def test_client_follows_config_by_default():
    assert ApiClient().enable_thinking == config.LLM_ENABLE_THINKING


def test_explicit_argument_overrides_config():
    assert ApiClient(enable_thinking=True).enable_thinking is True
    assert ApiClient(enable_thinking=False).enable_thinking is False


def test_stream_payload_carries_thinking_flag():
    payload = ApiClient(enable_thinking=False)._build_payload("问", 4096, stream=True)
    assert payload["enable_thinking"] is False
    assert payload["stream"] is True
    assert payload["max_tokens"] == DEFAULT_MAX_NEW_TOKENS


def test_non_stream_payload_carries_same_flag():
    payload = ApiClient(enable_thinking=True)._build_payload("问", 4096, stream=False)
    assert payload["enable_thinking"] is True
    assert payload["stream"] is False


def test_payload_is_the_single_source_of_request_params():
    """模型名/token 上限/思考开关只能从 _build_payload 出，别在调用处手拼。"""
    payload = ApiClient()._build_payload("问", 1024, stream=True)
    assert set(payload) == {
        "model",
        "messages",
        "max_tokens",
        "temperature",
        "top_p",
        "stream",
        "enable_thinking",
    }
    assert payload["messages"] == [{"role": "user", "content": "问"}]
