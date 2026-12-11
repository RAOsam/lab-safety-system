from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import SessionLocal, get_db
from ..models import QARecord
from ..rag_engine import rag
from ..llm_client import ApiClient
from ..auth import get_current_user
from ..classifier import is_greeting, is_knowledge_question, is_safety_related
from ..plaintext import StreamSanitizer
from ..sse import format_sse
from anyio import to_thread
import asyncio
import time

router = APIRouter(prefix="/api/qa", tags=["问答"])

class Question(BaseModel):
    user_id: int = None
    question: str

# 安全相关问题提示词模板 - 严肃严谨版本
SERIOUS_SAFETY_PROMPT_TEMPLATE = """你是一位专业的实验室安全专家。请根据以下参考资料回答用户问题。

参考资料：
{context}

用户问题：{question}

请严格按照以下格式回答，**不要从参考资料中直接复制整段内容**，而是用自己的话总结生成：

隐患类型：
风险等级：
处置步骤：
预防建议：

要求：
1. 使用专业术语
2. 避免口语化表达
3. 提供具体的安全指导
4. 不要使用比喻或拟人化表达
5. 不要使用感叹号和表情符号
6. **不要直接从参考资料中复制"预防建议"等章节内容**，需自行归纳总结
7. 如果参考资料中有数学公式（如LaTeX语法），请用文字描述代替
8. 输出纯文本：禁止使用任何 Markdown 标记（** 加粗、## 标题、行首 - 或 * 列表、反引号）
9. 处置步骤必须可执行：每一步写清【做什么动作 + 看什么判断标准 + 不满足时怎么办】。
   禁止只写"检查X""注意Y"，必须写清"看哪里、什么算正常、不正常如何处理"
"""

# 闲聊提示词模板
CHAT_PROMPT_TEMPLATE = """你是一位友好的实验室安全助手。用户现在说："{question}"

如果这是打招呼、闲聊或与实验室安全无关的问题，请用自然、友好的语言回复。
如果这是实验室安全相关的问题，请按照以下格式回答：
隐患类型：xxx
风险等级：高/中/低
处置步骤：1. xxx 2. xxx ...
预防建议：xxx

输出纯文本，禁止使用任何 Markdown 标记（** 加粗、## 标题、行首 - 或 * 列表）。
"""

# 问题分类（is_greeting / is_safety_related / is_knowledge_question）已抽到
# app/classifier.py，它不依赖模型加载，可以秒级单测。

# 知识科普提示词模板 - 用于知识性问题（不用隐患格式）
# 知识科普提示词模板 - 用于知识性问题（不用隐患格式）
KNOWLEDGE_PROMPT_TEMPLATE = """你是一位专业的实验室安全知识顾问。请根据以下参考资料回答用户问题。

参考资料：
{context}

用户问题：{question}

重要：这是一个知识科普问题，请用自然段落回答，**严禁使用"隐患类型："、"风险等级："、"处置步骤："、"预防建议："这些标题**。

正确的回答格式示例：
[开头段落：直接回答问题]

一、[小标题]
[内容]

二、[小标题]
[内容]

要求：
1. 用自然段落或编号列表来组织内容，不要使用"隐患类型"等标题
2. 使用专业术语但也要解释清楚
3. 如果参考资料中有数学公式（如LaTeX语法），请用文字描述代替
4. 输出纯文本：禁止使用任何 Markdown 标记（** 加粗、## 标题、行首 - 或 * 列表、反引号）
5. 涉及具体操作或检查时，给出可执行细节：看哪个部位、什么数值或状态算正常、
   不正常如何处理。不要停在"要定期检查""要注意安全"这种无法照做的层面
"""

def clean_knowledge_answer(answer: str) -> str:
    """清理知识科普回答，移除隐患格式标题和内容"""
    import re
    
    # 移除隐患格式的标题行及其内容
    hazard_sections = [
        '隐患类型[：:].*?(?=\n风险等级[：:]|\n处置步骤[：:]|\n预防建议[：:]|$)',
        '风险等级[：:].*?(?=\n处置步骤[：:]|\n预防建议[：:]|$)',
        '处置步骤[：:].*?(?=\n预防建议[：:]|$)',
        '预防建议[：:].*'
    ]
    
    cleaned = answer
    for pattern in hazard_sections:
        cleaned = re.sub(pattern, '', cleaned, flags=re.DOTALL)
    
    # 清理多余空行
    cleaned = re.sub(r'\n{3,}', '\n\n', cleaned).strip()
    
    return cleaned if cleaned else answer


