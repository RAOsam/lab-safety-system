# 流式输出实现问题记录

> 记录时间：2026-09-11
> 涉及文件：`backend/app/routers/qa.py`、`backend/app/llm_client.py`、`frontend/src/views/Home.vue`

---

## 1. 同步生成器 + 线程池执行（性能隐患）

**位置：** `qa.py:356` — `generate_stream_response()`

```python
def generate_stream_response(prompt: str):  # ← 普通 generator，不是 async
    ...
    for line in response.iter_lines():      # ← 同步迭代
        yield f"data: ..."
```

```python
return StreamingResponse(
    generate_stream_response(prompt),       # ← FastAPI 自动扔线程池
    ...
)
```

**问题：** 同步 generator 被 `StreamingResponse` 包装后跑在 FastAPI 线程池里，不是事件循环。高并发时线程池耗尽，阻塞其他请求。

**目标：** 改成 `async def generate_stream_response()` + `httpx.AsyncClient`，跑在事件循环上。

---

## 2. 绕过 LLM 客户端，配置分散

**位置：** `qa.py:357-397`

```python
def generate_stream_response(prompt: str):
    from ..config import API_BASE_URL, API_KEY
    from ..llm_client import ApiClient

    client = ApiClient()
    model_name = client._get_model_name()

    headers = {
        "Authorization": f"Bearer {API_KEY}"
    }
    data = {
        "model": model_name,
        "messages": [...],
        "stream": True
    }
    response = requests.post(...)  # 直接调 DashScope API
```

**问题：** 流式和非流式走了两套完全不同的调用链路：
- 非流式：`ask()` → `llm_client.generate()` (封装了 API_KEY/BASE_URL/model)
- 流式：`ask_stream()` → `generate_stream_response()` (自己拼 headers/data)

改 API 地址或换模型时得改两个地方。

**目标：** `llm_client.py` 加一个 `generate_stream(prompt)` 方法，流式/非流式统一走客户端。

---

## 3. `max_tokens=512` 过低

**位置：** `qa.py:377`

```python
"max_tokens": 512,   # 最多生成 512 token
```

**问题：** 安全问答通常需要完整的处置步骤 + 预防建议 + 引用说明，512 token 大约 300~400 汉字，经常被截断。非流式接口的 `max_new_tokens=4096` 是合理的。

**修复：** 改成和 `generate()` 一致的 4096。

---

## 4. 流式完成后答案不落库

**位置：** `qa.py:467-473`

```python
record = QARecord(
    user_id=current_user["user_id"],
    question=question.question,
    answer="",          # 流式开始就创建记录，答案为空
    risk_level="待分析"
)
db.add(record)
db.commit()
```

**问题：** 非流式接口在 `ask()` 里生成答案后 `record.answer = answer` 再保存。流式接口创建完记录就返回了，没有回调机制把完整答案写回去。导致 `qa_records` 表里流式问答全是空答案。

**目标：** 加一个回写机制——流结束后把拼接的完整答案更新到数据库记录。

---

## 5. `requests` 运行时 import（风格问题）

**位置：** `qa.py:357`

```python
def generate_stream_response(prompt: str):
    import requests
    from ..config import API_BASE_URL, API_KEY
    from ..llm_client import ApiClient
```

**问题：** 函数内部 import 是运行时加载，每次调用都解析一遍，不如文件顶部 `import`。

---

# 修复记录（2026-12-11）

五项全部修复。核心改动：流式不再自己拼 HTTP，统一走 `ApiClient.generate_stream()`。

| # | 原问题 | 现在怎么改的 | 怎么验的 |
|---|---|---|---|
| 1 | 同步 generator 落到线程池 | `llm_client.ApiClient.generate_stream()` 是 `async def` + `yield`；`qa._stream_and_persist()` 也是 async generator | `tests/test_stream_pipeline.py::test_async_generator_is_used_not_threadpool_generator`、`tests/test_llm_client.py::test_generate_stream_is_async_generator` |
| 2 | 绕过客户端、配置分散 | `qa.py` 里那套手拼 headers/data/requests 全删；鉴权头收敛到 `ApiClient._auth_headers()`，流式非流式共用 | `tests/test_llm_client.py::test_auth_headers_are_shared` |
| 3 | `max_tokens=512` 截断 | 统一取 `DEFAULT_MAX_NEW_TOKENS = 4096` | `tests/test_llm_client.py::test_stream_and_non_stream_take_the_same_max_tokens` |
| 4 | 流式答案不落库 | 建记录拿到 id，流结束（含中途断开）用独立 session 按 id 回填；回写走 `to_thread`，不占事件循环 | `tests/test_stream_writeback.py`（4 条）、`tests/test_stream_pipeline.py`（2 条） |
| 5 | 函数内运行时 `import requests` | 顶部 import；`requests` 只留在非流式的 `generate()` 里，并已声明进 `pyproject.toml` / `requirements.txt` | `python -m compileall backend/app` → EXIT=0 |

## 两个实现上的坑，记下来免得重踩

**坑 1：不能在 `finally` 里 `await`。**
客户端中途断开时 Starlette 会对生成器抛 `GeneratorExit`，此时在 `finally` 里
`await` 会触发 `async generator ignored GeneratorExit`。所以回写改成
`_schedule_writeback()`：只建 task、不等待，模块级 set 持有引用防 GC。

**坑 2：`ask_stream` 保持同步 `def`。**
改成 `async def` 会把建记录那段阻塞 DB 挪到事件循环上，属于反向优化。
同步 `def` + 内部 async generator，是这里的正确组合。

## 顺带修的一个分类 bug

`如何正确使用灭火器？` 原来 `is_safety_related()` 返回 `False`（`SAFETY_KEYWORDS`
里没有"灭火器"），问题被甩进 `CHAT_PROMPT_TEMPLATE`，LLM 自由发挥套了隐患格式，
于是 `scripts/test_result.json` 第 3 条记成 `is_hazard: true`。
`app/classifier.py` 补了 `灭火器 / 消防 / 气瓶 / 试剂` 四个词。
回归用例：`tests/test_classifier.py::test_fire_extinguisher_counts_as_safety_related`。

## 还没做的

- ~~性能没动~~ → 2026-12-11 已定位并修复。根因不是检索（0.1~0.4s，占不到 1%），
  而是上游思考流被丢弃：qwen3 默认开思考，前 30 秒只下发 `reasoning_content`，
  本项目的 `parse_stream_line()` 只读 `delta.content`，于是整段丢掉。
  加 `LLM_ENABLE_THINKING`（默认 false）后：首字 30.6s → 1.0s，总时长 37.9s → 9.2s。
  对照数据见 `scripts/ab_thinking_result.json`，端到端见 `scripts/timing_result.json`。
- ~~README 里"首字延迟 < 0.5 秒""后续响应 < 5 秒"两句与实测不符~~ → 已改为实测值，
  并新增「已知限制」表。
- **质量缺口**：关思考的代价只做了 2 个问题的肉眼对照（字数差 2~5%，处置步骤无缺失），
  没有系统化评测集。要拿这条上简历，得补 20 题以上的评分表。
