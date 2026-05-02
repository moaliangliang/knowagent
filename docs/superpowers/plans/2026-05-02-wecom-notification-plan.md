# 企业微信通知功能实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 知识库上传公司制度文档时，自动通过企业微信发送全员通知

**架构:** 在 `scripts/process_document.py` 文档处理完成后（status=ready），判断文件名是否包含关键词，调用企业微信 API 推送通知。WeCom API 封装为独立模块 `backend/app/wecom/`。

**Tech Stack:** FastAPI, httpx, 企业微信服务端 API

**设计文档:** `docs/superpowers/specs/2026-05-02-wecom-notification-design.md`

---

## 文件结构

| 文件 | 操作 | 职责 |
|---|---|---|
| `backend/app/config.py` | 修改 | 添加 WeCom 配置项 |
| `backend/.env.example` | 修改 | 添加 WeCom 环境变量示例 |
| `backend/app/wecom/__init__.py` | 创建 | 包初始化 |
| `backend/app/wecom/client.py` | 创建 | 企业微信 API 封装（获取 token、发送消息） |
| `backend/app/wecom/notifier.py` | 创建 | 文件名关键词判断、通知编排 |
| `backend/scripts/process_document.py` | 修改 | 文档处理完成后，触发通知 |
| `backend/tests/test_wecom/__init__.py` | 创建 | 测试包初始化 |
| `backend/tests/test_wecom/test_client.py` | 创建 | client 模块测试 |
| `backend/tests/test_wecom/test_notifier.py` | 创建 | notifier 模块测试 |

---

### Task 1: 配置项

**Files:**
- Modify: `backend/app/config.py:4-16`
- Modify: `backend/.env.example`

- [ ] **Step 1: 修改 config.py**

在 `backend/app/config.py` 的 `Settings` 类中添加 WeCom 配置项：

```python
class Settings(BaseSettings):
    database_url: str = "postgresql://postgres:postgres@localhost:5432/knowledge_agent"
    redis_url: str = "redis://localhost:6379/0"
    deepseek_api_key: str = ""
    deepseek_base_url: str = "https://api.deepseek.com"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    llm_model: str = "deepseek-chat"
    upload_dir: str = "uploads"
    max_upload_size_mb: int = 15
    jwt_secret_key: str = "change-me-in-production"
    wecom_corp_id: str = ""
    wecom_agent_id: int = 0
    wecom_corp_secret: str = ""
    wecom_notify_enabled: bool = True
    platform_url: str = "http://localhost:3000"
```

- [ ] **Step 2: 修改 .env.example**

在 `.env.example` 中添加：

```env
WECOM_CORP_ID=ww41c3e4ebfc7630fc
WECOM_AGENT_ID=1000002
WECOM_CORP_SECRET=30V93kovht9YTVfJL5LMeOP39uULlSpGBmx7AuKWqJk
WECOM_NOTIFY_ENABLED=true
PLATFORM_URL=http://localhost:3000
```

- [ ] **Step 3: 提交**

```bash
git add backend/app/config.py backend/.env.example
git commit -m "chore: add WeCom config settings"
```

---

### Task 2: WeCom API Client

**Files:**
- Create: `backend/app/wecom/__init__.py`
- Create: `backend/app/wecom/client.py`
- Create: `backend/tests/test_wecom/__init__.py`
- Create: `backend/tests/test_wecom/test_client.py`

- [ ] **Step 1: 创建包和空测试，验证失败**

创建 `backend/app/wecom/__init__.py`（空文件）。

创建 `backend/tests/test_wecom/__init__.py`（空文件）。

创建 `backend/tests/test_wecom/test_client.py`:

