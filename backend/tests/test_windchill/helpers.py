"""测试辅助：样例数据与工具函数（不依赖 DB 连接）。"""

from unittest.mock import Mock

# ── 样例数据 ───────────────────────────────────────────────

SAMPLE_PART = {
    "ID": "OR:wt.part.WTPart:12345",
    "Number": "MZ-001",
    "Name": "测试物料",
    "Version": "A.1",
    "State": {"Display": "已发布"},
    "CabinetName": "Default",
    "CreatedBy": "admin",
    "CreatedOn": "2026-08-01T10:00:00Z",
    "Cls": {"ClfNodeDisplayName": "标准件", "ClfNodeHierarchyDisplayName": "/标准件"},
}

SAMPLE_DOC = {
    "ID": "OR:wt.doc.WTDocument:67890",
    "Number": "DOC-001",
    "Name": "测试文档",
    "Version": "A.1",
    "State": {"Display": "已发布"},
}

SAMPLE_BOM_ITEM = {
    "Uses": {"Number": "MZ-002", "Name": "子件物料"},
    "Quantity": 2,
    "Unit": {"Value": "ea"},
}

ACTION_OK = {"value": [SAMPLE_PART]}      # OData Action 成功响应
ACTION_DOC_OK = {"value": [SAMPLE_DOC]}


# ── 工具函数 ───────────────────────────────────────────────

def configure(client, method: str, value):
    """配置 Mock client 某方法的返回值。"""
    getattr(client, method).return_value = value


def make_response(json_data: dict, status: int = 200):
    """构造伪 HTTP 响应（client 层测试用）。"""
    resp = Mock()
    resp.json.return_value = json_data
    resp.raise_for_status.return_value = None
    resp.status_code = status
    resp.text = ""
    return resp


def call_tool(tool_name: str, **kwargs) -> str:
    """调用 tools 模块中的工具函数（tools_mod 由 conftest stub 后导入）。"""
    from app.agent import tools as tools_mod
    return getattr(tools_mod, tool_name)(**kwargs)
