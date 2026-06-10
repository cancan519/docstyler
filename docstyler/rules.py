from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from .loader import DetectionRule, InternalConfig
from .models import MatchResult, ParagraphContext


@dataclass
class _CompiledRule:
    src: DetectionRule
    include_regex: List[re.Pattern]
    exclude_regex: List[re.Pattern]


class RuleEngine:
    """
    Context-aware rule engine.

    It receives the normalized DetectionRule list, compiles regex patterns, and
    exposes a simple `match` API for paragraphs.
    """

    def __init__(self, config: InternalConfig):
        self._config = config
        self._compiled: List[_CompiledRule] = []

        # Precompile patterns and sort by priority (desc) then by role/level
        rules = list(config.rules)
        rules.sort(key=lambda r: (r.priority, (r.level or 0)), reverse=True)

        for rule in rules:
            include_regex: List[re.Pattern] = []
            exclude_regex: List[re.Pattern] = []
            for pat in rule.detect_patterns:
                try:
                    include_regex.append(re.compile(pat))
                except re.error:
                    continue
            for pat in rule.exclude_patterns:
                try:
                    exclude_regex.append(re.compile(pat))
                except re.error:
                    continue

            if include_regex:
                self._compiled.append(
                    _CompiledRule(src=rule, include_regex=include_regex, exclude_regex=exclude_regex)
                )

    def match(self, text: str, ctx: ParagraphContext) -> Optional[MatchResult]:
        """Return the best matching rule for a paragraph, or None."""
        stripped = (text or "").strip()
        if not stripped:
            return None

        for cr in self._compiled:
            rule = cr.src

            # Respect apply_to section constraints, if any.
            if rule.apply_to:
                section = rule.apply_to.get("section")
                if section and ctx.section != section:
                    continue

            # Apply include patterns
            matched = False
            for rgx in cr.include_regex:
                if rgx.search(stripped):
                    matched = True
                    break
            if not matched:
                continue

            # Apply exclude patterns
            excluded = False
            for rgx in cr.exclude_regex:
                if rgx.search(stripped):
                    excluded = True
                    break
            if excluded:
                continue

            return MatchResult(
                rule_id=rule.id,
                role=rule.role,
                level=rule.level,
                style_key=rule.apply_style_key,
            )

        return None