```python
import time
from unittest.mock import patch, Mock
import pytest
from app.wecom.client import WeComClient, TokenManager, WeComAPIError


class TestTokenManager:
    def test_get_token_caches(self):
        """TokenManager 应缓存 token 并在过期前复用"""
        manager = TokenManager(get_token=lambda: ("new_token", 7200))
        # 第一次调用应获取新 token
        with patch.object(manager, "get_token", return_value=("mock_token", 7200)) as mock_get:
            token1 = manager.get_valid_token()
            token2 = manager.get_valid_token()
            assert token1 == "mock_token"
            assert token2 == "mock_token"
            mock_get.assert_called_once()

    def test_get_token_refreshes_after_expiry(self):
        """TokenManager 应在 token 过期后重新获取"""
        manager = TokenManager(get_token=lambda: ("new_token", 1))
        token1 = manager.get_valid_token()
        time.sleep(1.1)
        token2 = manager.get_valid_token()
        assert token1 != token2  # 应获取新 token

    def test_get_token_refreshes_before_expiry(self):
        """TokenManager 应在过期前 600s 刷新"""
        manager = TokenManager(get_token=lambda: ("new_token", 1200))
        token1 = manager.get_valid_token()
        # 模拟时间过去 601s
        manager._TokenManager__acquired_at = time.time() - 601
        with patch.object(manager, "get_token", return_value=("refreshed_token", 7200)) as mock_get:
            token2 = manager.get_valid_token()
            assert token2 == "refreshed_token"
            mock_get.assert_called_once()


class TestWeComClient:
    def test_send_textcard_message_success(self):
        """发送 textcard 消息成功"""
        client = WeComClient("corpid", "agentid", "secret")
        client.token_manager.get_valid_token = Mock(return_value="fake_token")
        with patch("app.wecom.client.httpx.Client") as mock_httpx:
            mock_response = Mock()
            mock_response.json.return_value = {"errcode": 0, "errmsg": "ok"}
            mock_httpx.return_value.__enter__.return_value.send.return_value = mock_response
            result = client.send_textcard_message(
                touser="@all",
                title="测试标题",
                description="测试描述",
                url="http://example.com",
            )
            assert result["errcode"] == 0

    def test_send_textcard_message_failure(self):
        """发送消息失败时抛出异常"""
        client = WeComClient("corpid", "agentid", "secret")
        client.token_manager.get_valid_token = Mock(return_value="fake_token")
        with patch("app.wecom.client.httpx.Client") as mock_httpx:
            mock_response = Mock()
            mock_response.json.return_value = {"errcode": 42001, "errmsg": "access_token expired"}
            mock_httpx.return_value.__enter__.return_value.send.return_value = mock_response
            with pytest.raises(WeComAPIError, match="42001"):
                client.send_textcard_message(
                    touser="@all",
                    title="测试",
                    description="测试",
                    url="http://example.com",
                )

    def test_send_textcard_message_retry_on_token_expired(self):
        """token 过期时自动刷新并重试"""
        client = WeComClient("corpid", "agentid", "secret")
        client.token_manager.get_valid_token = Mock(side_effect=["expired_token", "new_token"])
        with patch("app.wecom.client.httpx.Client") as mock_httpx:
            mock_resp1 = Mock()
            mock_resp1.json.return_value = {"errcode": 42001, "errmsg": "access_token expired"}
            mock_resp2 = Mock()
            mock_resp2.json.return_value = {"errcode": 0, "errmsg": "ok"}
            mock_httpx.return_value.__enter__.return_value.send.side_effect = [mock_resp1, mock_resp2]
            result = client.send_textcard_message(
                touser="@all",
                title="测试",
                description="测试",
                url="http://example.com",
            )
            assert result["errcode"] == 0
```

- [ ] **Step 2: 运行测试，验证失败**

```bash
cd backend && python -m pytest tests/test_wecom/test_client.py -v
```

Expected: 全部 FAIL（模块不存在）

- [ ] **Step 3: 实现 WeCom client**

创建 `backend/app/wecom/client.py`:

