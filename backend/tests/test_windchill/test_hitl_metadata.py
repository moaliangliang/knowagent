"""HITL 元数据与审批拦截判定测试。

验证：
  - preview.py：所有 Windchill 工具的变异分类 / 不可逆标记 / 显示名 / 预览生成
  - nodes.py 的 _should_hitl：只读工具放行、写操作拦截
"""

import json

import pytest

from app.agent import tools as tools_mod
from app.hitl import preview

# ── 分类清单（与 preview.py 的 MUTATION_TOOLS 保持同步）──────

READ_ONLY_TOOLS = [
    "windchill_query_by_number", "windchill_query_by_name", "windchill_list_parts",
    "windchill_query_bom", "windchill_get_parts_list", "windchill_get_part_structure",
    "windchill_get_valid_state_transitions", "windchill_query_workitems",
    "windchill_query_change_orders", "windchill_query_change_requests",
    "windchill_query_change_notices", "windchill_query_problem_reports",
    "windchill_query_variances", "windchill_query_users", "windchill_query_groups",
    "windchill_query_documents", "windchill_query_cad_documents",
    "windchill_query_classification_nodes", "windchill_query_container_contexts",
    "windchill_query_part_lists", "windchill_list_events",
    "windchill_list_event_subscriptions", "windchill_get_workitem_reassign_user_list",
    "windchill_server_status",
]

MUTATION_TOOLS = [
    "windchill_create_part", "windchill_create_document", "windchill_create_cr",
    "windchill_create_co", "windchill_add_bom_item", "windchill_delete_bom_item",
    "windchill_obsolete_part", "windchill_revise_part", "windchill_update_part",
    "windchill_delete_part", "windchill_approve_task", "windchill_reject_task",
    "windchill_reassign_task", "windchill_save_workitem",
    "windchill_update_common_properties", "windchill_edit_part_security_labels",
    "windchill_create_event_subscription", "windchill_delete_event_subscription",
    "windchill_undo_checkout_part",
    "windchill_update_document", "windchill_delete_document", "windchill_revise_document",
    "windchill_set_document_state", "windchill_create_documents_batch",
    "windchill_set_change_order_state", "windchill_set_change_request_state",
    "windchill_create_part_list", "windchill_add_part_list_item",
    "windchill_delete_part_list",
    # 系统级（SSH 通道，同样需要审批）
    "windchill_system_rehost", "windchill_system_clone", "windchill_oracle_backup",
    "windchill_oracle_sql", "windchill_server_methodserver", "windchill_worker_control",
    "windchill_add_worker", "windchill_set_preference", "windchill_send_wecom_message",
]

IRREVERSIBLE_TOOLS = {
    "windchill_delete_part", "windchill_delete_bom_item", "windchill_obsolete_part",
    "windchill_system_rehost", "windchill_oracle_sql",
    "windchill_delete_document", "windchill_delete_part_list",
}


# ══════════════════════════════════════════════════════════
# preview 元数据
# ══════════════════════════════════════════════════════════

@pytest.mark.parametrize("tool_name", MUTATION_TOOLS)
def test_mutation_tools_classified(tool_name):
    """所有写操作都应被标记为变异操作。"""
    assert preview.is_mutation(tool_name), f"{tool_name} 应被标记为 mutation"


@pytest.mark.parametrize("tool_name", READ_ONLY_TOOLS)
def test_readonly_tools_not_mutation(tool_name):
    """只读工具不应触发 HITL。"""
    assert not preview.is_mutation(tool_name), f"{tool_name} 不应被标记为 mutation"


@pytest.mark.parametrize("tool_name", sorted(IRREVERSIBLE_TOOLS))
def test_irreversible_tools_marked(tool_name):
    """不可逆操作应有标记。"""
    assert preview.is_irreversible(tool_name), f"{tool_name} 应标记为不可逆"


def test_all_mutation_tools_have_display_name():
    """每个变异工具（会走 HITL 审批）都必须有中文显示名。"""
    for name in preview.MUTATION_TOOLS:
        assert preview.get_display_name(name) != name, f"{name} 缺中文显示名"


def test_preview_generation_for_mutations():
    """每个变异工具都能生成预览（含显示名，不抛异常）。"""
    for tool_name in MUTATION_TOOLS:
        text = preview.generate_preview(tool_name, {"number": "MZ-001", "name": "X"})
        assert isinstance(text, str) and preview.get_display_name(tool_name) in text


def test_irreversible_preview_contains_warning():
    """不可逆操作的预览包含红色警告。"""
    text = preview.generate_preview("windchill_delete_document", {"number": "DOC-1"})
    assert "不可逆" in text


def test_rollback_guide_available_for_delete():
    """删除类操作有回滚指南。"""
    guide = preview.generate_rollback_guide("windchill_delete_part", {"number": "MZ-1"})
    assert isinstance(guide, str) and guide


# ══════════════════════════════════════════════════════════
# nodes._should_hitl 判定（Agent 循环中的拦截点）
# ══════════════════════════════════════════════════════════

def _import_should_hitl():
    from app.agent.nodes import _should_hitl
    return _should_hitl


@pytest.mark.parametrize("tool_name", READ_ONLY_TOOLS)
def test_should_hitl_allows_readonly(tool_name):
    """只读工具在 _should_hitl 中应放行（False）。"""
    fn = _import_should_hitl()
    assert fn(tool_name) is False, f"{tool_name} 不应触发 HITL"


@pytest.mark.parametrize("tool_name", [
    "windchill_create_part", "windchill_delete_part", "windchill_update_document",
    "windchill_delete_document", "windchill_set_change_order_state",
    "windchill_create_part_list", "windchill_delete_part_list",
    "windchill_create_documents_batch", "windchill_add_bom_item",
])
def test_should_hitl_blocks_mutations(tool_name):
    """写操作在 _should_hitl 中应被拦截（True）。"""
    fn = _import_should_hitl()
    assert fn(tool_name) is True, f"{tool_name} 应触发 HITL"
