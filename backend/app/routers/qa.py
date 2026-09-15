from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session
from ..database import SessionLocal
from ..models import QARecord
from ..rag_engine import rag
from ..llm_client import ApiClient
from ..auth import get_current_user
import json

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
"""

# 闲聊提示词模板
CHAT_PROMPT_TEMPLATE = """你是一位友好的实验室安全助手。用户现在说："{question}"

如果这是打招呼、闲聊或与实验室安全无关的问题，请用自然、友好的语言回复。
如果这是实验室安全相关的问题，请按照以下格式回答：
隐患类型：xxx
风险等级：高/中/低
处置步骤：1. xxx 2. xxx ...
预防建议：xxx
"""

# 优化的关键词检测
GREETING_KEYWORDS = ["你好", "您好", "嗨", "Hello", "Hi", "早上好", "下午好", "晚上好", "拜拜", "再见", "谢谢", "感谢", "你是谁", "介绍一下"]

# 安全关键词列表
SAFETY_KEYWORDS = ["安全", "隐患", "风险", "危险", "泄漏", "火灾", "爆炸", "中毒", "腐蚀", "防护", "应急", "事故", "急救", "泄漏处理", "安全操作", "防护措施", "安全规程"]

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
"""

# 知识科普类关键词（问规范、问知识，不是报告隐患）
KNOWLEDGE_KEYWORDS = ["有哪些", "什么是", "如何", "怎么", "规范", "规程", "标准", "要求", "注意事项", "基本", "常见", "介绍", "方法", "步骤", "说明", "作用", "功能", "用途", "区别", "比较", "分类", "种类", "类型", "组成", "结构", "原理", "为什么", "流程", "处理", "存放", "使用", "操作", "安全要求"]

# 设备相关关键词
EQUIPMENT_KEYWORDS = ["设备", "仪器", "仪器使用", "操作", "使用方法", "注意事项", "维护", "保养", "校准", "调试"]

def is_greeting(question: str) -> bool:
    """判断是否是打招呼或闲聊"""
    question_lower = question.lower().strip()
    for keyword in GREETING_KEYWORDS:
        if keyword.lower() in question_lower:
            return True
    return False

def is_safety_related(question: str) -> bool:
    """判断是否与实验室安全相关"""
    question_lower = question.lower()
    
    # 如果包含明显的危险词汇，认为是安全问题
    for keyword in SAFETY_KEYWORDS:
        if keyword in question_lower:
            return True
    
    # 如果包含设备操作相关词汇，也认为是安全问题
    for keyword in EQUIPMENT_KEYWORDS:
        if keyword in question_lower:
            return True
    
    return False

def is_knowledge_question(question: str) -> bool:
    """判断是否是知识科普类问题（不是报告隐患，而是问知识）"""
    question_lower = question.lower()
    
    # 如果包含危险关键词，优先判断为隐患报告，除非明确是知识提问
    hazard_keywords = ["隐患", "泄漏", "火灾", "爆炸", "中毒", "事故", "紧急", "报警", "求救", "伤亡"]
    has_hazard = any(kw in question_lower for kw in hazard_keywords)
    
    # 检查知识类关键词
    has_knowledge = any(kw in question_lower for kw in KNOWLEDGE_KEYWORDS)
    
    # 同时包含危险和知识关键词时，看是否以知识提问为主
    if has_hazard and has_knowledge:
        # 知识提问模式：含"如何"、"怎么"、"处理"、"流程"等说明是问方法而非报告隐患
        knowledge_indicators = ["如何", "怎么", "处理方法", "处理流程", "应该", "步骤", "规范"]
        for ind in knowledge_indicators:
            if ind in question_lower:
                return True
        return False
    
    return has_knowledge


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
def ask(question: Question, db: Session = Depends(lambda: SessionLocal())):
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

def generate_stream_response(prompt: str):
    """生成流式响应（使用 ApiClient 的配置）"""
    try:
        import requests
        from ..config import API_BASE_URL, API_KEY
        from ..llm_client import ApiClient
        
        # 使用 ApiClient 获取配置的模型名
        client = ApiClient()
        model_name = client._get_model_name()
        
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_KEY}"
        }
        
        data = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 512,
            "temperature": 0.7,
            "top_p": 0.9,
            "stream": True
        }
        
        response = requests.post(
            f"{API_BASE_URL}/chat/completions",
            headers=headers,
            json=data,
            stream=True,
            timeout=120
        )
        
        for line in response.iter_lines():
            if line:
                line = line.decode('utf-8')
                if line.startswith('data: '):
                    data_str = line[6:]
                    if data_str == '[DONE]':
                        break
                    try:
                        chunk = json.loads(data_str)
                        if 'choices' in chunk and len(chunk['choices']) > 0:
                            delta = chunk['choices'][0].get('delta', {})
                            content = delta.get('content', '')
                            if content:
                                yield f"data: {json.dumps({'content': content}, ensure_ascii=False)}\n\n"
                    except json.JSONDecodeError:
                        continue
                        
    except Exception as e:
        print(f"流式响应生成失败: {e}")
        yield f"data: {json.dumps({'content': '抱歉，服务暂时不可用。'}, ensure_ascii=False)}\n\n"

@router.post("/ask/stream")
def ask_stream(question: Question, current_user: dict = Depends(get_current_user), db: Session = Depends(lambda: SessionLocal())):
    """流式问答接口"""
    print(f"收到流式问答请求: {question.question}")
    
    # 判断是否是打招呼或闲聊
    if is_greeting(question.question):
        prompt = CHAT_PROMPT_TEMPLATE.format(question=question.question)
    elif not is_safety_related(question.question):
        prompt = CHAT_PROMPT_TEMPLATE.format(question=question.question)
    elif is_knowledge_question(question.question):
        # 知识科普类问题，使用知识科普模板
        docs = rag.retrieve(question.question, top_k=5)
        context = "\n\n".join(docs) if docs else "无相关参考资料。"
        prompt = KNOWLEDGE_PROMPT_TEMPLATE.format(question=question.question, context=context)
    else:
        # 隐患报告类问题，使用RAG流程
        docs = rag.retrieve(question.question, top_k=5)
        context = "\n\n".join(docs) if docs else "无相关参考资料。"
        prompt = SERIOUS_SAFETY_PROMPT_TEMPLATE.format(question=question.question, context=context)
    
    # 保存问答记录（空答案，后续会更新）
    record = QARecord(
        user_id=current_user["user_id"],
        question=question.question,
        answer="",
        risk_level="待分析"
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    
    # 返回流式响应
    return StreamingResponse(
        generate_stream_response(prompt),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )