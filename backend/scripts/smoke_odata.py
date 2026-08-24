"""Windchill OData 真机冒烟测试 — 只读操作。

仅执行查询类调用，不执行任何写操作（创建/修改/删除）。
"""

import os
import sys

# 从项目根 .env 加载 Windchill 配置（pydantic env_file 是相对 cwd 的）
_ENV_PATH = "os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".env")"
if os.path.exists(_ENV_PATH):
    for line in open(_ENV_PATH, encoding="utf-8"):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from app.windchill.client import create_client_from_settings

PASS = 0
FAIL = 0


def report(name, fn):
    global PASS, FAIL
    try:
        result = fn()
        print(f"  ✅ {name}: {result}")
        PASS += 1
    except Exception as e:
        print(f"  ❌ {name}: {type(e).__name__}: {str(e)[:200]}")
        FAIL += 1


def main():
    client = create_client_from_settings()
    print(f"连接: {client.base_url} (user={client.username})\n")

    # 1. 服务器健康检查
    def status():
        s = client.check_server_status()
        return f"server={s.get('server')}, odata={s.get('odata')}, tomcat={s.get('tomcat')}, latency={s.get('response_time_ms')}ms, parts={s.get('parts_count')}, docs={s.get('documents_count')}"
    report("server_status", status)

    # 2. 物料查询
    report("query_parts(top=3)", lambda: _fmt_list(client.query_parts(limit=3)))
    report("query_part_by_number", lambda: _fmt_part(client.query_part_by_number(_first_part_number(client))))

    # 3. 文档
    report("query_documents(top=3)", lambda: _fmt_list(client.query_documents(limit=3)))

    # 4. 工作流（WorkItem 结构: Activity.Name）
    def workitems():
        items = client.query_workitems(status="POTENTIAL", limit=3)
        names = [it.get("Activity", {}).get("Name", "?") for it in items[:3]]
        return f"{len(items)} 项: {', '.join(names)}"
    report("query_workitems", workitems)

    # 5. 变更管理
    report("query_change_orders(top=3)", lambda: _fmt_list(client.query_change_orders(limit=3)))
    report("query_change_requests(top=3)", lambda: _fmt_list(client.query_change_requests(limit=3)))
    report("query_change_notices(top=3)", lambda: _fmt_list(client.query_change_notices(limit=3)))

    # 6. 用户/组
    report("query_users(top=3)", lambda: _fmt_list(client.query_users(limit=3)))
    report("query_groups(top=3)", lambda: _fmt_list(client.query_groups(limit=3)))

    # 7. 分类/容器
    report("query_classification_nodes", lambda: _fmt_list(client.query_classification_nodes(), short=True))
    report("query_container_contexts", lambda: _fmt_list(client.query_container_contexts(), short=True))

    # 8. CAD 文档 / 零件清单
    report("query_cad_documents(top=3)", lambda: _fmt_list(client.query_cad_documents(limit=3)))
    report("query_part_lists(top=3)", lambda: _fmt_list(client.query_part_lists(limit=3)))

    # 9. 事件
    report("list_events(top=3)", lambda: _fmt_list(client.list_events(limit=3), short=True))
    report("list_event_subscriptions", lambda: _fmt_list(client.list_event_subscriptions(limit=3), short=True))

    client.close()
    print(f"\n════════ 结果: {PASS} 通过 / {FAIL} 失败 ════════")
    sys.exit(1 if FAIL else 0)


def _first_part_number(client):
    parts = client.query_parts(limit=1)
    if parts:
        return parts[0].get("Number", "")
    return "MZ-"


def _fmt_part(part):
    if not part:
        return "(未找到)"
    return f"{part.get('Number')} | {part.get('Name')} | v{part.get('Version')} | {part.get('State', {}).get('Display', '')}"


def _fmt_list(items, short=False):
    if not items:
        return "(空)"
    if short:
        parts = []
        for it in items[:3]:
            parts.append(it.get("DisplayName") or it.get("Name") or it.get("Number") or str(it)[:40])
        return f"{len(items)} 项: {', '.join(parts)}"
    lines = []
    for it in items[:3]:
        num = it.get("Number", "")
        name = it.get("Name", "")
        st = it.get("State", {})
        st_d = st.get("Display", "") if isinstance(st, dict) else ""
        lines.append(f"{num} | {name} | {st_d}".strip(" |"))
    return f"{len(items)} 项: " + " / ".join(lines)


if __name__ == "__main__":
    main()
