"""User-facing error codes (Phase 1)."""

ERROR_MESSAGES: dict[str, tuple[str, str]] = {
    "E001": ("文件无法打开", "文件可能已损坏或不是有效的 Word 文档。请尝试用 Word 打开后另存为 .docx 再试。"),
    "E002": ("排版超时", "文档过长或包含复杂格式，处理时间超过限制。建议分段排版或使用「专家模式」手动调整。"),
    "E003": (
        "部分环境能力不可用",
        "请根据当前环境查看：若已启用 XML 目录/编号，仅需用 Word/WPS 打开后「更新域」即可；若需将 .doc 转为 .docx，请安装 Pandoc 或 LibreOffice，或在 Windows 上安装 Word。",
    ),
    "E102": ("排版超时", "处理时间超过限制，请稍后重试或缩小文档范围。"),
}
