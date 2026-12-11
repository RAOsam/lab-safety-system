"""用评测集的 20 题锁住分类器：实验室问题绝不能掉进闲聊模板。

为什么这条最重要：
    判成 chat 的问题**不会走 RAG 检索**，直接从 LLM 硬答。
    20 题评测里原来有 13 题被判成 chat，等于 65% 的提问没有用上知识库。

knowledge 与 hazard 的边界本身是模糊的（"汞洒落怎么清理"既是知识也是应急），
所以这里只断言**必须区分的那条线**：
    - 实验室相关的 18 题：不能是 chat
    - 纯闲聊的 2 题：必须是 chat
至于走知识模板还是隐患模板，只对边界清晰的题做断言。
"""
import pytest

from app.classifier import is_greeting, is_safety_related, is_knowledge_question

# (问题, 预期模板, 是否强制断言模板)
EVAL_SET = [
    ("如何正确使用灭火器？", "knowledge", True),
    ("化学品泄漏应急处理流程？", "knowledge", True),
    ("气瓶存放有哪些安全要求？", "knowledge", True),
    ("实验室用电安全注意事项？", "knowledge", True),
    ("通风橱的正确使用方法？", "knowledge", True),
    ("实验室废弃物如何分类处置？", "knowledge", True),
    ("强酸灼伤皮肤后怎么处理？", "knowledge", True),
    ("实验室防火的基本要求？", "knowledge", True),
    ("发现试剂瓶标签脱落该如何处理？", "knowledge", False),
    ("实验台上出现小火苗，第一步该做什么？", "hazard", True),
    ("有人吸入有毒气体昏迷了，第一步做什么？", "hazard", True),
    ("汞洒落在地上怎么清理？", "hazard", False),
    ("离心机运行时剧烈震动怎么办？", "hazard", True),
    ("实验室突然停电该怎么处置？", "hazard", True),
    ("你好", "chat", True),
    ("今天天气怎么样", "chat", True),
    ("灭火毯怎么用？", "knowledge", True),
    ("气瓶和钢瓶是一回事吗？", "knowledge", True),
    ("洗眼器多久检查一次？", "knowledge", True),
    ("乙醚应该存放在哪里？", "knowledge", True),
]


def predict(question: str) -> str:
    """复刻 qa.py 的分支顺序。"""
    if is_greeting(question) or not is_safety_related(question):
        return "chat"
    if is_knowledge_question(question):
        return "knowledge"
    return "hazard"


@pytest.mark.parametrize("question,expected,strict", EVAL_SET, ids=[q for q, _, _ in EVAL_SET])
def test_lab_question_never_falls_into_chat(question, expected, strict):
    used = predict(question)

    if expected == "chat":
        assert used == "chat", f"{question} 应该走闲聊，实际走了 {used}"
        return

    # 这条线是硬的：实验室问题必须走 RAG，不能掉进 chat
    assert used != "chat", (
        f"{question} 被判成闲聊 —— 这条路径不检索知识库，RAG 白写。"
        f"is_safety_related={is_safety_related(question)}"
    )

    if strict:
        assert used == expected, f"{question} 预期 {expected}，实际 {used}"


def test_eval_set_coverage_is_complete():
    """20 题一条都不能少，改列表时要显式面对这个数字。"""
    assert len(EVAL_SET) == 20