def clean_answer(answer: str) -> str:
    """清理回答，移除不相关内容和重复标题，保留格式"""
    # YOLO类别列表（用于过滤不相关检测结果）
    YOLO_CLASSES = set([
        'person', 'bicycle', 'car', 'motorcycle', 'airplane', 'bus', 'train', 'truck', 'boat',
        'traffic light', 'fire hydrant', 'stop sign', 'parking meter', 'bench', 'bird', 'cat',
        'dog', 'horse', 'sheep', 'cow', 'elephant', 'bear', 'zebra', 'giraffe', 'backpack',
        'umbrella', 'handbag', 'tie', 'suitcase', 'frisbee', 'skis', 'snowboard', 'sports ball',
        'kite', 'baseball bat', 'baseball glove', 'skateboard', 'surfboard', 'tennis racket',
        'bottle', 'wine glass', 'cup', 'fork', 'knife', 'spoon', 'bowl', 'banana', 'apple',
        'sandwich', 'orange', 'broccoli', 'carrot', 'hot dog', 'pizza', 'donut', 'cake',
        'chair', 'couch', 'potted plant', 'bed', 'dining table', 'toilet', 'tv', 'laptop',
        'mouse', 'remote', 'keyboard', 'cell phone', 'microwave', 'oven', 'toaster', 'sink',
        'refrigerator', 'book', 'clock', 'vase', 'scissors', 'teddy bear', 'hair drier',
        'toothbrush', 'fire extinguisher', 'trash can'
    ])
    
    REQUIRED_SECTIONS = ['隐患类型：', '风险等级：', '处置步骤：', '预防建议：']
    
    lines = answer.split('\n')
    cleaned = []
    seen_sections = set()
    
    def is_yolo_line(line):
        """判断是否为YOLO检测结果行"""
        lower = line.lower()
        for cls in YOLO_CLASSES:
            if cls in lower:
                return True
        return False
    
    def is_confidence_line(line):
        """判断是否为置信度行（如 72.6%）"""
        return '%' in line and (line.strip().endswith('%') or ('(' in line and '%)' in line))
    
    def get_section_key(line):
        """提取行对应的章节键名"""
        for section in REQUIRED_SECTIONS:
            if line.strip().startswith(section.rstrip('：')):
                return section
        return None
    
    # 第一遍：过滤YOLO/置信度结果，去重章节标题
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if is_yolo_line(stripped) or is_confidence_line(stripped):
            continue
        if '检测到的物体' in stripped or 'detections' in stripped.lower():
            continue
        
        section_key = get_section_key(stripped)
        if section_key:
            if section_key in seen_sections:
                continue  # 跳过重复标题
            seen_sections.add(section_key)
        
        cleaned.append(stripped)
    
    if not cleaned:
        return answer
    
    # 第二遍：确保必要章节存在，补齐缺失
    result = '\n'.join(cleaned)
    missing = [s for s in REQUIRED_SECTIONS if s not in result]
    
    for section in missing:
        # 在最后一个已有的章节标题后插入
        for i, line in enumerate(cleaned):
            if get_section_key(line):
                # 检查是否后面已经有了缺失的章节
                has_after = False
                for j in range(i + 1, len(cleaned)):
                    if get_section_key(cleaned[j]):
                        break
                    if section in cleaned[j]:
                        has_after = True
                        break
                if not has_after:
                    result = result + '\n' + section
                    break
    
    return result

