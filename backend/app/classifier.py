"""问题分类：闲聊 / 安全知识 / 隐患报告。

从 routers/qa.py 抽出来，原因有两个：
1. 这里全是纯字符串逻辑，不该被 rag_engine 的模型加载绑架，抽出来才能秒级单测；
2. 分类规则本身有 bug（灭火器被判成闲聊），需要独立可测的落点。

注意：本模块不得 import 任何重量级依赖（chromadb / torch / sentence_transformers）。
"""

# 打招呼、闲聊
GREETING_KEYWORDS = [
    "你好", "您好", "嗨", "Hello", "Hi", "早上好", "下午好", "晚上好",
    "拜拜", "再见", "谢谢", "感谢", "你是谁", "介绍一下",
]

# 安全相关名词。缺一个词，问题就会被甩进闲聊模板，由 LLM 自由发挥。
SAFETY_KEYWORDS = [
    "安全", "隐患", "风险", "危险", "泄漏", "火灾", "爆炸", "中毒", "腐蚀",
    "防护", "应急", "事故", "急救", "泄漏处理", "安全操作", "防护措施", "安全规程",
    # 2026-12-11 补：这些是实验室安全里最常被问的具体物件/场景，
    # 缺了它们 "如何正确使用灭火器" 会被判成闲聊，进而让 LLM 套用隐患模板。
    "灭火器", "消防", "气瓶", "试剂",
]

# 设备操作相关
EQUIPMENT_KEYWORDS = [
    "设备", "仪器", "仪器使用", "操作", "使用方法", "注意事项",
    "维护", "保养", "校准", "调试",
]

# 知识科普类关键词（问规范、问知识，不是报告隐患）
KNOWLEDGE_KEYWORDS = [
    "有哪些", "什么是", "如何", "怎么", "规范", "规程", "标准", "要求",
    "注意事项", "基本", "常见", "介绍", "方法", "步骤", "说明", "作用",
    "功能", "用途", "区别", "比较", "分类", "种类", "类型", "组成",
    "结构", "原理", "为什么", "流程", "处理", "存放", "使用", "操作", "安全要求",
]

# 只有这些词才是"在报告一个正在发生的隐患"，不是"在问知识"
HAZARD_KEYWORDS = [
    "隐患", "泄漏", "火灾", "爆炸", "中毒", "事故", "紧急", "报警", "求救", "伤亡",
]

# 出现这些词说明用户在问"怎么做"，即便撞上 HAZARD_KEYWORDS 也按知识题处理
KNOWLEDGE_INDICATORS = [
    "如何", "怎么", "处理方法", "处理流程", "应该", "步骤", "规范",
]


def is_greeting(question: str) -> bool:
    """判断是否是打招呼或闲聊。"""
    question_lower = (question or "").lower().strip()
    return any(kw.lower() in question_lower for kw in GREETING_KEYWORDS)


def is_safety_related(question: str) -> bool:
    """判断是否与实验室安全相关。"""
    question_lower = (question or "").lower()
    if any(kw in question_lower for kw in SAFETY_KEYWORDS):
        return True
    if any(kw in question_lower for kw in EQUIPMENT_KEYWORDS):
        return True
    return False


def is_knowledge_question(question: str) -> bool:
    """判断是否是知识科普类问题（问知识，不是报告隐患）。"""
    question_lower = (question or "").lower()

    has_hazard = any(kw in question_lower for kw in HAZARD_KEYWORDS)
    has_knowledge = any(kw in question_lower for kw in KNOWLEDGE_KEYWORDS)

    if has_hazard and has_knowledge:
        # 既撞危险词又撞知识词，看有没有"问方法"的信号
        return any(ind in question_lower for ind in KNOWLEDGE_INDICATORS)

    return has_knowledge
