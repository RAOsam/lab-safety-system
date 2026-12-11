"""纯文本化的断言。

背景：README 承诺"纯文本输出，禁止 Markdown"，但 prompt 里的要求管不住模型。
20 题评测里有 3 题吐了 `**` 或行首 `- `（Q12/Q13 是列表，Q19 是加粗）。
所以出口做确定性清洗，这里锁住清洗行为，尤其流式那种被分片切开的情况。
"""
from app.plaintext import StreamSanitizer, to_plain_text


def test_bold_is_removed():
    assert to_plain_text("这是**重点**内容") == "这是重点内容"


def test_heading_marker_is_removed():
    assert to_plain_text("## 一、现场处置") == "一、现场处置"


def test_bullet_becomes_middle_dot():
    assert to_plain_text("- 关闭阀门\n- 通风") == "· 关闭阀门\n· 通风"


def test_plain_text_passes_through_unchanged():
    src = "隐患类型：消防器材失效\n风险等级：高"
    assert to_plain_text(src) == src


def test_indented_bullet_is_also_handled():
    assert to_plain_text("   - 检查压力表") == "· 检查压力表"


def _run(chunks):
    s = StreamSanitizer()
    out = "".join(s.feed(c) for c in chunks)
    return out + s.flush()


def test_stream_splits_bold_across_chunks():
    """`**` 被切成两半是最容易漏的情况。"""
    assert _run(["这是", "*", "*重要", "*", "*内容"]) == "这是重要内容"


def test_stream_splits_bullet_at_line_start():
    assert _run(["\n", "-", " ", "关闭阀门"]) == "\n· 关闭阀门"


def test_stream_heading_across_chunks():
    assert _run(["#", "#", " 一、处置", "\n正文"]) == "一、处置\n正文"


def test_stream_never_emits_lone_double_star():
    out = _run(["**", "a", "**"])
    assert "**" not in out
    assert "a" in out


def test_single_asterisk_is_preserved_inside_text():
    # 单个 * 不是加粗，不该被吞掉（比如数学写法）
    assert "*" in _run(["a * b"])
