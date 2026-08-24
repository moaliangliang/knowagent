"""Windchill OData 测试公共配置。

关键处理：
- 本机 psycopg2 无可用二进制（x86_64 vs arm64），stub app.rag.retriever
  绕开 app.agent.tools 顶层的 psycopg2 import 链
- patch app.windchill.client.create_client_from_settings，为工具层测试
  提供可配置的 Mock client（tools.py 的函数内 from-import 每次从该模块取）
"""

import os
import sys
import types
from unittest.mock import Mock, patch

import pytest

# nodes.py 顶层构造 OpenAI client，需要 api_key（测试环境用占位）
os.environ.setdefault("DEEPSEEK_API_KEY", "sk-test-placeholder")

from .helpers import call_tool  # noqa: F401  (测试用)


# ── Stub app.rag.retriever（避免 psycopg2 架构问题）──────────

class _FakeRetriever:
    """最小可用的假检索器（知识检索不在 OData 测试范围）。"""

    def retrieve(self, query, **kwargs):
        return []


_fake_rag = types.ModuleType("app.rag.retriever")
_fake_rag.HybridRetriever = lambda: _FakeRetriever()
_fake_rag.rewrite_query = lambda query, **kw: query
sys.modules.setdefault("app.rag.retriever", _fake_rag)


# 被测模块（必须在 stub 之后导入）
from app.agent import tools as tools_mod  # noqa: E402


# ── Fixtures ───────────────────────────────────────────────

@pytest.fixture
def wc_client():
    """Mock Windchill client。

    tools.py 的函数内 `from app.windchill.client import create_client_from_settings`
    每次执行时从模块属性取，因此 patch 该属性即可全局生效。
    返回的 Mock client 方法默认返回 Mock，需按用例配置 return_value。
    """
    client = Mock()
    with patch("app.windchill.client.create_client_from_settings", return_value=client):
        yield client


@pytest.fixture
def wc_client_raises():
    """create_client_from_settings 本身抛异常（连接失败场景）。"""
    with patch(
        "app.windchill.client.create_client_from_settings",
        side_effect=RuntimeError("connection refused"),
    ):
        yield
