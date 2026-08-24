"""差异预览生成器。

为每个 Windchill 操作生成人类可读的「将要做什么」预览。
用户看到预览后，可以在 3 秒内判断操作是否正确。
"""

from typing import Any

# ── 操作显示名映射 ──

TOOL_DISPLAY_NAMES = {
    "windchill_create_part": "创建物料",
    "windchill_create_document": "创建文档",
    "windchill_add_bom_item": "BOM 添加子件",
    "windchill_delete_bom_item": "BOM 删除子件",
    "windchill_approve_task": "审批工作流",
    "windchill_reject_task": "驳回工作流",
    "windchill_revise_part": "修订/升版物料",
    "windchill_update_part": "修改物料属性",
    "windchill_obsolete_part": "废弃物料",
    "windchill_delete_part": "删除物料",
    "windchill_create_cr": "创建变更请求(CR)",
    "windchill_create_co": "创建变更通告(CO)",
    "windchill_system_rehost": "系统重托管",
    "windchill_system_clone": "系统克隆准备",
    "windchill_oracle_backup": "Oracle 数据库备份",
    "windchill_oracle_sql": "Oracle SQL 执行",
    "windchill_server_methodserver": "MethodServer 操作",
    "windchill_worker_control": "Worker Agent 控制",
    "windchill_reassign_task": "转派工作流任务",
    "windchill_send_wecom_message": "发送企业微信消息",
    "windchill_set_preference": "修改首选项",
    "windchill_add_worker": "添加 Worker",
    "windchill_delete_event_subscription": "删除事件订阅",
    "windchill_create_event_subscription": "创建事件订阅",
    "windchill_update_common_properties": "更新通用属性",
    "windchill_delete_part_use": "删除物料使用关系",
    "windchill_oracle_sqlplus": "Oracle SQL 执行",
    "windchill_save_workitem": "暂存工作流任务",
    "windchill_edit_part_security_labels": "编辑物料安全标签",
    # ── 文档扩展操作 ──
    "windchill_query_cad_documents": "查询 CAD 文档",
    "windchill_query_classification_nodes": "查询分类节点",
    "windchill_query_container_contexts": "查询容器上下文",
    "windchill_query_change_notices": "查询变更通告(CN)",
    "windchill_get_part_structure": "查询物料结构树",
    "windchill_get_valid_state_transitions": "查询合法状态转换",
    "windchill_update_document": "修改文档属性",
    "windchill_delete_document": "删除文档",
    "windchill_revise_document": "升版文档",
    "windchill_set_document_state": "变更文档状态",
    "windchill_undo_checkout_part": "撤销物料检出",
    "windchill_set_change_order_state": "变更通告状态流转",
    "windchill_set_change_request_state": "变更请求状态流转",
    "windchill_create_part_list": "创建零件清单",
    "windchill_add_part_list_item": "添加清单物料项",
    "windchill_delete_part_list": "删除零件清单",
    "windchill_create_documents_batch": "批量创建文档",
}


def get_display_name(tool_name: str) -> str:
    return TOOL_DISPLAY_NAMES.get(tool_name, tool_name)


# ── 变异类型识别 ──

MUTATION_TOOLS = {
    # 创建类
    "windchill_create_part": "create",
    "windchill_create_document": "create",
    "windchill_create_cr": "create",
    "windchill_create_co": "create",
    "windchill_add_bom_item": "create",
    "windchill_create_event_subscription": "create",

    # 修改类
    "windchill_update_part": "update",
    "windchill_revise_part": "update",
    "windchill_update_common_properties": "update",
    "windchill_set_preference": "update",
    "windchill_reassign_task": "update",
    "windchill_add_worker": "update",

    # 审批类
    "windchill_approve_task": "approve",
    "windchill_reject_task": "approve",
    "windchill_save_workitem": "approve",
    "windchill_edit_part_security_labels": "update",

    # 删除类
    "windchill_delete_part": "delete",
    "windchill_delete_bom_item": "delete",
    "windchill_obsolete_part": "delete",
    "windchill_delete_event_subscription": "delete",

    # 系统类
    "windchill_system_rehost": "system",
    "windchill_system_clone": "system",
    "windchill_oracle_backup": "system",
    "windchill_oracle_sql": "system",
    "windchill_server_methodserver": "system",
    "windchill_worker_control": "system",

    # 消息类
    "windchill_send_wecom_message": "message",

    # ── 文档扩展操作 ──
    "windchill_update_document": "update",
    "windchill_revise_document": "update",
    "windchill_set_document_state": "update",
    "windchill_undo_checkout_part": "update",
    "windchill_delete_document": "delete",
    "windchill_create_documents_batch": "create",

    # 变更状态流转
    "windchill_set_change_order_state": "approve",
    "windchill_set_change_request_state": "approve",

    # 部件清单
    "windchill_create_part_list": "create",
    "windchill_add_part_list_item": "create",
    "windchill_delete_part_list": "delete",
}


