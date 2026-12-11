"""把 LLM 输出压成纯文本。

README 承诺"纯文本输出，禁止 Markdown"，但只在 prompt 里写一句话管不住模型：
实测 20 题里有 3 题混进了行首 `- ` 列表或 `**` 加粗。

所以出口处做一次确定性的清洗，不依赖模型听话。

两个入口：
    to_plain_text(text)        整段文本，用于非流式
    StreamSanitizer            逐块喂，用于流式（`**` 可能被切在两个 chunk 之间）
"""
import re

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
_BOLD_EMPTY = re.compile(r"\*\*")
_BULLET = re.compile(r"(?m)^[ \t]*[-*+][ \t]+")
_HEADING = re.compile(r"(?m)^[ \t]*#{1,6}[ \t]+")
_BACKTICK = re.compile(r"`{1,3}")


def to_plain_text(text: str) -> str:
    """去掉 Markdown 标记，保留文字内容。"""
    if not text:
        return text

    out = _BOLD.sub(r"\1", text)   # **加粗** -> 加粗
    out = _BOLD_EMPTY.sub("", out)  # 落单的 **
    out = _HEADING.sub("", out)     # ## 标题 -> 标题
    out = _BULLET.sub("· ", out)    # - 列表 -> · 列表（保留可读的分行）
    out = _BACKTICK.sub("", out)
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out


class StreamSanitizer:
    """流式版的纯文本清洗。

    难点：`**` 和行首 `- ` 都可能被 TCP 分片切成两半。所以遇到"可能是标记
    开头"的字符时先扣住不吐，等下一块到了再决定。整段结束时用 flush() 收尾。
    """

    def __init__(self):
        self._pending = ""
        self._at_line_start = True

    def feed(self, chunk: str) -> str:
        buf = self._pending + (chunk or "")
        out = []
        i = 0
        n = len(buf)

        while i < n:
            ch = buf[i]

            if self._at_line_start:
                if ch in " \t":
                    out.append(ch)
                    i += 1
                    continue

                # 行首可能是列表符号或标题
                if ch in "-*+":
                    if i + 1 >= n:
                        break  # 等下一块判断
                    if buf[i + 1] in " \t":
                        out.append("· ")
                        i += 2
                        self._at_line_start = False
                        continue
                elif ch == "#":
                    j = i
                    while j < n and buf[j] == "#":
                        j += 1
                    if j >= n:
                        break  # 等下一块
                    if buf[j] in " \t":
                        i = j + 1  # 丢掉 # 和空格
                        continue

            # 加粗标记
            if ch == "*":
                if i + 1 >= n:
                    break  # 等下一块判断是不是 **
                if buf[i + 1] == "*":
                    i += 2
                    continue

            out.append(ch)
            self._at_line_start = ch == "\n"
            i += 1

        self._pending = buf[i:]
        return "".join(out)

    def flush(self) -> str:
        rest = self._pending.replace("**", "")
        self._pending = ""
        if rest:
            self._at_line_start = rest.endswith("\n")
        return rest