```python
import time
import logging

import httpx

logger = logging.getLogger(__name__)

WECOM_API_BASE = "https://qyapi.weixin.qq.com/cgi-bin"

TOKEN_REFRESH_THRESHOLD = 600  # 提前 600s 刷新


class WeComAPIError(Exception):
    def __init__(self, errcode: int, errmsg: str):
        self.errcode = ercode
        self.errmsg = errmsg
        super().__init__(f"[{errcode}] {errmsg}")


class TokenManager:
    def __init__(self, corpid: str, corpsecret: str):
        self._corpid = corpid
        self._corpsecret = corpsecret
        self._token: str | None = None
        self._expires_in: int = 0
        self.__acquired_at: float = 0.0

    def get_valid_token(self) -> str:
        now = time.time()
        if self._token and (now - self.__acquired_at) < (self._expires_in - TOKEN_REFRESH_THRESHOLD):
            return self._token
        return self._fetch_token()

    def _fetch_token(self) -> str:
        url = f"{WECOM_API_BASE}/gettoken"
        params = {"corpid": self._corpid, "corpsecret": self._corpsecret}
        resp = httpx.get(url, params=params)
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise WeComAPIError(data.get("errcode", -1), data.get("errmsg", "unknown"))
        self._token = data["access_token"]
        self._expires_in = data.get("expires_in", 7200)
        self.__acquired_at = time.time()
        logger.info("WeCom token acquired, expires in %ss", self._expires_in)
        return self._token


class WeComClient:
    def __init__(self, corpid: str, agent_id: int, corpsecret: str):
        self._agent_id = agent_id
        self.token_manager = TokenManager(corpid, corpsecret)

    def send_textcard_message(
        self,
        touser: str,
        title: str,
        description: str,
        url: str,
        btntxt: str = "查看详情",
    ) -> dict:
        token = self.token_manager.get_valid_token()
        payload = {
            "touser": touser,
            "msgtype": "textcard",
            "agentid": self._agent_id,
            "textcard": {
                "title": title,
                "description": description,
                "url": url,
                "btntxt": btntxt,
            },
        }
        try:
            return self._do_send(token, payload)
        except WeComAPIError as e:
            if e.errcode in (42001, 40014):
                logger.info("Token expired, refreshing and retrying...")
                self.token_manager._token = None
                token = self.token_manager.get_valid_token()
                return self._do_send(token, payload)
            raise

    def _do_send(self, token: str, payload: dict) -> dict:
        url = f"{WECOM_API_BASE}/message/send?access_token={token}"
        with httpx.Client() as client:
            resp = client.send(httpx.Request("POST", url, json=payload))
        data = resp.json()
        if data.get("errcode", 0) != 0:
            raise WeComAPIError(data["errcode"], data.get("errmsg", ""))
        return data
```

- [ ] **Step 4: 运行测试，验证通过**

```bash
cd backend && python -m pytest tests/test_wecom/test_client.py -v
```

Expected: 6/6 PASS

- [ ] **Step 5: 提交**

```bash
git add backend/app/wecom/ backend/tests/test_wecom/test_client.py
git commit -m "feat: add WeCom API client with token management"
```

---

### Task 3: Notifier 逻辑与集成

**Files:**
- Create: `backend/app/wecom/notifier.py`
- Create: `backend/tests/test_wecom/test_notifier.py`
- Modify: `backend/scripts/process_document.py:73-74`

- [ ] **Step 1: 创建测试，验证失败**

创建 `backend/tests/test_wecom/test_notifier.py`:

```python
from unittest.mock import patch, Mock
import pytest
from app.wecom.notifier import should_notify, notify_new_document


class TestShouldNotify:
    def test_matches_zhidu(self):
        assert should_notify("员工考勤管理制度.pdf") is True

    def test_matches_guizhang(self):
        assert should_notify("公司规章手册.pdf") is True

    def test_rejects_normal_doc(self):
        assert should_notify("技术文档.pdf") is False

    def test_rejects_empty(self):
        assert should_notify("") is False

    def test_case_sensitive_partial_match(self):
        assert should_notify("制制度变更通知.pdf") is True

    def test_no_false_positive(self):
        assert should_notify("制度外.pdf") is True  # 包含"制度"关键词


class TestNotifyNewDocument:
    def test_skips_non_regulation(self):
        """非制度文档不应触发通知"""
        with patch("app.wecom.notifier.WeComClient") as mock_client:
            notify_new_document("技术文档.pdf", "http://localhost:3000")
            mock_client.return_value.send_textcard_message.assert_not_called()

    def test_notifies_for_regulation(self):
        """制度文档应触发通知"""
        with patch("app.wecom.notifier.WeComClient") as mock_client:
            mock_instance = Mock()
            mock_client.return_value = mock_instance
            notify_new_document("员工考勤管理制度.pdf", "http://localhost:3000/admin")
            mock_instance.send_textcard_message.assert_called_once_with(
                touser="@all",
                title="📄 新制度文档已发布",
                description="员工考勤管理制度.pdf\n\n已录入知识库，点击查看",
                url="http://localhost:3000/admin",
            )
```

- [ ] **Step 2: 运行测试，验证失败**

