"""问题分类：闲聊 / 安全知识 / 隐患应急。

从 routers/qa.py 抽出来，原因两个：
1. 这里全是纯字符串逻辑，不该被 rag_engine 的模型加载绑架，抽出来才能秒级单测；
2. 分类规则本身容易出错，需要独立可测的落点。

**为什么判成 chat 很致命**：chat 分支不调 rag.retrieve()，也就是不走知识库检索。
一份 20 题评测里原来有 13 题被判成 chat，等于 65% 的提问 RAG 白写。
所以这里的原则是：宁可多判成安全题，也不能把实验室问题漏进闲聊。

三条判定：
    is_greeting           打招呼
    is_safety_related     跟实验室安全沾边（决定走不走 RAG）
    is_knowledge_question 问方法/规范（知识模板）还是描述现场状况（隐患模板）

注意：本模块不得 import 任何重量级依赖（chromadb / torch / sentence_transformers）。
"""

# 打招呼、闲聊
GREETING_KEYWORDS = [
    "你好", "您好", "嗨", "Hello", "Hi", "早上好", "下午好", "晚上好",
    "拜拜", "再见", "谢谢", "感谢", "你是谁", "介绍一下",
]

# 实验室上下文：出现这些词基本可以确定是在问实验室的事
LAB_CONTEXT = [
    "实验", "实验室", "试剂", "化学", "样本", "器材", "危化", "操作台", "通风",
]

# 安全相关：事故、伤害、化学物质、设施、管理动作
SAFETY_KEYWORDS = [
    # 通用安全概念
    "安全", "隐患", "风险", "危险", "防护", "应急", "事故", "急救",
    "泄漏", "泄漏处理", "防护措施", "安全规程", "安全操作",
    # 火灾与消防
    "火灾", "防火", "消防", "灭火器", "灭火毯", "起火", "冒烟", "燃烧", "静电", "防爆",
    # 伤害与中毒
    "爆炸", "中毒", "腐蚀", "灼伤", "烫伤", "冻伤", "窒息", "昏迷", "过敏", "伤亡", "受伤",
    # 常见危险化学品
    "强酸", "强碱", "酸", "碱", "有机溶剂", "乙醚", "丙酮", "甲醇", "乙醇", "甲醛",
    "苯", "汞", "液氮", "氢气", "氧气", "氮气", "氯气", "氨",
    # 气瓶
    "气瓶", "钢瓶", "气瓶柜", "防倾倒",
    # 设施与器材
    "离心机", "通风橱", "洗眼器", "喷淋", "沙箱", "废液桶", "烘箱", "马弗炉",
    "灭菌锅", "高压灭菌", "超净台", "移液枪", "天平",
    # 废弃物与现场状态
    "废弃物", "废液", "固废", "废弃", "过期", "标签脱落", "洒落", "溢洒",
    "断电", "停电", "震动", "故障",
    # 管理动作
    "培训", "演练", "应急预案", "疏散", "警戒", "洗眼", "接地",
    "存放", "储存", "处理", "处置",
]

# 设备操作相关
EQUIPMENT_KEYWORDS = [
    "设备", "仪器", "仪器使用", "操作", "使用方法", "注意事项",
    "维护", "保养", "校准", "调试",
]

# 知识科普类关键词（问规范、问方法，不是报告现场状况）
KNOWLEDGE_KEYWORDS = [
    "有哪些", "什么是", "如何", "怎么", "规范", "规程", "标准", "要求",
    "注意事项", "基本", "常见", "介绍", "方法", "步骤", "说明", "作用",
    "功能", "用途", "区别", "比较", "分类", "种类", "类型", "组成",
    "结构", "原理", "为什么", "流程", "处理", "存放", "使用", "操作", "安全要求",
    "一回事", "多久", "哪里", "是否", "能不能", "规定", "制度", "检查",
]

# 只有这些词才是"在报告一个正在发生的状况"，不是"在问知识"
HAZARD_KEYWORDS = [
    "隐患", "泄漏", "火灾", "爆炸", "中毒", "事故", "紧急", "报警", "求救", "伤亡",
]

# 现场正在发生的信号。用于把"离心机剧烈震动怎么办"这类
# 描述眼前状况的问题推到隐患模板，而不是知识模板。
# 刻意不含"发生"——"发生泄漏应该如何处理"是在问方法，属知识题。
INCIDENT_MARKERS = [
    "突然", "正在", "出现", "有人", "已经", "剧烈", "冒烟", "起火",
    "洒落", "溢洒", "破裂", "昏迷", "昏倒", "摔倒", "报警",
]

# 出现这些词说明用户在问"怎么做"，即便撞上 HAZARD_KEYWORDS 也按知识题处理
KNOWLEDGE_INDICATORS = [
    "如何", "怎么", "处理方法", "处理流程", "应该", "步骤", "规范",
]


def _contains_any(text: str, words) -> bool:
    return any(w in text for w in words)


def is_greeting(question: str) -> bool:
    """判断是否是打招呼或闲聊。"""
    question_lower = (question or "").lower().strip()
    return _contains_any(question_lower, [w.lower() for w in GREETING_KEYWORDS])


def is_safety_related(question: str) -> bool:
    """判断是否与实验室安全相关——决定走不走 RAG 检索。

    宁可多判：漏判的代价是这个问题完全不检索知识库。
    """
    text = (question or "").lower()
    if _contains_any(text, LAB_CONTEXT):
        return True
    if _contains_any(text, SAFETY_KEYWORDS):
        return True
    if _contains_any(text, EQUIPMENT_KEYWORDS):
        return True
    return False


def is_knowledge_question(question: str) -> bool:
    """问方法/规范 -> True（知识模板）；描述现场状况 -> False（隐患模板）。"""
    text = (question or "").lower()

    # 现场信号优先：正在发生的事按应急处理，别拿科普腔回答
    if _contains_any(text, INCIDENT_MARKERS):
        return False

    has_hazard = _contains_any(text, HAZARD_KEYWORDS)
    has_knowledge = _contains_any(text, KNOWLEDGE_KEYWORDS)

    if has_hazard and has_knowledge:
        # 既撞危险词又撞知识词，看有没有"问方法"的信号
        return _contains_any(text, KNOWLEDGE_INDICATORS)

    return has_knowledge
