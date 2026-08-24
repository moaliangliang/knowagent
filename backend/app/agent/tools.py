import json
from typing import Any

import base64
import httpx

from contextvars import ContextVar

from app.config import settings
from app.harness.registry import PermissionLevel, register_tool
from app.rag.retriever import HybridRetriever, rewrite_query

retriever = HybridRetriever()
# 替换全局字典为 ContextVar（线程安全 + 异步安全）
_current_user: ContextVar[dict] = ContextVar("_current_user", default={})


def knowledge_retrieve(query: str) -> str:
    """Search the enterprise knowledge base for relevant documents. Use when the question asks about internal documentation, policies, or company knowledge."""
    _cu = _current_user.get() or {}
    results: list[dict[str, Any]] = retriever.retrieve(
        query,
        user_id=_cu.get("user_id"),
        user_role=_cu.get("user_role"),
    )
    if not results:
        return "No relevant knowledge found."

    formatted = []
    for r in results:
        formatted.append(f"[来源: {r['metadata'].get('source', 'unknown')}]\n{r['content']}")
    return "\n\n---\n\n".join(formatted)


def web_search(query: str, max_results: int = 5) -> str:
    """Search the web for current information. Use when the question needs up-to-date external knowledge not covered in internal docs."""
    api_key = settings.search_api_key
    if not api_key:
        return "Web search 功能未配置。请在 .env 中设置 SEARCH_API_KEY (Azure Bing Search API key)。"

    try:
        response = httpx.get(
            "https://api.bing.microsoft.com/v7.0/search",
            params={"q": query, "count": max_results, "mkt": "zh-CN"},
            headers={"Ocp-Apim-Subscription-Key": api_key},
            timeout=15.0,
        )
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as e:
        return f"Web search API error: HTTP {e.response.status_code}"
    except httpx.RequestError as e:
        return f"Web search request failed: {e}"

    results = (data.get("webPages") or {}).get("value", [])
    if not results:
        return "No web search results found."

    formatted = []
    for r in results[:max_results]:
        title = r.get("name", "Untitled")
        snippet = r.get("snippet", "")
        url = r.get("url", "")
        formatted.append(f"[{title}]({url})\n{snippet}")
    return "\n\n---\n\n".join(formatted)


def calculator(expression: str) -> str:
    """Evaluate a mathematical expression. Input should be a valid Python math expression."""
    try:
        result = eval(expression, {"__builtins__": {}}, {"abs": abs, "round": round, "min": min, "max": max, "sum": sum})
        return str(result)
    except Exception as e:
        return f"Error: {e}"


def query_drawing_bom(drawing_number: str) -> str:
    """Search for a drawing by its drawing number and return its BOM data（支持精确+模糊匹配）。"""
    from app.db.drawing_models import Drawing, BOMItem
    from app.db.models import SessionLocal
    from sqlalchemy import func

    session = SessionLocal()
    try:
        # 策略 1: 精确匹配
        drawing = (
            session.query(Drawing)
            .filter(Drawing.drawing_number == drawing_number)
            .order_by(Drawing.created_at.desc())
            .first()
        )
        # 策略 2: ILIKE 模糊匹配（不区分大小写，支持通配符）
        if not drawing:
            drawing = (
                session.query(Drawing)
                .filter(Drawing.drawing_number.ilike(f"%{drawing_number}%"))
                .order_by(Drawing.created_at.desc())
                .first()
            )
        # 策略 3: drawing_name 模糊匹配（用户可能输入了图名而非图号）
        if not drawing:
            drawing = (
                session.query(Drawing)
                .filter(Drawing.drawing_name.ilike(f"%{drawing_number}%"))
                .order_by(Drawing.created_at.desc())
                .first()
            )
        if not drawing:
            return f"未找到与「{drawing_number}」匹配的图纸（已尝试图号精确、图号模糊、名称模糊匹配）。"

        items = (
            session.query(BOMItem)
            .filter(BOMItem.drawing_id == drawing.id)
            .order_by(BOMItem.item_no)
            .all()
        )

        if not items:
            return (
                f"图纸 {drawing.drawing_number}「{drawing.drawing_name}」"
                f"（物料编码: {drawing.material_code or '无'}，"
                f"文件夹: {drawing.folder_path}）\n"
                f"该图纸没有 BOM 明细。"
            )

        lines = [
            f"图纸 {drawing.drawing_number}「{drawing.drawing_name}」BOM 明细表：",
            f"物料编码: {drawing.material_code or '无'} | 文件夹: {drawing.folder_path}",
            "",
            "| 序号 | 代号 | 名称 | 数量 | 材料 | 备注 |",
            "|------|------|------|------|------|------|",
        ]
        for item in items:
            child_status = (
                " (有零件图)" if item.child_drawing_id else " (缺图纸)"
            )
            lines.append(
                f"| {item.item_no} | {item.part_number} | {item.part_name} "
                f"| {item.quantity} | {item.material or '—'} "
                f"| {item.remark}{child_status if item.remark else child_status.strip()} |"
            )

        lines.append("")
        lines.append(f"共 {len(items)} 项明细")
        return "\n".join(lines)
    finally:
        session.close()


# ═══════════════════════════════════════════
# Windchill 集成 — WRS OData REST API
# ═══════════════════════════════════════════

def _get_wc_client():
    """创建并返回 OData 客户端实例。"""
    from app.windchill.client import create_client_from_settings
    return create_client_from_settings()


def windchill_query_by_number(number: str) -> str:
    """按物料编号查询 Windchill 物料信息（支持精确 → 前缀 → 包含三级模糊匹配）"""
    try:
        client = _get_wc_client()
        part = client.query_part_by_number(number)
        client.close()
        if part:
            return _format_part(part)
        # 如 OData 客户端自身有模糊回落，这里不会走到；但确保兜底提示
        return f"未找到编号包含「{number}」的物料。提示: 可尝试 windchill_query_by_name 使用名称模糊搜索。"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_query_by_name(name: str, limit: int = 20) -> str:
    """按物料名称模糊搜索 Windchill 物料列表（支持中文分词 + 多词搜索）。limit=最大返回条数(可选,默认20)"""
    try:
        client = _get_wc_client()
        # 尝试直接搜索原始名称
        parts = client.query_part_by_name(name, limit=limit)
        # 如果结果太少且名称包含中文，尝试用 jieba 分词后取最长词搜索
        if len(parts) < 3:
            import jieba
            tokens = [w.strip() for w in jieba.lcut(name) if len(w.strip()) >= 2]
            if tokens:
                # 取最长 token 作为补充搜索
                main_token = max(tokens, key=len)
                if main_token != name:
                    extra = client.query_part_by_name(main_token, limit=limit)
                    # 合并去重
                    seen = {p.get("Number", "") for p in parts}
                    for p in extra:
                        if p.get("Number", "") not in seen:
                            parts.append(p)
                            seen.add(p.get("Number", ""))
        client.close()
        if parts:
            result = f"找到 {len(parts)} 个物料:\n\n"
            for p in parts:
                result += f"- {p.get('Number','')} | {p.get('Name','')} | v{p.get('Version','')} | {p.get('State',{}).get('Display','')}\n"
            return result
        return f"未找到名称包含「{name}」的物料。提示: 尝试使用 windchill_query_by_number 按编号精确查询。"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_create_part(name: str, number: str = "") -> str:
    """在 Windchill 中创建新物料。name=物料名称, number=物料编号(可选,用CreateParts自动生成)"""
    try:
        client = _get_wc_client()
        result = client.create_part(
            name=name,
            material="testtest",
            classification="Bush_HousingAssy",
            chinese_name=name,
            english_name=name,
        )
        client.close()
        created = result.get("value", [{}])[0]
        return (
            f"物料创建成功！\n"
            f"  编号: {created.get('Number', '')}\n"
            f"  名称: {created.get('Name', '')}\n"
            f"  版本: {created.get('Version', '')}\n"
            f"  状态: {created.get('State', {}).get('Display', '')}"
        )
    except Exception as e:
        return json.dumps({"error": f"创建物料失败: {str(e)}"})


def windchill_list_parts(max_results: str = "20") -> str:
    """列出 Windchill 物料列表"""
    try:
        client = _get_wc_client()
        parts = client.query_parts(limit=int(max_results))
        client.close()
        if parts:
            result = f"最近 {len(parts)} 个物料:\n\n"
            for p in parts:
                result += f"- {p.get('Number','')} | {p.get('Name','')} | v{p.get('Version','')} | {p.get('State',{}).get('Display','')}\n"
            return result
        return "Windchill 中没有物料数据。"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_query_bom(part_number: str) -> str:
    """查询 Windchill 物料的 BOM 结构树（产品结构树展开）。返回下级子件列表。"""
    try:
        client = _get_wc_client()
        part = client.query_part_by_number(part_number)
        bom_items = client.get_part_bom(part_number, bom_view="设计")
        client.close()

        lines = []
        if part:
            lines.append(f"物料: {part.get('Number','')} | {part.get('Name','')} | v{part.get('Version','')}")
            lines.append("")

        if not bom_items:
            lines.append("该物料没有 BOM 子件明细（产品结构树为空）。")
        else:
            lines.append(f"BOM 结构树（共 {len(bom_items)} 项子件）:")
            lines.append("")
            for i, item in enumerate(bom_items):
                child = item.get("Uses", {})
                pn = child.get("Number", "") or ""
                nm = child.get("Name", "") or ""
                qty = item.get("Quantity", "1")
                link_id = item.get("ID", "")
                lines.append(f"  {i+1}. [{pn}] {nm} × {qty}  (BOM链接ID: {link_id})")
            lines.append("")
            lines.append(f"共 {len(bom_items)} 项")
        return "\n".join(lines)
    except Exception as e:
        return json.dumps({"error": f"查询 BOM 失败: {str(e)}"})


def windchill_delete_bom_item(parent_number: str, child_number: str) -> str:
    """删除 Windchill 物料的 BOM 子件。parent_number=父物料编号, child_number=要删除的子件编号。自动处理检出→删除→检入。"""
    try:
        client = _get_wc_client()
        result = client.delete_part_use(child_number, parent_number)
        client.close()
        if result.get("success"):
            return f"✅ 已成功从物料 {parent_number} 的 BOM 中删除子件 {child_number}。系统已自动完成检出→删除→检入。"
        return "删除失败"
    except ValueError as e:
        return str(e)
    except Exception as e:
        return json.dumps({"error": f"删除 BOM 子件失败: {str(e)}"})


def windchill_add_bom_item(parent_number: str, child_number: str, quantity: float = 1.0) -> str:
    """向 Windchill 物料的 BOM 中添加子件。parent_number=父物料编号, child_number=子件编号, quantity=数量(默认1)。自动处理检出→添加→检入。"""
    try:
        client = _get_wc_client()
        result = client.add_part_use(parent_number, child_number, quantity)
        client.close()
        if result.get("success"):
            return f"✅ 已成功向物料 {parent_number} 的 BOM 中添加子件 [{child_number}]，数量 {quantity}。系统已自动完成检出→添加→检入。"
        return "添加失败"
    except ValueError as e:
        return str(e)
    except Exception as e:
        return json.dumps({"error": f"添加 BOM 子件失败: {str(e)}"})


def windchill_create_document(name: str, title: str = "", description: str = "", filepath: str = "") -> str:
    """在 Windchill 中创建新文档。name=文档名称, title=文档标题(可选), description=文档描述/内容(可选), filepath=上传文件路径(可选，提供后自动上传文件作为主内容)"""
    import os
    try:
        # 先检查文件是否存在（支持容器内 /host 挂载路径）
        actual_path = filepath
        if filepath:
            if not os.path.exists(filepath):
                host_path = '/host' + filepath
                if os.path.exists(host_path):
                    actual_path = host_path
                else:
                    return f"⚠️ 文件不存在: {filepath}\n请确认文件路径是否正确。文档尚未创建。"
            if not os.path.isfile(actual_path):
                return f"⚠️ 路径不是文件: {filepath}"

        client = _get_wc_client()
        result = client.create_document(name=name, title=title or name, description=description)
        created = result.get("value", [{}])[0]
        doc_id = created.get("ID", "")
        doc_num = created.get("Number", "")
        client.close()

        upload_info = ""
        upload_error = ""
        if actual_path and os.path.exists(actual_path):
            try:
                import urllib.request as _ur, ssl as _ssl, json as _json
                with open(actual_path, "rb") as f:
                    file_content = f.read()
                base_name = os.path.basename(filepath)
                ext = os.path.splitext(base_name)[1].lower()
                mime_map = {'.txt': 'text/plain', '.pdf': 'application/pdf', '.doc': 'application/msword',
                            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
                            '.xls': 'application/vnd.ms-excel', '.xlsx': 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                            '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg',
                            '.zip': 'application/zip', '.md': 'text/markdown', '.py': 'text/x-python'}
                mime_type = mime_map.get(ext, 'application/octet-stream')
                # 直接三阶上传（不检出）
                h_base = {"Authorization": f"Basic {base64.b64encode(b'wcadmin:wcadmin').decode()}"}
                import httpx as _httpx
                hc = _httpx.Client(verify=False, timeout=60)
                base_url = f"http://{getattr(settings,'windchill_host','61.169.97.58')}:7380/Windchill/servlet/odata"
                nonce = hc.get(f"{base_url}/v2/PTC/GetCSRFToken()", headers=h_base).json().get("NonceValue","")
                h = {**h_base, "CSRF_NONCE": nonce, "Content-Type": "application/json"}
                s1 = hc.post(f"{base_url}/v6/DocMgmt/Documents('{doc_id}')/PTC.DocMgmt.UploadStage1Action", json={"NoOfFiles":1}, headers=h)
                cache = s1.json()["value"][0]
                sid = str(cache["FileNames"][0])
                bound = f"----Boundary_{sid}"
                mp = (f"--{bound}\r\nContent-Disposition: form-data; name=\"Master_URL\"\r\n\r\n{cache['MasterUrl']}\r\n"
                      f"--{bound}\r\nContent-Disposition: form-data; name=\"CacheDescriptor_array\"\r\n\r\n{sid}:{sid}:{sid}:{len(file_content)};\r\n"
                      f"--{bound}\r\nContent-Disposition: form-data; name=\"{sid}\"; filename=\"{base_name}\"\r\nContent-Type: {mime_type}\r\n\r\n").encode() + file_content + (f"\r\n--{bound}--\r\n").encode()
                s2_h = {"Content-Type": f"multipart/form-data; boundary={bound}", "CSRF_NONCE": nonce,
                        "Authorization": f"Basic {base64.b64encode(b'wcadmin:wcadmin').decode()}",
                        "PTC-Applied-Container-Context": "Default"}
                ctx = _ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = _ssl.CERT_NONE
                s2_r = _ur.urlopen(_ur.Request(cache['ReplicaUrl'], data=mp, headers=s2_h, method="POST"), timeout=60, context=ctx)
                ci = _json.loads(s2_r.read())["contentInfos"][0]
                nonce = hc.get(f"{base_url}/v2/PTC/GetCSRFToken()", headers=h_base).json().get("NonceValue","")
                h = {**h_base, "CSRF_NONCE": nonce, "Content-Type": "application/json"}
                s3 = hc.post(f"{base_url}/v6/DocMgmt/Documents('{doc_id}')/PTC.DocMgmt.UploadStage3Action",
                    json={"ContentInfo":[{"StreamId":ci["streamId"],"EncodedInfo":ci["encodedInfo"],"FileName":base_name,
                                         "PrimaryContent":True,"MimeType":mime_type,"FileSize":ci["fileSize"]}]}, headers=h)
                hc.close()
                if s3.status_code in (200, 201):
                    upload_info = f"\n  ✅ 上传文件: {base_name} ({len(file_content)} 字节)"
                else:
                    upload_error = f"\n  ⚠️ 上传失败 (HTTP {s3.status_code})"
            except Exception as e:
                upload_error = f"\n  ⚠️ 上传出错: {str(e)[:200]}"

        desc_preview = (description[:80].replace('\n', '\\n') + "...") if description else "无"
        return (
            f"文档创建{'成功' if not upload_error else '成功但上传失败'}！\n"
            f"  编号: {doc_num}\n"
            f"  名称: {created.get('Name', '')}\n"
            f"  版本: {created.get('Version', '')}"
            f"{upload_info}"
            f"{upload_error}\n"
            f"  描述: {desc_preview}"
        )
    except Exception as e:
        return json.dumps({"error": f"创建文档失败: {str(e)}"})


# 废弃函数已移除 — 使用 windchill_create_document（支持上传文件）


# ── 通过 OData REST API 的生命周期/工作流操作 ─────────

def windchill_obsolete_part(number: str) -> str:
    """作废 Windchill 中的指定物料。通过 OData SetStateParts 操作。将状态设置为终态（Default Life Cycle 支持的状态：INWORK, UNDERREVIEW, RELEASED）。number=物料编号"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            # 查询有效状态转换
            valid = client.get_valid_state_transitions(number)
            if valid:
                states_str = "、".join(f"{s['display']}({s['value']})" for s in valid)
                return f"物料 {number} 的有效状态转换有：{states_str}\n该物料的 LifeCycleTemplate 中没有 OBSOLETE 状态，不支持直接作废，请管理员在 Windchill 中手动操作。"
            return f"未找到物料 {number} 的状态转换信息。"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"查询物料状态失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_create_cr(subject: str, description: str = "") -> str:
    """创建工程变更请求(CR)。OData ChangeMgmt API 不支持 CREATE 操作，需通过 SSH + WindchillAgent 执行。"""
    return _wc_run("create_cr", subject, description)


def windchill_create_co(subject: str, description: str = "") -> str:
    """创建工程变更通告(CO/ECN)。OData ChangeMgmt API 不支持 CREATE 操作，需通过 SSH + WindchillAgent 执行。"""
    return _wc_run("create_co", subject, description)


def windchill_approve_task(task_id: str, comment: str = "") -> str:
    """审批通过工作流任务。通过 OData Workflow API CompleteWorkitem 执行。task_id=工作流任务ID, comment=审批意见(可选)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.complete_workitem(
                workitem_id=task_id,
                vote_action="Approve",
                comment=comment or "",
            )
            return f"✅ 工作流任务已审批通过。\n结果: {json.dumps(result, ensure_ascii=False)[:300]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"审批任务失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_reject_task(task_id: str, comment: str = "") -> str:
    """驳回工作流任务。通过 OData Workflow API CompleteWorkitem 执行。task_id=工作流任务ID, comment=驳回原因(可选)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.complete_workitem(
                workitem_id=task_id,
                vote_action="Reject",
                comment=comment or "",
            )
            return f"✅ 工作流任务已驳回。\n结果: {json.dumps(result, ensure_ascii=False)[:300]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"驳回任务失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_workitems(status: str = "ACTIVE", max_results: str = "20") -> str:
    """查询 Windchill 工作流任务列表。status=状态(ACTIVE/POTENTIAL/COMPLETED)，max_results=最大条数"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_workitems(status=status, limit=int(max_results))
            if not items:
                return f"没有 {status} 状态的工作流任务。"
            lines = [f"共 {len(items)} 个工作流任务（状态: {status}）:\n"]
            for wi in items:
                act = wi.get("Activity", {})
                owner = wi.get("Owner", {})
                lines.append(
                    f"- 任务: {wi.get('TaskName', '')}\n"
                    f"  ID: {wi.get('ID', '')}\n"
                    f"  状态: {wi.get('Status', {}).get('Display', '')}\n"
                    f"  负责人: {owner.get('Name', '未知')}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})

def windchill_revise_part(number: str) -> str:
    """修订（升版）Windchill 物料。通过 OData ReviseParts 操作创建新版本。number=物料编号"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.revise_part(number)
            revised = result.get("value", [{}])[0]
            return (
                f"✅ 物料 {number} 已成功升版！\n"
                f"  新版本: {revised.get('Version', '')}\n"
                f"  新物料ID: {revised.get('ID', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"升版物料失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_update_part(number: str, field: str = "", value: str = "") -> str:
    """更新 Windchill 物料属性。通过 OData UpdateParts 操作。number=物料编号, field=属性名, value=新值"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            # 常用属性映射
            FIELD_MAP = {
                "名称": "Name",
                "name": "Name",
                "材质": "ComTrrdcMAT",
                "材料": "ComTrrdcMAT",
                "material": "ComTrrdcMAT",
                "中文名称": "ComTrrdcZWMC",
                "英文名称": "ComTrrdcYWMC",
                "设计等级": "ComTrrdcDesignLevel",
            }
            api_field = FIELD_MAP.get(field, field)
            updates = {api_field: value}

            result = client.update_part(number, updates)
            updated = result.get("value", [{}])[0]
            return (
                f"✅ 物料 {number} 已更新！\n"
                f"  修改字段: {field} → {value}\n"
                f"  状态: {updated.get('State', {}).get('Display', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"更新物料失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_change_orders(max_results: str = "20") -> str:
    """查询 Windchill 变更通告(CO)列表。通过 OData ChangeMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_change_orders(limit=int(max_results))
            if not items:
                return "Windchill 中没有变更通告。"
            lines = [f"共 {len(items)} 个变更通告:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Number','')} | {item.get('Name','')}\n"
                    f"  状态: {item.get('State',{}).get('Display','')} | "
                    f"  创建者: {item.get('CreatedBy','')}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_change_requests(max_results: str = "20") -> str:
    """查询 Windchill 变更请求(CR)列表。通过 OData ChangeMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_change_requests(limit=int(max_results))
            if not items:
                return "Windchill 中没有变更请求。"
            lines = [f"共 {len(items)} 个变更请求:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Number','')} | {item.get('Name','')}\n"
                    f"  状态: {item.get('State',{}).get('Display','')}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_users(max_results: str = "20") -> str:
    """查询 Windchill 用户列表。通过 OData PrincipalMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_users(limit=int(max_results))
            if not items:
                return "未查询到用户信息，当前 API 可能没有开放用户查询权限。"
            lines = [f"共 {len(items)} 个用户:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Name','')}"
                    f"{' | ' + item.get('FullName','') if item.get('FullName') else ''}"
                    f"{' | ' + item.get('Email','') if item.get('Email') else ''}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_groups(max_results: str = "20") -> str:
    """查询 Windchill 用户组列表。通过 OData PrincipalMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_groups(limit=int(max_results))
            if not items:
                return "未查询到用户组信息。"
            lines = [f"共 {len(items)} 个用户组:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Name','')}"
                    f"{' — ' + item.get('Description','') if item.get('Description') else ''}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_reassign_task(task_id: str, user_name: str, comment: str = "") -> str:
    """转派 Windchill 工作流任务给其他用户。通过 OData Workflow API ReassignWorkItems 执行。task_id=任务ID, user_name=目标用户名, comment=转派原因"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.reassign_workitem(
                workitem_id=task_id,
                user_name=user_name,
                comment=comment or "",
            )
            return f"✅ 工作流任务已转派给 {user_name}。\n结果: {json.dumps(result, ensure_ascii=False)[:200]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"转派任务失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_documents(max_results: str = "20") -> str:
    """查询 Windchill 文档列表。通过 OData DocMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_documents(limit=int(max_results))
            if not items:
                return "Windchill 中没有文档。"
            lines = [f"共 {len(items)} 个文档:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Number','')} | {item.get('Name','')}\n"
                    f"  版本: {item.get('Version','')} | "
                    f"状态: {item.get('State',{}).get('Display','')}\n"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_server_status() -> str:
    """查询 Windchill 服务器整体状态。检测 OData API、Tomcat、响应延迟、实体数量等。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            status = client.check_server_status()
            if status.get("server") == "offline":
                return "❌ Windchill 服务器离线（OData API 无响应）"

            lines = [
                "## Windchill 服务器状态",
                "",
                f"**服务器**: {'✅ 在线' if status.get('odata') else '❌ 离线'}",
                f"**Tomcat**: {'✅ 运行中' if status.get('tomcat') else '❌ 异常'}",
                f"**OData API**: {'✅ 正常' if status.get('odata') else '❌ 异常'}",
                f"**响应延迟**: {status.get('response_time_ms', 0)}ms",
                "",
                "### 数据统计",
                f"- 物料总数（近20条）: {status.get('parts_count', 'N/A')}",
                f"- 文档总数（近20条）: {status.get('documents_count', 'N/A')}",
                f"- 变更通告数（近20条）: {status.get('change_orders_count', 'N/A')}",
                f"- 变更请求数（近20条）: {status.get('change_requests_count', 'N/A')}",
                f"- 活跃工作流任务: {status.get('active_workitems', 'N/A')}",
                f"- 待分配工作流任务: {status.get('potential_workitems', 'N/A')}",
            ]
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"查询状态失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_worker_agent_status() -> str:
    """查询 Windchill Worker Agent（工作器代理）状态。通过访问 WVS 管理页面提取 CAD 工作器状态信息。"""
    try:
        import httpx
        from app.config import settings

        host = getattr(settings, "windchill_host", "61.169.97.58")
        port = getattr(settings, "windchill_http_port", "7380")
        user = getattr(settings, "windchill_odata_user", "wcadmin")
        pwd = getattr(settings, "windchill_odata_password", "wcadmin")

        import base64
        auth = base64.b64encode(f"{user}:{pwd}".encode()).decode()

        url = (
            f"http://{host}:{port}/Windchill/wtcore/jsp/wvs/admincad.jsp"
            "?containerOid=OR:wt.inf.container.ExchangeContainer:6&u8=1"
        )

        with httpx.Client(verify=False, timeout=30) as client:
            resp = client.get(
                url,
                headers={
                    "Authorization": f"Basic {auth}",
                    "Accept": "text/html",
                },
            )
            resp.raise_for_status()
            html = resp.text

        # 解析 Worker Agent 状态
        import re
        lines = ["## Worker Agent（工作器代理）状态", ""]

        # 查找所有 worker 行
        worker_rows = re.findall(
            r'<TR[^>]*class="table(?:odd|even)rowbg"[^>]*>.*?</TR>',
            html, re.DOTALL
        )

        if not worker_rows:
            # 备用提取方式：找包含 Worker 表头和 VM 行的数据
            all_rows = re.findall(r'<TR[^>]*>(.*?)</TR>', html, re.DOTALL)
            for row in all_rows:
                if 'VM' in row or 'worker' in row.lower():
                    cells = re.findall(r'<DIV[^>]*class="tabledatacell"[^>]*>(.*?)</DIV>', row, re.DOTALL)
                    if not cells:
                        cells = re.findall(r'<DIV[^>]*>(.*?)</DIV>', row, re.DOTALL)
                    worker_name = ''
                    status = ''
                    online = ''
                    jobs = ''

                    for j, cell in enumerate(cells):
                        text = re.sub(r'<[^>]+>', ' ', cell)
                        text = re.sub(r'\s+', ' ', text).strip()

                        if j == 1:
                            worker_name = text
                        elif j == 2:
                            online = "在线" if 'checked.gif' in cell or 'checked' in cell else "离线" if 'unchecked.gif' in cell else ""
                        elif j == 3:
                            status = text
                        elif j == 5:
                            jobs = text

                    if worker_name:
                        lines.append(f"- **{worker_name}**")
                        if online:
                            lines.append(f"  在线状态: {online}")
                        lines.append(f"  运行状态: {status or '未知'}")
                        if jobs:
                            lines.append(f"  作业数: {jobs}")
                        lines.append("")

        if len(lines) <= 3:
            # 尝试简单关键词提取
            for row in all_rows:
                if 'VM' in row:
                    text = re.sub(r'<[^>]+>', ' ', row)
                    text = re.sub(r'\s+', ' ', text).strip()
                    lines.append(f"- {text[:100]}")

        if len(lines) <= 3:
            lines.append("未找到 Worker Agent 状态数据，可能是页面访问受限。")

        lines.append("---")
        lines.append(f"*数据来源: {url}*")

        return "\n".join(lines)

    except httpx.HTTPStatusError as e:
        return f"❌ 访问 Worker Agent 管理页面失败 (HTTP {e.response.status_code})"
    except httpx.RequestError as e:
        return f"❌ 无法连接 Windchill 服务器: {e}"
    except Exception as e:
        return json.dumps({"error": f"查询 Worker Agent 状态失败: {str(e)}"})


def windchill_worker_control(action: str = "status", name: str = "", host: str = "", instance: str = "1") -> str:
    """控制 Windchill Worker Agent（工作器代理/工作器）。
    通过 WVS 管理页面 admincad.jsp 操作。
    action=操作(status/start/stop/start_all/stop_all/reload),
    name=工作器类型(PROE/OFFICE等), host=主机名, instance=实例号。
    start和stop需要name+host+instance参数（从 worker_agent_status 查看）。"""
    try:
        import httpx, re
        from app.config import settings

        wc_host = getattr(settings, "windchill_host", "61.169.97.58")
        wc_port = getattr(settings, "windchill_http_port", "7380")
        user = getattr(settings, "windchill_odata_user", "wcadmin")
        pwd = getattr(settings, "windchill_odata_password", "wcadmin")

        import base64
        auth = base64.b64encode(f"{user}:{pwd}".encode()).decode()
        headers = {"Authorization": f"Basic {auth}"}
        base_url = f"http://{wc_host}:{wc_port}/Windchill/wtcore/jsp/wvs"

        with httpx.Client(verify=False, timeout=15) as client:
            # Step 1: 先获取 CSRF_NONCE
            r = client.get(
                f"{base_url}/admincad.jsp",
                params={"containerOid": "OR:wt.inf.container.ExchangeContainer:6", "u8": "1"},
                headers=headers,
            )
            r.raise_for_status()
            nonce_match = re.search(r'CSRF_NONCE=([^"&]+)', r.text)
            if not nonce_match:
                return "无法获取 CSRF_NONCE，页面访问可能受限。"
            nonce = nonce_match.group(1)

            act = action.lower().strip()

            # Step 2: 执行操作
            if act == "status":
                # 直接返回 agent status 的结果
                r = client.get(
                    f"{base_url}/admincad.jsp",
                    params={"containerOid": "OR:wt.inf.container.ExchangeContainer:6", "u8": "1"},
                    headers=headers,
                )
                html = r.text
                return _parse_worker_status(html, base_url)

            elif act == "start_all":
                r = client.get(f"{base_url}/admincad.jsp?startAll=1&CSRF_NONCE={nonce}", headers=headers)
                return "✅ 已发送启动所有工作器命令，请稍后用 status 查看结果。"

            elif act == "stop_all":
                r = client.get(f"{base_url}/admincad.jsp?stopAll=1&CSRF_NONCE={nonce}", headers=headers)
                return "✅ 已发送停止所有工作器命令，请稍后用 status 查看结果。"

            elif act == "reload":
                r = client.get(f"{base_url}/admincad.jsp?reload=1&CSRF_NONCE={nonce}", headers=headers)
                return "✅ 工作器配置文件已重新加载。"

            elif act == "start":
                if not name or not host:
                    return "启动工作器需要 name(类型) 和 host(主机名) 参数。\n示例: start&name=PROE&host=VM73&instance=1"
                r = client.get(
                    f"{base_url}/admincad.jsp?start={name}&host={host}&instanceNumber={instance}&starttime=60&CSRF_NONCE={nonce}",
                    headers=headers,
                )
                return f"✅ 已发送启动 {name}@{host}:{instance} 命令，请稍后用 status 查看。"

            elif act == "stop":
                if not name or not host:
                    return "停止工作器需要 name(类型) 和 host(主机名) 参数。\n示例: stop&name=PROE&host=VM73&instance=1"
                r = client.get(
                    f"{base_url}/admincad.jsp?offline={name}&host={host}&instanceNumber={instance}&CSRF_NONCE={nonce}",
                    headers=headers,
                )
                return f"✅ 已发送停止 {name}@{host}:{instance} 命令，请稍后用 status 查看。"

            elif act == "restart":
                # 先停止再启动
                if not name or not host:
                    return "重启工作器需要 name 和 host 参数。"
                client.get(
                    f"{base_url}/admincad.jsp?offline={name}&host={host}&instanceNumber={instance}&CSRF_NONCE={nonce}",
                    headers=headers,
                )
                client.get(
                    f"{base_url}/admincad.jsp?start={name}&host={host}&instanceNumber={instance}&starttime=60&CSRF_NONCE={nonce}",
                    headers=headers,
                )
                return f"✅ 已发送重启 {name}@{host}:{instance} 命令（先停止→再启动），请稍后用 status 查看。"

            elif act == "debug":
                r = client.get(f"{base_url}/admincad.jsp?startindebug=1&CSRF_NONCE={nonce}", headers=headers)
                return "✅ 已发送调试模式启动命令（详细日志输出）。"

            else:
                return (f"不支持的操作: {act}。支持: status, start_all, stop_all, "
                        f"reload, start, stop, restart, debug\n"
                        f"start/stop/restart 需要: name(类型)+host(主机)+instance(实例号)")

    except httpx.HTTPStatusError as e:
        return f"❌ Worker Agent 操作失败 (HTTP {e.response.status_code})"
    except httpx.RequestError as e:
        return f"❌ 无法连接 Windchill 服务器: {e}"
    except Exception as e:
        return json.dumps({"error": f"Worker Agent 控制失败: {str(e)}"})


def _parse_worker_status(html: str, base_url: str) -> str:
    """解析 Worker Agent 管理页面的 HTML 为状态文本"""
    import re
    lines = ["## Worker Agent 状态\n"]

    # 查找 worker 数据行
    all_rows = re.findall(r'<TR[^>]*>(.*?)</TR>', html, re.DOTALL)
    for row in all_rows:
        if 'VM' in row or 'worker' in row.lower():
            cells = re.findall(r'<DIV[^>]*class="tabledatacell"[^>]*>(.*?)</DIV>', row, re.DOTALL)
            if not cells:
                cells = re.findall(r'<DIV[^>]*>(.*?)</DIV>', row, re.DOTALL)

            worker_name = ''
            status = ''
            online = ''
            jobs = ''
            for j, cell in enumerate(cells):
                text = re.sub(r'<[^>]+>', ' ', cell)
                text = re.sub(r'\s+', ' ', text).strip()
                if j == 1:
                    worker_name = text
                elif j == 2:
                    online = "✅ 在线" if 'checked.gif' in cell else "❌ 离线"
                elif j == 3:
                    status = text
                elif j == 5:
                    jobs = text

            if worker_name:
                lines.append(f"  {worker_name}")
                lines.append(f"    在线: {online}")
                lines.append(f"    状态: {status or '未知'}")
                lines.append(f"    作业: {jobs or '0'}")
                lines.append("")

    if len(lines) <= 2:
        lines.append("未找到 Worker 数据。")

    return "\n".join(lines)


def windchill_query_logs(directory: str = "wt.logs.dir", file_pattern: str = "", max_age: str = "", max_results: str = "30") -> str:
    """查询 Windchill 系统日志文件列表。通过 Log File Viewer 页面获取。directory=日志目录(wt.logs.dir/wt.webserver.logs.dir)，file_pattern=文件名过滤，max_age=最大天数，max_results=最大返回数。支持同时搜索两个目录用逗号分隔：wt.logs.dir,wt.webserver.logs.dir"""
    try:
        import httpx, re
        from app.config import settings

        host = getattr(settings, "windchill_host", "61.169.97.58")
        port = getattr(settings, "windchill_http_port", "7380")
        user = getattr(settings, "windchill_odata_user", "wcadmin")
        pwd = getattr(settings, "windchill_odata_password", "wcadmin")

        import base64
        auth = base64.b64encode(f"{user}:{pwd}".encode()).decode()

        dirs = [d.strip() for d in directory.split(",")]
        data = {"fs": "true", "maxLines": max_results}
        for d in dirs:
            data["logDir"] = d
        if file_pattern:
            data["filePattern"] = file_pattern
        if max_age:
            data["maxAge"] = max_age

        with httpx.Client(verify=False, timeout=30) as client:
            resp = client.post(
                f"http://{host}:{port}/Windchill/wtcore/jsp/jmx/logFiles.jsp",
                data=data,
                headers={"Authorization": f"Basic {auth}"},
            )
            resp.raise_for_status()
            html = resp.text

        links = re.findall(r'href="([^"]*viewLogFile[^"]*)"[^>]*>([^<]+)</a>', html)
        if not links:
            return "未找到匹配的日志文件。"

        limit = int(max_results)
        lines = [f"共 {len(links)} 个日志文件:" if file_pattern else f"共 {len(links)} 个日志文件（最新{limit}条）:"]
        lines.append("")
        for url, name in links[:limit]:
            lines.append(f"- {name}")
        return "\n".join(lines)
    except httpx.HTTPStatusError as e:
        return f"❌ 访问日志页面失败 (HTTP {e.response.status_code})"
    except Exception as e:
        return json.dumps({"error": f"查询日志失败: {str(e)}"})


def windchill_view_log(filename: str, directory: str = "wt.logs.dir", max_lines: str = "50", search: str = "") -> str:
    """查看 Windchill 日志文件内容。filename=日志文件名(从查询结果中获取)，directory=日志目录，max_lines=最大行数，search=内容搜索关键词(可选)"""
    try:
        import httpx, re
        from app.config import settings

        host = getattr(settings, "windchill_host", "61.169.97.58")
        port = getattr(settings, "windchill_http_port", "7380")
        user = getattr(settings, "windchill_odata_user", "wcadmin")
        pwd = getattr(settings, "windchill_odata_password", "wcadmin")

        import base64
        auth = base64.b64encode(f"{user}:{pwd}".encode()).decode()

        with httpx.Client(verify=False, timeout=30) as client:
            # Step 1: 先查询日志列表获取正确 view 路径（含 sm 参数）
            list_resp = client.post(
                f"http://{host}:{port}/Windchill/wtcore/jsp/jmx/logFiles.jsp",
                data={"fs": "true", "logDir": directory, "maxLines": "50", "filePattern": filename},
                headers={"Authorization": f"Basic {auth}"},
            )
            list_resp.raise_for_status()
            list_html = list_resp.text

            # 在列表中找到匹配的 view URL
            view_path = None
            for m in re.finditer(r'href="([^"]*viewLogFile[^"]*)"[^>]*>([^<]+)</a>', list_html):
                if m.group(2).strip() == filename.strip() or filename.strip() in m.group(2):
                    view_path = m.group(1)
                    break

            if not view_path:
                # 如果没找到精确匹配，用第一个 viewLogFile 链接的 sm 参数构建
                all_links = re.findall(r'href="([^"]*viewLogFile[^"]+)"', list_html)
                if all_links:
                    import urllib.parse
                    parsed = urllib.parse.urlparse(all_links[0])
                    params = urllib.parse.parse_qs(parsed.query)
                    sm_val = params.get("sm", [""])[0]
                    from urllib.parse import quote
                    view_path = f"viewLogFile.jsp?sm={quote(sm_val)}&logDir={quote(directory)}&re=&file={quote(filename)}"
                else:
                    return "无法获取日志文件的查看路径。"

            # Step 2: 构建完整的 view URL（解码 HTML 实体 &amp; → &）
            import html as html_mod
            clean_path = html_mod.unescape(view_path)
            full_url = f"http://{host}:{port}/Windchill/wtcore/jsp/jmx/{clean_path}"
            if search:
                from urllib.parse import quote
                sep = "&" if "?" in clean_path else "?"
                full_url += f"{sep}searchString={quote(search)}"

            resp = client.get(
                full_url,
                headers={"Authorization": f"Basic {auth}"},
                timeout=60,
            )
            resp.raise_for_status()
            text = resp.text

        pre_match = re.search(r"<pre>(.*?)</pre>", text, re.DOTALL)
        if pre_match:
            content = pre_match.group(1)
        else:
            content = re.sub(r"<[^>]+>", "\n", text)
            content = "\n".join(l for l in content.split("\n") if l.strip())

        lines_list = [l for l in content.split("\n") if l.strip()]
        limit = int(max_lines)
        if len(lines_list) > limit:
            lines_list = lines_list[-limit:]
            info = f"（显示最后 {limit} 行，共 {len(lines_list)}+ 行）"
        else:
            info = f"（共 {len(lines_list)} 行）"
        if search:
            info += f"，搜索关键词: {search}"

        result = f"## 日志文件: {filename}\n{info}\n\n```\n"
        result += "\n".join(lines_list)
        result += "\n```"
        if len(result) > 8000:
            result = result[:8000] + "\n...（内容过长已截断）"
        return result
    except httpx.HTTPStatusError as e:
        return f"❌ 读取日志失败 (HTTP {e.response.status_code})"
    except Exception as e:
        return json.dumps({"error": f"读取日志失败: {str(e)}"})


def windchill_generate_type_xml(name: str, base_type: str = "WTPart", attributes: str = "") -> str:
    """生成 Windchill 类型属性定义 XML 文件。用于 LoadFileDefinition 命令导入。name=类型显示名称，base_type=基类型(默认WTPart)，attributes=属性定义，JSON格式：[{"name":"属性名","type":"STRING","label":"标签","searchable":true}]"""
    try:
        import json
        attr_list = json.loads(attributes) if attributes else []
        if not attr_list:
            return "请提供至少一个属性定义。"

        DATA_TYPES = ["STRING", "INTEGER", "DOUBLE", "BOOLEAN", "DATE", "LONG", "SHORT", "FLOAT", "BIGDECIMAL"]
        lines = [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<UDFDefinitions xmlns="http://www.ptc.com/Windchill/load/TypeDef.xsd">',
            f'  <TypeDef name="{name}" baseType="{base_type}">',
        ]
        for attr in attr_list:
            attr_name = attr.get("name", "")
            if not attr_name:
                continue
            attr_type = attr.get("type", "STRING").upper()
            if attr_type not in DATA_TYPES:
                attr_type = "STRING"
            attr_label = attr.get("label", attr_name)
            attr_desc = attr.get("description", attr_label)
            attr_searchable = str(attr.get("searchable", True)).lower()
            attr_required = str(attr.get("required", False)).lower()
            lines.append(f'    <AttributeDef name="{attr_name}" dataType="{attr_type}" description="{attr_desc}">')
            lines.append(f'      <Property name="label" value="{attr_label}"/>')
            lines.append(f'      <Property name="searchable" value="{attr_searchable}"/>')
            lines.append(f'      <Property name="required" value="{attr_required}"/>')
            lines.append("    </AttributeDef>")
        lines.append("  </TypeDef>")
        lines.append("</UDFDefinitions>")
        xml_content = "\n".join(lines)

        table_rows = "\n".join(
            f"| {a.get('name','')} | {a.get('type','STRING')} | {a.get('label', a.get('name',''))} | {str(a.get('searchable', True))} | {str(a.get('required', False))} |"
            for a in attr_list if a.get("name")
        )
        return (
            f"XML 已生成！\n"
            f"```xml\n{xml_content}\n```\n"
            f"---\n"
            f"保存为 `{name}_TypeDef.xml`，上传到服务器后执行:\n"
            f"`windchill LoadFileDefinition {name}_TypeDef.xml`\n\n"
            f"| 属性 | 类型 | 标签 | 可搜索 | 必填 |\n"
            f"|------|------|------|:------:|:----:|\n"
            f"{table_rows}"
        )
    except json.JSONDecodeError:
        return 'attributes 格式错误，需为 JSON 数组，如 [{"name":"硬度","type":"STRING"}]'
    except Exception as e:
        return json.dumps({"error": f"生成 XML 失败: {str(e)}"})


def windchill_generate_class_xml(name: str, nodes: str = "") -> str:
    """生成 Windchill 分类定义 XML 文件。name=分类树名称，nodes=JSON数组：[{"name":"标准件","internalName":"Standard","children":[{"name":"螺栓","attributes":[{"name":"规格","type":"STRING"}]}]}]"""
    try:
        import json
        node_list = json.loads(nodes) if nodes else []
        if not node_list:
            return "请提供至少一个分类节点。"

        lines = ['<?xml version="1.0" encoding="UTF-8"?>', f'<ClassificationSchema name="{name}">']

        def render_nodes(nodes_data, indent=2):
            prefix = "  " * indent
            for node in nodes_data:
                node_name = node.get("name", "")
                node_internal = node.get("internalName", node_name)
                if not node_name:
                    continue
                lines.append(f'{prefix}<Node name="{node_name}" internalName="{node_internal}">')
                for attr in node.get("attributes", []):
                    attr_name = attr.get("name", "")
                    if not attr_name:
                        continue
                    attr_type = attr.get("type", "STRING").upper()
                    attr_internal = attr.get("internalName", attr_name)
                    a = f'{prefix}  <Attribute name="{attr_name}" internalName="{attr_internal}" dataType="{attr_type}"'
                    if attr.get("description"):
                        a += f' description="{attr["description"]}"'
                    a += "/>"
                    lines.append(a)
                render_nodes(node.get("children", []), indent + 1)
                lines.append(f"{prefix}</Node>")

        render_nodes(node_list)
        lines.append("</ClassificationSchema>")
        xml_content = "\n".join(lines)

        def count_nodes(nodes_data):
            c = len(nodes_data)
            for n in nodes_data:
                c += count_nodes(n.get("children", []))
            return c

        def count_attrs(nodes_data):
            c = sum(len(n.get("attributes", [])) for n in nodes_data)
            for n in nodes_data:
                c += count_attrs(n.get("children", []))
            return c

        return (
            f"XML 已生成！\n"
            f"```xml\n{xml_content}\n```\n"
            f"---\n"
            f"统计: {count_nodes(node_list)} 个节点, {count_attrs(node_list)} 个属性\n"
            f"保存为 `{name}_Classification.xml`，上传到服务器后执行:\n"
            f"`windchill LoadClassification {name}_Classification.xml`"
        )
    except json.JSONDecodeError:
        return 'nodes 格式错误，需为 JSON 数组'
    except Exception as e:
        return json.dumps({"error": f"生成 XML 失败: {str(e)}"})


# ── SSH 遗留工具（仅用于 OData 不支持的变更管理创建操作） ─────────

def _wc_run(operation: str, *args: str) -> str:
    """通过 SSH 执行 Windchill 操作（仅用于 create_cr/create_co 等 OData 不支持的创建操作）。"""
    import subprocess
    host = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
    port = getattr(settings, "windchill_ssh_port", "2222")
    user = getattr(settings, "windchill_user", "administrator")
    pwd = getattr(settings, "windchill_password", "Pisx@123")
    wt_home = getattr(settings, "windchill_home", "D:/ptc/Windchill_12.1/Windchill")
    all_args = " ".join(f'"{a}"' for a in args if a)
    remote_cmd = f'cd {wt_home}\\bin; .\\windchill.exe WindchillAgent {operation} {all_args}'
    cmd = ["sshpass","-p",pwd,"ssh","-o","StrictHostKeyChecking=no","-o","ConnectTimeout=15","-p",port,f"{user}@{host}",remote_cmd]
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=30)
        raw = result.stdout
        for enc in ('utf-8','gbk','gb18030'):
            try: return raw.decode(enc).strip()
            except: continue
        return raw.decode('gbk',errors='replace').strip()
    except subprocess.TimeoutExpired:
        return json.dumps({"error":"Windchill operation timed out"})
    except Exception as e:
        return json.dumps({"error":str(e)})


def _ssh_run(host: str, port: str, user: str, pwd: str, cmd: str, timeout: int = 60) -> str:
    """通过 SSH 在远程服务器上执行命令并返回输出。"""
    import subprocess
    full_cmd = ["sshpass", "-p", pwd, "ssh",
                "-o", "StrictHostKeyChecking=no",
                "-o", "ConnectTimeout=15",
                "-p", port,
                f"{user}@{host}", cmd]
    try:
        result = subprocess.run(full_cmd, capture_output=True, timeout=timeout)
        for enc in ('utf-8', 'gbk', 'gb18030'):
            try:
                return result.stdout.decode(enc).strip()
            except UnicodeDecodeError:
                continue
        return result.stdout.decode('gbk', errors='replace').strip()
    except subprocess.TimeoutExpired:
        return "TIMEOUT"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_server_methodserver(action: str = "status") -> str:
    """启动/停止/重启/查询 Windchill MethodServer 状态。通过 SSH 执行 windchill 命令。action=操作(status/start/stop/restart)"""
    try:
        from app.config import settings
        host, port, user, pwd = _ssh_params()
        wt_home = getattr(settings, "windchill_home", "D:/ptc/Windchill_12.1/Windchill")

        action = action.lower().strip()

        if action == "status":
            remote_cmd = f'cd {wt_home}\\bin; .\\windchill.exe status'
        elif action == "start":
            remote_cmd = f'cd {wt_home}\\bin; .\\windchill.exe start'
        elif action == "stop":
            remote_cmd = f'cd {wt_home}\\bin; .\\windchill.exe stop'
        elif action == "restart":
            remote_cmd = f'cd {wt_home}\\bin; .\\windchill.exe stop; Start-Sleep 30; .\\windchill.exe start'
        else:
            return f"不支持的操作: {action}，支持: status/start/stop/restart"

        result = _ssh_run(host, port, user, pwd, remote_cmd, timeout=120 if action != "status" else 30)

        if result == "TIMEOUT":
            return f"⏱ MethodServer {action} 操作超时（命令可能仍在后台执行）"

        return f"MethodServer {action}:\n```\n{result[:2000]}\n```"
    except Exception as e:
        return json.dumps({"error": f"MethodServer 操作失败: {str(e)}"})


def _ora_sql(sqlplus: str, sql_text: str, timeout: int = 30) -> str:
    """在远程 Oracle 上执行 SQL 并返回结果（tempfile + --%）。"""
    import random
    tag = random.randint(10000, 99999)
    host, port, user, pwd = _ssh_params()
    temp = f'C:\\Windows\\Temp\\o_{tag}.sql'
    oh = 'D:\\oracle\\WINDOWS.X64_193000_db_home'
    lines = sql_text.strip().split('\n')
    echo_cmds = ' & echo '.join(l.strip() for l in lines if l.strip() and not l.strip().startswith('SET '))
    cmd = (f'cmd /c --% "echo SET PAGESIZE 1000 LINESIZE 200 FEEDBACK OFF HEADING ON > {temp}'
           f' & echo {echo_cmds} >> {temp}'
           f' & echo EXIT >> {temp}'
           f' & {oh}\\bin\\sqlplus -S / as sysdba @{temp}'
           f' & del {temp}"')
    return _ssh_run(host, port, user, pwd, cmd, timeout=timeout)


_ORA_SQL = {
    "tablespace": "SELECT t.tablespace_name, ROUND(SUM(f.bytes)/1024/1024/1024,2) AS total_gb FROM dba_data_files f GROUP BY t.tablespace_name ORDER BY 1",
    "session": "SELECT s.status, COUNT(*) AS cnt, ROUND(AVG(s.last_call_et)/60,1) AS avg_idle_min, NVL(SUBSTR(s.program,1,30),'N/A') AS program FROM v$session s WHERE s.type!='BACKGROUND' GROUP BY s.status, SUBSTR(s.program,1,30) ORDER BY cnt DESC",
    "session_detail": "SELECT s.sid, s.serial#, s.username, s.status, ROUND(s.last_call_et/60,1) AS idle_min, SUBSTR(s.program,1,40) AS program, SUBSTR(s.machine,1,30) AS machine, s.sql_id, s.event FROM v$session s WHERE s.username IS NOT NULL ORDER BY s.last_call_et ASC",
    "top_sql": "SELECT * FROM (SELECT ROUND(elapsed_time/1000000,1) AS elapsed_sec, ROUND(cpu_time/1000000,1) AS cpu_sec, executions, ROUND(rows_processed/NULLIF(executions,0)) AS rows_per_exec, SUBSTR(sql_text,1,100) AS sql_text FROM v$sqlstats ORDER BY elapsed_time DESC) WHERE ROWNUM <= 20",
    "size": "SELECT file_type, COUNT(*) AS files, ROUND(SUM(bytes)/1024/1024/1024,2) AS total_gb FROM dba_data_files GROUP BY file_type UNION ALL SELECT 'REDO_LOG', COUNT(*), ROUND(SUM(bytes)/1024/1024/1024,2) FROM v$log",
    "user": "SELECT username, account_status, TO_CHAR(created,'YYYY-MM-DD') AS created, default_tablespace FROM dba_users WHERE username NOT IN ('SYS','SYSTEM','DBSNMP','XDB','OUTLN') ORDER BY created DESC",
    "wait": "SELECT event, wait_class, total_waits, ROUND(time_waited_micro/1000000,1) AS waited_sec FROM v$system_event WHERE wait_class!='Idle' ORDER BY time_waited_micro DESC FETCH FIRST 15 ROWS ONLY",
    "autoextend": "SELECT TABLESPACE_NAME, FILE_NAME, BYTES/1024/1024 AS SIZE_MB, AUTOEXTENSIBLE, MAXBYTES/1024/1024 AS MAX_MB FROM DBA_DATA_FILES WHERE TABLESPACE_NAME = 'USERS'",
    "awr_snapshots": "SELECT SNAP_ID, TO_CHAR(BEGIN_INTERVAL_TIME,'YYYY-MM-DD HH24:MI') AS BEGIN_TIME, TO_CHAR(END_INTERVAL_TIME,'YYYY-MM-DD HH24:MI') AS END_TIME FROM DBA_HIST_SNAPSHOT WHERE DBID = (SELECT DBID FROM V$DATABASE) AND BEGIN_INTERVAL_TIME > SYSDATE - 7 ORDER BY SNAP_ID",
}


def windchill_oracle_backup(method: str = "expdp", dump_dir: str = "", schemas: str = "") -> str:
    """备份 Oracle 数据库。method=备份方式(expdp/rman)，dump_dir=导出目录，schemas=要导出的模式列表"""
    import datetime
    try:
        host, port, user, pwd = _ssh_params()
        oh = "D:\\oracle\\WINDOWS.X64_193000_db_home"
        date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        method = method.lower().strip()

        if method == "expdp":
            dump_file = f"knowagent_{date_str}.dmp"
            log_file = f"knowagent_{date_str}.log"
            dir_name = dump_dir or "DATA_PUMP_DIR"
            expdp_exe = f"{oh}\\bin\\expdp"
            cmd = f'cmd /c --% "echo {expdp_exe} system/Pisx123 directory={dir_name} dumpfile={dump_file} logfile={log_file}'
            if schemas:
                cmd += f' schemas={schemas}'
            cmd += '"'
            result = _ssh_run(host, port, user, pwd, cmd, timeout=300)
            return f"expdp 备份:\n```\n{dump_file}\n```\n{result[:2000]}"
        elif method == "rman":
            # 先检查归档模式
            oh = "D:\\oracle\\WINDOWS.X64_193000_db_home"
            check_cmd = f'cmd /c --% "echo ARCHIVE LOG LIST; | {oh}\\bin\\sqlplus -S / as sysdba"'
            check_result = _ssh_run(host, port, user, pwd, check_cmd, timeout=15)
            if "Database log mode" in check_result and "No Archive" in check_result:
                return ("❌ 数据库未开启归档模式，无法执行 RMAN 备份。\n\n"
                        "请先执行归档日志开启操作。\n"
                        "这会重启数据库，请确保没有其他用户连接。\n\n"
                        "如需开启，请确认：oracle_enable_archivelog")
            elif "Database log mode" not in check_result:
                return f"无法检查归档模式:\n{check_result[:500]}"
            tag = f"KNOWAGENT_{date_str}"
            rman_exe = f"{oh}\\bin\\rman"
            cmd = f'cmd /c --% "echo BACKUP DATABASE PLUS ARCHIVELOG TAG {tag}; | {rman_exe} target /"'
            result = _ssh_run(host, port, user, pwd, cmd, timeout=600)
            return f"RMAN 备份:\n```\n{tag}\n```\n{result[:2000]}"

        if act == "status":
            cmd = f'{{lsnrctl}} status 2>&1 & echo ===DB=== & cmd /c --% "echo SELECT instance_name, version, status, database_status, TO_CHAR(startup_time,CHR(39)||\"YYYY-MM-DD HH24:MI:SS\"||CHR(39)) AS started FROM v$instance & echo SELECT ROUND(SUM(bytes)/1024/1024/1024,2)||CHR(39)||\" GB\"||CHR(39) AS db_size FROM dba_data_files & echo SELECT COUNT(*) AS active_sessions FROM v$session WHERE status=CHR(39)||\"ACTIVE\"||CHR(39) AND type!=CHR(39)||\"BACKGROUND\"||CHR(39) | D:\\oracle\\WINDOWS.X64_193000_db_home\\bin\\sqlplus -S / as sysdba"'

        elif act == "start":
            cmd = f'{{lsnrctl}} start 2>&1 && echo "===DB===" && echo "startup" | {{sqlplus}} -S / as sysdba'
            timeout = 180
        elif act == "stop":
            cmd = f'echo "shutdown immediate" | {{sqlplus}} -S / as sysdba && echo "===LSNR===" && {{lsnrctl}} stop 2>&1'
            timeout = 120
        elif act == "restart":
            cmd = f'echo "shutdown immediate" | {{sqlplus}} -S / as sysdba && echo "startup" | {{sqlplus}} -S / as sysdba && echo "===LSNR===" && {{lsnrctl}} restart 2>&1'
            timeout = 240
        elif act == "kill_session":
            if not sid or not serial:
                return "终止会话需要提供 sid 和 serial 参数（用 session_detail 查看）"
            cmd = f'echo "ALTER SYSTEM KILL SESSION CHR(39)||\"{sid},{serial}\"||CHR(39) IMMEDIATE;" | {{sqlplus}} -S / as sysdba'
        elif act == "resize":
            if not size_mb:
                return "扩容需要指定 size_mb 参数，如 size_mb=200"
            datafile = _ora_datafile(sqlplus)
            if not datafile or datafile == "''":
                return "无法获取 USERS 表空间数据文件路径"
            cmd = f'echo "ALTER DATABASE DATAFILE CHR(39)||\"{datafile}\"||CHR(39) RESIZE {size_mb}M;" | {{sqlplus}} -S / as sysdba'
            timeout = 60
        elif act == "autoextend":
            datafile = _ora_datafile(sqlplus)
            if not datafile or datafile == "''":
                return "无法获取 USERS 表空间数据文件路径"
            cmd = f'echo "ALTER DATABASE DATAFILE CHR(39)||\"{datafile}\"||CHR(39) AUTOEXTEND ON NEXT 100M MAXSIZE UNLIMITED;" | {{sqlplus}} -S / as sysdba'
            timeout = 60
        elif act in _ORA_SQL:
            result = _ora_sql(sqlplus, _ORA_SQL[act], timeout=60)
            if result == "TIMEOUT":
                return f"超时: Oracle {act}"
            labels = {"tablespace":"表空间使用率","session":"会话统计","session_detail":"活跃会话详情","top_sql":"TOP SQL","size":"数据库文件大小","user":"用户列表","wait":"等待事件"}
            return f"## Oracle {labels.get(act,act)}\n```\n{result[:3000]}\n```"
        elif act.startswith("awr_report"):
            parts = act.split(":")
            if len(parts) == 3:
                _, snap_from, snap_to = parts
                result = _ora_sql(sqlplus, f"SELECT DBMS_WORKLOAD_REPOSITORY.AWR_REPORT_HTML({_ora_dbid(sqlplus)}, 1, {snap_from}, {snap_to}) AS REPORT FROM DUAL", timeout=120)
                if result == "TIMEOUT":
                    return "AWR 报告生成超时"
                import re as _re
                html = _re.sub(r'^.*?(<html)', r'\1', result, flags=_re.DOTALL)
                return f"AWR 报告（{{snap_from}}-{{snap_to}}）:\n```html\n{{html[:5000]}}\n```\n（报告过长已截断，如需完整报告请告知）"
            return "格式: awr_report:100:120（snap_from:snap_to）"
        elif act.startswith("awr_html"):
            parts = act.split(":")
            if len(parts) == 3:
                _, snap_from, snap_to = parts
                out_file = f"/tmp/awr_{{snap_from}}_{{snap_to}}.html"
                host, port, user, pwd = _ssh_params()
                tag = 20000
                sql = f"SELECT DBMS_WORKLOAD_REPOSITORY.AWR_REPORT_HTML({_ora_dbid(sqlplus)}, 1, {snap_from}, {snap_to}) AS REPORT FROM DUAL"
                cmd = f'echo SET PAGESIZE 0 FEEDBACK OFF LONG 1000000 > C:\\Windows\\Temp\\o_{{tag}}.sql && echo SPOOL {{out_file}} >> C:\\Windows\\Temp\\o_{{tag}}.sql && echo {{sql}} >> C:\\Windows\\Temp\\o_{{tag}}.sql && echo SPOOL OFF >> C:\\Windows\\Temp\\o_{{tag}}.sql && echo EXIT >> C:\\Windows\\Temp\\o_{{tag}}.sql && {{sqlplus}} -S / as sysdba @C:\\Windows\\Temp\\o_{{tag}}.sql && del C:\\Windows\\Temp\\o_{{tag}}.sql'
                result = _ssh_run(host, port, user, pwd, cmd, timeout=120)
                if result == "TIMEOUT":
                    return "AWR 报告生成超时"
                return f"AWR 报告已保存到服务器: {{out_file}}"
            return "格式: awr_html:100:120"
        else:
            ops_list = "status|start|stop|restart|tablespace|session|session_detail|top_sql|size|wait|user|kill_session|resize|autoextend|awr_snapshots|awr_report:from:to|awr_html:from:to"
            return f"不支持: {{act}}。支持: {{ops_list}}"

        host, port, user, pwd = _ssh_params()
        result = _ssh_run(host, port, user, pwd, cmd, timeout=timeout)
        if result == "TIMEOUT":
            return f'超时: Oracle {act}'
        return f"## Oracle {{act}}\n```\n{result[:3000]}\n```"
        return f"## Oracle {{act}}\n```\n{result[:3000]}\n```"
    except Exception as e:
        return json.dumps({{"error": f'Oracle {act} 失败: {str(e)}'}})




def _ora_datafile(sqlplus: str) -> str:
    """获取 USERS 表空间的数据文件路径（PowerShell 兼容）"""
    host, port, user, pwd = _ssh_params()
    import subprocess, random
    tag = random.randint(10000, 99999)
    sql = 'SELECT FILE_NAME FROM DBA_DATA_FILES WHERE TABLESPACE_NAME = ' + chr(39) + 'USERS' + chr(39) + ' AND ROWNUM = 1'
    cmd = "cmd /c 'echo SELECT FILE_NAME FROM DBA_DATA_FILES WHERE TABLESPACE_NAME ='\''USERS'\'' AND ROWNUM = 1 & echo EXIT' | %ORACLE_HOME%\bin\sqlplus -S / as sysdba"
    cmd = "cmd /c 'echo SELECT FILE_NAME FROM DBA_DATA_FILES WHERE TABLESPACE_NAME ='\''USERS'\'' AND ROWNUM = 1 & echo EXIT' | %ORACLE_HOME%\bin\sqlplus -S / as sysdba"
    try:
        r = subprocess.run(full_cmd, capture_output=True, timeout=15)
        out = r.stdout.decode('gbk', errors='replace').strip()
        lines = [l.strip() for l in out.split('\n') if l.strip() and 'SQL>' not in l]
        return lines[-1] if lines else ''
    except Exception:
        return ''
def _ora_dbid(sqlplus: str) -> str:
    """获取 Oracle 数据库的 DBID（PowerShell 兼容）"""
    host, port, user, pwd = _ssh_params()
    import subprocess, random
    tag = random.randint(10000, 99999)
    cmd = "cmd /c 'echo SELECT DBID FROM V$DATABASE & echo EXIT' | %ORACLE_HOME%\bin\sqlplus -S / as sysdba"
    cmd = "cmd /c 'echo SELECT DBID FROM V$DATABASE & echo EXIT' | %ORACLE_HOME%\bin\sqlplus -S / as sysdba"
    try:
        r = subprocess.run(full_cmd, capture_output=True, timeout=15)
        out = r.stdout.decode('gbk', errors='replace').strip()
        lines = [l.strip() for l in out.split('\n') if l.strip() and 'SQL>' not in l]
        return lines[-1] if lines else '0'
    except Exception:
        return '0'
def _ssh_params():
    """获取 SSH 连接参数"""
    from app.config import settings
    host = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
    return (
        host,
        getattr(settings, "windchill_ssh_port", "2222"),
        getattr(settings, "windchill_user", "administrator"),
        getattr(settings, "windchill_password", "Pisx@123"),
    )





# ── 系统级操作 ───────────────────────────────────────────

def windchill_system_rehost(new_hostname: str = "", new_http_port: str = "", new_rmi_port: str = "") -> str:
    """Windchill 系统重托管（Rehost）：修改主机名/端口配置。需要提供 new_hostname(新主机名), new_http_port(新HTTP端口,可选), new_rmi_port(新RMI端口,可选)。此操作会修改 xconfmanager 配置并传播。"""
    if not new_hostname:
        return "需要 new_hostname 参数（新主机名或 IP）"
    try:
        from app.config import settings
        h = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
        p = getattr(settings, "windchill_ssh_port", "7322")
        u = getattr(settings, "windchill_user", "administrator")
        pw = getattr(settings, "windchill_password", "Pisx@123")
        wt_home = getattr(settings, "windchill_home", "D:/ptc/Windchill_12.1/Windchill")
        xconf = f"{wt_home}/bin/xconfmanager"
        
        import subprocess, time
        results = []
        
        # 1. 修改 hostname
        results.append("=== 步骤 1: 更新主机名 ===")
        cmd = f'cmd /c --% "{xconf} -s wt.rmi.server.hostname={new_hostname} -t {wt_home}/codebase/wt.properties"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        results.append(r.stdout.decode('gbk',errors='replace').strip() or "已设置 hostname")
        
        # 2. 更新 HTTP 端口（如提供）
        if new_http_port:
            results.append("\n=== 步骤 2: 更新 HTTP 端口 ===")
            for prop in [f"wt.rmi.server.httpPort={new_http_port}"]:
                cmd = f'cmd /c --% "{xconf} -s {prop} -t {wt_home}/codebase/wt.properties"'
                subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
            results.append(f"已设置 HTTP 端口为 {new_http_port}")
        
        # 3. 传播配置
        results.append("\n=== 步骤 3: 传播配置 ===")
        cmd = f'cmd /c --% "{xconf} -p"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=60)
        results.append(r.stdout.decode('gbk',errors='replace').strip() or "配置已传播")
        
        # 4. 提供后续操作说明
        manual_steps = """\n\n=== 后续需手动操作 ===
1. 重启 MethodServer: windchill_server_methodserver(action="restart")
2. 更新 Tomcat 配置（server.xml 中的端口）
3. 如域名变更，需更新 Windchill Web UI 中的 baseurl
4. 重新生成 SSL 证书（如适用）
5. 更新引用此系统的集成配置（OData URL 等）"""
        
        return f"## Rehost 执行结果\n{'\n'.join(results)}{manual_steps}"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_system_clone(output_dir: str = "", db_schema: str = "WNC12", oracle_home: str = "") -> str:
    """Windchill 系统克隆准备：导出配置 + 版本信息 + 数据库 + vault 信息。
    output_dir=备份文件输出目录(可选，默认 DATA_PUMP_DIR)
    db_schema=数据库 Schema 名称(可选，默认 WNC12)
    oracle_home=Oracle 安装路径(可选，默认从 settings 读取)
    注意：克隆需要目标服务器有相同的 Windchill 版本和补丁级别。"""
    try:
        from app.config import settings
        oh = oracle_home or getattr(settings, "oracle_home", "D:/app/oracle/product/12.1.0/dbhome_1")
        h = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
        p = getattr(settings, "windchill_ssh_port", "7322")
        u = getattr(settings, "windchill_user", "administrator")
        pw = getattr(settings, "windchill_password", "Pisx@123")
        wt_home = getattr(settings, "windchill_home", "D:/ptc/Windchill_12.1/Windchill")
        xconf = f"{wt_home}/bin/xconfmanager"

        import subprocess, datetime
        date_str = datetime.datetime.now().strftime("%Y%m%d_%H%M")
        results = []

        # 1. 导出配置
        results.append("=== 步骤 1: 导出系统配置 ===")
        cfg_file = f"D:\\temp\\windchill_config_{date_str}.txt"
        cmd = f'cmd /c --% "mkdir D:\\temp 2>nul & {xconf} -dump > {cfg_file}"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=60)
        if r.returncode != 0:
            results.append(f"⚠️ 配置导出可能有问题: {r.stderr.decode('gbk',errors='replace')[:200]}")
        results.append(f"配置已导出: {cfg_file}")

        # 2. 导出 Windchill 版本信息
        results.append("\n=== 步骤 2: 版本信息 ===")
        cmd = f'cmd /c --% "echo Windchill > D:\\temp\\windchill_version_{date_str}.txt & {wt_home}/bin/windchill.exe version >> D:\\temp\\windchill_version_{date_str}.txt 2>&1"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        results.append(f"版本已记录 (D:\\temp\\windchill_version_{date_str}.txt)")

        # 3. 导出 vault 信息
        results.append("\n=== 步骤 3: 文件保险库信息 ===")
        cmd = f'cmd /c --% "echo {oh}/bin/sqlplus -S / as sysdba @echo SELECT VAULT_NAME, VAULT_PATH, IS_REPLICA FROM {db_schema}.WTVAULT; > D:\\temp\\vault_info_{date_str}.txt"'
        subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        results.append(f"Vault 信息已记录 (D:\\temp\\vault_info_{date_str}.txt)")

        # 4. expdp 导出数据库
        results.append("\n=== 步骤 4: 导出数据库 ===")
        dp_dir = output_dir or "DATA_PUMP_DIR"
        dump_file = f"windchill_clone_{date_str}.dmp"
        log_file = f"clone_{date_str}.log"
        expdp_path = f"{oh}/bin/expdp"
        cmd = f'cmd /c --% "echo {expdp_path} system/manager directory={dp_dir} dumpfile={dump_file} logfile={log_file} schemas={db_schema} parallel=4 compression=ALL >> D:\\temp\\expdp_run_{date_str}.bat & echo expdp 命令已生成，请登录服务器手动执行 D:\\temp\\expdp_run_{date_str}.bat"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        results.append(f"expdp 命令脚本已生成: D:\\temp\\expdp_run_{date_str}.bat")
        results.append(f"⚠️ expdp 需要在服务器本地执行（本工具生成脚本，不直接执行 expdp）")

        # 5. 导出 WRS 配置
        results.append("\n=== 步骤 5: WRS 配置 ===")
        cmd = f'cmd /c --% "copy {wt_home}/codebase/wrs.properties D:\\temp\\wrs_config_{date_str}.txt 2>nul || echo wrs.properties 不存在 > D:\\temp\\wrs_config_{date_str}.txt"'
        subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=15)
        results.append(f"WRS 配置已导出")

        # 6. Clone 后续手动操作指南
        manual_steps = f"""\n\n═══════════════════════════════════════════════════════
  克隆后续手动操作（目标服务器上执行）
═══════════════════════════════════════════════════════

┃ 步骤 A: 复制配置备份
┃   → 将 D:\\temp\\ 下的配置文件复制到目标服务器 D:\\temp\\
┃     包含: windchill_config_{date_str}.txt
┃           windchill_version_{date_str}.txt
┃           vault_info_{date_str}.txt
┃           wrs_config_{date_str}.txt
┃
┃ 步骤 B: 在源服务器上执行 expdp（登录服务器本地）
┃   执行 D:\\temp\\expdp_run_{date_str}.bat
┃
┃   实际命令:
┃     {expdp_path} system/manager directory={dp_dir} ^
┃       dumpfile={dump_file} logfile={log_file} ^
┃       schemas={db_schema} parallel=4 compression=ALL
┃
┃   完成后将 {dump_file} 复制到目标服务器 DATA_PUMP_DIR
┃
┃ 步骤 C: 复制 vaults
┃   在目标服务器:
┃     rsync -avz 源服务器:{wt_home}/vaults/ {wt_home}/vaults/
┃   或:
┃     robocopy \\\\源服务器\\vaults {wt_home}\\vaults /E /Z
┃
┃ 步骤 D: 目标服务器恢复数据库
┃   1. 确认字符集一致
┃   2. 创建自定义表空间
┃   3. 执行导入:
┃      impdp system/manager directory={dp_dir} ^
┃        dumpfile={dump_file} logfile=impdp_{date_str}.log ^
┃        schemas={db_schema} parallel=4 ^
┃        transform=segment_attributes:n
┃   4. 收集统计信息:
┃      EXEC DBMS_STATS.GATHER_SCHEMA_STATS('{db_schema}');
┃
┃ 步骤 E: Rehost（修改主机名/端口）
┃   cd {wt_home}\\bin
┃   rehost.bat D:\\temp\\rehost.properties
┃   (参考 Windchill-RehostSOP.md)
┃
┃ 步骤 F: 更新 Tomcat + 网络配置
┃   1. 更新 server.xml 端口
┃   2. 更新 tnsnames.ora
┃   3. 更新 hosts 文件
┃   4. SSL 证书（如适用）
┃
┃ 步骤 G: 重启服务
┃   windchill stop && windchill start
┃
┃ 步骤 H: 验证
┃   - windchill status
┃   - curl OData API
┃   - 登录 Web UI
┃
┃ 详细操作请参考 docs/Windchill-克隆系统SOP.md
═══════════════════════════════════════════════════════"""

        return f"## 克隆准备完成\n{chr(10).join(results)}{manual_steps}"
    except Exception as e:
        import traceback
        return json.dumps({"error": str(e), "traceback": traceback.format_exc()}, ensure_ascii=False)

def windchill_server_oracle(action: str = "status", oracle_home: str = "", sid: str = "", serial: str = "", size_mb: str = "") -> str:
    """Oracle 数据库运维工具。支持: status(状态), start(启动), stop(停止), restart(重启),
    tablespace(表空间), session(会话统计), session_detail(会话详情),
    top_sql(TOP SQL), size(数据库大小), wait(等待事件),
    user(用户列表), kill_session(终止会话,需sid+serial)。
    oracle_home=Oracle安装路径，sid/serial=终止会话用。"""
    try:
        from app.config import settings
        ora_home = oracle_home or getattr(settings, "oracle_home", "D:/oracle/WINDOWS.X64_193000_db_home")
        lsnrctl = f"{ora_home}/bin/lsnrctl"
        oh = "D:\\oracle\\WINDOWS.X64_193000_db_home"
        act = action.lower().strip()
        timeout = 30

        if act == "status":
            cmd = f'cmd /c --% "echo SELECT instance_name, version, status, database_status, TO_CHAR(startup_time, CHR(39)||YYYY-MM-DD HH24:MI:SS||CHR(39)) AS started FROM v$instance; | {oh}\\bin\\sqlplus -S / as sysdba"'
        elif act == "start":
            cmd = f'cmd /c --% "echo STARTUP; | {oh}\\bin\\sqlplus -S / as sysdba"'
            timeout = 180
        elif act == "stop":
            cmd = f'cmd /c --% "echo SHUTDOWN IMMEDIATE; | {oh}\\bin\\sqlplus -S / as sysdba"'
            timeout = 120
        elif act == "restart":
            cmd = f'cmd /c --% "echo SHUTDOWN IMMEDIATE; | {oh}\\bin\\sqlplus -S / as sysdba" & cmd /c --% "echo STARTUP; | {oh}\\bin\\sqlplus -S / as sysdba"'
            timeout = 240
        elif act == "kill_session":
            if not sid or not serial:
                return "终止会话需要提供 sid 和 serial 参数"
            cmd = f'cmd /c --% "echo ALTER SYSTEM KILL SESSION CHR(39)||{sid},{serial}||CHR(39) IMMEDIATE; | {oh}\\bin\\sqlplus -S / as sysdba"'
        elif act == "tablespace":
            result = _ora_sql(oh, "SELECT tablespace_name, ROUND(SUM(bytes)/1024/1024,2) AS total_mb FROM dba_data_files GROUP BY tablespace_name ORDER BY 1")
            if result and len(result) > 10:
                return f"## 表空间使用率\n```\n{result[:3000]}\n```"
            return f"查询结果:\n```\n{result[:3000]}\n```"
        elif act == "session":
            result = _ora_sql(oh, "SELECT s.status, COUNT(*) AS cnt FROM v$session s WHERE s.type!='BACKGROUND' GROUP BY s.status")
            return f"## 会话统计\n```\n{result[:3000]}\n```"
        elif act.startswith("awr_report"):
            parts = act.split(":")
            if len(parts) == 3:
                _, snap_from, snap_to = parts
                return f"AWR 报告生成需要先解决 Oracle SQL 管道问题，目前不可用。"
            return "格式: awr_report:from:to"
        else:
            ops = "status|start|stop|restart|kill_session|session|tablespace|awr_report:from:to"
            return f"不支持: {act}。支持: {ops}"

        host, port, user, pwd = _ssh_params()
        result = _ssh_run(host, port, user, pwd, cmd, timeout=timeout)
        if result == "TIMEOUT":
            return f"超时: Oracle {act}"
        return f"## Oracle {act}\n```\n{result[:3000]}\n```"
    except Exception as e:
        return json.dumps({"error": f"Oracle {act} 失败: {str(e)}"})


# ── 事件订阅 (Event Mgmt) ──────────────────────────────────

def windchill_list_events(max_results: str = "50") -> str:
    """查询 Windchill 中可订阅的事件类型列表。通过 OData EventMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            items = c.list_events(limit=int(max_results))
            if not items:
                return "没有可用的事件类型。"
            lines = [f"共 {len(items)} 个可用事件:\n"]
            for e in items:
                lines.append(f"- {e.get('Name','')} ({e.get('ID','')})")
            return "\n".join(lines)
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})


def windchill_list_event_subscriptions(max_results: str = "20") -> str:
    """查询 Windchill 事件订阅列表。通过 OData EventMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            items = c.list_event_subscriptions(limit=int(max_results))
            if not items:
                return "当前没有事件订阅。"
            lines = [f"共 {len(items)} 个事件订阅:\n"]
            for s in items:
                lines.append(f"- {s.get('Name','')} | {s.get('CallbackURL','')} | {s.get('LifeCycleState','')}")
            return "\n".join(lines)
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})


def windchill_create_event_subscription(name: str, callback_url: str, event_name: str, entity_type: str = "", entity_id: str = "") -> str:
    """创建 Windchill 事件订阅。当指定事件发生时自动回调指定 URL。
    name=订阅名称, callback_url=回调地址, event_name=事件ID(用 list_events 查看),
    entity_type=监听的实体类型(如wt.part.WTPart), entity_id=特定实体ID(可选)。"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            if entity_id:
                result = c.create_entity_event_subscription(name, callback_url, event_name, entity_id)
            else:
                result = c.create_type_event_subscription(name, callback_url, event_name, entity_type or "wt.part.WTPart")
            created = result.get("value", [{}])[0]
            return f"✅ 事件订阅已创建: {created.get('Name','')} (ID: {created.get('ID','')})"
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})


def windchill_delete_event_subscription(subscription_id: str) -> str:
    """删除 Windchill 事件订阅。subscription_id=订阅ID。"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            c.delete_event_subscription(subscription_id)
            return f"✅ 事件订阅已删除: {subscription_id}"
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})



def windchill_update_common_properties(number: str, field: str = "", value: str = "") -> str:
    """更新 Windchill 物料通用属性（名称、单位等）。number=物料编号, field=属性名, value=新值。常用属性: Name(名称), DefaultUnit(单位), Source(来源)"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            result = c.update_common_properties(number, {field: value})
            updated = result.get("value", [{}])[0]
            return f"✅ 物料 {number} 通用属性已更新: {updated.get('State',{}).get('Display','')}"
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})

