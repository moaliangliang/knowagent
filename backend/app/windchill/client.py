"""Windchill WRS OData API 客户端。

通过 Windchill REST Services (WRS) OData API 查询和操作数据。
支持:
  - 物料查询（按编号、名称、列表）
  - 物料创建（CreateParts Action）
  - 物料状态变更（SetStateParts Action）
  - 文档创建（CreateDocuments Action）
  - 文档三段式上传
  - BOM 操作（添加/删除子件，自动 CheckOut → 操作 → CheckIn）
  - 分类节点查询
  - 工作流操作（CompleteWorkitem — 审批/驳回）
  - WorkItem 查询
  - CSRF Token 自动管理

变更管理等部分操作（如创建 CR/CO）需通过 SSH + WindchillAgent 完成。
"""

import json
import logging
from typing import Any, Optional

import httpx

logger = logging.getLogger(__name__)


class WindchillODataClient:
    """Windchill WRS OData API 客户端。

    用法:
        client = WindchillODataClient(
            base_url="http://host:7380/Windchill/servlet/odata",
            username="wcadmin",
            password="wcadmin",
        )
        parts = client.query_parts(search="MZ-")
        result = client.create_part(name="新物料", classification="Bush_HousingAssy")
    """

    def __init__(
        self,
        base_url: str = "",
        username: str = "wcadmin",
        password: str = "wcadmin",
        context: str = "Default",
        timeout: int = 30,
    ):
        self.base_url = base_url.rstrip("/")
        self.username = username
        self.password = password
        self.context = context
        self.timeout = timeout

        import base64
        auth_str = base64.b64encode(f"{username}:{password}".encode()).decode()
        self._auth_header_value = f"Basic {auth_str}"

        self._client = httpx.Client(
            timeout=timeout,
            verify=False,
        )
        self._nonce: Optional[str] = None

    # ── 公共 API ────────────────────────────────────────────

    def query_parts(
        self,
        search: str = "",
        limit: int = 20,
        skip: int = 0,
    ) -> list[dict[str, Any]]:
        """查询物料列表。

        Args:
            search: 搜索关键字（匹配编号或名称）
            limit:  最大返回条数
            skip:   跳过条数（分页用）

        Returns:
            物料列表。
        """
        params = [f"$top={limit}", f"$skip={skip}"]
        if search:
            params.append(
                f"$filter=contains(Number,'{search}') or contains(Name,'{search}')"
            )
        params.append("$orderby=CreatedOn desc")
        url = f"{self._v3()}/Parts?{'&'.join(params)}"

        data = self._get(url)
        return data.get("value", [])

    def query_part_by_number(self, number: str) -> Optional[dict[str, Any]]:
        """按物料编号查询，支持模糊回落。

        查询策略：
        1. 精确匹配（eq）
        2. 如无结果：以编号开头（startswith）
        3. 如仍无结果：编号包含匹配（contains）
        """
        # 策略 1：精确匹配
        params = f"$filter=Number eq '{number}'&$top=1"
        url = f"{self._v3()}/Parts?{params}"
        data = self._get(url)
        items = data.get("value", [])
        if items:
            return items[0]

        # 策略 2：开头匹配（适合编号前缀查询）
        params = f"$filter=startswith(Number,'{number}')&$top=1"
        url = f"{self._v3()}/Parts?{params}"
        data = self._get(url)
        items = data.get("value", [])
        if items:
            return items[0]

        # 策略 3：包含匹配（适合部分编号输入）
        params = f"$filter=contains(Number,'{number}')&$top=1"
        url = f"{self._v3()}/Parts?{params}"
        data = self._get(url)
        items = data.get("value", [])
        return items[0] if items else None

    def query_part_by_name(self, name: str, limit: int = 20) -> list[dict[str, Any]]:
        """按物料名称模糊搜索。"""
        params = f"$filter=contains(Name,'{name}')&$top={limit}"
        url = f"{self._v3()}/Parts?{params}"

        data = self._get(url)
        return data.get("value", [])

    def create_part(
        self,
        name: str,
        material: str = "testtest",
        classification: str = "Bush_HousingAssy",
        chinese_name: str = "",
        english_name: str = "",
        cabinet: str = "Default",
        assembly_mode: str = "separable",
        source: str = "make",
    ) -> dict[str, Any]:
        """创建物料（使用 CreateParts Action）。

        Args:
            name:         物料名称
            material:     材料（默认 testtest）
            classification: 分类内部名称（如 Bush_HousingAssy）
            chinese_name:  中文名称（ComTrrdcZWMC）
            english_name:  英文名称（ComTrrdcYWMC）
            cabinet:       容器名称
            assembly_mode: 装配模式 (separable/component)
            source:        来源 (make/buy)

        Returns:
            创建的物料信息。
        """
        part: dict[str, Any] = {
            "Name": name,
            "CabinetName": cabinet,
            "DefaultUnit": {"Value": "ea"},
            "AssemblyMode": {"Value": assembly_mode},
            "Source": {"Value": source},
            "DefaultTraceCode": {"Value": "0"},
            "EndItem": False,
            "GatheringPart": False,
            "PhantomManufacturingPart": False,
        }

        # 自定义属性
        if material:
            part["ComTrrdcMAT"] = material
        if chinese_name:
            part["ComTrrdcZWMC"] = chinese_name
        if english_name:
            part["ComTrrdcYWMC"] = english_name

        # 分类
        if classification:
            part["Cls"] = {"ClfNodeInternalName": classification}

        return self._run_action("v3/ProdMgmt/CreateParts", {"Parts": [part]})

    def create_document(
        self,
        name: str,
        title: str = "",
        description: str = "",
        cabinet: str = "Default",
    ) -> dict[str, Any]:
        """创建文档（使用 CreateDocuments Action）。

        Args:
            name:        文档名称
            title:       文档标题
            description: 文档描述/内容
            cabinet:     容器名称

        Returns:
            创建的文档信息。
        """
        doc: dict[str, Any] = {
            "Name": name,
            "CabinetName": cabinet,
        }
        if title:
            doc["Title"] = title
        if description:
            doc["Description"] = description

        return self._run_action("v6/DocMgmt/CreateDocuments", {"Documents": [doc]})

    def create_documents_batch(
        self, documents: list[dict[str, Any]]
    ) -> dict[str, Any]:
        """批量创建文档。

        Args:
            documents: 文档列表，每项含 Name, Title, CabinetName 等

        Returns:
            创建的文档列表。
        """
        return self._run_action("v6/DocMgmt/CreateDocuments", {"Documents": documents})

    def query_classification_nodes(
        self, parent: str = ""
    ) -> list[dict[str, Any]]:
        """查询分类节点列表。

        Args:
            parent: 父节点 InternalName，空则返回根节点

        Returns:
            分类节点列表。
        """
        if parent:
            url = f"{self._v4()}/ClfStructure/ClfNodes('{parent}')/ChildNodes"
        else:
            url = f"{self._v4()}/ClfStructure/ClfNodes"

        data = self._get(url)
        return data.get("value", [])

    def query_cad_documents(
        self,
        folder: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """查询 CAD 文档列表。

        Args:
            folder: 文件夹路径（OData 中可能通过 filter 实现）
            limit:  最大返回条数

        Returns:
            CAD 文档列表。
        """
        params = [f"$top={limit}", "$orderby=CreatedOn desc"]
        if folder:
            # 按文件夹位置过滤
            params.append(f"$filter=contains(FolderLocation,'{folder}')")
        url = f"{self._v4()}/CADDocumentMgmt/CADDocuments?{'&'.join(params)}"

        data = self._get(url)
        return data.get("value", [])

    def get_part_bom(
        self,
        part_number: str,
        bom_view: str = "设计",
    ) -> list[dict[str, Any]]:
        """获取物料的 BOM 明细（通过 Uses 导航属性）。

        Args:
            part_number: 物料编号
            bom_view:    BOM 视图名称（当前未使用，Uses 导航默认返回设计视图）

        Returns:
            BOM 条目列表，每项含 Quantity, Uses(子件) 等。
        """
        # 先查物料的 OData ID
        from urllib.parse import urlencode
        params = urlencode({"$filter": f"Number eq '{part_number}'", "$top": "1", "$select": "ID,Number"})
        search_url = f"{self._v3()}/Parts?{params}"
        data = self._get(search_url)
        items = data.get("value", [])
        if not items:
            return []

        part_id = items[0].get("ID", "")
        if not part_id:
            return []

        # 通过 Uses 导航属性获取 BOM
        params2 = urlencode({"$expand": "Uses", "$top": "100"})
        bom_url = f"{self._v3()}/Parts('{part_id}')/Uses?{params2}"
        bom_data = self._get(bom_url)
        return bom_data.get("value", [])

    def delete_part_use(self, child_part_number: str, parent_part_number: str) -> dict:
        """删除 BOM 子件。自动处理 CheckOut → 删除 → CheckIn 流程。

        Args:
            child_part_number: 要删除的子件编号
            parent_part_number: 父物料编号

        Returns:
            操作结果信息。
        """
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        # 1. 查父物料
        parent = self.query_part_by_number(parent_part_number)
        if not parent:
            raise ValueError(f"未找到父物料 {parent_part_number}")
        parent_id = parent.get("ID", "")

        # 2. 查当前 BOM，找到要删除的子件的 PartUse ID
        bom = self.get_part_bom(parent_part_number)
        target_use_id = None
        for item in bom:
            child = item.get("Uses", {})
            if child.get("Number", "") == child_part_number:
                target_use_id = item.get("ID", "")
                break

        if not target_use_id:
            self._nonce = None  # reset nonce after action
            raise ValueError(f"未在 {parent_part_number} 的 BOM 中找到子件 {child_part_number}")

        try:
            # 3. CheckOut 父物料（使用 ID 标识）
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            co_body = {"Workables": [{"ID": parent_id}]}
            co_resp = self._client.post(
                f"{self._v3()}/CheckOutParts", json=co_body, headers=headers
            )
            co_resp.raise_for_status()
            self._nonce = None
            logger.info("Checked out: %s", parent_part_number)

            # 4. 查 working copy 的 PartUse ID
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"

            from urllib.parse import urlencode
            params = urlencode({"$filter": f"Number eq '{parent_part_number}'", "$top": "5", "$select": "ID,Version"})
            search = self._get(f"{self._v3()}/Parts?{params}")
            working_copy = None
            for p in search.get("value", []):
                wid = p.get("ID", "")
                if wid != parent_id:
                    working_copy = p
                    break

            if not working_copy:
                # 可能 checkout 后还是同一个 ID，尝试用 parent_id
                working_copy_id = parent_id
            else:
                working_copy_id = working_copy.get("ID", parent_id)

            # 查 working copy 的 Uses，找到新的 PartUse ID
            params2 = urlencode({"$top": "50", "$expand": "Uses"})
            uses_url = f"{self._v3()}/Parts('{working_copy_id}')/Uses?{params2}"
            uses_data = self._get(uses_url)
            new_use_id = None
            for item in uses_data.get("value", []):
                child = item.get("Uses", {})
                if child.get("Number", "") == child_part_number:
                    new_use_id = item.get("ID", "")
                    break

            if not new_use_id:
                new_use_id = target_use_id  # fallback

            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"

            # 5. DELETE PartUse from working copy
            del_url = f"{self._v3()}/Parts('{working_copy_id}')/Uses('{new_use_id}')"
            del_resp = self._client.delete(del_url, headers=headers)
            del_resp.raise_for_status()
            self._nonce = None
            logger.info("Deleted PartUse: %s from %s", child_part_number, working_copy_id)

            # 6. CheckIn
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            ci_body = {"Workables": [{"ID": working_copy_id}]}
            ci_resp = self._client.post(
                f"{self._v3()}/CheckInParts", json=ci_body, headers=headers
            )
            ci_resp.raise_for_status()
            self._nonce = None
            logger.info("Checked in: %s", parent_part_number)

            return {
                "success": True,
                "parent": parent_part_number,
                "child": child_part_number,
            }
        except httpx.HTTPStatusError as e:
            logger.error("Delete BOM item failed [%d]: %s", e.response.status_code, e.response.text[:300])
            raise

    def add_part_use(
        self, parent_part_number: str, child_part_number: str, quantity: float = 1.0
    ) -> dict:
        """向 BOM 添加子件。自动处理 CheckOut → POST → CheckIn 流程。

        Args:
            parent_part_number: 父物料编号
            child_part_number:  要添加的子件编号
            quantity:           数量

        Returns:
            操作结果信息。
        """
        # 1. 查父物料
        parent = self.query_part_by_number(parent_part_number)
        if not parent:
            raise ValueError(f"未找到父物料 {parent_part_number}")
        parent_id = parent.get("ID", "")

        # 2. 查子物料
        child = self.query_part_by_number(child_part_number)
        if not child:
            raise ValueError(f"未找到子物料 {child_part_number}")
        child_id = child.get("ID", "")

        try:
            # 3. CheckOut
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            co_resp = self._client.post(
                f"{self._v3()}/CheckOutParts",
                json={"Workables": [{"ID": parent_id}]},
                headers=headers,
            )
            co_resp.raise_for_status()
            self._nonce = None

            # 4. 找 working copy ID
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"

            from urllib.parse import urlencode
            params = urlencode({"$filter": f"Number eq '{parent_part_number}'", "$top": "5", "$select": "ID,Version"})
            search = self._get(f"{self._v3()}/Parts?{params}")
            working_copy_id = parent_id
            for p in search.get("value", []):
                wid = p.get("ID", "")
                if wid != parent_id:
                    working_copy_id = wid
                    break

            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"

            # 5. POST 创建 PartUse
            body = {
                "Quantity": quantity,
                "Unit": {"Value": "ea"},
                "TraceCode": {"Value": "0"},
                "Uses@odata.bind": f"{self._v3()}/Parts('{child_id}')",
            }
            post_url = f"{self._v3()}/Parts('{working_copy_id}')/Uses"
            post_resp = self._client.post(post_url, json=body, headers=headers)
            post_resp.raise_for_status()
            self._nonce = None

            # 6. CheckIn
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            ci_resp = self._client.post(
                f"{self._v3()}/CheckInParts",
                json={"Workables": [{"ID": working_copy_id}]},
                headers=headers,
            )
            ci_resp.raise_for_status()
            self._nonce = None

            return {"success": True, "parent": parent_part_number, "child": child_part_number, "quantity": quantity}
        except httpx.HTTPStatusError as e:
            logger.error("Add BOM item failed [%d]: %s", e.response.status_code, e.response.text[:300])
            raise

    def upload_document_content(
        self,
        document_id: str,
        file_content: bytes,
        filename: str = "document.txt",
        mime_type: str = "text/plain",
        auto_checkin: bool = True,
    ) -> dict:
        """上传文件作为文档的主内容（三段式上传）。自动处理 CheckOut → Stage1 → Stage2 → Stage3 → CheckIn。

        Args:
            document_id: 文档 ID
            file_content: 文件内容（二进制）
            filename:    文件名
            mime_type:   文件 MIME 类型
            auto_checkin: 是否自动检入（默认True）。设为False则保持检出状态，
                          内容更稳定，用户可到Windchill UI手动检入。

        Returns:
            操作结果信息。
        """
        import urllib.request as ur_req
        import ssl

        try:
            # 1. CheckOut
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            co_resp = self._client.post(
                f"{self._v6()}/DocMgmt/CheckOutDocuments",
                json={"Workables": [{"ID": document_id}]},
                headers=headers,
            )
            co_resp.raise_for_status()
            self._nonce = None
            logger.info("Document checked out: %s", document_id)

            # Re-fetch document ID (in case CheckOut created a working copy)
            # Query by number to find the working copy
            try:
                num_url = f"{self._v6()}/DocMgmt/Documents('{document_id}')?$select=Number&$top=1"
                doc_num = self._get(num_url).get("Number", "")
                if doc_num:
                    ver_url = f"{self._v6()}/DocMgmt/Documents?$filter=Number eq '{doc_num}'&$select=ID,CheckoutState"
                    for v in self._get(ver_url).get("value", []):
                        if v.get("ID") != document_id and "check" in v.get("CheckoutState","").lower():
                            document_id = v["ID"]
                            logger.info("Found working copy: %s", document_id)
                            break
            except Exception:
                pass
            logger.info("Upload target ID: %s", document_id)

            # 2. Stage1: 获取上传缓存
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            stage1_url = f"{self._v6()}/DocMgmt/Documents('{document_id}')/PTC.DocMgmt.UploadStage1Action"
            stage1_resp = self._client.post(stage1_url, json={"NoOfFiles": 1}, headers=headers)
            stage1_resp.raise_for_status()
            cache = stage1_resp.json().get("value", [{}])[0]
            sid = str(cache["FileNames"][0])
            replica_url = cache["ReplicaUrl"]
            master_url = cache["MasterUrl"]
            self._nonce = None
            logger.info("Stage1 OK: streamId=%s", sid)

            # 3. Stage2: 上传文件到缓存
            nonce = self._get_nonce()
            bound = "----FormBoundary_" + sid
            cd_array = f"{sid}:{sid}:{sid}:{len(file_content)};"
            mp = (
                f"--{bound}\r\n"
                f'Content-Disposition: form-data; name="Master_URL"\r\n\r\n'
                f"{master_url}\r\n"
                f"--{bound}\r\n"
                f'Content-Disposition: form-data; name="CacheDescriptor_array"\r\n\r\n'
                f"{cd_array}\r\n"
                f"--{bound}\r\n"
                f'Content-Disposition: form-data; name="{sid}"; filename="{filename}"\r\n'
                f"Content-Type: {mime_type}\r\n\r\n"
            ).encode() + file_content + (f"\r\n--{bound}--\r\n").encode()

            stage2_headers = {
                "Content-Type": f"multipart/form-data; boundary={bound}",
                "CSRF_NONCE": nonce,
                "PTC-Applied-Container-Context": self.context,
            }
            # 用 urllib 发送（ReplicaUrl 是 WindchillGW，非 OData）
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            stage2_req = ur_req.Request(replica_url, data=mp, headers=stage2_headers, method="POST")
            stage2_resp = ur_req.urlopen(stage2_req, timeout=60, context=ctx)
            stage2_data = json.loads(stage2_resp.read())
            content_info = stage2_data["contentInfos"][0]
            self._nonce = None
            logger.info("Stage2 OK: file uploaded to cache (%d bytes)", len(file_content))

            # 4. Stage3: 确认上传并关联到文档
            nonce = self._get_nonce()
            headers = self._build_headers(nonce=nonce)
            headers["Content-Type"] = "application/json"
            stage3_body = {"ContentInfo": [{
                "StreamId": content_info["streamId"],
                "EncodedInfo": content_info["encodedInfo"],
                "FileName": filename,
                "PrimaryContent": True,
                "MimeType": mime_type,
                "FileSize": content_info["fileSize"],
            }]}
            stage3_url = f"{self._v6()}/DocMgmt/Documents('{document_id}')/PTC.DocMgmt.UploadStage3Action"
            stage3_resp = self._client.post(stage3_url, json=stage3_body, headers=headers)
            stage3_resp.raise_for_status()
            self._nonce = None
            logger.info("Stage3 OK: content attached to document")

            # 5. CheckIn（可选）
            checkin_info = ""
            if auto_checkin:
                nonce = self._get_nonce()
                headers = self._build_headers(nonce=nonce)
                headers["Content-Type"] = "application/json"
                ci_resp = self._client.post(
                    f"{self._v6()}/DocMgmt/CheckInDocuments",
                    json={"Workables": [{"ID": document_id}]},
                    headers=headers,
                )
                ci_resp.raise_for_status()
                self._nonce = None
                logger.info("Document checked in: %s", document_id)
                checkin_info = "已检入"
            else:
                logger.info("Document left checked out: %s", document_id)
                checkin_info = "保持检出状态（内容更稳定，请到 Windchill UI 检入）"

            return {"success": True, "document_id": document_id, "filename": filename,
                    "size": len(file_content), "auto_checkin": auto_checkin}
        except Exception as e:
            logger.error("Upload content failed: %s", str(e))
            raise

    def query_container_contexts(self) -> list[dict[str, Any]]:
        """查询可用容器上下文列表。"""
        url = f"{self._v6()}/DataAdmin/Containers"
        data = self._get(url)
        return data.get("value", [])

    # ── 工作流操作 ───────────────────────────────────────────

    def query_workitems(
        self,
        status: str = "POTENTIAL",
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        """查询工作流任务列表。

        Args:
            status: 状态过滤 (ACTIVE/POTENTIAL/COMPLETED 等)
            limit:  最大返回条数

        Returns:
            WorkItem 列表。
        """
        params = f"$top={limit}&$filter=Status/Value eq '{status}'&$expand=Activity($select=ID,Name,UserEventList,ValidVotes)"
        url = f"{self.base_url}/v1/Workflow/WorkItems?{params}"
        data = self._get(url)
        return data.get("value", [])

    def complete_workitem(
        self,
        workitem_id: str,
        vote_action: str = "",
        comment: str = "",
        routing_event: Optional[str] = None,
    ) -> dict[str, Any]:
        """完成工作流任务（审批/驳回）。

        使用 Workflow Domain 的 CompleteWorkitem 绑定 Action。

        Windchill 工作流分两种模式：
        - 路由模式（最常见）：UserEventList 传入具体路由事件（如 "Review"、"Reject"），VoteAction 留空
        - 投票模式：VoteAction 传入 "Approve"/"Reject"，UserEventList 对应投票选项

        Args:
            workitem_id:   WorkItem 的 OData ID
            vote_action:   投票动作（路由模式下留空，投票模式下填 "Approve"/"Reject"）
            comment:       审批意见
            routing_event: 路由事件名（如 "Review"、"Reject"）。不提供时自动从 vote_action 映射
                           "approve" → "Review"，"reject" → "Reject"

        Returns:
            CompleteWorkitem 操作结果。
        """
        # 自动映射路由事件
        if routing_event is None and vote_action:
            lower_action = vote_action.lower().strip()
            if lower_action in ("approve", "approved"):
                routing_event = "Review"
            elif lower_action in ("reject", "rejected"):
                routing_event = "Reject"
            else:
                routing_event = vote_action

        # 构建请求
        user_event_list = [routing_event] if routing_event else []

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {
            "UserEventList": user_event_list or [],
            "WorkitemComment": comment or "",
            "VoteAction": vote_action,
            "AutomateFastTrack": False,
            "Variables": [],
        }

        url = f"{self.base_url}/v1/Workflow/WorkItems('{workitem_id}')/PTC.Workflow.CompleteWorkitem"
        try:
            resp = self._client.post(url, json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("CompleteWorkitem failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 生命周期/状态操作 ──────────────────────────────────────

    def set_part_state(self, part_number: str, state: str) -> dict[str, Any]:
        """设置物料的生命周期状态（如 RELEASED / UNDERREVIEW）。

        使用 v3/ProdMgmt 的 SetStateParts Action。
        注意：状态值必须匹配物料 LifeCycleTemplate 中的有效状态。
        Default Life Cycle 支持: INWORK, UNDERREVIEW, RELEASED

        Args:
            part_number: 物料编号
            state:       目标状态值（如 "RELEASED", "UNDERREVIEW"）

        Returns:
            SetStateParts 操作结果。
        """
        # 先查物料 ID
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")
        part_id = part.get("ID", "")

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {
            "Parts": [{"ID": part_id}],
            "State": {"Value": state},
        }

        try:
            resp = self._client.post(
                f"{self._v3()}/SetStateParts", json=body, headers=headers
            )
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("SetStateParts failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def get_valid_state_transitions(self, part_number: str) -> list[dict[str, str]]:
        """查询物料的有效状态转换。

        Args:
            part_number: 物料编号

        Returns:
            可转换到的状态列表，每项含 Value 和 Display。
        """
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")
        part_id = part.get("ID", "")

        url = f"{self._v3()}/Parts('{part_id}')/PTC.ProdMgmt.GetValidStateTransitions()"
        data = self._get(url)
        items = data.get("Items", [])
        return [{"value": s.get("Value", ""), "display": s.get("Display", "")} for s in items]

    # ── 物料修订/更新 ──────────────────────────────────────────

    def revise_part(self, part_number: str) -> dict[str, Any]:
        """修订（升版）物料，创建新版本。

        Args:
            part_number: 物料编号

        Returns:
            修订后的物料信息。
        """
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")
        part_id = part.get("ID", "")

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {"Parts": [{"ID": part_id}]}
        try:
            resp = self._client.post(f"{self._v3()}/ReviseParts", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("ReviseParts failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def update_part(self, part_number: str, updates: dict[str, Any]) -> dict[str, Any]:
        """更新物料属性。

        使用 UpdateParts Action。

        Args:
            part_number: 物料编号
            updates:     要更新的属性字典，如 {"Name": "新名称", "ComTrrdcMAT": "不锈钢"}

        Returns:
            更新后的物料信息。
        """
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")

        # 保留原始 ID 和不变的属性
        update_data = {"ID": part.get("ID", "")}
        update_data.update(updates)

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {"Parts": [update_data]}
        try:
            resp = self._client.post(f"{self._v3()}/UpdateParts", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("UpdateParts failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 变更管理查询 ──────────────────────────────────────────

    def query_change_orders(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询变更通告(CO)列表。"""
        url = f"{self.base_url}/v1/ChangeMgmt/ChangeOrders?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    def query_change_requests(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询变更请求(CR)列表。"""
        url = f"{self.base_url}/v1/ChangeMgmt/ChangeRequests?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    def query_change_notices(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询变更通知列表。"""
        url = f"{self.base_url}/v1/ChangeMgmt/ChangeNotices?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    # ── 用户/组查询 ──────────────────────────────────────────

    def query_users(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询 Windchill 用户列表。"""
        # 注意: 该版本 Users 实体的邮箱字段是 EMail（大写 M），不是 Email
        url = f"{self.base_url}/v3/PrincipalMgmt/Users?$top={limit}&$select=Name,FullName,EMail"
        data = self._get(url)
        return data.get("value", [])

    def query_groups(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询 Windchill 用户组列表。"""
        url = f"{self.base_url}/v3/PrincipalMgmt/Groups?$top={limit}&$select=Name,Description"
        data = self._get(url)
        return data.get("value", [])

    # ── 文档扩展操作 ──────────────────────────────────────────

    def query_documents(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询文档列表。"""
        url = f"{self._v6()}/DocMgmt/Documents?$top={limit}&$orderby=CreatedOn desc&$select=Number,Name,State,Version"
        data = self._get(url)
        return data.get("value", [])

    def update_document(self, document_number_or_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        """更新文档属性。

        Args:
            document_number_or_id: 文档编号或 ID
            updates:                要更新的属性字典

        Returns:
            更新后的文档信息。
        """
        # 查文档 ID
        if "/" not in document_number_or_id:
            r = self._client.get(
                f"{self._v6()}/DocMgmt/Documents?$filter=Number eq '{document_number_or_id}'&$top=1&$select=ID",
                headers=self._build_headers(),
            )
            r.raise_for_status()
            items = r.json().get("value", [])
            if not items:
                raise ValueError(f"未找到文档 {document_number_or_id}")
            doc_id = items[0].get("ID", "")
        else:
            doc_id = document_number_or_id

        update_data = {"ID": doc_id}
        update_data.update(updates)

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {"Documents": [update_data]}
        try:
            resp = self._client.post(f"{self._v6()}/DocMgmt/UpdateDocuments", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("UpdateDocuments failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def delete_document(self, document_number_or_id: str) -> dict[str, Any]:
        """删除文档。

        Args:
            document_number_or_id: 文档编号或 ID

        Returns:
            删除操作结果。
        """
        if "/" not in document_number_or_id:
            r = self._client.get(
                f"{self._v6()}/DocMgmt/Documents?$filter=Number eq '{document_number_or_id}'&$top=1&$select=ID",
                headers=self._build_headers(),
            )
            r.raise_for_status()
            items = r.json().get("value", [])
            if not items:
                raise ValueError(f"未找到文档 {document_number_or_id}")
            doc_id = items[0].get("ID", "")
        else:
            doc_id = document_number_or_id

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {"Documents": [{"ID": doc_id}]}
        try:
            resp = self._client.post(f"{self._v6()}/DocMgmt/DeleteDocuments", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("DeleteDocuments failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def revise_document(self, document_number_or_id: str) -> dict[str, Any]:
        """修订（升版）文档。"""
        if "/" not in document_number_or_id:
            r = self._client.get(
                f"{self._v6()}/DocMgmt/Documents?$filter=Number eq '{document_number_or_id}'&$top=1&$select=ID",
                headers=self._build_headers(),
            )
            r.raise_for_status()
            items = r.json().get("value", [])
            if not items:
                raise ValueError(f"未找到文档 {document_number_or_id}")
            doc_id = items[0].get("ID", "")
        else:
            doc_id = document_number_or_id

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {"Workables": [{"ID": doc_id}]}
        try:
            resp = self._client.post(f"{self._v6()}/DocMgmt/ReviseDocuments", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("ReviseDocuments failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 工作流转派 ────────────────────────────────────────────

    def reassign_workitem(self, workitem_id: str, user_name: str, comment: str = "") -> dict[str, Any]:
        """转派工作流任务给其他用户。

        Args:
            workitem_id: WorkItem 的 OData ID
            user_name:   目标用户名
            comment:     转派原因

        Returns:
            转派操作结果。
        """
        # 查目标用户的 OData ID
        r = self._client.get(
            f"{self.base_url}/v3/PrincipalMgmt/Users?$filter=Name eq '{user_name}'&$top=1",
            headers=self._build_headers(),
        )
        r.raise_for_status()
        users = r.json().get("value", [])
        if not users:
            # 尝试用 FullName 查
            r2 = self._client.get(
                f"{self.base_url}/v3/PrincipalMgmt/Users?$filter=FullName eq '{user_name}'&$top=1",
                headers=self._build_headers(),
            )
            r2.raise_for_status()
            users = r2.json().get("value", [])
        if not users:
            raise ValueError(f"未找到用户 {user_name}")
        user_id = users[0].get("ID", "")

        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        body = {
            "WorkItems": [{"ID": workitem_id}],
            "User": {"ID": user_id},
            "Comment": comment or "",
            "RestrictReassignToRole": False,
        }
        try:
            resp = self._client.post(
                f"{self.base_url}/v1/Workflow/ReassignWorkItems", json=body, headers=headers
            )
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("ReassignWorkItems failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 服务器状态检查 ──────────────────────────────────────────

    def check_server_status(self) -> dict[str, Any]:
        """检查 Windchill 服务器整体状态。

        综合检测 OData API 连通性、响应延迟、Tomcat 存活状态，
        以及各部分实体数量。

        Returns:
            状态字典，包含各维度检测结果。
        """
        import time
        status: dict[str, Any] = {
            "server": "unknown",
            "odata": False,
            "tomcat": False,
            "response_time_ms": 0,
            "parts_count": 0,
            "documents_count": 0,
            "change_orders_count": 0,
            "change_requests_count": 0,
            "active_workitems": 0,
            "potential_workitems": 0,
        }

        try:
            start = time.time()
            r = self._client.get(
                f"{self._v3()}/Parts?$top=1&$select=Number",
                headers=self._build_headers(),
                timeout=15,
            )
            elapsed = int((time.time() - start) * 1000)

            if r.status_code == 200:
                status["odata"] = True
                status["response_time_ms"] = elapsed
                status["tomcat"] = True
                status["server"] = "online"
        except Exception:
            status["server"] = "offline"
            return status

        def safe_count(url: str) -> int:
            try:
                r = self._client.get(url, headers=self._build_headers(), timeout=10)
                if r.status_code == 200:
                    return len(r.json().get("value", []))
            except Exception:
                pass
            return -1

        # 查询各实体数量（限 20 条作为近似指标）
        status["parts_count"] = safe_count(f"{self._v3()}/Parts?$top=20&$select=Number")
        status["documents_count"] = safe_count(f"{self._v6()}/DocMgmt/Documents?$top=20&$select=Number")
        status["change_orders_count"] = safe_count(f"{self.base_url}/v1/ChangeMgmt/ChangeOrders?$top=20&$select=Number")
        status["change_requests_count"] = safe_count(f"{self.base_url}/v1/ChangeMgmt/ChangeRequests?$top=20&$select=Number")
        status["active_workitems"] = safe_count(f"{self.base_url}/v1/Workflow/WorkItems?$top=20&$filter=Status/Value eq 'ACTIVE'")
        status["potential_workitems"] = safe_count(f"{self.base_url}/v1/Workflow/WorkItems?$top=20&$filter=Status/Value eq 'POTENTIAL'")

        return status

    # ── PartList 管理 ──────────────────────────────────────────

    def query_part_lists(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询零件清单列表。"""
        url = f"{self.base_url}/v1/PartListMgmt/PartLists?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    def create_part_list(self, name: str, number: str = "") -> dict[str, Any]:
        """创建零件清单。"""
        pl = {"Name": name, "CabinetName": self.context}
        if number:
            pl["Number"] = number
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        try:
            resp = self._client.post(
                f"{self.base_url}/v1/PartListMgmt/PartLists",
                json=pl, headers=headers,
            )
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("CreatePartList failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def add_part_list_item(self, part_list_id: str, part_number: str, quantity: float = 1.0) -> dict[str, Any]:
        """向零件清单添加物料项。"""
        # 查子物料的 ID
        child = self.query_part_by_number(part_number)
        if not child:
            raise ValueError(f"未找到物料 {part_number}")
        child_id = child.get("ID", "")

        item = {
            "Quantity": quantity,
            "Unit": {"Value": "ea"},
            "ItemNumber@odata.bind": f"{self._v3()}/Parts('{child_id}')",
        }
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        try:
            resp = self._client.post(
                f"{self.base_url}/v1/PartListMgmt/PartLists('{part_list_id}')/Items",
                json=item, headers=headers,
            )
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("AddPartListItem failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def delete_part_list(self, part_list_id: str) -> dict[str, Any]:
        """删除零件清单。"""
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        try:
            resp = self._client.delete(
                f"{self.base_url}/v1/PartListMgmt/PartLists('{part_list_id}')",
                headers=headers,
            )
            resp.raise_for_status()
            self._nonce = None
            return {"success": True}
        except httpx.HTTPStatusError as e:
            logger.error("DeletePartList failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 问题报告/偏差查询 ──────────────────────────────────────

    def query_problem_reports(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询问题报告列表。"""
        url = f"{self.base_url}/v1/ChangeMgmt/ProblemReports?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    def query_variances(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询偏差列表。"""
        url = f"{self.base_url}/v1/ChangeMgmt/Variances?$top={limit}&$orderby=CreatedOn desc"
        data = self._get(url)
        return data.get("value", [])

    # ── 工作流暂存 ────────────────────────────────────────────

    def save_workitem(self, workitem_id: str, comment: str = "") -> dict[str, Any]:
        """暂存工作流任务（不提交审批/驳回，仅保存备注）。"""
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {
            "UserEventList": [],
            "WorkitemComment": comment or "",
            "VoteAction": "",
            "AutomateFastTrack": False,
            "Variables": [],
        }
        try:
            resp = self._client.post(
                f"{self.base_url}/v1/Workflow/WorkItems('{workitem_id}')/PTC.Workflow.SaveWorkitem",
                json=body, headers=headers,
            )
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("SaveWorkitem failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    # ── 删除物料 ─────────────────────────────────────────────

    def delete_part(self, part_number: str) -> dict[str, Any]:
        """删除物料。"""
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")
        part_id = part.get("ID", "")
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {"Parts": [{"ID": part_id}]}
        try:
            resp = self._client.post(f"{self._v3()}/DeleteParts", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("DeleteParts failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise


    def set_document_state(self, document_number_or_id: str, state: str) -> dict[str, Any]:
        """设置文档生命周期状态（使用 SetStateDocuments Action）。"""
        doc_id = self._resolve_doc_id(document_number_or_id)
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {"Workables": [{"ID": doc_id}], "State": {"Value": state}}
        try:
            resp = self._client.post(f"{self._v6()}/DocMgmt/SetStateDocuments", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("SetStateDocuments failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def undo_checkout_part(self, part_number: str) -> dict[str, Any]:
        """撤销物料检出。"""
        part = self.query_part_by_number(part_number)
        if not part:
            raise ValueError(f"未找到物料 {part_number}")
        part_id = part.get("ID", "")
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {"Workables": [{"ID": part_id}]}
        try:
            resp = self._client.post(f"{self._v3()}/UndoCheckOutParts", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("UndoCheckOutParts failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def set_change_order_state(self, change_order_number: str, state: str) -> dict[str, Any]:
        """设置变更通告(CO)的状态。"""
        r = self._client.get(
            f"{self.base_url}/v1/ChangeMgmt/ChangeOrders?$filter=Number eq '{change_order_number}'&$top=1&$select=ID",
            headers=self._build_headers(),
        )
        r.raise_for_status()
        items = r.json().get("value", [])
        if not items:
            raise ValueError(f"未找到变更通告 {change_order_number}")
        co_id = items[0].get("ID", "")
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {"Workables": [{"ID": co_id}], "State": {"Value": state}}
        try:
            resp = self._client.post(f"{self.base_url}/v1/ChangeMgmt/SetStateChangeOrders", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("SetStateChangeOrders failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def set_change_request_state(self, change_request_number: str, state: str) -> dict[str, Any]:
        """设置变更请求(CR)的状态。"""
        r = self._client.get(
            f"{self.base_url}/v1/ChangeMgmt/ChangeRequests?$filter=Number eq '{change_request_number}'&$top=1&$select=ID",
            headers=self._build_headers(),
        )
        r.raise_for_status()
        items = r.json().get("value", [])
        if not items:
            raise ValueError(f"未找到变更请求 {change_request_number}")
        cr_id = items[0].get("ID", "")
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"
        body = {"Workables": [{"ID": cr_id}], "State": {"Value": state}}
        try:
            resp = self._client.post(f"{self.base_url}/v1/ChangeMgmt/SetStateChangeRequests", json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error("SetStateChangeRequests failed [%d]: %s", e.response.status_code, e.response.text[:300])
            self._nonce = None
            raise

    def _resolve_doc_id(self, number_or_id: str) -> str:
        """将文档编号或 ID 解析为 OData ID。"""
        if "/" in number_or_id:
            return number_or_id
        r = self._client.get(
            f"{self._v6()}/DocMgmt/Documents?$filter=Number eq '{number_or_id}'&$top=1&$select=ID",
            headers=self._build_headers(),
        )
        r.raise_for_status()
        items = r.json().get("value", [])
        if not items:
            raise ValueError(f"未找到文档 {number_or_id}")
        return items[0].get("ID", "")


    def list_event_subscriptions(self, limit: int = 20) -> list[dict[str, Any]]:
        """查询所有事件订阅。"""
        url = f"{self.base_url}/v1/EventMgmt/EventSubscriptions?$top={limit}"
        data = self._get(url)
        return data.get("value", [])

    def list_events(self, limit: int = 100) -> list[dict[str, Any]]:
        """查询可用事件类型。"""
        url = f"{self.base_url}/v1/EventMgmt/Events?$top={limit}"
        data = self._get(url)
        return data.get("value", [])

    def create_entity_event_subscription(self, name: str, callback_url: str, event_name: str, entity_id: str = "") -> dict[str, Any]:
        """创建实体事件订阅。"""
        sub = {"Name": name, "CallbackURL": callback_url, "SubscribedEvent@odata.bind": f"{self.base_url}/v1/EventMgmt/Events('{event_name}')"}
        if entity_id:
            sub["SubscribedOnEntity@odata.bind"] = entity_id
        nonce = self._get_nonce()
        h = self._build_headers(nonce=nonce)
        h["Content-Type"] = "application/json"
        try:
            resp = self._client.post(f"{self.base_url}/v1/EventMgmt/EntityEventSubscriptions", json=sub, headers=h)
            resp.raise_for_status()
            result = resp.json(); self._nonce = None; return result
        except httpx.HTTPStatusError as e:
            logger.error("CreateEventSub failed [%d]: %s", e.response.status_code, e.response.text[:300]); self._nonce = None; raise

    def create_type_event_subscription(self, name: str, callback_url: str, event_name: str, entity_type: str = "wt.part.WTPart") -> dict[str, Any]:
        """创建类型事件订阅。"""
        sub = {"Name": name, "CallbackURL": callback_url, "SubscribedEvent@odata.bind": f"{self.base_url}/v1/EventMgmt/Events('{event_name}')", "SubscribedOnEntityType": entity_type}
        nonce = self._get_nonce()
        h = self._build_headers(nonce=nonce)
        h["Content-Type"] = "application/json"
        try:
            resp = self._client.post(f"{self.base_url}/v1/EventMgmt/EntityTypeInContainerEventSubscriptions", json=sub, headers=h)
            resp.raise_for_status()
            result = resp.json(); self._nonce = None; return result
        except httpx.HTTPStatusError as e:
            logger.error("CreateTypeEventSub failed [%d]: %s", e.response.status_code, e.response.text[:300]); self._nonce = None; raise

    def delete_event_subscription(self, subscription_id: str) -> dict[str, Any]:
        """删除事件订阅。"""
        nonce = self._get_nonce()
        h = self._build_headers(nonce=nonce)
        try:
            resp = self._client.delete(f"{self.base_url}/v1/EventMgmt/EventSubscriptions('{subscription_id}')", headers=h)
            resp.raise_for_status(); self._nonce = None; return {"success": True}
        except httpx.HTTPStatusError as e:
            logger.error("DeleteEventSub failed [%d]: %s", e.response.status_code, e.response.text[:300]); self._nonce = None; raise


    def update_common_properties(self, part_number: str, updates: dict) -> dict:
        p = self.query_part_by_number(part_number)
        if not p: raise ValueError(f"未找到物料 {part_number}")
        n = self._get_nonce(); h = self._build_headers(nonce=n); h["Content-Type"] = "application/json"
        body = {"Updates": {"ID": p.get("ID","")}}; body["Updates"].update(updates)
        try:
            r = self._client.post(f"{self._v3()}/Parts('{p.get('ID','')}')/PTC.ProdMgmt.UpdateCommonProperties", json=body, headers=h)
            r.raise_for_status(); x = r.json(); self._nonce = None; return x
        except httpx.HTTPStatusError as e: logger.error("UpdateCommonProps failed"); self._nonce = None; raise

    def get_parts_list(self, part_number: str) -> list:
        p = self.query_part_by_number(part_number)
        if not p: raise ValueError(f"未找到物料 {part_number}")
        d = self._get(f"{self._v3()}/Parts('{p.get('ID','')}')/PTC.ProdMgmt.GetPartsList")
        return [{"number":i.get("Part",{}).get("Number",""),"name":i.get("Part",{}).get("Name",""),"qty":i.get("Quantity",0)} for i in d.get("value",[])]

    def get_part_structure(self, part_number: str) -> list:
        p = self.query_part_by_number(part_number)
        if not p: raise ValueError(f"未找到物料 {part_number}")
        d = self._get(f"{self._v3()}/Parts('{p.get('ID','')}')/PTC.ProdMgmt.GetPartStructure")
        return d.get("value", [])

    def get_workitem_reassign_user_list(self, workitem_id: str) -> list:
        d = self._get(f"{self.base_url}/v1/Workflow/GetWorkItemReassignUserList(WorkItems=[{workitem_id}])")
        return d.get("value", [])


    def edit_part_security_labels(self, part_number: str, labels: dict[str, Any]) -> dict[str, Any]:
        """编辑物料安全标签。"""
        p = self.query_part_by_number(part_number)
        if not p: raise ValueError(f"未找到物料 {part_number}")
        nonce = self._get_nonce()
        h = self._build_headers(nonce=nonce)
        h["Content-Type"] = "application/json"
        body = {"Parts": [{"ID": p.get("ID","")}], "SecurityLabels": labels}
        try:
            r = self._client.post(f"{self._v3()}/EditPartsSecurityLabels", json=body, headers=h)
            r.raise_for_status(); x = r.json(); self._nonce = None; return x
        except httpx.HTTPStatusError as e: logger.error("EditSecurityLabels failed"); self._nonce = None; raise

    def set_preference(self, pref_name: str, pref_value: str) -> dict[str, Any]:
        """通过 SSH 设置 Windchill 首选项。"""
        h, p, u, pw = self._ssh_params()
        cmd = f'cmd /c --% "D:\\ptc\\Windchill_12.1\\Windchill\\bin\\windchill.exe setprop {pref_name}={pref_value}"'
        import subprocess
        r = subprocess.run(["sshpass","-p",pw,"ssh","-p",p,f"{u}@{h}",cmd], capture_output=True, timeout=30)
        out = r.stdout.decode('gbk', errors='replace')
        return {"output": out.strip(), "success": r.returncode == 0}

    def close(self):
        """关闭 HTTP 会话。"""
        self._client.close()

    # ── 内部方法 ────────────────────────────────────────────

    def _get_nonce(self) -> str:
        """获取或刷新 CSRF Nonce Token。"""
        if self._nonce:
            return self._nonce

        url = f"{self.base_url}/PTC/GetCSRFToken()"
        data = self._get(url)
        self._nonce = data.get("NonceValue", "")
        return self._nonce or ""

    def _get(self, url: str) -> dict[str, Any]:
        """执行 GET 请求并返回 JSON。"""
        headers = self._build_headers()
        try:
            resp = self._client.get(url, headers=headers)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Windchill GET failed [%d]: %s", e.response.status_code, url)
            logger.debug("Response: %s", e.response.text[:300])
            raise
        except httpx.RequestError as e:
            logger.error("Windchill GET request error: %s", e)
            raise

    def _run_action(
        self, action_path: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        """执行 OData Action（POST）并返回 JSON。"""
        nonce = self._get_nonce()
        headers = self._build_headers(nonce=nonce)
        headers["Content-Type"] = "application/json"

        url = f"{self.base_url}/{action_path.lstrip('/')}"
        try:
            resp = self._client.post(url, json=body, headers=headers)
            resp.raise_for_status()
            result = resp.json()
            # 刷新 nonce（每次 Action 后重新获取）
            self._nonce = None
            return result
        except httpx.HTTPStatusError as e:
            logger.error(
                "Windchill Action failed [%d]: %s",
                e.response.status_code,
                action_path,
            )
            logger.debug("Request: %s", json.dumps(body, ensure_ascii=False)[:500])
            logger.debug("Response: %s", e.response.text[:500])
            raise

    def _build_headers(self, nonce: str = "") -> dict[str, str]:
        """构建请求头。"""
        headers = {
            "Authorization": self._auth_header_value,
            "Accept": "application/json",
        }
        if nonce:
            headers["CSRF_NONCE"] = nonce
        if self.context:
            headers["PTC-Applied-Container-Context"] = self.context
        return headers

    def _v3(self) -> str:
        return f"{self.base_url}/v3/ProdMgmt"

    def _v4(self) -> str:
        return f"{self.base_url}/v4"

    def _v6(self) -> str:
        return f"{self.base_url}/v6"


def create_client_from_settings() -> WindchillODataClient:
    """从 app.config.settings 创建客户端。"""
    from app.config import settings

    host = getattr(settings, "windchill_host", "61.169.97.58")
    port = getattr(settings, "windchill_http_port", "7380")
    user = getattr(settings, "windchill_odata_user", "wcadmin")
    pwd = getattr(settings, "windchill_odata_password", "wcadmin")

    base_url = f"http://{host}:{port}/Windchill/servlet/odata"
    return WindchillODataClient(
        base_url=base_url,
        username=user,
        password=pwd,
        context="Default",
    )
