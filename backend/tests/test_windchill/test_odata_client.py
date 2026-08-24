"""Windchill OData Client 层测试。

验证 WindchillODataClient 的请求构造：
  - Basic 认证头 + 容器上下文头
  - 查询 URL（$filter/$top/$select）
  - CSRF nonce 获取/复用/刷新
  - HTTP 错误处理
Mock 方式：构造真实 client 后替换 _client 为 Mock，不发起真实网络请求。
"""

import base64

import httpx
import pytest

from app.windchill.client import WindchillODataClient, create_client_from_settings

from .helpers import make_response


@pytest.fixture
def client():
    """构造 client 并替换底层 HTTP 会话为 Mock。"""
    c = WindchillODataClient(
        base_url="http://wc:7380/Windchill/servlet/odata",
        username="wcadmin",
        password="wcsecret",
        context="Default",
    )
    c._client = httpx.Client()  # 占位，下面直接 patch
    return c


@pytest.fixture
def mock_http(client, monkeypatch):
    """Mock client 的底层 _client（get/post 方法）。"""
    from unittest.mock import Mock

    fake = Mock()
    monkeypatch.setattr(client, "_client", fake)
    return fake


# ══════════════════════════════════════════════════════════
# 认证与请求头
# ══════════════════════════════════════════════════════════

def test_basic_auth_and_context_header(client, mock_http):
    """GET 请求携带 Basic 认证头与容器上下文头。"""
    mock_http.get.return_value = make_response({"value": []})
    client.query_parts(search="MZ-")

    args, kwargs = mock_http.get.call_args
    headers = kwargs.get("headers") or args[1]
    expected = "Basic " + base64.b64encode(b"wcadmin:wcsecret").decode()
    assert headers["Authorization"] == expected
    assert headers["PTC-Applied-Container-Context"] == "Default"


def test_query_url_with_filter(client, mock_http):
    """query_parts 构造带 $filter/$top 的查询 URL。"""
    mock_http.get.return_value = make_response({"value": []})
    client.query_parts(search="MZ-001", limit=10)

    url = mock_http.get.call_args.args[0]
    assert "/ProdMgmt/Parts" in url
    assert "$filter=" in url and "MZ-001" in url
    assert "$top=10" in url


# ══════════════════════════════════════════════════════════
# CSRF Nonce 管理
# ══════════════════════════════════════════════════════════

def test_nonce_fetch_and_cache(client, mock_http):
    """_get_nonce 首次调用请求 CSRF Token 并缓存。"""
    mock_http.get.return_value = make_response({"NonceValue": "NONCE-1"})

    assert client._get_nonce() == "NONCE-1"
    assert client._get_nonce() == "NONCE-1"  # 第二次不重复请求
    assert mock_http.get.call_count == 1
    assert "/GetCSRFToken()" in mock_http.get.call_args.args[0]


def test_action_sends_csrf_header_and_refreshes(client, mock_http):
    """Action（POST）携带 CSRF_NONCE 头，成功后刷新 nonce。"""
    mock_http.get.return_value = make_response({"NonceValue": "NONCE-1"})
    mock_http.post.return_value = make_response({"value": [{"Number": "MZ-001"}]})

    client.create_part(name="新物料")

    post_args, post_kwargs = mock_http.post.call_args
    headers = post_kwargs.get("headers", {})
    assert headers.get("CSRF_NONCE") == "NONCE-1"
    assert headers.get("Content-Type") == "application/json"
    assert "/CreateParts" in post_args[0]
    # Action 成功后 nonce 被清除，下次 Action 重新获取
    assert client._nonce is None


# ══════════════════════════════════════════════════════════
# 错误处理
# ══════════════════════════════════════════════════════════

def test_http_error_raises(client, mock_http):
    """HTTP 4xx/5xx → 抛出 httpx.HTTPStatusError。"""
    resp = make_response({}, status=500)
    resp.raise_for_status.side_effect = httpx.HTTPStatusError(
        "500 Server Error", request=httpx.Request("GET", "http://x"), response=resp
    )
    mock_http.get.return_value = resp

    with pytest.raises(httpx.HTTPStatusError):
        client.query_parts(search="X")


def test_request_error_raises(client, mock_http):
    """网络层错误 → 抛出 httpx.RequestError。"""
    mock_http.get.side_effect = httpx.ConnectError("connection refused")

    with pytest.raises(httpx.RequestError):
        client.query_parts(search="X")


# ══════════════════════════════════════════════════════════
# 实体解析与 Action
# ══════════════════════════════════════════════════════════

def test_query_part_by_number_uses_filter(client, mock_http):
    """按编号查询物料：$filter 精确匹配。"""
    mock_http.get.return_value = make_response({"value": [{"Number": "MZ-001"}]})

    part = client.query_part_by_number("MZ-001")
    assert part["Number"] == "MZ-001"
    url = mock_http.get.call_args.args[0]
    assert "Number eq 'MZ-001'" in url


def test_create_client_from_settings_builds_url(monkeypatch):
    """create_client_from_settings 按配置拼接 OData base_url。"""
    # client.py 函数内 `from app.config import settings` → patch app.config.settings
    monkeypatch.setattr("app.config.settings", type("S", (), {
        "windchill_host": "10.0.0.1",
        "windchill_http_port": "7380",
        "windchill_odata_user": "wcadmin",
        "windchill_odata_password": "secret",
    })())
    client = create_client_from_settings()
    assert client.base_url == "http://10.0.0.1:7380/Windchill/servlet/odata"
    assert client.username == "wcadmin"
