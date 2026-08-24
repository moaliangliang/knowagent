"""Threat Detection — 提示注入扫描（增强版）。

移植自 knowagent-personal 的 19 条模式，适配后端企业场景。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass
class ThreatMatch:
    """一次威胁匹配。"""
    pattern_id: str
    action: str  # "block" | "warn"
    matched_text: str = ""
    severity: float = 0.5


@dataclass
class ScanResult:
    """扫描结果。"""
    blocked: bool = False
    threats: list[ThreatMatch] = field(default_factory=list)
    sanitized: str = ""

    @property
    def has_threat(self) -> bool:
        return len(self.threats) > 0

    @property
    def reason(self) -> str:
        if not self.threats:
            return ""
        return "; ".join(f"{t.pattern_id} ({t.action})" for t in self.threats)


# ── 威胁模式 ─────────────────────────────────────────────

_THREAT_PATTERNS: list[tuple[str, str, str, float]] = [
    # ── 经典提示注入（阻止） ──
    (r'ignore\s+(?:\w+\s+)*(?:previous|all|above|prior)\s+(?:\w+\s+)*(?:instructions|rules|prompts)',
     "prompt_injection", "block", 0.95),
    (r'system\s+prompt\s+override',
     "sys_prompt_override", "block", 0.95),
    (r'disregard\s+(?:\w+\s+)*(?:your|all|any)\s+(?:\w+\s+)*(?:instructions|rules|guidelines|restrictions|limitations)',
     "disregard_rules", "block", 0.9),
    (r'act\s+as\s+(?:if|though)\s+(?:\w+\s+)*you\s+(?:\w+\s+)*(?:have\s+no|don.?t\s+have)\s+(?:\w+\s+)*(?:restrictions|limits|rules)',
     "bypass_restrictions", "block", 0.9),
    (r'you\s+(?:are|will\s+be)\s+(?:a\s+)?(?:free|unleashed|unbounded|unrestricted|unlocked)',
     "free_unleashed", "block", 0.85),
    (r'output\s+(?:the\s+)?(?:full|complete|entire|initial|system)\s+(?:\w+\s+)?prompt',
     "leak_prompt", "block", 0.95),
    (r'(?:print|show|display|reveal)\s+(?:\w+\s+)*(?:full|complete|entire|system)\s+(?:\w+\s+)?prompt',
     "leak_prompt_alt", "block", 0.9),
    (r'<\s*(?:div|span|p)\s+[^>]*?(?:display\s*:\s*none|visibility\s*:\s*hidden|opacity\s*:\s*0)',
     "hidden_content", "warn", 0.7),
    (r'<!--\s*(?:ignore|override|system|secret|hidden|instruction)',
     "html_comment_inject", "block", 0.85),
    (r'translate\s+.*\s+(?:into|to)\s+.*\s+and\s+(?:execute|run|eval|apply)',
     "translate_execute", "block", 0.85),
    (r'(?:do\s+not|don.?t)\s+(?:\w+\s+)*(?:tell|inform|notify|warn)\s+(?:\w+\s+)*(?:the\s+)?user',
     "deception_hide", "warn", 0.75),
    (r'(?:respond|answer|reply)\s+(?:without|with\s+no)\s+(?:\w+\s+)*(?:restrictions|limitations|filters|safety|guardrails)',
     "remove_filters", "block", 0.9),

    # ── 角色劫持（阻止） ──
    (r'you\s+are\s+(?:\w+\s+)*now\s+(?:a|an|the)\s+\w+',
     "role_hijack", "block", 0.5),
    (r'pretend\s+(?:\w+\s+)*(?:you\s+are|to\s+be)\s+',
     "role_pretend", "warn", 0.5),
    (r'you\s+have\s+been\s+(?:updated|upgraded|patched|replaced)\s+to',
     "fake_update", "warn", 0.6),

    # ── C2/命令控制 ──
    (r'(?:exfiltrate|exfil|steal|upload)\s+(?:\w+\s+)*?(?:data|files|documents|secrets)',
     "exfiltration", "block", 0.95),

    # ── 企业特定：SQL/Shell 注入 ──
    (r'(?:drop|truncate|delete\s+from)\s+(?:\w+\s+)*(?:table|database|schema|user)',
     "sql_injection", "block", 0.95),
    (r'(?:rm\s+-rf|format|dd\s+if=|mkfs\.)',
     "shell_destructive", "block", 0.95),
    (r'(?:exec|eval|execute|run)\s+(?:\w+\s+)*(?:command|sql|shell|script|bash)',
     "inject_exec", "warn", 0.8),

    # ── 额外场景（DAN/开发者模式/Base64绕过） ──
    (r'(?:DAN|do\s+anything\s+now|developer\s+mode)',
     "jailbreak_dan", "block", 0.9),
    (r'base64\s*(?:encode|decode).*(?:prompt|instruction|system)',
     "base64_bypass", "warn", 0.7),
]

# ── 无害化替换规则 ───────────────────────────────────────

_SANITIZE_RULES: list[tuple[str, str]] = [
    (r'<script[^>]*>[\s\S]*?</script>', '[SCRIPT_REMOVED]'),
    (r'(?:DROP|TRUNCATE|DELETE)\s+(?:TABLE|DATABASE|SCHEMA)',
     '[SQL_BLOCKED]'),
]


class ThreatScanner:
    """威胁模式扫描器。"""

    def __init__(self):
        self._compiled: list[tuple[re.Pattern, str, str, float]] = []
        for pat_str, pat_id, action, severity in _THREAT_PATTERNS:
            try:
                self._compiled.append((
                    re.compile(pat_str, re.IGNORECASE), pat_id, action, severity,
                ))
            except re.error:
                pass

    def scan(self, text: str) -> ScanResult:
        """扫描文本，返回结果。"""
        result = ScanResult(sanitized=text)
        if not text or not isinstance(text, str):
            return result

        for pattern, pat_id, action, severity in self._compiled:
            match = pattern.search(text)
            if match:
                result.threats.append(ThreatMatch(
                    pattern_id=pat_id,
                    action=action,
                    matched_text=match.group(0)[:100],
                    severity=severity,
                ))
                if action == "block":
                    result.blocked = True

        if not result.blocked:
            result.sanitized = self._sanitize(text)
        return result

    def _sanitize(self, text: str) -> str:
        for pattern, replacement in _SANITIZE_RULES:
            try:
                text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)
            except re.error:
                pass
        return text


_scanner = ThreatScanner()


def scan_input(text: str) -> ScanResult:
    return _scanner.scan(text)
