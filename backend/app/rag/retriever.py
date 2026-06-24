from abc import ABC, abstractmethod
from typing import Any

import jieba
from rank_bm25 import BM25Okapi

from app.db.models import SessionLocal
from app.db.vector_store import VectorStore
from app.rag.embedding import embed_query
from sqlalchemy import text


class Retriever(ABC):
    """Abstract retriever interface."""

    @abstractmethod
    def retrieve(self, query: str, k: int = 5) -> list[dict[str, Any]]:
        pass


class VectorRetriever(Retriever):
    """Pure vector similarity retriever (kept for backward compatibility)."""

    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5,
                 user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        query_embedding = embed_query(query)
        return self.store.similarity_search(query_embedding, k=k, user_id=user_id, user_role=user_role)


# ---------------------------------------------------------------------------
# BM25 corpus cache (module-level, invalidated when chunk count changes)
# ---------------------------------------------------------------------------
_bm25_cache: tuple[int, BM25Okapi, list[dict]] | None = None


def _ensure_bm25() -> tuple[BM25Okapi, list[dict]]:
    """Return (bm25_index, chunks_list), rebuilding if chunk count changed."""
    global _bm25_cache
    store = VectorStore()
    total = store.count_chunks()

    if _bm25_cache is not None and _bm25_cache[0] == total:
        return _bm25_cache[1], _bm25_cache[2]

    chunks = store.get_all_chunks()
    if not chunks:
        _bm25_cache = (0, None, [])
        return None, chunks
    tokenized_corpus = [list(jieba.cut(c["content"])) for c in chunks]
    index = BM25Okapi(tokenized_corpus)
    _bm25_cache = (total, index, chunks)
    return index, chunks