def is_mutation(tool_name: str) -> bool:
    """判断工具是否为变异操作（需要 HITL）。"""
    return tool_name in MUTATION_TOOLS


def get_mutation_type(tool_name: str) -> str:
    """获取变异类型。"""
    return MUTATION_TOOLS.get(tool_name, "none")


# ── 危险/不可逆操作 ──

IRREVERSIBLE_TOOLS = {
    "windchill_delete_part",
    "windchill_delete_bom_item",
    "windchill_obsolete_part",
    "windchill_system_rehost",
    "windchill_oracle_sql",
    "windchill_delete_document",
    "windchill_delete_part_list",
}


def is_irreversible(tool_name: str) -> bool:
    return tool_name in IRREVERSIBLE_TOOLS


# ── 预览模板 ──

MUTATION_ICONS = {
    "create": "📦",
    "update": "✏️",
    "delete": "🗑️",
    "approve": "✅",
    "system": "⚙️",
    "message": "💬",
    "none": "🔍",
}


def generate_preview(tool_name: str, params: dict) -> str:
    """生成人类可读的操作预览。

    Args:
        tool_name: 工具名，如 windchill_create_part
        params: 工具参数

    Returns:
        格式化的中文预览文本
    """
    icon = MUTATION_ICONS.get(get_mutation_type(tool_name), "🔧")
    display_name = get_display_name(tool_name)

    generator = _PREVIEW_GENERATORS.get(tool_name, _default_preview)
    detail = generator(params)

    lines = [
        f"{icon} **{display_name}**",
        detail,
    ]

    if is_irreversible(tool_name):
        lines.append("\n🔴 **此操作不可逆**，请仔细确认。")

    return "\n".join(lines)


def generate_rollback_guide(tool_name: str, params: dict) -> str:
    """生成回滚指南（操作出问题后如何恢复）。"""
    guide = _ROLLBACK_GUIDES.get(tool_name, "")
    if guide:
        try:
            return guide(params)
        except Exception:
            return guide({})
    return "请手动在 Windchill 界面中撤销此操作。"


# ── 各工具的预览生成器 ──

def _preview_create_part(params: dict) -> str:
    return (
        f"  · 名称: {params.get('name', '?')}\n"
        f"  · 编号: {params.get('number', '自动生成')}\n"
        f"  · 分类: {params.get('classification', '默认')}\n"
        f"  · 材质: {params.get('material', '默认')}\n"
        f"  · 容器: {params.get('cabinet', 'Default')}"
    )


def _preview_create_document(params: dict) -> str:
    desc = params.get('description', '')
    return (
        f"  · 名称: {params.get('name', '?')}\n"
        f"  · 标题: {params.get('title', '(同名称)')}\n"
        f"  · 描述: {desc[:100] if desc else '(无)'}\n"
        f"  · 附件: {params.get('filepath', '(无)')}"
    )


def _preview_add_bom_item(params: dict) -> str:
    return (
        f"  · 父物料: {params.get('parent_number', '?')}\n"
        f"  · 子件: {params.get('child_number', '?')}\n"
        f"  · 数量: {params.get('quantity', 1)}\n"
        f"  ⚠️ 流程: CheckOut → 添加子件 → CheckIn"
    )


def _preview_delete_bom_item(params: dict) -> str:
    return (
        f"  · 父物料: {params.get('parent_number', '?')}\n"
        f"  · 子件: {params.get('child_number', '?')}\n"
        f"  ⚠️ 流程: CheckOut → 删除子件 → CheckIn"
    )


def _preview_approve_task(params: dict) -> str:
    return (
        f"  · 任务ID: {params.get('task_id', '?')}\n"
        f"  · 审批意见: {params.get('comment', '(无)')}\n"
        f"  ⚠️ 此操作将推进工作流到下一节点"
    )


def _preview_reject_task(params: dict) -> str:
    return (
        f"  · 任务ID: {params.get('task_id', '?')}\n"
        f"  · 驳回原因: {params.get('comment', '(无)')}\n"
        f"  ⚠️ 此操作将退回工作流"
    )


def _preview_update_part(params: dict) -> str:
    return (
        f"  · 物料编号: {params.get('number', '?')}\n"
        f"  · 修改字段: {params.get('field', '?')}\n"
        f"  · 新值: {params.get('value', '?')}"
    )


def _preview_revise_part(params: dict) -> str:
    return (
        f"  · 物料编号: {params.get('number', '?')}\n"
        f"  · 操作: 创建新版本\n"
        f"  ⚠️ 此操作将增加一个新版本迭代"
    )


