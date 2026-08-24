"""Windchill OData Agent 工具全功能测试。

覆盖 tools.py 中全部 OData 相关工具（50+ 个）：
  - 查询类：正常返回 / 空结果 / 异常
  - 写操作类：正常返回 / 参数错误 / 异常
  - 错误处理：ValueError 透传、运行时错误转 JSON、连接失败
Mock 方式：conftest 的 wc_client fixture patch create_client_from_settings。
"""

import json

import pytest

from .helpers import (
    ACTION_DOC_OK,
    ACTION_OK,
    SAMPLE_BOM_ITEM,
    SAMPLE_DOC,
    SAMPLE_PART,
    call_tool,
    configure,
)

# ══════════════════════════════════════════════════════════
# 一、查询类工具 — 成功路径
# ══════════════════════════════════════════════════════════

QUERY_CASES = [
    # (工具名, client方法, 参数, mock返回值, 断言子串)
    ("windchill_query_by_number", "query_part_by_number", {"number": "MZ-001"},
     SAMPLE_PART, "MZ-001"),
    ("windchill_query_by_name", "query_part_by_name", {"name": "测试"},
     [SAMPLE_PART], "MZ-001"),
    ("windchill_list_parts", "query_parts", {}, [SAMPLE_PART], "MZ-001"),
    ("windchill_query_workitems", "query_workitems", {},
     [{"ID": "WI-1", "Activity": {"Name": "评审"}}], "WI-1"),
    ("windchill_query_change_orders", "query_change_orders", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_change_requests", "query_change_requests", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_change_notices", "query_change_notices", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_problem_reports", "query_problem_reports", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_variances", "query_variances", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_users", "query_users", {},
     [{"Name": "u1", "FullName": "用户一", "Email": "u1@x.com"}], "u1"),
    ("windchill_query_groups", "query_groups", {},
     [{"Name": "g1", "Description": "工程组"}], "g1"),
    ("windchill_query_documents", "query_documents", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_cad_documents", "query_cad_documents", {}, [SAMPLE_DOC], "DOC-001"),
    ("windchill_query_part_lists", "query_part_lists", {},
     [{"Number": "PL-1", "Name": "标准件清单"}], "PL-1"),
    ("windchill_list_events", "list_events", {},
     [{"Name": "Created", "Key": "wt.part.WTPart.Created"}], "Created"),
    ("windchill_list_event_subscriptions", "list_event_subscriptions", {},
     [{"Name": "订阅A", "CallbackURL": "http://cb", "LifeCycleState": "ACTIVE"}], "订阅A"),
    ("windchill_get_workitem_reassign_user_list", "get_workitem_reassign_user_list",
     {"task_id": "WI-1"}, [{"Name": "zhangsan"}], "zhangsan"),
    ("windchill_query_classification_nodes", "query_classification_nodes", {},
     [{"DisplayName": "标准件", "InternalName": "Standard"}], "标准件"),
    ("windchill_query_container_contexts", "query_container_contexts", {},
     [{"DisplayName": "产品库A", "ContainerType": "Product"}], "产品库A"),
    ("windchill_get_part_structure", "get_part_structure", {"part_number": "MZ-001"},
     [{"Part": SAMPLE_PART, "Quantity": 3}], "MZ-001"),
    ("windchill_get_valid_state_transitions", "get_valid_state_transitions",
     {"number": "MZ-001"},
     [{"value": "RELEASED", "display": "已发布"}, {"value": "INWORK", "display": "工作中"}],
     "RELEASED"),
]


@pytest.mark.parametrize(
    "tool_name, client_method, kwargs, ret, expect",
    QUERY_CASES,
    ids=[c[0] for c in QUERY_CASES],
)
def test_query_tool_success(wc_client, tool_name, client_method, kwargs, ret, expect):
    """查询工具：client 返回数据时输出格式化文本且包含关键字段。"""
    configure(wc_client, client_method, ret)
    result = call_tool(tool_name, **kwargs)
    assert isinstance(result, str) and result
    assert expect in result, f"{tool_name} 输出缺少 {expect!r}: {result}"


def test_query_bom_two_calls(wc_client):
    """query_bom 先查物料再查 BOM（两个 client 调用）。"""
    configure(wc_client, "query_part_by_number", SAMPLE_PART)
    configure(wc_client, "get_part_bom", [SAMPLE_BOM_ITEM])
    result = call_tool("windchill_query_bom", part_number="MZ-001")
    assert "MZ-002" in result and "子件物料" in result


def test_get_parts_list_aggregate(wc_client):
    """get_parts_list 汇总 BOM：每个唯一零件合计数量。"""
    configure(wc_client, "query_part_by_number", SAMPLE_PART)
    configure(wc_client, "get_parts_list", [{"number": "MZ-002", "name": "子件", "qty": 4}])
    result = call_tool("windchill_get_parts_list", part_number="MZ-001")
    assert "MZ-002" in result


# ══════════════════════════════════════════════════════════
# 二、查询类工具 — 空结果
# ══════════════════════════════════════════════════════════

EMPTY_CASES = [
    ("windchill_query_by_name", "query_part_by_name", {"name": "不存在"}, []),
    ("windchill_list_parts", "query_parts", {}, []),
    ("windchill_query_change_orders", "query_change_orders", {}, []),
    ("windchill_query_documents", "query_documents", {}, []),
    ("windchill_query_cad_documents", "query_cad_documents", {}, []),
    ("windchill_query_users", "query_users", {}, []),
    ("windchill_query_groups", "query_groups", {}, []),
    ("windchill_list_events", "list_events", {}, []),
    ("windchill_list_event_subscriptions", "list_event_subscriptions", {}, []),
    ("windchill_query_part_lists", "query_part_lists", {}, []),
    ("windchill_query_classification_nodes", "query_classification_nodes", {}, []),
    ("windchill_query_container_contexts", "query_container_contexts", {}, []),
    ("windchill_query_change_notices", "query_change_notices", {}, []),
    ("windchill_get_part_structure", "get_part_structure", {"part_number": "MZ-001"}, []),
    ("windchill_get_valid_state_transitions", "get_valid_state_transitions",
     {"number": "MZ-001"}, []),
]


@pytest.mark.parametrize(
    "tool_name, client_method, kwargs, ret",
    EMPTY_CASES,
    ids=[c[0] for c in EMPTY_CASES],
)
def test_query_tool_empty(wc_client, tool_name, client_method, kwargs, ret):
    """查询工具：空结果时返回友好提示且不抛异常。"""
    configure(wc_client, client_method, ret)
    result = call_tool(tool_name, **kwargs)
    assert isinstance(result, str) and result


# ══════════════════════════════════════════════════════════
# 三、写操作类工具 — 成功路径
# ══════════════════════════════════════════════════════════

MUTATION_CASES = [
    # (工具名, client方法, 参数, mock返回值, 断言子串)
    ("windchill_create_part", "create_part", {"name": "新物料"},
     ACTION_OK, "MZ-001"),
    ("windchill_create_document", "create_document", {"name": "新文档"},
     {"value": [SAMPLE_DOC]}, "DOC-001"),
    ("windchill_revise_part", "revise_part", {"number": "MZ-001"},
     ACTION_OK, "MZ-001"),
    ("windchill_update_part", "update_part", {"number": "MZ-001", "field": "名称", "value": "新名"},
     ACTION_OK, "MZ-001"),
    ("windchill_update_common_properties", "update_common_properties",
     {"number": "MZ-001", "field": "Name", "value": "新名"},
     {"value": [{"State": {"Display": "已更新"}}]}, "已更新"),
    ("windchill_delete_part", "delete_part", {"number": "MZ-001"},
     ACTION_OK, "MZ-001"),
    ("windchill_undo_checkout_part", "undo_checkout_part", {"number": "MZ-001"},
     ACTION_OK, "撤销"),
    ("windchill_edit_part_security_labels", "edit_part_security_labels",
     {"number": "MZ-001", "labels": '{"Secret": "A"}'},
     ACTION_OK, "安全标签"),
    ("windchill_add_bom_item", "add_part_use",
     {"parent_number": "MZ-001", "child_number": "MZ-002"},
     {"success": True, "value": [SAMPLE_PART]}, "MZ-001"),
    ("windchill_delete_bom_item", "delete_part_use",
     {"parent_number": "MZ-001", "child_number": "MZ-002"},
     {"success": True, "value": [SAMPLE_PART]}, "MZ-001"),
    ("windchill_approve_task", "complete_workitem", {"task_id": "WI-1", "comment": "同意"},
     ACTION_OK, "审批通过"),
    ("windchill_reject_task", "complete_workitem", {"task_id": "WI-1", "comment": "驳回"},
     ACTION_OK, "驳回"),
    ("windchill_reassign_task", "reassign_workitem",
     {"task_id": "WI-1", "user_name": "zhangsan"},
     ACTION_OK, "转派"),
    ("windchill_save_workitem", "save_workitem", {"task_id": "WI-1"},
     ACTION_OK, "暂存"),
    ("windchill_create_event_subscription", "create_type_event_subscription",
     {"name": "订阅", "callback_url": "http://x", "event_name": "Created"},
     {"value": [{"Name": "订阅", "ID": "S-9"}]}, "S-9"),
    ("windchill_delete_event_subscription", "delete_event_subscription",
     {"subscription_id": "S-1"}, {"success": True}, "S-1"),
    # ── 新增工具 ──
    ("windchill_update_document", "update_document",
     {"number": "DOC-001", "field": "Name", "value": "新名"},
     ACTION_DOC_OK, "DOC-001"),
    ("windchill_delete_document", "delete_document", {"number": "DOC-001"},
     ACTION_DOC_OK, "DOC-001"),
    ("windchill_revise_document", "revise_document", {"number": "DOC-001"},
     ACTION_DOC_OK, "DOC-001"),
    ("windchill_set_document_state", "set_document_state",
     {"number": "DOC-001", "state": "RELEASED"},
     ACTION_DOC_OK, "DOC-001"),
    ("windchill_set_change_order_state", "set_change_order_state",
     {"number": "ECO-1", "state": "RELEASED"},
     ACTION_DOC_OK, "ECO-1"),
    ("windchill_set_change_request_state", "set_change_request_state",
     {"number": "ECR-1", "state": "RELEASED"},
     ACTION_DOC_OK, "ECR-1"),
    ("windchill_create_part_list", "create_part_list", {"name": "新清单"},
     {"value": [{"Number": "PL-9", "Name": "新清单", "ID": "PL-ID"}]}, "PL-9"),
    ("windchill_add_part_list_item", "add_part_list_item",
     {"part_list_id": "PL-1", "part_number": "MZ-001"},
     ACTION_OK, "MZ-001"),
    ("windchill_delete_part_list", "delete_part_list", {"part_list_id": "PL-1"},
     {"success": True}, "PL-1"),
    ("windchill_create_documents_batch", "create_documents_batch",
     {"documents": '[{"name": "A.pdf"}, {"name": "B.pdf"}]'},
     {"value": [SAMPLE_DOC, SAMPLE_DOC]}, "DOC-001"),
]


@pytest.mark.parametrize(
    "tool_name, client_method, kwargs, ret, expect",
    MUTATION_CASES,
    ids=[c[0] for c in MUTATION_CASES],
)
def test_mutation_tool_success(wc_client, tool_name, client_method, kwargs, ret, expect):
    """写操作工具：OData Action 成功时返回成功文案。"""
    configure(wc_client, client_method, ret)
    result = call_tool(tool_name, **kwargs)
    assert isinstance(result, str) and result
    assert expect in result, f"{tool_name} 输出缺少 {expect!r}: {result}"


def test_create_event_subscription_entity_variant(wc_client):
    """事件订阅：提供 entity_id 时走实体订阅分支。"""
    configure(wc_client, "create_entity_event_subscription",
              {"value": [{"Name": "订阅", "ID": "S-10"}]})
    result = call_tool(
        "windchill_create_event_subscription",
        name="订阅", callback_url="http://x", event_name="Created", entity_id="OR:wt.part:1",
    )
    assert "S-10" in result
    wc_client.create_entity_event_subscription.assert_called_once()


def test_create_documents_batch_invalid_json():
    """批量创建：documents 不是合法 JSON 时返回错误。"""
    result = call_tool("windchill_create_documents_batch", documents="not-json")
    assert "error" in result


def test_edit_part_security_labels_missing_args():
    """安全标签：缺参数时返回参数说明。"""
    result = call_tool("windchill_edit_part_security_labels", number="", labels="")
    assert "需要 number" in result


# ══════════════════════════════════════════════════════════
# 四、错误处理
# ══════════════════════════════════════════════════════════

def test_value_error_passthrough(wc_client):
    """client 抛 ValueError（如未找到实体）→ 工具返回含错误信息的 JSON。"""
    wc_client.query_part_by_number.side_effect = ValueError("未找到物料 MZ-999")
    result = call_tool("windchill_query_by_number", number="MZ-999")
    # json.dumps(ensure_ascii=True) 转义中文，断言 ASCII 部分
    assert "MZ-999" in result
    assert "error" in result


def test_runtime_error_becomes_json(wc_client):
    """client 抛运行时异常 → 工具返回 {"error": ...} JSON。"""
    wc_client.query_documents.side_effect = RuntimeError("boom")
    result = call_tool("windchill_query_documents")
    parsed = json.loads(result)
    assert "error" in parsed


@pytest.mark.parametrize("tool_name, kwargs", [
    (t, k) for t, k in [
        ("windchill_query_documents", {}),
        ("windchill_create_part", {"name": "X"}),
        ("windchill_query_by_number", {"number": "MZ-001"}),
        ("windchill_delete_part", {"number": "MZ-001"}),
        ("windchill_set_change_order_state", {"number": "ECO-1", "state": "RELEASED"}),
    ]
], ids=["query", "create", "query_by_number", "delete", "change_state"])
def test_connection_error(wc_client_raises, tool_name, kwargs):
    """连接失败：create_client_from_settings 抛异常 → 返回连接失败提示。"""
    result = call_tool(tool_name, **kwargs)
    assert "失败" in result or "error" in result


def test_client_close_called(wc_client):
    """每次工具调用后应关闭 client 会话。"""
    configure(wc_client, "query_part_by_number", SAMPLE_PART)
    call_tool("windchill_query_by_number", number="MZ-001")
    wc_client.close.assert_called_once()
