from __future__ import annotations

import argparse
from pathlib import Path
import platform
import time

from docstyler.config.yaml_loader import load_config
from docstyler.engine.bleach import apply_reset, plan_paragraphs
from docstyler.engine.style_apply import apply_styles
from docstyler.output.writer import save_document
from docstyler.parser.docx_reader import load_docx


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="docstyler",
        description="DocStyler - 一键文档格式调整（含样式漂白）",
    )
    parser.add_argument("input", help="输入 .docx 文件路径")
    parser.add_argument(
        "-c",
        "--config",
        dest="config_path",
        required=True,
        help="YAML 配置文件路径",
    )
    parser.add_argument(
        "-o",
        "--output",
        dest="output_path",
        required=True,
        help="输出 .docx 文件路径",
    )
    parser.add_argument(
        "--bleach",
        action="store_true",
        help="启用样式漂白（scan→reset→apply）",
    )
    parser.add_argument(
        "--include-table-paragraphs",
        dest="include_table_paragraphs",
        choices=["true", "false"],
        help="覆盖 YAML 中 scope.include_table_paragraphs 设置",
    )
    parser.add_argument(
        "--benchmark",
        action="store_true",
        help="打印运行环境与耗时统计（用于性能基线/回归）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    input_path = Path(args.input)
    config_path = Path(args.config_path)
    output_path = Path(args.output_path)

    cfg = load_config(config_path)
    doc = load_docx(input_path)
    t0 = time.perf_counter()

    # Determine paragraph scope
    if args.include_table_paragraphs is None:
        include_tables = cfg.scope.include_table_paragraphs
    else:
        include_tables = args.include_table_paragraphs.lower() == "true"

    if args.bleach:
        # scan
        decisions = plan_paragraphs(doc, cfg)
        # reset
        preserve = set((cfg.bleach.preserve_run_styles or []))
        apply_reset(decisions, preserve_run_styles=preserve)

    # apply styles according to YAML (always run so手动样式调整也能生效)
    apply_styles(doc, cfg)

    save_document(doc, output_path)
    t1 = time.perf_counter()

    if args.benchmark:
        print("=== DocStyler Benchmark ===")
        print(f"os={platform.platform()}")
        print(f"python={platform.python_version()}")
        print(f"processor={platform.processor()}")
        print(f"input={input_path}")
        print(f"output={output_path}")
        print(f"elapsed_s={t1 - t0:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

