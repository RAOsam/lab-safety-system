import json
import time
import traceback

import httpx
import requests

from .config import API_BASE_URL, API_KEY, LLM_ENABLE_THINKING
from .plaintext import to_plain_text
from .sse import STREAM_DONE, parse_stream_line

DEFAULT_MAX_NEW_TOKENS = 4096


class ApiClient:
    """LLM 调用客户端。

    流式与非流式**必须**共用这里：模型名、base_url、鉴权头只有一处真源。
    历史上流式走的是 qa.py 里另拼的一套 requests 调用，改配置要改两个地方。
    """

    def __init__(self, enable_thinking=None):
        print("使用 API 调用模式")
        self.api_base_url = API_BASE_URL
        self.api_key = API_KEY
        # None = 跟环境变量走；显式传 True/False 可临时覆盖（测试用）
        self.enable_thinking = LLM_ENABLE_THINKING if enable_thinking is None else enable_thinking
        print(f"API基础URL: {self.api_base_url}")
        print(f"API密钥状态: {'已配置' if self.api_key else '未配置'}")
        print(f"思考模式: {'开启' if self.enable_thinking else '关闭（快）'}")

        # 检测API提供商
        if "dashscope" in self.api_base_url:
            self.provider = "aliyun"
        elif "siliconflow" in self.api_base_url:
            self.provider = "siliconflow"
        elif "openai" in self.api_base_url.lower():
            self.provider = "openai"
        else:
            self.provider = "default"
        print(f"API提供商: {self.provider}")

    def _get_model_name(self):
        """获取当前提供商对应的模型名称"""
        if self.provider == "aliyun":
            return "qwen3.6-plus"
        elif self.provider == "siliconflow":
            return "Qwen/Qwen3-8B"
        elif self.provider == "openai":
            return "gpt-4o-mini"
        else:
            # Default fallback to qwen-plus which has long context
            return "qwen3.6-plus"

    def _auth_headers(self):
        """鉴权头。流式/非流式共用，避免两边各拼一套。"""
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def _build_payload(self, prompt: str, max_new_tokens: int, stream: bool) -> dict:
        """请求体唯一真源：模型名、token 上限、思考开关都在这里。

        抽出来是为了能单测——以前这套参数散在 qa.py 里手拼，改一个漏一个。
        """
        return {
            "model": self._get_model_name(),
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_new_tokens,
            "temperature": 0.7,
            "top_p": 0.9,
            "stream": stream,
            "enable_thinking": self.enable_thinking,
        }

    def generate(self, prompt: str, max_new_tokens=DEFAULT_MAX_NEW_TOKENS):
        headers = self._auth_headers()
        data = self._build_payload(prompt, max_new_tokens, stream=False)
        model_name = data["model"]

        try:
            t0 = time.perf_counter()
            response = requests.post(
                f"{self.api_base_url}/chat/completions",
                headers=headers,
                data=json.dumps(data),
                timeout=120
            )
            elapsed = time.perf_counter() - t0
            print(f"[timing] llm.generate model={model_name} http={elapsed:.2f}s "
                  f"max_tokens={max_new_tokens} thinking={self.enable_thinking}")

            response.raise_for_status()
            result = response.json()
            content = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            # 出口统一纯文本化：prompt 里写了"禁止 Markdown"也管不住模型，
            # 实测 20 题里有 3 题吐 ** 和行首 -，所以在代码层面兜底。
            return to_plain_text(content)

        except requests.exceptions.HTTPError as e:
            return f"API调用失败: HTTP {response.status_code} - {response.text[:200]}"
        except Exception as e:
            traceback.print_exc()
            return "抱歉，当前服务暂时不可用，请稍后重试。"

    async def generate_stream(self, prompt: str, max_new_tokens=DEFAULT_MAX_NEW_TOKENS):
        """流式生成，异步。

        必须以 `async for` 消费；每次 yield 一段正文增量（str，不含 SSE 包装）。

        为什么是 async 而不是普通 generator：
        同步 generator 被 StreamingResponse 包起来后会掉进 FastAPI 的线程池，
        uvicorn 默认线程池只有 40 个槽，几个并发流式请求就能把它耗干，
        连带把普通接口一起堵死。跑在事件循环上才是它该待的地方。
        """
        payload = self._build_payload(prompt, max_new_tokens, stream=True)

        timeout = httpx.Timeout(120.0, connect=10.0)
        started = time.perf_counter()
        first_at = None
        chunks = 0
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    f"{self.api_base_url}/chat/completions",
                    headers=self._auth_headers(),
                    json=payload,
                ) as response:
                    if response.status_code >= 400:
                        body = (await response.aread())[:200]
                        raise RuntimeError(
                            f"上游流式接口返回 HTTP {response.status_code}: {body!r}"
                        )

                    async for raw_line in response.aiter_lines():
                        chunk = parse_stream_line(raw_line)
                        if chunk is STREAM_DONE:
                            break
                        if chunk:
                            if first_at is None:
                                first_at = time.perf_counter()
                            chunks += 1
                            yield chunk
        finally:
            # 只打日志、不 await，所以在 GeneratorExit 下也是安全的
            now = time.perf_counter()
            ttfb = (first_at - started) if first_at else -1.0
            print(f"[timing] llm.generate_stream ttfb={ttfb:.2f}s "
                  f"total={now - started:.2f}s chunks={chunks} "
                  f"thinking={self.enable_thinking}")
