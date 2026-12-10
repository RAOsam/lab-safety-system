"""问题分类器断言。

这批用例的目的不是覆盖率，是钉住三条曾经出过错的行为：
1. 安全名词（灭火器）必须被认成安全题，否则会被甩进闲聊模板；
2. 问方法（如何/怎么）必须走知识模板，不能被套上隐患格式；
3. 真正在报告隐患的陈述句，必须仍然走隐患模板。
"""
from app.classifier import is_greeting, is_knowledge_question, is_safety_related


def test_greeting_is_detected():
    assert is_greeting("你好")


def test_question_containing_safety_noun_is_not_greeting():
    assert not is_greeting("如何正确使用灭火器？")


def test_fire_extinguisher_counts_as_safety_related():
    # 回归点：补 SAFETY_KEYWORDS 之前这里返回 False。
    # 后果是问题落入 CHAT_PROMPT_TEMPLATE，由 LLM 自由发挥，
    # 结果被 batch_test 记成 is_hazard=True（见 scripts/test_result.json 第 3 条）。
    assert is_safety_related("如何正确使用灭火器？")


def test_fire_extinguisher_is_knowledge_not_hazard():
    assert is_knowledge_question("如何正确使用灭火器？") is True


def test_leak_emergency_procedure_is_knowledge():
    assert is_knowledge_question("发生化学品泄漏应该如何处理？") is True


def test_gas_cylinder_storage_is_knowledge():
    assert is_knowledge_question("气瓶存放有哪些安全要求？") is True


def test_hazard_statement_is_not_knowledge():
    assert is_knowledge_question("现场有安全隐患，赶紧处置") is False


def test_hazard_report_without_question_words_is_not_knowledge():
    assert is_knowledge_question("3号实验台试剂瓶倾倒") is False
