from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Severity = Literal["info", "warn", "error"]


@dataclass(frozen=True)
class ErrorCode:
    code: str
    severity: Severity
    title: str
    user_message: str
    action_hint: str = ""


ERRORS: dict[str, ErrorCode] = {
    "E101": ErrorCode(
        code="E101",
        severity="error",
        title="文档加载失败",
        user_message="输入文件无法作为有效的 .docx 打开。",
        action_hint="请用 Microsoft Word 打开后“另存为 .docx”再试；若是 .doc 需先转换。",
    ),
    "E102": ErrorCode(
        code="E102",
        severity="error",
        title="处理超时",
        user_message="文档过于复杂或内容过多，处理已超时中止。",
        action_hint="建议拆分文档、关闭部分选项，或在 Windows+Word 环境下尝试兼容/降级路径。",
    ),
    "W201": ErrorCode(
        code="W201",
        severity="warn",
        title="检测到浮动对象",
        user_message="检测到浮动图片等复杂对象，已采取保守处理（不改变布局）。",
        action_hint="如最终效果不稳定，建议将浮动对象改为“嵌入型”或手动检查相关段落。",
    ),
    "W202": ErrorCode(
        code="W202",
        severity="warn",
        title="检测到文本框",
        user_message="检测到文本框内容，已尽量对内部段落应用样式。",
        action_hint="若存在嵌套/复杂文本框，可能仍需人工复核。",
    ),
    "W203": ErrorCode(
        code="W203",
        severity="warn",
        title="检测到嵌套表格",
        user_message="检测到嵌套表格，内层表格可能无法完全自动排版。",
        action_hint="建议尽量避免嵌套表格，或拆分为多个表格后再运行。",
    ),
}


def format_error(code: str) -> str:
    c = ERRORS.get(code)
    if not c:
        return code
    hint = f"\n建议：{c.action_hint}" if c.action_hint else ""
    return f"{c.code} {c.title}\n{c.user_message}{hint}"