def windchill_get_parts_list(part_number: str) -> str:
    """获取 Windchill 物料汇总 BOM（每个唯一零件的合计数量）。part_number=物料编号"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            items = c.get_parts_list(part_number)
            if not items: return f"物料 {part_number} 没有 BOM 子件。"
            lines = [f"物料 {part_number} 汇总 BOM（共 {len(items)} 种零件）:\n"]
            for i in items:
                lines.append(f"- {i.get('number','')} | {i.get('name','')} × {i.get('qty',0)}")
            return "\n".join(lines)
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})

def windchill_get_workitem_reassign_user_list(task_id: str) -> str:
    """查询 Windchill 工作流任务可转派的用户列表。task_id=工作流任务ID"""
    try:
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            users = c.get_workitem_reassign_user_list(task_id)
            if not users: return "没有可转派的用户。"
            lines = [f"共 {len(users)} 个可转派用户:\n"]
            for u in users:
                lines.append(f"- {u.get('Name','')} ({u.get('FullName','')})")
            return "\n".join(lines)
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e: return json.dumps({"error": f"连接失败: {str(e)}"})


# ── Windchill 实施配置工具 ──────────────────────────────────



def windchill_oracle_sql(sql: str = "") -> str:
    """在 Oracle 数据库上执行任意 SQL 语句（通过 SSH + sqlplus）。sql=要执行的 SQL 语句。支持 SELECT/INSERT/UPDATE/DELETE/CREATE/ALTER/DROP。注意：此操作有风险，请谨慎使用。"""
    if not sql:
        return "需要 sql 参数"
    sql_upper = sql.strip().upper()
    is_query = sql_upper.startswith("SELECT") or sql_upper.startswith("WITH")
    is_modify = any(sql_upper.startswith(kw) for kw in ["INSERT","UPDATE","DELETE","CREATE","ALTER","DROP","TRUNCATE","MERGE","GRANT","REVOKE"])
    timeout = 120 if not is_query else 60
    
    try:
        # 使用模块内函数
        oh = "D:\\oracle\\WINDOWS.X64_193000_db_home"
        host, port, user, pwd = _ssh_params()
        import random
        tag = random.randint(10000, 99999)
        safe_sql = sql.replace('"', '\\"')
        
        if is_modify:
            # DDL/DML - 需要确认
            cmd = f'cmd /c --% "echo {safe_sql}; & echo COMMIT; | {oh}\\bin\\sqlplus -S / as sysdba"'
            result = _ssh_run(host, port, user, pwd, cmd, timeout=timeout)
            warn = "\n\n⚠️ 注意：已执行修改操作，请确认影响范围。"
            return f"## Oracle SQL 执行结果{warn}\n```\n{result[:3000]}\n```"
        else:
            # 查询
            temp = f'C:\\Windows\\Temp\\sql_{tag}.sql'
            cmd = (f'cmd /c --% "echo SET PAGESIZE 1000 LINESIZE 200 FEEDBACK OFF HEADING ON > {temp}'
                   f' & echo {safe_sql}; >> {temp}'
                   f' & echo EXIT >> {temp}'
                   f' & {oh}\\bin\\sqlplus -S / as sysdba @{temp}'
                   f' & del {temp}"')
            result = _ssh_run(host, port, user, pwd, cmd, timeout=timeout)
            return f"## Oracle 查询结果\n```\n{result[:3000]}\n```"
    except Exception as e:
        return json.dumps({"error": str(e)})

def windchill_add_worker(name: str = "OFFICE", host: str = "VM73", exe_path: str = "", instances: str = "1", worker_type: str = "") -> str:
    """添加新的 Windchill Worker Agent 工作器（通过修改 agent.ini）。
    name=工作器类型(PROE/OFFICE/等), host=主机名, exe_path=可执行文件路径,
    instances=最大实例数, worker_type=形状类型(PROE/OFFICE/MSC等)。"""
    try:
        from app.config import settings
        h = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
        p = getattr(settings, "windchill_ssh_port", "7322")
        u = getattr(settings, "windchill_user", "administrator")
        pw = getattr(settings, "windchill_password", "Pisx@123")
        wt_home = getattr(settings, "windchill_home", "D:/ptc/Windchill_12.1/Windchill")
        import subprocess
        ini_file = f"{wt_home}/conf/wvs/agent.ini"
        shaptype = worker_type or name
        
        # 先读当前配置，找下一个 worker 编号
        read_cmd = f'cmd /c --% "type {ini_file} | findstr /c:\"[worker\""'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-o","StrictHostKeyChecking=no","-p",p,f"{u}@{h}",read_cmd], capture_output=True, timeout=10)
        existing = r.stdout.decode('gbk', errors='replace').strip()
        worker_count = sum(1 for line in existing.split('\n') if line.strip().startswith('[worker'))
        next_num = worker_count + 1
        
        # 添加新 worker 配置
        new_section = (
            f"\n[worker{next_num}]\n"
            f"distributed=false\n"
            f"autostart=true\n"
            f"host={host}\n"
            f"starttime=60\n"
            f"startfromlocal=FALSE\n"
            f"hosttype=local\n"
            f"localpath=ftp:\n"
        )
        if exe_path:
            new_section += f"exe={exe_path}\n"
        new_section += (
            f"maxinstances={instances}\n"
            f"shapetype={shaptype}\n"
            f"port={5600 + next_num}\n;\n"
        )
        
        append_cmd = f'cmd /c --% "echo {new_section} >> {ini_file}"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-o","StrictHostKeyChecking=no","-p",p,f"{u}@{h}",append_cmd], capture_output=True, timeout=10)
        
        # 更新 numworkers
        update_cmd = f'cmd /c --% "powershell -Command \"(Get-Content {ini_file}) -replace \'numworkers={worker_count}\',\'numworkers={next_num}\' | Set-Content {ini_file}\""'
        subprocess.run(["sshpass","-p",pw,"ssh","-o","StrictHostKeyChecking=no","-p",p,f"{u}@{h}",update_cmd], capture_output=True, timeout=10)
        
        # Reload Worker Agent
        reload_result = ""
        try:
            import httpx, base64
            wc_host = getattr(settings, "windchill_host", "61.169.97.58")
            wc_port = getattr(settings, "windchill_http_port", "7380")
            auth = base64.b64encode(b"wcadmin:wcadmin").decode()
            nonce_resp = httpx.get(f"http://{wc_host}:{wc_port}/Windchill/wtcore/jsp/wvs/admincad.jsp?containerOid=OR:wt.inf.container.ExchangeContainer:6&u8=1", headers={"Authorization":f"Basic {auth}"}, verify=False, timeout=10)
            import re
            nonce = re.search(r'CSRF_NONCE=([^"&]+)', nonce_resp.text)
            if nonce:
                reload_resp = httpx.get(f"http://{wc_host}:{wc_port}/Windchill/wtcore/jsp/wvs/admincad.jsp?reload=1&CSRF_NONCE={nonce.group(1)}", headers={"Authorization":f"Basic {auth}"}, verify=False, timeout=10)
                reload_result = "（已发送重载配置命令）"
        except Exception:
            reload_result = "（请手动在管理页面 Reload 配置）"
        
        return f"✅ Worker {name}@{host} 已添加 (worker{next_num})\n配置: {ini_file}\n{reload_result}"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_send_wecom_message(user_id: str = "", content: str = "") -> str:
    """通过企业微信向指定用户发送消息。user_id=企业微信用户ID(@all 发给所有人), content=消息内容"""
    if not user_id or not content:
        return "需要 user_id(用户ID或@all) 和 content(消息内容) 参数"
    try:
        from app.wecom.client import WeComClient
        from app.config import settings
        client = WeComClient(settings.wecom_corp_id, settings.wecom_agent_id, settings.wecom_corp_secret)
        # 获取 access_token
        import httpx
        token_resp = client.token_manager.get_access_token()
        if not token_resp:
            return "获取 WeCom access_token 失败"
        
        # 发送文本消息
        url = f"https://qyapi.weixin.qq.com/cgi-bin/message/send?access_token={token_resp}"
        body = {
            "touser": user_id,
            "msgtype": "text",
            "agentid": settings.wecom_agent_id,
            "text": {"content": content},
            "safe": 0
        }
        r = httpx.post(url, json=body, timeout=10)
        result = r.json()
        if result.get("errcode") == 0:
            return f"✅ 消息已发送至 {user_id}"
        return f"❌ 发送失败: {result.get('errmsg','')}"
    except Exception as e:
        return json.dumps({"error": str(e)})

def windchill_set_preference(name: str = "", value: str = "") -> str:
    """设置 Windchill 系统首选项。通过 SSH 执行 windchill setprop。name=首选项名称, value=值"""
    if not name or not value:
        return "需要 name(首选项名) 和 value(值) 参数。\n常见首选项如: wt.pom.searcgDirectoryForContainer, wt.admin.enableVerboseLogging"
    try:
        from app.config import settings
        h = getattr(settings, "windchill_ssh_host", "") or getattr(settings, "windchill_host", "61.169.97.58")
        p = getattr(settings, "windchill_ssh_port", "7322")
        u = getattr(settings, "windchill_user", "administrator")
        pw = getattr(settings, "windchill_password", "Pisx@123")
        import subprocess, time
        cmd = f'cmd /c --% "D:\\ptc\\Windchill_12.1\\Windchill\\bin\\windchill.exe setprop {name}={value}"'
        r = subprocess.run(["sshpass","-p",pw,"ssh","-o","StrictHostKeyChecking=no","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        out = r.stdout.decode('gbk', errors='replace').strip()
        if r.returncode == 0:
            return f"✅ 首选项已设置: {name}={value}\n{out[:500]}"
        return f"⚠️ 设置可能失败:\n{out[:500]}"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_generate_lifecycle_xml(name: str = "", states: str = "") -> str:
    """生成 Windchill 生命周期模板 XML 定义文件。name=模板名称, states=JSON状态列表。需要手动上传到服务器执行 windchill LoadFileDefinition 导入"""
    try:
        import json
        state_list = json.loads(states) if states else []
        if not name or not state_list:
            return "需要 name(模板名) 和 states(状态列表) 参数\nstates示例: [{\"name\":\"INWORK\",\"display\":\"工作中\"},{\"name\":\"RELEASED\",\"display\":\"已发布\"}]"
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<LifeCycleTemplates>', f'  <LifeCycleTemplate name="{name}">']
        for s in state_list:
            sn = s.get("name","")
            sd = s.get("display", sn)
            lines.append(f'    <State name="{sn}" display="{sd}"/>')
        lines.append('  </LifeCycleTemplate>')
        lines.append('</LifeCycleTemplates>')
        xml = "\n".join(lines)
        return f"✅ 生命周期模板 XML 已生成\n\n```xml\n{xml}\n```\n\n使用: 保存后上传到服务器，执行 windchill LoadFileDefinition <文件名>"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_generate_oir_xml(name: str = "", type_name: str = "wt.part.WTPart", attributes: str = "") -> str:
    """生成 Windchill 对象初始化规则(OIR) XML。name=规则名, type_name=对象类型, attributes=JSON属性默认值。手动导入"""
    try:
        import json
        attr_list = json.loads(attributes) if attributes else []
        if not name or not attr_list:
            return "需要 name(规则名) 和 attributes(JSON属性) 参数"
        lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<ObjectInitializationRules>',
                 f'  <ObjectInitializationRule name="{name}" type="{type_name}">']
        for a in attr_list:
            an = a.get("name","")
            av = a.get("value","")
            lines.append(f'    <Attribute name="{an}" value="{av}"/>')
        lines.append('  </ObjectInitializationRule>')
        lines.append('</ObjectInitializationRules>')
        xml = "\n".join(lines)
        return f"✅ OIR XML 已生成\n\n```xml\n{xml}\n```\n\n需手动上传到服务器，使用 windchill LoadFileDefinition 导入"
    except Exception as e:
        return json.dumps({"error": str(e)})


def windchill_edit_part_security_labels(number: str = "", labels: str = "") -> str:
    """编辑 Windchill 物料安全标签。通过 OData EditPartsSecurityLabels。number=物料编号, labels=JSON格式标签"""
    try:
        import json
        label_dict = json.loads(labels) if labels else {}
        if not number or not label_dict:
            return "需要 number(物料编号) 和 labels(JSON标签) 参数\nlabels示例: {\"SecurityLabel1\":\"value\"}"
        from app.windchill.client import create_client_from_settings
        c = create_client_from_settings()
        try:
            r = c.edit_part_security_labels(number, label_dict)
            return f"✅ 物料 {number} 安全标签已更新: {json.dumps(r.get('value',[{}])[0], ensure_ascii=False)[:200]}"
        except Exception as e: return json.dumps({"error": str(e)})
        finally: c.close()
    except Exception as e:
        return json.dumps({"error": str(e)})

def windchill_query_part_lists(max_results: str = "20") -> str:
    """查询 Windchill 零件清单列表。通过 OData PartListMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_part_lists(limit=int(max_results))
            if not items:
                return "Windchill 中没有零件清单。"
            lines = [f"共 {len(items)} 个零件清单:\n"]
            for item in items:
                lines.append(f"- {item.get('Number','')} | {item.get('Name','')} | "
                             f"状态: {item.get('State',{}).get('Display','')}")
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_problem_reports(max_results: str = "20") -> str:
    """查询 Windchill 问题报告(PR)列表。通过 OData ChangeMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_problem_reports(limit=int(max_results))
            if not items:
                return "Windchill 中没有问题报告。"
            lines = [f"共 {len(items)} 个问题报告:\n"]
            for item in items:
                lines.append(f"- {item.get('Number','')} | {item.get('Name','')} | "
                             f"状态: {item.get('State',{}).get('Display','')}")
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_query_variances(max_results: str = "20") -> str:
    """查询 Windchill 偏差列表。通过 OData ChangeMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_variances(limit=int(max_results))
            if not items:
                return "Windchill 中没有偏差记录。"
            lines = [f"共 {len(items)} 个偏差:\n"]
            for item in items:
                lines.append(f"- {item.get('Number','')} | {item.get('Name','')} | "
                             f"状态: {item.get('State',{}).get('Display','')}")
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": str(e)})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_save_workitem(task_id: str, comment: str = "") -> str:
    """暂存 Windchill 工作流任务（保存备注，不提交审批/驳回）。通过 OData Workflow API SaveWorkitem。task_id=任务ID, comment=备注"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.save_workitem(workitem_id=task_id, comment=comment or "")
            return f"✅ 工作流任务已暂存。\n结果: {json.dumps(result, ensure_ascii=False)[:200]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"暂存任务失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


def windchill_delete_part(number: str) -> str:
    """删除 Windchill 物料。通过 OData DeleteParts 操作。number=物料编号"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.delete_part(number)
            return f"✅ 物料 {number} 已删除。"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"删除物料失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


