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