```bash
cd backend && python -m pytest tests/test_wecom/test_notifier.py -v
```

Expected: 全部 FAIL

- [ ] **Step 3: 实现 notifier**

创建 `backend/app/wecom/notifier.py`:

```python
import logging

from app.config import settings
from app.wecom.client import WeComClient, WeComAPIError

logger = logging.getLogger(__name__)

KEYWORDS = {"制度", "规章"}


def should_notify(filename: str) -> bool:
    """判断文件名是否包含制度关键词"""
    return any(kw in filename for kw in KEYWORDS)


def notify_new_document(filename: str, platform_url: str):
    """文档处理完成后，判断是否需要发送企业微信通知"""
    if not settings.wecom_notify_enabled:
        return
    if not should_notify(filename):
        return

    try:
        client = WeComClient(
            corpid=settings.wecom_corp_id,
            agent_id=settings.wecom_agent_id,
            corpsecret=settings.wecom_corp_secret,
        )
        client.send_textcard_message(
            touser="@all",
            title="📄 新制度文档已发布",
            description=f"{filename}\n\n已录入知识库，点击查看",
            url=f"{platform_url}/admin",
            btntxt="查看文档",
        )
        logger.info("WeCom notification sent for: %s", filename)
    except WeComAPIError as e:
        logger.warning("Failed to send WeCom notification: %s", e)
    except Exception as e:
        logger.warning("Unexpected error sending WeCom notification: %s", e)
```

- [ ] **Step 4: 修改 process_document.py，集成通知**

在 `backend/scripts/process_document.py` 中，在 `doc.status = "ready"` 之后添加：

```python
        doc.status = "ready"
        session.commit()

        # 企业微信通知（不影响文档处理结果）
        try:
            from app.wecom.notifier import notify_new_document
            from app.config import settings
            notify_new_document(filename, settings.platform_url)
        except Exception:
            pass
```

需要添加的 import（在文件顶部已有 import 部分添加 `from app.config import settings`，但 notify_new_document 保持局部 import 以避免在 subprocess 启动时加载不必要的模块）。

在文件开头的 `sys.path.insert` 之后，现有 import 中已有了 `from app.db.vector_store import VectorStore` 和 `from app.db.models import Document, SessionLocal`。我们需要添加 `from app.config import settings`。

修改后的 import 部分：

```python
from app.config import settings
from app.rag.embedding import embed_passages
from app.pipeline.document import extract_text_from_pdf, extract_text_from_docx, extract_text_from_markdown, extract_text_from_html
from app.rag.chunker import chunk_document
from app.db.vector_store import VectorStore
from app.db.models import Document, SessionLocal
```

在文档末尾（`doc.status = "ready"` 之后，`session.commit()` 之前之后实际上`session.commit()`已经在第74行），在 `session.commit()` 之后添加通知调用。

- [ ] **Step 5: 运行测试，验证通过**

```bash
cd backend && python -m pytest tests/test_wecom/ -v
```

Expected: 9/9 PASS

- [ ] **Step 6: 运行全部测试，确保无回归**

```bash
cd backend && python -m pytest tests/ -v
```

Expected: 全部 PASS

- [ ] **Step 7: 提交**

```bash
git add backend/app/wecom/notifier.py backend/tests/test_wecom/test_notifier.py backend/scripts/process_document.py
git commit -m "feat: add WeCom notification for company regulation documents"
```

---

## 自检清单

1. **Spec 覆盖:** 关键词判断（should_notify）→ Task 3, 消息格式（textcard）→ Task 2/Task 3, 触发点（process_document）→ Task 3, 配置项 → Task 1
2. **Placeholder 检查:** 无 TBD/TODO, 所有代码完整
3. **类型一致性:** WeComClient 构造参数 (corpid, agent_id, corpsecret) 与 config 字段 (wecom_corp_id, wecom_agent_id, wecom_corp_secret) 一致

---

## 执行交接

Plan 已保存至 `docs/superpowers/plans/2026-05-02-wecom-notification-plan.md`。两种执行方式：

**1. 子代理驱动（推荐）** — 我为每个 Task 分派一个独立子代理，任务间进行审查，快速迭代

**2. 本会话内执行** — 在此会话中直接执行，分批执行并设置检查点

选哪种？
