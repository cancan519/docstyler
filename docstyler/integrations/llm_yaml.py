"""
Stage 2: Call LLM with structure JSON to generate standard YAML config.

Configuration (environment variables):
- DOCSTYLER_LLM_API_KEY: required; API key for the LLM provider.
- DOCSTYLER_LLM_BASE_URL: optional; base URL for OpenAI-compatible API (e.g. domestic LLM endpoints).
- DOCSTYLER_LLM_MODEL: optional; model name (default: gpt-4o-mini).

When API key is not set, the "AI 生成 YAML" / "从 docx 生成" buttons are disabled.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

import yaml

# Optional: validate generated YAML with DSL loader
try:
    from docstyler.dsl.yaml_loader import load_dsl_config_from_raw
except ImportError:
    load_dsl_config_from_raw = None


def _get_prompts_dir() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
        return base / "docstyler" / "prompts"
    return Path(__file__).resolve().parents[1] / "prompts"


def get_system_prompt() -> str:
    """Load production system prompt from file, with fallback to minimal embedded prompt."""
    path = _get_prompts_dir() / "docx_to_yaml_system.txt"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return """你是一名 Word 文档版式解析专家。任务：根据用户提供的 docx 文档结构信息（JSON），生成 DocStyler 可用的 YAML 排版规则。
输出要求：只输出合法 YAML，不要 Markdown、不要解释、不要 JSON。无法确定的字段使用 null。"""


def get_llm_config() -> Tuple[Optional[str], Optional[str], str]:
    """
    Returns (base_url, api_key, model).
    base_url or api_key None means LLM is not configured.
    """
    base_url = os.environ.get("DOCSTYLER_LLM_BASE_URL", "https://dashscope.aliyuncs.com/compatible-mode/v1").strip() or None
    api_key = os.environ.get("DOCSTYLER_LLM_API_KEY", "sk-421ac896cccf4751981df80c5b554397").strip() or None
    # model = os.environ.get("DOCSTYLER_LLM_MODEL", "gpt-4o-mini").strip()
    model = os.environ.get("DOCSTYLER_LLM_MODEL", "qwen3-max").strip()
    return base_url, api_key, model


def is_llm_configured() -> bool:
    """True if API key and base URL are set (or default OpenAI endpoint can be used)."""
    base_url, api_key, _ = get_llm_config()
    if api_key is None or not api_key:
        return False
    if base_url is None or not base_url:
        return True
    return True


def _extract_yaml_from_response(text: str) -> str:
    """Remove markdown code fences if present; return trimmed YAML body."""
    text = (text or "").strip()
    if not text:
        return ""
    pattern = re.compile(r"^```(?:yaml|yml)?\s*\n?(.*?)\n?```\s*$", re.DOTALL)
    m = pattern.search(text)
    if m:
        return m.group(1).strip()
    if text.startswith("```"):
        lines = text.split("\n")
        start = 0
        for i, line in enumerate(lines):
            if line.strip().startswith("```"):
                start = i + 1
                break
        end = len(lines)
        for i in range(len(lines) - 1, start - 1, -1):
            if lines[i].strip() == "```":
                end = i
                break
        return "\n".join(lines[start:end]).strip()
    return text


def generate_yaml_from_structure_json(
    structure_json: str,
    *,
    system_prompt: Optional[str] = None,
    validate_with_dsl: bool = True,
    timeout_seconds: int = 120,
) -> Tuple[Dict[str, Any], Optional[str]]:
    """
    Call LLM with structure JSON; return (yaml_dict, error_message).

    On success: error_message is None, yaml_dict is the parsed YAML.
    On failure: error_message is set, yaml_dict may still be the raw parsed dict if only validation failed.
    """
    base_url, api_key, model = get_llm_config()
    if not api_key:
        return {}, "未配置 LLM：请设置环境变量 DOCSTYLER_LLM_API_KEY（以及可选的 DOCSTYLER_LLM_BASE_URL、DOCSTYLER_LLM_MODEL）。"

    system = (system_prompt or get_system_prompt()).strip()
    user_content = structure_json.strip()
    if not user_content:
        return {}, "输入为空：需要提供文档结构 JSON。"

    try:
        from openai import OpenAI
    except ImportError:
        return {}, "未安装 openai 包，请执行: pip install openai"

    client_kw: Dict[str, Any] = {"api_key": api_key}
    if base_url:
        client_kw["base_url"] = base_url
    client = OpenAI(**client_kw)

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": "请根据以下 docx 文档结构信息，生成符合 DocStyler 规范的 YAML 配置。\n\n" + user_content},
            ],
            timeout=timeout_seconds,
        )
    except Exception as e:
        return {}, f"LLM 调用失败: {e}"

    choice = response.choices[0] if response.choices else None
    if not choice or not getattr(choice, "message", None):
        return {}, "LLM 返回为空。"

    content = (choice.message.content or "").strip()
    yaml_body = _extract_yaml_from_response(content)
    if not yaml_body:
        return {}, "LLM 返回中未找到有效 YAML 内容。"

    try:
        data = yaml.safe_load(yaml_body)
    except yaml.YAMLError as e:
        return {}, f"YAML 解析失败: {e}"

    if not isinstance(data, dict):
        return {}, "YAML 根节点必须是对象（字典）。"

    if validate_with_dsl and load_dsl_config_from_raw is not None:
        try:
            load_dsl_config_from_raw(data)
        except Exception as e:
            return data, f"DSL 校验警告（YAML 已解析，可保存后手动修改）: {e}"

    return data, None