# ── 桌面 Agent 操作 ────────────────────────────────────────

def _get_agent_manager():
    """获取 agent_manager（从 sys.modules 获取确保单例）"""
    import sys
    mod = sys.modules.get("app.api.agent_bridge")
    if mod is None:
        # 尚未加载，执行 import 会触发加载
        from app.api.agent_bridge import agent_manager
        return agent_manager
    return mod.agent_manager


def desktop_agent_list() -> str:
    """列出所有已连接的桌面 Agent（Mac/Windows）。"""
    try:
        import logging
        log = logging.getLogger("knowagent.tools")
        manager = _get_agent_manager()
        agents = manager.list_agents()
        log.warning("desktop_agent_list: agents=%s, manager=%s", len(agents), id(manager))
        if not agents:
            return "当前没有已连接的桌面 Agent。\n请确保在目标电脑上运行了 Desktop Agent 客户端。"
        lines = [f"共 {len(agents)} 个桌面 Agent:\n"]
        for a in agents:
            system = a.get("system", "?")
            hostname = a.get("hostname", "?")
            user = a.get("user", "?")
            status = a.get("status", "?")
            lines.append(f"- [{system}] {hostname} ({user}) — {status}")
        return "\n".join(lines)
    except ImportError:
        return "Agent Bridge 未启用（需先启动 WebSocket 服务）"
    except Exception as e:
        return json.dumps({"error": str(e)})


def desktop_agent_command(agent_id: str = "", command: str = "", params: str = "") -> str:
    """向桌面 Agent 发送命令并获取结果。
    agent_id=Agent ID（留空则发到第一个在线Agent），
    command=命令名(system_status/mail_read/mail_send/notification/file_list/screenshot/clipboard/calendar),
    params=JSON格式参数(可选)。
    常用命令:
    - system_status: 查 CPU/内存/磁盘/系统信息
    - mail_read: 读取邮件（可选 params={"limit":5}）
    - mail_send: 发送邮件（params={"to":"a@b.com","subject":"标题","body":"内容"}）
    - notification: 系统通知弹窗（params={"text":"消息"}）
    - file_list: 文件列表（params={"path":"/Users/..."}）
    - screenshot: 截屏
    - clipboard_read: 读取剪贴板
    - clipboard_write: 写入剪贴板（params={"text":"内容"}）
	    - music_play: 播放/暂停音乐（params={"song":"歌名","artist":"歌手"}）
	    - music_next: 下一首
	    - music_volume: 调节音量（params={"level":50}）
	    - music_search: 搜索本地音乐库（params={"keyword":"关键词"}）
	    - music_search_online: 【推荐】搜索Apple Music在线曲库并自动播放（params={"keyword":"歌手/歌名"}）。当用户说"播放某首歌/某个歌手"时，优先使用此命令，比music_play更好用（在线曲库覆盖更全）。
	    注意：用户说"搜索/播放/听歌"时，必须优先使用music_search_online在线搜索Apple Music曲库！只有music_search_online找不到时才试用music_play搜索本地库。"""
    try:
        import json as _json
        manager = _get_agent_manager()

        # 确定目标 Agent
        if not agent_id:
            agents = manager.list_agents()
            if not agents:
                return "没有在线的桌面 Agent，请在目标电脑上先启动 Desktop Agent。"
            agent_id = agents[0]["agent_id"]

        # 解析参数
        params_dict = {}
        if params:
            try:
                params_dict = _json.loads(params)
            except _json.JSONDecodeError:
                return "params 格式错误，需为 JSON 对象"

        # 发送命令（同步工具函数中执行异步命令）
        import asyncio
        async def _do_cmd():
            return await manager.send_command(agent_id, command, params_dict)
        try:
            loop = asyncio.get_running_loop()
            # 在 async 上下文中：用 run_coroutine_threadsafe 投递到主循环
            future = asyncio.run_coroutine_threadsafe(_do_cmd(), loop)
            result = future.result(timeout=30)
        except RuntimeError:
            # 无运行中的 loop：直接 run
            result = asyncio.run(_do_cmd())
        if isinstance(result, str):
            return result
        return _json.dumps(result, ensure_ascii=False, indent=2)
    except ImportError:
        return "Agent Bridge 未启用"
    except RuntimeError:
        return "命令执行失败，Agent 可能已断开连接"
    except Exception as e:
        return _json.dumps({"error": str(e)}) if isinstance({}, dict) else f"错误: {e}"


def _format_part(part: dict[str, Any]) -> str:
    """格式化物料信息为可读文本。"""
    lines = [
        f"物料编号: {part.get('Number', '')}",
        f"物料名称: {part.get('Name', '')}",
        f"版本: {part.get('Version', '')}",
        f"状态: {part.get('State', {}).get('Display', '')}",
        f"修订: {part.get('Revision', '')}",
        f"查看: {part.get('View', '')}",












    ]
    for attr, label in [
        ("ComTrrdcMAT", "材料"),
        ("ComTrrdcZWMC", "中文名称"),
        ("ComTrrdcYWMC", "英文名称"),
        ("ComTrrdcDesignLevel", "设计等级"),
    ]:
        val = part.get(attr)
        if val:
            display = val.get("Display", val) if isinstance(val, dict) else val
            lines.append(f"{label}: {display}")

    # 分类信息
    cls = part.get("Cls")
    if cls:
        lines.append(f"分类: {cls.get('ClfNodeDisplayName', '')}")
        lines.append(f"分类路径: {cls.get('ClfNodeHierarchyDisplayName', '')}")

    lines.append(f"容器: {part.get('CabinetName', '')}")
    lines.append(f"创建者: {part.get('CreatedBy', '')}")
    lines.append(f"创建时间: {part.get('CreatedOn', '')}")
    return "\n".join(lines)