@router.post("/ask")
def ask(question: Question, db: Session = Depends(get_db)):
    print(f"收到问答请求: {question.question}")
    
    # 判断是否是打招呼或闲聊
    if is_greeting(question.question):
        print("检测到打招呼，使用闲聊模式")
        llm_client = ApiClient()
        answer = llm_client.generate(CHAT_PROMPT_TEMPLATE.format(question=question.question))
        
        record = QARecord(
            user_id=question.user_id if question.user_id is not None else 1,
            question=question.question,
            answer=answer,
            risk_level="无"
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        
        return {"answer": answer, "risk_level": "无"}
    
    # 判断是否明显与安全无关
    if not is_safety_related(question.question):
        print("检测到非安全问题，使用闲聊模式")
        llm_client = ApiClient()
        answer = llm_client.generate(CHAT_PROMPT_TEMPLATE.format(question=question.question))
        
        record = QARecord(
            user_id=question.user_id if question.user_id is not None else 1,
            question=question.question,
            answer=answer,
            risk_level="无"
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        
        return {"answer": answer, "risk_level": "无"}
    
    # 安全相关问题，使用RAG流程
    # 1. 检索相关知识
    docs = rag.retrieve(question.question, top_k=5)
    context = "\n\n".join(docs) if docs else "无相关参考资料。"
    print(f"检索到 {len(docs)} 条相关知识")

    # 2. 判断是知识科普问题还是隐患报告问题
    if is_knowledge_question(question.question):
        print("检测到知识科普类问题，使用知识科普模板")
        prompt = KNOWLEDGE_PROMPT_TEMPLATE.format(question=question.question, context=context)
        llm_client = ApiClient()
        answer = llm_client.generate(prompt)
        # 后处理：如果 LLM 不听话用了隐患格式，直接截掉
        import re as _re
        # 找到第一个隐患格式标题出现的位置，截掉它及之后所有内容
        for kw in ['隐患类型', '风险等级', '处置步骤', '预防建议']:
            idx = answer.find(kw + '：')
            if idx >= 0:
                answer = answer[:idx].strip()
        # 清理多余空行
        answer = _re.sub(r'\n{3,}', '\n\n', answer).strip()
        
        record = QARecord(
            user_id=question.user_id if question.user_id is not None else 1,
            question=question.question,
            answer=answer,
            risk_level="无"
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        
        return {"answer": answer, "risk_level": "无"}
    
    print("检测到隐患报告类问题，使用严肃模板")
    # 3. 构造提示词 - 使用严肃严谨的版本
    prompt = SERIOUS_SAFETY_PROMPT_TEMPLATE.format(question=question.question, context=context)
    print(f"提示词长度: {len(prompt)}")

    # 4. 调用大模型生成回答
    print("创建新的ApiClient实例...")
    llm_client = ApiClient()
    print(f"ApiClient提供商: {llm_client.provider}")
    print(f"ApiClient模型URL: {llm_client.api_base_url}")
    answer = llm_client.generate(prompt)
    
    # 5. 清理回答，移除不相关内容和重复标题
    answer = clean_answer(answer)
    print(f"清理后的回答: {answer[:400]}...")

    # 6. 解析风险等级（用于存储）
    risk = "中"
    if "风险等级：高" in answer:
        risk = "高"
    elif "风险等级：低" in answer:
        risk = "低"

    # 7. 保存到数据库
    record = QARecord(
        user_id=question.user_id if question.user_id is not None else 1,
        question=question.question,
        answer=answer,
        risk_level=risk
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return {"answer": answer, "risk_level": risk}

# ---------------------------------------------------------------------------
# 流式问答
# ---------------------------------------------------------------------------

def _infer_risk_level(answer: str) -> str:
    """从答案正文里抠风险等级，抠不到就默认「中」。"""
    if not answer:
        return "待分析"
    if "风险等级：高" in answer:
        return "高"
    if "风险等级：低" in answer:
        return "低"
    return "中"


def _persist_stream_answer(record_id, answer: str, risk_hint=None) -> None:
    """把流式拼完的完整答案写回 qa_records。

    历史 bug：流式接口建完记录就 return，答案是空串，于是库里所有流式问答
    答案都是空的。这里用独立的 session 回写——请求那个 session 在流还没结束
    时就已经出了作用域。
    """
    if record_id is None:
        return
    db = SessionLocal()
    try:
        record = db.get(QARecord, record_id)
        if record is None:
            return
        record.answer = answer or "(流式输出为空)"
        record.risk_level = risk_hint or _infer_risk_level(answer)
        db.commit()
    except Exception as e:  # 回写失败不该把已经吐出去的回答变成 500
        print(f"[stream] 回写答案失败 record_id={record_id}: {e}")
        db.rollback()
    finally:
        db.close()


# 持有后台回写任务的引用，防止被 GC 提前回收
_STREAM_WRITEBACK_TASKS = set()


def _schedule_writeback(record_id, answer: str, risk_hint=None) -> None:
    """把回写扔到后台线程，不阻塞事件循环。

    为什么不在 finally 里 await：客户端中途断开时 Starlette 会对生成器抛
    GeneratorExit，此时在 finally 里 await 会触发
    "async generator ignored GeneratorExit"。所以只建任务、不等待。
    """
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        # 没有事件循环（比如被同步代码直接调用），就地同步写
        _persist_stream_answer(record_id, answer, risk_hint)
        return

    task = loop.create_task(
        to_thread.run_sync(_persist_stream_answer, record_id, answer, risk_hint)
    )
    _STREAM_WRITEBACK_TASKS.add(task)
    task.add_done_callback(_STREAM_WRITEBACK_TASKS.discard)


# 明确的终止帧。以前收到上游 [DONE] 直接 break，不给前端发结束标记，
# 前端只能靠"连接被关闭"判断流结束——代理或中间件一缓冲就卡死。
SSE_TERMINATOR = "data: [DONE]\n\n"


async def _stream_and_persist(prompt: str, record_id, risk_hint=None):
    """边转发上游增量，边攒完整答案；流结束（含中途断开）时回写数据库。"""
    client = ApiClient()
    parts = []
    started = time.perf_counter()
    first_at = None
    # 流式也要纯文本化：** 和行首 "- " 会被 TCP 分片切开，
    # 所以用带状态的 sanitizer 扣住可能是标记开头的那一两个字符。
    sanitizer = StreamSanitizer()
    try:
        async for chunk in client.generate_stream(prompt):
            if first_at is None:
                first_at = time.perf_counter()
            clean = sanitizer.feed(chunk)
            if clean:
                parts.append(clean)
                yield format_sse({"content": clean})
        tail = sanitizer.flush()
        if tail:
            parts.append(tail)
            yield format_sse({"content": tail})
        yield SSE_TERMINATOR
    except Exception as e:
        print(f"流式响应生成失败: {e}")
        yield format_sse({"content": "抱歉，服务暂时不可用。"})
        yield SSE_TERMINATOR
    finally:
        _schedule_writeback(record_id, "".join(parts), risk_hint)
        now = time.perf_counter()
        ttfb = (first_at - started) if first_at else -1.0
        print(f"[timing] stream.forward ttfb={ttfb:.2f}s "
              f"total={now - started:.2f}s chars={len(''.join(parts))}")


@router.post("/ask/stream")
def ask_stream(question: Question, current_user: dict = Depends(get_current_user), db: Session = Depends(get_db)):
    """流式问答接口（SSE）。

    保持同步 def：建记录这段阻塞 DB 交给 FastAPI 线程池；
    流本身由 async 生成器在事件循环上跑。
    """
    print(f"收到流式问答请求: {question.question}")

    risk_hint = "无"  # 闲聊/知识题没有风险等级
    if is_greeting(question.question) or not is_safety_related(question.question):
        prompt = CHAT_PROMPT_TEMPLATE.format(question=question.question)
    elif is_knowledge_question(question.question):
        docs = rag.retrieve(question.question, top_k=5)
        context = "\n\n".join(docs) if docs else "无相关参考资料。"
        prompt = KNOWLEDGE_PROMPT_TEMPLATE.format(question=question.question, context=context)
    else:
        # 隐患报告类问题，使用RAG流程
        docs = rag.retrieve(question.question, top_k=5)
        context = "\n\n".join(docs) if docs else "无相关参考资料。"
        prompt = SERIOUS_SAFETY_PROMPT_TEMPLATE.format(question=question.question, context=context)
        risk_hint = None  # 从答案正文里抠

    # 先落一条空答案记录，拿到 id，流结束后按 id 回填
    record = QARecord(
        user_id=current_user["user_id"],
        question=question.question,
        answer="",
        risk_level="待分析"
    )
    db.add(record)
    db.commit()
    db.refresh(record)

    return StreamingResponse(
        _stream_and_persist(prompt, record.id, risk_hint),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )