"""Windchill REST API 客户端。

通过 Windchill REST Services 读取图纸和 BOM 数据。
API 参考: https://www.ptc.com/en/support/article/CS268783
"""

import logging
from typing import Any, Optional

import httpx

from app.windchill.config import WindchillConfig

logger = logging.getLogger(__name__)


class WindchillClient:
    """Windchill REST API 客户端。

    用法:
        config = load_config()
        client = WindchillClient(config)
        drawings = client.query_cad_documents(folder="/Default/Engineering/Drawings")
    """

    def __init__(self, config: WindchillConfig):
        self.config = config
        self._base = f"{config.connection.url}/servlet/rest" if config.connection.url else ""
        self._client = httpx.Client(
            auth=(config.connection.username, config.connection.password)
            if config.connection.auth_type == "basic"
            else None,
            timeout=config.connection.timeout,
            verify=config.connection.verify_ssl,
        )

    # ── CAD Documents ────────────────────────────────────────────

    def query_cad_documents(
        self,
        folder: str = "",
        search: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """查询 CAD 文档列表。

        Args:
            folder: Windchill 文件夹路径，如 /Default/Engineering/Drawings
            search:  搜索关键字（匹配名称）
            limit:   最大返回条数

        Returns:
            CAD 文档列表，每项含 id/type/fields 等字段。
        """
        url = f"{self._base}/caddocuments"
        params = {}
        if search:
            params["q"] = search
        if limit:
            params["$limit"] = str(limit)

        data = self._get(url, params=params)
        return self._extract_collection(data)

    def get_cad_document(self, doc_id: str) -> Optional[dict[str, Any]]:
        """获取单个 CAD 文档详情。"""
        url = f"{self._base}/caddocuments/{doc_id}"
        data = self._get(url)
        return self._extract_single(data)

    # ── Parts ────────────────────────────────────────────────────

    def query_parts(
        self,
        search: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """查询零件/部件列表。"""
        url = f"{self._base}/parts"
        params = {}
        if search:
            params["q"] = search
        if limit:
            params["$limit"] = str(limit)
        data = self._get(url, params=params)
        return self._extract_collection(data)

    def get_part(self, part_id: str) -> Optional[dict[str, Any]]:
        """获取单个零件/部件详情。"""
        url = f"{self._base}/parts/{part_id}"
        data = self._get(url)
        return self._extract_single(data)

    def get_part_bom(
        self,
        part_id: str,
        bom_view: str = "设计",
    ) -> list[dict[str, Any]]:
        """获取零件/部件的 BOM 结构。

        Args:
            part_id:   Windchill Part 的内部 ID
            bom_view:  BOM 视图名称（如 "设计", "制造"）

        Returns:
            BOM 条目列表，每项含数量、子件信息等。
        """
        url = f"{self._base}/parts/{part_id}/partBOM"
        params = {}
        if bom_view:
            params["bomView"] = bom_view

        data = self._get(url, params=params)
        return self._extract_collection(data)

    # ── Folder / Container browsing ──────────────────────────────

    def query_by_folder(
        self,
        resource: str = "caddocuments",
        folder: str = "",
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """按文件夹查询指定类型的对象。

        Args:
            resource: 资源类型 (caddocuments, parts, wtparts, 等)
            folder:   Windchill 文件夹路径

        Returns:
            对象列表。
        """
        url = f"{self._base}/{resource.lstrip('/')}"
        params = {}
        if folder:
            params["folder"] = folder
        if limit:
            params["$limit"] = str(limit)
        data = self._get(url, params=params)
        return self._extract_collection(data)

    # ── 内部方法 ────────────────────────────────────────────────

    def _get(self, url: str, params: Optional[dict] = None) -> dict:
        """执行 GET 请求并返回 JSON 结果。"""
        try:
            resp = self._client.get(url, params=params)
            resp.raise_for_status()
            return resp.json()
        except httpx.HTTPStatusError as e:
            logger.error("Windchill HTTP %d: %s — %s", e.response.status_code, url, e.response.text[:200])
            raise
        except httpx.RequestError as e:
            logger.error("Windchill request failed: %s — %s", url, e)
            raise

    def _extract_collection(self, data: dict) -> list[dict]:
        """从 Windchill REST 响应中提取列表数据。

        Windchill 集合响应的典型结构:
        {"result": {"data": [...], "totalCount": N}}
        """
        result = data.get("result") or {}
        items = result.get("data") or []
        return list(items)

    def _extract_single(self, data: dict) -> Optional[dict]:
        """从 Windchill REST 响应中提取单个对象。

        单对象响应的典型结构:
        {"result": {"data": {...}}}
        """
        result = data.get("result") or {}
        item = result.get("data")
        return item if item else None

    def close(self):
        """关闭 HTTP 会话。"""
        self._client.close()
