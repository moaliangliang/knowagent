"""回滚指南生成器。

为每个已执行的 Windchill 操作生成「出问题了怎么办」的恢复步骤。
"""

from app.hitl.preview import generate_rollback_guide


def format_rollback_info(tool_name: str, params: dict, execution_result: str) -> str:
    """生成完整的回滚信息。

    Args:
        tool_name: 工具名
        params: 执行参数
        execution_result: 执行结果（包含创建实体的编号等信息）

    Returns:
        格式化的回滚指南
    """
    guide = generate_rollback_guide(tool_name, params)

    # 从执行结果提取关键信息
    created_number = _extract_created_number(execution_result)

    lines = [
        "🔄 **回滚指南**",
        "",
        f"操作「{tool_name}」已执行完成。如果发现问题，可按以下步骤回滚：",
        "",
        guide,
    ]

    if created_number:
        lines.extend([
            "",
            f"📝 如需进一步协助，请提供以下信息给管理员：",
            f"  · 操作: {tool_name}",
            f"  · 创建编号: {created_number}",
        ])

    return "\n".join(lines)


def _extract_created_number(result: str) -> str:
    """从执行结果中提取创建的实体编号。"""
    import re

    # 匹配 "编号: xxx" 或 "物料编号: xxx"
    patterns = [
        r"编号:\s*(\S+)",
        r"物料编号:\s*(\S+)",
        r"Number['\"]?\s*:\s*['\"]?(\S+?)['\"\s,\}\]]",
    ]

    for pattern in patterns:
        match = re.search(pattern, result)
        if match:
            return match.group(1).strip().rstrip(",").rstrip("}")

    return ""
