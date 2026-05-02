from fastembed import TextEmbedding

# jina-embeddings-v2-base-zh supports mixed Chinese-English content
# No query/passage prefixes needed (unlike E5 models)
MODEL_NAME = "jinaai/jina-embeddings-v2-base-zh"

_model = None


def _get_model() -> TextEmbedding:
    global _model
    if _model is None:
        _model = TextEmbedding(model_name=MODEL_NAME)
    return _model


def preload_model():
    """Preload the embedding model at startup."""
    _get_model()


def embed_query(text: str) -> list[float]:
    return list(_get_model().embed(text))[0].tolist()


def embed_passages(texts: list[str], batch_size: int = 20) -> list[list[float]]:
    """Embed document passages in batches."""
    results = []
    model = _get_model()
    for i in range(0, len(texts), batch_size):
        batch = texts[i : i + batch_size]
        results.extend(e.tolist() for e in model.embed(batch))
    return results