# ── 文档扩展操作（OData DocMgmt）────────────────────────


@register_tool("windchill_query_cad_documents", permission=PermissionLevel.READONLY, category="windchill")
def windchill_query_cad_documents(folder: str = "", max_results: str = "20") -> str:
    """查询 Windchill CAD 文档列表。通过 OData CADDocumentMgmt API。folder=文件夹路径(可选), max_results=最大返回条数"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_cad_documents(folder=folder, limit=int(max_results))
            if not items:
                return "Windchill 中没有 CAD 文档。"
            lines = [f"共 {len(items)} 个 CAD 文档:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Number', '')} | {item.get('Name', '')}\n"
                    f"  版本: {item.get('Version', '')} | "
                    f"状态: {item.get('State', {}).get('Display', '')}"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"查询 CAD 文档失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_query_classification_nodes", permission=PermissionLevel.READONLY, category="windchill")
def windchill_query_classification_nodes(parent: str = "") -> str:
    """查询 Windchill 分类树节点。通过 OData ClfStructure API。parent=父节点 InternalName(可选，空则返回根节点)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_classification_nodes(parent=parent)
            if not items:
                return "没有分类节点。"
            lines = [f"共 {len(items)} 个分类节点:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('DisplayName', item.get('Name', ''))} "
                    f"({item.get('InternalName', '')})"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"查询分类节点失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_query_container_contexts", permission=PermissionLevel.READONLY, category="windchill")
def windchill_query_container_contexts() -> str:
    """查询 Windchill 可用容器上下文列表。通过 OData DataAdmin API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_container_contexts()
            if not items:
                return "没有可用的容器上下文。"
            lines = [f"共 {len(items)} 个容器:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('DisplayName', item.get('Name', ''))} "
                    f"({item.get('ContainerType', '')})"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"查询容器上下文失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_query_change_notices", permission=PermissionLevel.READONLY, category="windchill")
def windchill_query_change_notices(max_results: str = "20") -> str:
    """查询 Windchill 变更通告(CN)列表。通过 OData ChangeMgmt API。"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.query_change_notices(limit=int(max_results))
            if not items:
                return "Windchill 中没有变更通告。"
            lines = [f"共 {len(items)} 个变更通告:\n"]
            for item in items:
                lines.append(
                    f"- {item.get('Number', '')} | {item.get('Name', '')}\n"
                    f"  状态: {item.get('State', {}).get('Display', '')} | "
                    f"创建时间: {item.get('CreatedOn', '')}"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"查询变更通告失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_get_part_structure", permission=PermissionLevel.READONLY, category="windchill")