# ---------------------------------------------------------------------------
# Hybrid Retriever (Vector + BM25 with RRF fusion)
# ---------------------------------------------------------------------------
class HybridRetriever(Retriever):
    """Hybrid retriever combining vector similarity and BM25 keyword search."""

    RRF_CONSTANT = 60

    def __init__(self):
        self.store = VectorStore()

    def retrieve(self, query: str, k: int = 5,
                 user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        # Step 1: vector search (permission-filtered inside similarity_search)
        query_embedding = embed_query(query)
        vector_results = self.store.similarity_search(
            query_embedding, k=k * 2, user_id=user_id, user_role=user_role,
        )

        # Step 2: BM25 search (post-filtered by permissions)
        bm25_results = self._bm25_search(query, k=k * 2, user_id=user_id, user_role=user_role)

        # Step 3: RRF fusion
        return self._rrf_merge(vector_results, bm25_results, k=k)

    def _bm25_search(self, query: str, k: int = 10,
                     user_id: str | None = None, user_role: str | None = None) -> list[dict[str, Any]]:
        index, chunks = _ensure_bm25()
        if index is None or not chunks:
            return []

        # Resolve allowed document IDs for non-admin users
        allowed_ids: set[str] | None = None
        if user_role and user_role != "admin" and user_id:
            allowed_ids = self._resolve_allowed_document_ids(user_id)

        query_tokens = list(jieba.cut(query))
        scores = index.get_scores(query_tokens)

        scored = []
        for i, bm25_score in enumerate(scores):
            if bm25_score <= 0:
                continue
            if allowed_ids is not None and chunks[i]["document_id"] not in allowed_ids:
                continue
            scored.append((i, bm25_score))

        scored.sort(key=lambda x: x[1], reverse=True)

        results = []
        for idx, bm25_score in scored[:k]:
            chunk = chunks[idx]
            results.append({
                "id": chunk["id"],
                "document_id": chunk["document_id"],
                "content": chunk["content"],
                "metadata": chunk["metadata"],
                "bm25_score": round(float(bm25_score), 4),
            })
        return results

    def _resolve_allowed_document_ids(self, user_id: str) -> set[str]:
        """Return document IDs visible to this non-admin user."""
        session = SessionLocal()
        try:
            rows = session.execute(
                text("""
                    SELECT d.id FROM documents d WHERE d.permission = 'public'
                    UNION
                    SELECT dg.document_id FROM document_group dg
                    WHERE dg.group_id IN (
                        SELECT ug.group_id FROM user_group ug WHERE ug.user_id = :uid
                    )
                """),
                {"uid": user_id},
            ).fetchall()
            return {str(row[0]) for row in rows}
        finally:
            session.close()

    def _rrf_merge(self, vector_results: list[dict[str, Any]],
                   bm25_results: list[dict[str, Any]], k: int = 5) -> list[dict[str, Any]]:
        """Merge two ranked lists using Reciprocal Rank Fusion."""
        combined: dict[str, dict] = {}

        for rank, doc in enumerate(vector_results):
            doc_id = doc["id"]
            combined[doc_id] = {
                "rrf": 1.0 / (self.RRF_CONSTANT + rank + 1),
                "content": doc["content"],
                "metadata": doc.get("metadata", {}),
            }

        for rank, doc in enumerate(bm25_results):
            doc_id = doc["id"]
            if doc_id in combined:
                combined[doc_id]["rrf"] += 1.0 / (self.RRF_CONSTANT + rank + 1)
            else:
                combined[doc_id] = {
                    "rrf": 1.0 / (self.RRF_CONSTANT + rank + 1),
                    "content": doc["content"],
                    "metadata": doc.get("metadata", {}),
                }

        sorted_ids = sorted(combined, key=lambda x: combined[x]["rrf"], reverse=True)

        return [
            {
                "id": doc_id,
                "content": combined[doc_id]["content"],
                "metadata": combined[doc_id]["metadata"],
                "score": round(combined[doc_id]["rrf"], 4),
            }
            for doc_id in sorted_ids[:k]
        ]


# ── 同义词映射（中英文技术术语扩展） ──────────────
_SYNONYM_MAP: dict[str, list[str]] = {
    # 零件/部件
    "零件": ["部件", "物料", "part", "Part", "元件", "组件"],
    "部件": ["零件", "物料", "part", "Part", "组件"],
    "物料": ["零件", "部件", "材料", "part"],
    # BOM
    "bom": ["物料清单", "零件表", "结构", "Bom", "BOM"],
    "物料清单": ["bom", "零件表", "BOM"],
    # 图纸
    "图纸": ["图", "drawing", "工程图", "cad"],
    "图号": ["图纸编号", "drawing_number", "代号", "零件号"],
    "零件号": ["图号", "物料编号", "零件编号", "代号", "part number", "number"],
    # 变更
    "变更": ["ecr", "eco", "ecn", "change", "工程变更", "改版"],
    "变更单": ["cr", "co", "cn", "ecr", "eco"],
    # 审批
    "审批": ["审核", "批准", "approve", "approval", "review"],
    "批准": ["审批", "同意", "approve"],
    # 文档
    "文档": ["文件", "document", "doc", "资料"],
    "文件": ["文档", "document"],
    # 查询
    "查找": ["搜索", "查询", "找", "search", "query", "find", "list"],
    "搜索": ["查找", "查询", "search"],
    "查询": ["查找", "搜索", "query"],
    # 生命周期
    "发布": ["发布", "release", "released", "已发布"],
    "废止": ["作废", "废", "obsolete", "废弃"],
    "在制": ["inwork", "工作中", "起草"],
    # 状态
    "状态": ["status", "state", "阶段", "生命周期"],
    # 数量
    "多少个": ["多少", "几个", "列表", "所有", "列出", "全部"],
    "有哪些": ["有哪些", "列出", "清单", "列表"],
}

# ── 常见拼写错误修正（目前是精确替换，可扩展为编辑距离） ──
_COMMON_TYPOS: dict[str, str] = {
    "parp": "part",
    "pars": "parts",
    "partss": "parts",
    "docment": "document",
    "documetn": "document",
    "documnts": "documents",
    "bom": "bom",
    "bomm": "bom",
    "windchill": "windchill",
    "windchil": "windchill",
    "windchilll": "windchill",
    "approv": "approve",
    "rejet": "reject",
    "rejct": "reject",
    "querying": "query",
    "qurey": "query",
    "serach": "search",
    "searc": "search",
    "seachr": "search",
    "qty": "quantity",
    "quntity": "quantity",
    "qunatity": "quantity",
}


def _apply_synonym_expansion(question: str) -> str:
    """对用户问题应用同义词扩展，生成更丰富的查询表达。

    策略：对每个中文问句中的关键词，在尾部追加英文/中文同义词，
    使 BM25 和向量检索都能命中不同表述。
    """
    import re

    expanded = question
    tokens = set(jieba.lcut(question.lower()))

    found_synonyms: list[str] = []
    for token in tokens:
        if token in _SYNONYM_MAP:
            for syn in _SYNONYM_MAP[token]:
                if syn not in question and syn not in found_synonyms:
                    found_synonyms.append(syn)

    # 英文同义词偏向尾部追加，中文直接嵌入
    if found_synonyms:
        en_syns = [s for s in found_synonyms if s.isascii() and not s.isdigit()]
        cn_syns = [s for s in found_synonyms if not s.isascii()]
        if en_syns:
            expanded = f"{expanded} {' '.join(en_syns[:5])}"
        if cn_syns:
            expanded = f"{expanded} {' '.join(cn_syns[:5])}"

    return expanded


def _correct_typos(question: str) -> str:
    """修正常见拼写错误（只针对英文 token）。"""
    import re
    tokens = re.findall(r'\b[a-zA-Z]+\b', question)
    fixed = question
    for token in tokens:
        lower = token.lower()
        if lower in _COMMON_TYPOS and _COMMON_TYPOS[lower] != lower:
            # 保留原大小写风格
            replacement = _COMMON_TYPOS[lower]
            if token[0].isupper():
                replacement = replacement.capitalize()
            fixed = fixed.replace(token, replacement, 1)
    return fixed


def rewrite_query(question: str, history: list[dict] | None = None) -> str:
    """重写用户查询以提升检索召回率。

    策略：
    1. 多轮对话：将历史上下文拼入当前问题（简单拼接，保留原始语义）
    2. 同义词扩展：中文关键词 → 中英文同义词追加
    3. 拼写修正：常见英文 typos 自动纠正

    Args:
        question: 用户当前问题
        history: 可选的历史消息列表 [{"role": ..., "content": ...}, ...]

    Returns:
        重写后的查询字符串。
    """

    # Step 1: 修正拼写
    question = _correct_typos(question)

    # Step 2: 多轮上下文拼接
    if history:
        # 取最近 1 轮用户问题作为上下文
        recent_questions = []
        for msg in reversed(history):
            if msg.get("role") == "user":
                recent_questions.append(msg.get("content", ""))
            if len(recent_questions) >= 1:
                break
        if recent_questions:
            # 如果当前问题太短（<4字），用前一轮的问题补充
            if len(question.strip()) < 4:
                question = f"{recent_questions[0]} {question}"

    # Step 3: 同义词扩展
    question = _apply_synonym_expansion(question)

    return question
