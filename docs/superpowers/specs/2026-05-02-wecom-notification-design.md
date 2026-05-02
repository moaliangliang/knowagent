# 企业微信通知功能设计文档

> **功能:** 知识库上传公司制度文档时，通过企业微信发送全员通知

**目标:** 当文件名包含"制度"或"规章"的文档处理完成时，自动推送到企业微信群/全员

**架构:** FastAPI 后端在文档处理完成后，调用企业微信 API 发送消息通知

**技术栈:** 企业微信服务端 API (work.weixin.qq.com), FastAPI, requests/httpx

---

## 需求

1. 知识库上传文档，处理完成后检查文件名
2. 文件名包含 `制度` 或 `规章` 关键词 → 推送全员消息
3. 文件名不包含 → 跳过，不做处理
4. 消息内容包含文档名称和链接

## 架构

```
上传文档 → scripts/process_document.py 处理完成 (status=completed)
                ↓ 文件名含"制度"/"规章"？
                ├── 否 → 结束
                └── 是 → wecom/client.py → 获取 access_token → 发全员消息
```

## 模块设计

### 新增目录: `backend/app/wecom/`

| 文件 | 职责 |
|---|---|
| `__init__.py` | 包初始化 |
| `client.py` | 企业微信 API 封装（获取 token、发送应用消息） |
| `notifier.py` | 通知逻辑：判断文件名、格式化消息、调用 client 发送 |

### client.py

```python
企业微信 API：
- 获取 token: POST /cgi-bin/gettoken?corpid=ID&corpsecret=SECRET
- 发送消息: POST /cgi-bin/message/send?access_token=TOKEN

获取 token 结果缓存到内存（默认 7200s 过期，提前 600s 刷新）

发送消息参数:
{
    "touser": "@all",
    "msgtype": "textcard",
    "agentid": AGENT_ID,
    "textcard": {
        "title": "📄 新制度文档已发布",
        "description": "文档名称\n时间\n点击查看",
        "url": "平台地址/admin",
    }
}
```

### notifier.py

```python
KEYWORDS = {"制度", "规章"}

def should_notify(filename: str) -> bool:
    """判断文件名是否包含制度关键词"""
    return any(kw in filename for kw in KEYWORDS)

def build_message(filename: str, platform_url: str) -> dict:
    """构建企业微信消息内容"""
    ...

def notify_new_document(filename: str, platform_url: str):
    """主入口：判断→构建→发送"""
    if not should_notify(filename):
        return
    client = WeComClient(...)
    msg = build_message(filename, platform_url)
    client.send_message(msg)
```

### 触发点

修改 `scripts/process_document.py`，在文档处理成功（status="completed"）后添加通知逻辑。

## 配置

新增 `.env` 配置项:
```
WECOM_CORP_ID=ww41c3e4ebfc7630fc
WECOM_AGENT_ID=1000002
WECOM_CORP_SECRET=30V93kovht9YTVfJL5LMeOP39uULlSpGBmx7AuKWqJk
WECOM_NOTIFY_ENABLED=true
PLATFORM_URL=http://localhost:8000
```

## 错误处理

- 获取 token 失败 → 打印 warning，不阻塞文档处理流程
- 发送消息失败 → 打印 warning，不影响文档处理结果
- token 过期自动重试

## 测试

- `test_should_notify` — 匹配/不匹配的文件名
- `test_build_message` — 消息格式正确
- `test_client_get_token` — token 获取和缓存
- `test_client_send_message` — 消息发送

## 不在此范围

- 用户关联企微 UserID（等扫码登录时做）
- 个人任务完成通知（等第二阶段）
- 聊天机器人功能（需要域名+HTTPS）