def windchill_get_part_structure(part_number: str) -> str:
    """查询 Windchill 物料的深层结构树（GetPartStructure）。part_number=物料编号。比 query_bom 返回更深的结构信息"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            items = client.get_part_structure(part_number)
            if not items:
                return f"物料 {part_number} 没有下级结构。"
            lines = [f"物料 {part_number} 的结构树（{len(items)} 条）:\n"]
            for item in items:
                part = item.get("Part", {})
                lines.append(
                    f"- {part.get('Number', '')} | {part.get('Name', '')} | "
                    f"数量: {item.get('Quantity', '')}"
                )
            return "\n".join(lines)
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"查询结构树失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_get_valid_state_transitions", permission=PermissionLevel.READONLY, category="windchill")
def windchill_get_valid_state_transitions(number: str) -> str:
    """查询 Windchill 物料的合法状态转换。number=物料编号。返回该物料可流转到的所有生命周期状态"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            valid = client.get_valid_state_transitions(number)
            if not valid:
                return f"物料 {number} 没有可用的状态转换。"
            states_str = "、".join(f"{s['display']}({s['value']})" for s in valid)
            return f"物料 {number} 可流转到的状态：\n{states_str}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"查询状态转换失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_update_document", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_update_document(number: str, field: str = "", value: str = "") -> str:
    """更新 Windchill 文档属性。通过 OData UpdateDocuments 操作。number=文档编号, field=属性名(如 Name/Title/Description), value=新值"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            FIELD_MAP = {
                "名称": "Name", "name": "Name",
                "标题": "Title", "title": "Title",
                "描述": "Description", "description": "Description",
            }
            api_field = FIELD_MAP.get(field, field)
            result = client.update_document(number, {api_field: value})
            updated = result.get("value", [{}])[0]
            return (
                f"✅ 文档 {number} 更新成功！\n"
                f"  名称: {updated.get('Name', '')}\n"
                f"  版本: {updated.get('Version', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"更新文档失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_delete_document", permission=PermissionLevel.DANGEROUS, category="windchill")
def windchill_delete_document(number: str) -> str:
    """删除 Windchill 文档。通过 OData DeleteDocuments 操作。number=文档编号。⚠️ 不可逆操作"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.delete_document(number)
            return f"✅ 文档 {number} 已删除。\n结果: {json.dumps(result, ensure_ascii=False)[:300]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"删除文档失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_revise_document", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_revise_document(number: str) -> str:
    """修订（升版）Windchill 文档。通过 OData ReviseDocuments 操作创建新版本。number=文档编号"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.revise_document(number)
            revised = result.get("value", [{}])[0]
            return (
                f"✅ 文档 {number} 已成功升版！\n"
                f"  新版本: {revised.get('Version', '')}\n"
                f"  新文档ID: {revised.get('ID', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"升版文档失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_set_document_state", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_set_document_state(number: str, state: str) -> str:
    """设置 Windchill 文档生命周期状态。通过 OData SetStateDocuments 操作。number=文档编号, state=目标状态(如 INWORK/RELEASED，先用 get_valid_state_transitions 查询合法状态)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.set_document_state(number, state)
            updated = result.get("value", [{}])[0]
            return (
                f"✅ 文档 {number} 状态已变更为 {state}！\n"
                f"  当前状态: {updated.get('State', {}).get('Display', '')}\n"
                f"  版本: {updated.get('Version', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"变更文档状态失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_undo_checkout_part", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_undo_checkout_part(number: str) -> str:
    """撤销 Windchill 物料的检出状态。通过 OData UndoCheckOutParts 操作。number=物料编号"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.undo_checkout_part(number)
            return f"✅ 物料 {number} 已撤销检出。\n结果: {json.dumps(result, ensure_ascii=False)[:300]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"撤销检出失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_set_change_order_state", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_set_change_order_state(number: str, state: str) -> str:
    """设置 Windchill 变更通告(CO)的状态。通过 OData SetStateChangeOrders 操作。number=变更通告编号, state=目标状态(如 INWORK/RELEASED)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.set_change_order_state(number, state)
            updated = result.get("value", [{}])[0]
            return (
                f"✅ 变更通告 {number} 状态已变更为 {state}！\n"
                f"  当前状态: {updated.get('State', {}).get('Display', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"变更通告状态失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_set_change_request_state", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_set_change_request_state(number: str, state: str) -> str:
    """设置 Windchill 变更请求(CR)的状态。通过 OData SetStateChangeRequests 操作。number=变更请求编号, state=目标状态"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.set_change_request_state(number, state)
            updated = result.get("value", [{}])[0]
            return (
                f"✅ 变更请求 {number} 状态已变更为 {state}！\n"
                f"  当前状态: {updated.get('State', {}).get('Display', '')}"
            )
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"变更请求状态失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


# ── 部件清单操作（OData PartListMgmt）──────────────────


@register_tool("windchill_create_part_list", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_create_part_list(name: str, number: str = "") -> str:
    """创建 Windchill 零件清单(PartList)。通过 OData PartListMgmt API。name=清单名称, number=清单编号(可选)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.create_part_list(name=name, number=number)
            created = result.get("value", [{}])[0]
            return (
                f"✅ 零件清单创建成功！\n"
                f"  编号: {created.get('Number', '')}\n"
                f"  名称: {created.get('Name', '')}\n"
                f"  清单ID: {created.get('ID', '')}"
            )
        except Exception as e:
            return json.dumps({"error": f"创建零件清单失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_add_part_list_item", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_add_part_list_item(part_list_id: str, part_number: str, quantity: float = 1.0) -> str:
    """向 Windchill 零件清单添加物料项。通过 OData PartListMgmt API。part_list_id=清单ID(从查询结果获取), part_number=物料编号, quantity=数量(默认1)"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.add_part_list_item(
                part_list_id=part_list_id,
                part_number=part_number,
                quantity=quantity,
            )
            return f"✅ 物料 {part_number} 已添加到清单 {part_list_id}。\n结果: {json.dumps(result, ensure_ascii=False)[:300]}"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"添加清单项失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_delete_part_list", permission=PermissionLevel.DANGEROUS, category="windchill")
def windchill_delete_part_list(part_list_id: str) -> str:
    """删除 Windchill 零件清单。通过 OData PartListMgmt API。part_list_id=清单ID。⚠️ 不可逆操作"""
    try:
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.delete_part_list(part_list_id)
            return f"✅ 零件清单 {part_list_id} 已删除。"
        except ValueError as e:
            return str(e)
        except Exception as e:
            return json.dumps({"error": f"删除零件清单失败: {str(e)}"})
        finally:
            client.close()
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


@register_tool("windchill_create_documents_batch", permission=PermissionLevel.SENSITIVE, category="windchill")
def windchill_create_documents_batch(documents: str) -> str:
    """批量创建 Windchill 文档。通过 OData CreateDocuments 操作。documents=JSON数组字符串，每项含 name(必填), title(可选), description(可选)"""
    try:
        docs = json.loads(documents)
        if not isinstance(docs, list) or not docs:
            return "参数 documents 必须是包含至少一个文档的 JSON 数组。"
        # 转换为 client 期望格式
        payload = []
        for d in docs:
            payload.append({
                "Name": d.get("name", d.get("Name", "")),
                "Title": d.get("title", d.get("Title", "")),
                "Description": d.get("description", d.get("Description", "")),
            })
        from app.windchill.client import create_client_from_settings
        client = create_client_from_settings()
        try:
            result = client.create_documents_batch(payload)
            created = result.get("value", [])
            lines = [f"✅ 批量创建完成，共 {len(created)} 个文档:\n"]
            for doc in created:
                lines.append(
                    f"- {doc.get('Number', '')} | {doc.get('Name', '')} | "
                    f"版本: {doc.get('Version', '')}"
                )
            return "\n".join(lines)
        except Exception as e:
            return json.dumps({"error": f"批量创建文档失败: {str(e)}"})
        finally:
            client.close()
    except json.JSONDecodeError as e:
        return json.dumps({"error": f"documents 参数不是合法 JSON: {str(e)}"})
    except Exception as e:
        return json.dumps({"error": f"连接 Windchill 失败: {str(e)}"})


TOOL_MAP = {
    "knowledge_retrieve": knowledge_retrieve,
    "web_search": web_search,
    "calculator": calculator,
    "query_drawing_bom": query_drawing_bom,
    "windchill_query_by_number": windchill_query_by_number,
    "windchill_query_by_name": windchill_query_by_name,
    "windchill_create_part": windchill_create_part,
    "windchill_create_document": windchill_create_document,
    "windchill_list_parts": windchill_list_parts,
    "windchill_query_bom": windchill_query_bom,
    "windchill_add_bom_item": windchill_add_bom_item,
    "windchill_delete_bom_item": windchill_delete_bom_item,
    "windchill_obsolete_part": windchill_obsolete_part,
    "windchill_create_cr": windchill_create_cr,
    "windchill_create_co": windchill_create_co,
    "windchill_approve_task": windchill_approve_task,
    "windchill_reject_task": windchill_reject_task,
    "windchill_query_workitems": windchill_query_workitems,
    "windchill_revise_part": windchill_revise_part,
    "windchill_update_part": windchill_update_part,
    "windchill_query_change_orders": windchill_query_change_orders,
    "windchill_query_change_requests": windchill_query_change_requests,
    "windchill_query_users": windchill_query_users,
    "windchill_query_groups": windchill_query_groups,
    "windchill_reassign_task": windchill_reassign_task,
    "windchill_query_documents": windchill_query_documents,
    "windchill_server_status": windchill_server_status,
    "windchill_worker_agent_status": windchill_worker_agent_status,
    "windchill_worker_control": windchill_worker_control,
    "windchill_query_logs": windchill_query_logs,
    "windchill_view_log": windchill_view_log,
    "windchill_generate_type_xml": windchill_generate_type_xml,
    "windchill_generate_class_xml": windchill_generate_class_xml,
    "windchill_server_methodserver": windchill_server_methodserver,
    "windchill_server_oracle": windchill_server_oracle,
    "windchill_query_part_lists": windchill_query_part_lists,
    "windchill_query_problem_reports": windchill_query_problem_reports,
    "windchill_query_variances": windchill_query_variances,
    "windchill_save_workitem": windchill_save_workitem,
    "windchill_delete_part": windchill_delete_part,
    "desktop_agent_list": desktop_agent_list,
    "desktop_agent_command": desktop_agent_command,
    "windchill_oracle_backup": windchill_oracle_backup,
    "windchill_delete_event_subscription": windchill_delete_event_subscription,
    "windchill_create_event_subscription": windchill_create_event_subscription,
    "windchill_list_event_subscriptions": windchill_list_event_subscriptions,
    "windchill_list_events": windchill_list_events,
    "windchill_update_common_properties": windchill_update_common_properties,
    "windchill_get_parts_list": windchill_get_parts_list,
    "windchill_get_workitem_reassign_user_list": windchill_get_workitem_reassign_user_list,
    "windchill_oracle_sql": windchill_oracle_sql,
    "windchill_send_wecom_message": windchill_send_wecom_message,
    "windchill_add_worker": windchill_add_worker,
    "windchill_set_preference": windchill_set_preference,
    "windchill_system_rehost": windchill_system_rehost,
    "windchill_system_clone": windchill_system_clone,
    # ── 文档扩展操作 ──
    "windchill_query_cad_documents": windchill_query_cad_documents,
    "windchill_query_classification_nodes": windchill_query_classification_nodes,
    "windchill_query_container_contexts": windchill_query_container_contexts,
    "windchill_query_change_notices": windchill_query_change_notices,
    "windchill_get_part_structure": windchill_get_part_structure,
    "windchill_get_valid_state_transitions": windchill_get_valid_state_transitions,
    "windchill_update_document": windchill_update_document,
    "windchill_delete_document": windchill_delete_document,
    "windchill_revise_document": windchill_revise_document,
    "windchill_set_document_state": windchill_set_document_state,
    "windchill_undo_checkout_part": windchill_undo_checkout_part,
    "windchill_set_change_order_state": windchill_set_change_order_state,
    "windchill_set_change_request_state": windchill_set_change_request_state,
    # ── 部件清单操作 ──
    "windchill_create_part_list": windchill_create_part_list,
    "windchill_add_part_list_item": windchill_add_part_list_item,
    "windchill_delete_part_list": windchill_delete_part_list,
    "windchill_create_documents_batch": windchill_create_documents_batch,
}


def get_tool_definitions() -> list[dict]:
    return [
        {"type":"function","function":{"name":"web_search","description":"Search the web for current information. Use for external/up-to-date topics not covered internally.","parameters":{"type":"object","properties":{"query":{"type":"string","description":"The search query"},"max_results":{"type":"integer","description":"Number of results (default 5)","default":5}},"required":["query"]}}},
        {"type":"function","function":{"name":"calculator","description":"Evaluate a mathematical expression.","parameters":{"type":"object","properties":{"expression":{"type":"string","description":"A valid math expression"}},"required":["expression"]}}},
        {"type":"function","function":{"name":"windchill_query_by_number","description":"按物料编号精确查询 Windchill 物料详细信息。","parameters":{"type":"object","properties":{"number":{"type":"string","description":"物料编号"}},"required":["number"]}}},
        {"type":"function","function":{"name":"windchill_query_by_name","description":"按物料名称模糊搜索 Windchill 物料列表。","parameters":{"type":"object","properties":{"name":{"type":"string","description":"物料名称关键词"}},"required":["name"]}}},
        {"type":"function","function":{"name":"windchill_create_part","description":"[Windchill 执行工具] 在 Windchill 创建新物料。当用户已确认要执行创建操作时使用此工具直接创建。","parameters":{"type":"object","properties":{"name":{"type":"string","description":"物料名称"},"number":{"type":"string","description":"物料编号(可选，建议不填让系统自动生成)"}},"required":["name"]}}},
        {"type":"function","function":{"name":"windchill_create_document","description":"在 Windchill 创建新文档。如有 filepath 则自动上传文件作为主内容（附件）。","parameters":{"type":"object","properties":{"name":{"type":"string","description":"文档名称"},"title":{"type":"string","description":"文档标题(可选)"},"description":{"type":"string","description":"文档描述/内容(可选)"},"filepath":{"type":"string","description":"要上传的文件路径(可选)，如 /tmp/chat_uploads/xxx.txt"}},"required":["name"]}}},
        {"type":"function","function":{"name":"windchill_list_parts","description":"列出 Windchill 最近创建的物料列表。","parameters":{"type":"object","properties":{"max_results":{"type":"integer","description":"最多返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_query_bom","description":"【Windchill 实时查询】查询 Windchill 物料的 BOM 结构树/产品结构树，返回实时的子件列表。当用户问物料的BOM、子件、结构树、展开BOM、下级物料时，优先使用此工具。","parameters":{"type":"object","properties":{"part_number":{"type":"string","description":"物料编号，如 3504.040.542 或 WCDS000658"}},"required":["part_number"]}}},
        {"type":"function","function":{"name":"windchill_add_bom_item","description":"【Windchill 实时操作】向指定父物料的 BOM 中添加一个子件。自动完成检出→添加→检入流程。仅当用户明确要求添加BOM子件时使用。","parameters":{"type":"object","properties":{"parent_number":{"type":"string","description":"父物料编号"},"child_number":{"type":"string","description":"要添加的子件编号"},"quantity":{"type":"number","description":"数量(默认1)"}},"required":["parent_number","child_number"]}}},
        {"type":"function","function":{"name":"windchill_delete_bom_item","description":"【Windchill 实时操作】从指定父物料的 BOM 中删除一个子件。自动完成检出→删除→检入流程。仅当用户明确要求删除BOM子件时使用。","parameters":{"type":"object","properties":{"parent_number":{"type":"string","description":"父物料编号"},"child_number":{"type":"string","description":"要删除的子件编号"}},"required":["parent_number","child_number"]}}},
        {"type":"function","function":{"name":"windchill_approve_task","description":"【OData CompleteWorkitem】审批通过 Windchill 工作流任务。通过 OData Workflow API 执行。","parameters":{"type":"object","properties":{"task_id":{"type":"string","description":"工作流任务ID"},"comment":{"type":"string","description":"审批意见(可选)"}},"required":["task_id"]}}},
        {"type":"function","function":{"name":"windchill_reject_task","description":"【OData CompleteWorkitem】驳回 Windchill 工作流任务。通过 OData Workflow API 执行。","parameters":{"type":"object","properties":{"task_id":{"type":"string","description":"工作流任务ID"},"comment":{"type":"string","description":"驳回原因(可选)"}},"required":["task_id"]}}},
        {"type":"function","function":{"name":"windchill_query_workitems","description":"【OData】查询 Windchill 工作流任务列表。status=状态(ACTIVE/POTENTIAL/COMPLETED)，max_results=最大条数。","parameters":{"type":"object","properties":{"status":{"type":"string","description":"状态过滤（ACTIVE/POTENTIAL/COMPLETED，默认 ACTIVE）"},"max_results":{"type":"string","description":"最大返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_revise_part","description":"【OData ReviseParts】修订/升版 Windchill 物料，创建新版本。","parameters":{"type":"object","properties":{"number":{"type":"string","description":"物料编号"}},"required":["number"]}}},
        {"type":"function","function":{"name":"windchill_update_part","description":"【OData UpdateParts】更新 Windchill 物料属性（名称、材质、中文名等）。","parameters":{"type":"object","properties":{"number":{"type":"string","description":"物料编号"},"field":{"type":"string","description":"属性名，如 名称/材质/中文名称/英文名称"},"value":{"type":"string","description":"新值"}},"required":["number","field","value"]}}},
        {"type":"function","function":{"name":"windchill_query_change_orders","description":"【OData ChangeMgmt】查询 Windchill 变更通告(CO)列表。","parameters":{"type":"object","properties":{"max_results":{"type":"string","description":"最大返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_query_change_requests","description":"【OData ChangeMgmt】查询 Windchill 变更请求(CR)列表。","parameters":{"type":"object","properties":{"max_results":{"type":"string","description":"最大返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_query_users","description":"【OData PrincipalMgmt】查询 Windchill 用户列表。","parameters":{"type":"object","properties":{"max_results":{"type":"string","description":"最大返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_reassign_task","description":"【OData Workflow】转派 Windchill 工作流任务给其他用户。","parameters":{"type":"object","properties":{"task_id":{"type":"string","description":"工作流任务ID"},"user_name":{"type":"string","description":"目标用户名"},"comment":{"type":"string","description":"转派原因(可选)"}},"required":["task_id","user_name"]}}},
        {"type":"function","function":{"name":"windchill_query_documents","description":"【OData DocMgmt】查询 Windchill 文档列表。","parameters":{"type":"object","properties":{"max_results":{"type":"string","description":"最大返回条数(默认20)"}}}}},
        {"type":"function","function":{"name":"windchill_server_status","description":"【OData】查询 Windchill 服务器整体状态：API连通性、响应延迟、Tomcat状态、数据统计等。","parameters":{"type":"object","properties":{}}}},
        {"type":"function","function":{"name":"windchill_worker_agent_status","description":"【WVS Admin Page】查询 Windchill Worker Agent（工作器代理/CAD工作器）状态。通过访问管理员页面获取各工作器运行状态。","parameters":{"type":"object","properties":{}}}},
        {"type":"function","function":{"name":"windchill_worker_control","description":"【WVS Admin Page】控制 Windchill Worker Agent。actions: status(状态), start_all/stop_all(启动/停止全部), reload(重载配置), start/stop/restart(启停单个工作器,需name+host参数), debug(调试模式)。","parameters":{"type":"object","properties":{"action":{"type":"string","description":"操作: status/start_all/stop_all/reload/start/stop/restart/debug"},"name":{"type":"string","description":"工作器类型(如 PROE/OFFICE，仅 start/stop/restart 需要)"},"host":{"type":"string","description":"主机名(如 VM73，仅 start/stop/restart 需要)"},"instance":{"type":"string","description":"实例号(默认1)"}},"required":["action"]}}},
        {"type":"function","function":{"name":"windchill_query_logs","description":"【Log File Viewer】查询 Windchill 系统日志文件列表。directory=日志目录(wt.logs.dir/wt.webserver.logs.dir，可组合用逗号分隔)，file_pattern=文件名过滤，max_age=最大天数，max_results=最大返回数。","parameters":{"type":"object","properties":{"directory":{"type":"string","description":"日志目录（wt.logs.dir 或 wt.webserver.logs.dir，可组合：wt.logs.dir,wt.webserver.logs.dir）"},"file_pattern":{"type":"string","description":"文件名过滤关键词（可选）"},"max_age":{"type":"string","description":"最大天数（可选）"},"max_results":{"type":"string","description":"最大返回条数(默认30)"}}}}},
        {"type":"function","function":{"name":"windchill_view_log","description":"【Log File Viewer】查看 Windchill 日志文件内容。filename=日志文件名(从 query_logs 结果中获取文件名)，directory=日志目录，max_lines=最大显示行数，search=内容搜索关键词(可选)。","parameters":{"type":"object","properties":{"filename":{"type":"string","description":"日志文件名"},"directory":{"type":"string","description":"日志目录(wt.logs.dir)"},"max_lines":{"type":"string","description":"最大显示行数(默认50)"},"search":{"type":"string","description":"内容搜索关键词(可选)"}},"required":["filename"]}}},
        {"type":"function","function":{"name":"windchill_server_methodserver","description":"【SSH】启动/停止/重启/查询 Windchill MethodServer 服务和 Worker Agent。action=操作(status/start/stop/restart)。注意：操作会重启 MethodServer 进程。","parameters":{"type":"object","properties":{"action":{"type":"string","description":"操作类型：status(查询状态，默认) / start(启动) / stop(停止) / restart(重启)"}},"required":["action"]}}},
        {"type":"function","function":{"name":"windchill_server_oracle","description":"【SSH】Oracle 运维。支持: status/start/stop/restart/tablespace/session/detail/top_sql/size/wait/user/kill_session/resize/autoextend/awr_snapshots/awr_report:from:to/awr_html:from:to。resize需size_mb,kill需sid+serial,awr需snap_id。","parameters":{"type":"object","properties":{"action":{"type":"string","description":"操作类型"},"oracle_home":{"type":"string","description":"Oracle安装路径(可选)"},"sid":{"type":"string","description":"SID(仅kill_session)"},"serial":{"type":"string","description":"SERIAL(仅kill_session)"},"size_mb":{"type":"string","description":"扩容大小MB(仅resize)"}},"required":["action"]}}},
        {"type":"function","function":{"name":"windchill_oracle_backup","description":"【SSH】Oracle 数据库备份。method=expdp(数据泵)或rman(全量备份)。expdp可选dump_dir+schemas参数。","parameters":{"type":"object","properties":{"method":{"type":"string","description":"备份方式: expdp或rman"},"dump_dir":{"type":"string","description":"expdp导出目录(可选)"},"schemas":{"type":"string","description":"expdp模式列表(可选)"}},"required":["method"]}}},
        {"type":"function","function":{"name":"desktop_agent_command","description":"【Desktop Agent】向Mac发送命令。支持:system_status/notification/mail_read/mail_send/file_list/screenshot/clipboard/calendar/music_play/music_next/music_volume/music_search/music_search_online。支持: system_status/notification/mail_read/mail_send/file_list/screenshot/screenshot_analyze/clipboard/calendar/music_play/music_next/music_volume/music_search/music_search_online/open_app/open_url/battery/wifi/speak/keyboard_type/keyboard_press/ui_tree/ui_find/ui_click/workflow_execute。MUSIC: 搜歌放歌用music_play。UI: ui_tree看屏幕元素, ui_find搜元素, ui_click点击, ui_tree+ui_click可实现GUI自动化。OCR: screenshot_analyze截屏识别文字。KEYBOARD: keyboard_type打字, keyboard_press快捷键。WORKFLOW: workflow_execute串行执行多步","parameters":{"type":"object","properties":{"agent_id":{"type":"string","description":"Agent ID"},"command":{"type":"string","description":"命令名"},"params":{"type":"string","description":"JSON参数"}},"required":["command"]}}},
        {"type":"function","function":{"name":"windchill_oracle_sql","description":"在 Oracle 数据库上直接执行任何 SQL 语句。支持 SELECT/INSERT/UPDATE/DELETE/CREATE/ALTER 等。通过 SSH+sqlplus 连接 Oracle。适用于查表数据、统计、修改等。","parameters":{"type":"object","properties":{"sql":{"type":"string","description":"要执行的完整 SQL 语句"}},"required":["sql"]}}},
        {"type":"function","function":{"name":"windchill_send_wecom_message","description":"【企业微信】通过企业微信向用户发送消息。user_id=用户ID或@all, content=内容。","parameters":{"type":"object","properties":{"user_id":{"type":"string","description":"用户ID或@all"},"content":{"type":"string","description":"消息内容"}},"required":["user_id","content"]}}},
        {"type":"function","function":{"name":"windchill_system_rehost","description":"Windchill 系统重托管：修改主机名和端口。new_hostname=新主机名(必填), new_http_port=new_rmi_port=可选。","parameters":{"type":"object","properties":{"new_hostname":{"type":"string","description":"新主机名"},"new_http_port":{"type":"string","description":"新HTTP端口(可选)"},"new_rmi_port":{"type":"string","description":"新RMI端口(可选)"}},"required":["new_hostname"]}}},
        {"type":"function","function":{"name":"windchill_system_clone","description":"Windchill 系统克隆准备：导出配置+数据库，提供克隆手册。output_dir=备份目录(可选)。","parameters":{"type":"object","properties":{"output_dir":{"type":"string","description":"备份输出目录(可选)"}}}}},
    ]










# ── 辅助函数 ────────────────────────────────────────────────

# ── Harness 注册 ─────────────────────────────────────────
# 将现有工具批量注册到 Harness Registry（自动生成 Schema）
# 迁移完成后，新增工具应优先使用 @register_tool 装饰器

from app.harness.registry import migrate_from_legacy  # noqa: E402

_migrated = migrate_from_legacy(TOOL_MAP)
if _migrated:
    import logging as _log
    _log.getLogger("knowagent.harness").info(
        "Migrated %d legacy tools to Harness Registry", _migrated
    )
