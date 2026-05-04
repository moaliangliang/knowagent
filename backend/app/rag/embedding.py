import hashlib

import redis as redis_client
from fastembed import TextEmbedding

from app.config import settings

# Use the configured embedding model from settings (default: BAAI/bge-small-en-v1.5)
# bge-small-en-v1.5 is fast and lightweight (~33MB), good for English content
MODEL_NAME = settings.embedding_model

_model = None

# Redis embedding cache (TTL 1 hour, to balance freshness vs speed)
_redis = None
_EMBEDDING_CACHE_TTL = 3600


def _get_cache() -> redis_client.Redis | None:
    global _redis
    if _redis is None:
        try:
            _redis = redis_client.from_url(settings.redis_url, socket_timeout=2)
            _redis.ping()
        except Exception:
            _redis = None
    return _redis


def _cache_key(text: str) -> str:
    return f"embed:{hashlib.md5(text.encode()).hexdigest()}"


def _get_model() -> TextEmbedding:
    global _model
    if _model is None:
        _model = TextEmbedding(model_name=MODEL_NAME)
    return _model


def preload_model():
    """Preload the embedding model at startup."""
    _get_model()


def embed_query(text: str) -> list[float]:
    # Try cache first
    r = _get_cache()
    if r:
        key = _cache_key(text)
        cached = r.get(key)
        if cached:
            import json
            return json.loads(cached)

    vector = list(_get_model().embed(text))[0].tolist()

    # Store in cache
    if r:
        try:
            import json
            key = _cache_key(text)
            r.setex(key, _EMBEDDING_CACHE_TTL, json.dumps(vector))
        except Exception:
            pass

    return vector


def embed_passages(texts: list[str], batch_size: int = 20) -> list[list[float]]:
    """Embed document passages in batches."""
    results = []
    model = _get_model()
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        results.extend(e.tolist() for e in model.embed(batch))
    return results