def _preview_obsolete_part(params: dict) -> str:
    return f"  · 物料编号: {params.get('number', '?')}"


def _preview_delete_part(params: dict) -> str:
    return f"  · 物料编号: {params.get('number', '?')}"


def _preview_system_rehost(params: dict) -> str:
    return (
        f"  · 新主机名: {params.get('new_hostname', '?')}\n"
        f"  · HTTP端口: {params.get('new_http_port', '默认')}\n"
        f"  · RMI端口: {params.get('new_rmi_port', '默认')}\n"
        f"  🔴 将修改 Windchill 服务器主机配置，会影响全部用户"
    )


def _preview_oracle_sql(params: dict) -> str:
    sql = params.get('sql', '?')
    return (
        f"  · SQL: {sql[:200]}{'…' if len(sql) > 200 else ''}\n"
        f"  🔴 直接对生产数据库执行 SQL"
    )


def _preview_oracle_backup(params: dict) -> str:
    return (
        f"  · 方式: {params.get('method', '?')}\n"
        f"  · 导出目录: {params.get('dump_dir', '默认')}\n"
        f"  · Schema: {params.get('schemas', '全部')}"
    )


def _preview_server_methodserver(params: dict) -> str:
    action = params.get('action', 'status')
    return (
        f"  · 操作: {action}\n"
        f"  {'⚠️ 仅查询状态' if action == 'status' else '🔴 将影响 Windchill 服务可用性'}"
    )


def _preview_worker_control(params: dict) -> str:
    action = params.get('action', '')
    return (
        f"  · 操作: {action}\n"
        f"  · Worker: {params.get('name', '全部')}\n"
        f"  · 主机: {params.get('host', '全部')}\n"
        f"  {'⚠️ 仅查询' if action == 'status' else '🔴 将影响 Worker 运行状态'}"
    )


def _preview_send_wecom_message(params: dict) -> str:
    content = params.get('content', '')
    return (
        f"  · 接收人: {params.get('user_id', '?')}\n"
        f"  · 内容: {content[:100]}{'…' if len(content) > 100 else ''}"
    )


def _preview_reassign_task(params: dict) -> str:
    return (
        f"  · 任务ID: {params.get('task_id', '?')}\n"
        f"  · 转派给: {params.get('user_name', '?')}\n"
        f"  · 原因: {params.get('comment', '(无)')}"
    )


def _preview_set_preference(params: dict) -> str:
    return (
        f"  · 首选项: {params.get('preference', '?')}\n"
        f"  · 新值: {params.get('value', '?')}"
    )


def _preview_add_worker(params: dict) -> str:
    return (
        f"  · Worker: {params.get('name', '?')}\n"
        f"  · 主机: {params.get('host', '?')}"
    )


def _preview_update_document(params: dict) -> str:
    return (
        f"  · 文档编号: {params.get('number', '?')}\n"
        f"  · 修改字段: {params.get('field', '?')}\n"
        f"  · 新值: {params.get('value', '?')}"
    )


def _preview_delete_document(params: dict) -> str:
    return f"  · 文档编号: {params.get('number', '?')}"


def _preview_revise_document(params: dict) -> str:
    return (
        f"  · 文档编号: {params.get('number', '?')}\n"
        f"  ⚠️ 此操作将创建文档新版本"
    )


def _preview_set_document_state(params: dict) -> str:
    return (
        f"  · 文档编号: {params.get('number', '?')}\n"
        f"  · 目标状态: {params.get('state', '?')}\n"
        f"  ⚠️ 此操作将推进文档生命周期"
    )


def _preview_undo_checkout_part(params: dict) -> str:
    return (
        f"  · 物料编号: {params.get('number', '?')}\n"
        f"  ⚠️ 将撤销该物料的检出状态，未检入的修改可能丢失"
    )


def _preview_change_state(params: dict) -> str:
    return (
        f"  · 变更单编号: {params.get('number', '?')}\n"
        f"  · 目标状态: {params.get('state', '?')}\n"
        f"  ⚠️ 此操作将推进变更单生命周期"
    )


def _preview_create_part_list(params: dict) -> str:
    return (
        f"  · 清单名称: {params.get('name', '?')}\n"
        f"  · 清单编号: {params.get('number', '(自动生成)')}"
    )


def _preview_add_part_list_item(params: dict) -> str:
    return (
        f"  · 清单ID: {params.get('part_list_id', '?')}\n"
        f"  · 物料: {params.get('part_number', '?')}\n"
        f"  · 数量: {params.get('quantity', 1)}"
    )


def _preview_delete_part_list(params: dict) -> str:
    return f"  · 清单ID: {params.get('part_list_id', '?')}"


