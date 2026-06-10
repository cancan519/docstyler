from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, List, Mapping, Optional, Sequence, Tuple

from docx.document import Document as _Document

from docstyler.dsl.models import DslConfig, StructureRule
from docstyler.parser.docx_reader import ParagraphRef, collect_paragraphs


@dataclass(frozen=True)
class DslDecision:
    ref: ParagraphRef
    rule_name: Optional[str]
    target_style: Optional[str]


_REGEX_META = set("^$\\.*+?[](){}|")


def _looks_like_regex(s: str) -> bool:
    return any(ch in s for ch in _REGEX_META)


def _compile_detect(spec) -> List[Tuple[str, object]]:  # noqa: ANN001
    """
    Return a list of matchers:
    - ("regex", compiled_pattern)
    - ("keyword", substring)
    """
    if spec is None:
        return []
    # dict-form detect
    if isinstance(spec, Mapping):
        out: List[Tuple[str, object]] = []
        if "regex" in spec and isinstance(spec.get("regex"), str) and str(spec.get("regex")).strip():
            out.append(("regex", re.compile(str(spec.get("regex")).strip())))
        if "keyword" in spec and isinstance(spec.get("keyword"), str) and str(spec.get("keyword")).strip():
            out.append(("keyword", str(spec.get("keyword")).strip()))
        if "length" in spec and isinstance(spec.get("length"), Mapping):
            length = spec.get("length")
            min_len = length.get("min") if isinstance(length.get("min"), int) else None
            max_len = length.get("max") if isinstance(length.get("max"), int) else None
            out.append(("length", (min_len, max_len)))
        return out

    patterns: List[str]
    if isinstance(spec, str):
        patterns = [spec]
    else:
        patterns = list(spec)
    compiled: List[Tuple[str, object]] = []
    for s in patterns:
        if not isinstance(s, str) or not s.strip():
            continue
        ss = s.strip()
        if _looks_like_regex(ss):
            compiled.append(("regex", re.compile(ss)))
        else:
            compiled.append(("keyword", ss))
    return compiled


def _compile_structure_rules(rules: Sequence[StructureRule]) -> List[Tuple[StructureRule, List[Tuple[str, object]]]]:
    out: List[Tuple[StructureRule, List[Tuple[str, object]]]] = []
    for r in rules:
        out.append((r, _compile_detect(r.detect)))
    return out


def match_structure_rule(
    text: str,
    compiled_rules: Sequence[Tuple[StructureRule, List[Tuple[str, object]]]],
) -> Optional[StructureRule]:
    t = (text or "").strip()
    if not t:
        return None
    default_rule: Optional[StructureRule] = None
    for rule, patterns in compiled_rules:
        # DSL: rules without detect act as default fallback (e.g., paragraph: {style: Normal})
        if not patterns:
            if rule.style and default_rule is None:
                default_rule = rule
            continue
        for kind, matcher in patterns:
            if kind == "regex":
                if matcher.search(t):  # type: ignore[attr-defined]
                    return rule
            else:
                if kind == "length":
                    min_len, max_len = matcher  # type: ignore[misc]
                    n = len(t)
                    if min_len is not None and n < int(min_len):
                        continue
                    if max_len is not None and n > int(max_len):
                        continue
                    return rule
                if str(matcher) in t:
                    return rule
    return default_rule


def plan_paragraphs_by_dsl(doc: _Document, config: DslConfig, *, include_table_paragraphs: bool = True) -> List[DslDecision]:
    refs = collect_paragraphs(doc, include_table_paragraphs=include_table_paragraphs)
    compiled = _compile_structure_rules(config.structure)
    decisions: List[DslDecision] = []
    for ref in refs:
        p = ref.paragraph
        text = p.text or ""
        rule = match_structure_rule(text, compiled)
        decisions.append(
            DslDecision(
                ref=ref,
                rule_name=(rule.name if rule else None),
                target_style=(rule.style if rule and rule.style else None),
            )
        )
    return decisions