def _preview_create_documents_batch(params: dict) -> str:
    docs_raw = params.get('documents', '[]')
    try:
        import json as _json
        docs = _json.loads(docs_raw)
        count = len(docs) if isinstance(docs, list) else 1
        names = ", ".join(d.get('name', '?') for d in docs[:5] if isinstance(d, dict))
    except Exception:
        count = 1
        names = docs_raw[:80]
    suffix = "…" if count > 5 else ""
    return (
        f"  · 批量创建 {count} 个文档\n"
        f"  · 文档: {names}{suffix}"
    )


def _default_preview(params: dict) -> str:
    lines = []
    for k, v in params.items():
        v_str = str(v)
        lines.append(f"  · {k}: {v_str[:100]}{'…' if len(v_str) > 100 else ''}")
    return "\n".join(lines) if lines else "  (无参数)"


# ── 注册表 ──

_PREVIEW_GENERATORS = {
    "windchill_create_part": _preview_create_part,
    "windchill_create_document": _preview_create_document,
    "windchill_add_bom_item": _preview_add_bom_item,
    "windchill_delete_bom_item": _preview_delete_bom_item,
    "windchill_approve_task": _preview_approve_task,
    "windchill_reject_task": _preview_reject_task,
    "windchill_update_part": _preview_update_part,
    "windchill_revise_part": _preview_revise_part,
    "windchill_obsolete_part": _preview_obsolete_part,
    "windchill_delete_part": _preview_delete_part,
    "windchill_system_rehost": _preview_system_rehost,
    "windchill_system_clone": _preview_oracle_backup,
    "windchill_oracle_sql": _preview_oracle_sql,
    "windchill_oracle_backup": _preview_oracle_backup,
    "windchill_server_methodserver": _preview_server_methodserver,
    "windchill_worker_control": _preview_worker_control,
    "windchill_send_wecom_message": _preview_send_wecom_message,
    "windchill_reassign_task": _preview_reassign_task,
    "windchill_set_preference": _preview_set_preference,
    "windchill_add_worker": _preview_add_worker,
    # ── 文档扩展操作 ──
    "windchill_update_document": _preview_update_document,
    "windchill_delete_document": _preview_delete_document,
    "windchill_revise_document": _preview_revise_document,
    "windchill_set_document_state": _preview_set_document_state,
    "windchill_undo_checkout_part": _preview_undo_checkout_part,
    "windchill_set_change_order_state": _preview_change_state,
    "windchill_set_change_request_state": _preview_change_state,
    "windchill_create_part_list": _preview_create_part_list,
    "windchill_add_part_list_item": _preview_add_part_list_item,
    "windchill_delete_part_list": _preview_delete_part_list,
    "windchill_create_documents_batch": _preview_create_documents_batch,
}


_ROLLBACK_GUIDES = {
    "windchill_create_part": lambda p: (
        f"在 Windchill → 部件 → 搜索「{p.get('name', '新物料')}」→ 右键 → 废弃"
    ),
    "windchill_add_bom_item": lambda p: (
        f"在 Windchill → 部件 → 搜索「{p.get('parent_number', '?')}」→ "
        f"BOM → 移除子件「{p.get('child_number', '?')}」→ 检入"
    ),
    "windchill_approve_task": lambda p: (
        "已审批的工作流无法撤回。如需回退，请联系工作流管理员重新分配任务。"
    ),
    "windchill_reject_task": lambda p: (
        "已驳回的工作流可重新提交。请通知发起人修改后重新提交。"
    ),
    "windchill_delete_part": lambda p: (
        f"已删除的物料不可恢复。如有备份，可通过 Windchill 数据恢复流程处理。"
    ),
    "windchill_update_part": lambda p: (
        f"在 Windchill → 部件 → 搜索「{p.get('number', '?')}」→ "
        f"编辑 → 将「{p.get('field', '?')}」改回原值"
    ),
    "windchill_system_rehost": lambda p: (
        "系统重托管不可逆。如出现问题，需重新执行 rehost 恢复到原配置。"
    ),
    "windchill_update_document": lambda p: (
        f"在 Windchill → 文档 → 搜索「{p.get('number', '?')}」→ "
        f"编辑 → 将「{p.get('field', '?')}」改回原值"
    ),
    "windchill_delete_document": lambda p: (
        f"已删除的文档不可恢复。如有备份，可通过 Windchill 数据恢复流程处理。"
    ),
    "windchill_set_document_state": lambda p: (
        f"在 Windchill → 文档 → 搜索「{p.get('number', '?')}」→ "
        f"编辑 → 将状态改回原状态（{p.get('state', '?')} 变更前状态）"
    ),
    "windchill_delete_part_list": lambda p: (
        "已删除的零件清单不可恢复。如有需要请重新创建。"
    ),
}
