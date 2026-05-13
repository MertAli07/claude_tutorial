"""FastAPI Docs Copilot — retrieval stage.

Embeds a question with the same model used at ingest time, queries the
persistent Chroma collection for the top-k nearest chunks, and applies the
confidence-distance gate that decides whether to bother the LLM.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import chromadb

from src import ingest

logger = logging.getLogger(__name__)


CONFIDENCE_DISTANCE_THRESHOLD: float = 0.6
DEFAULT_K: int = 4


class RetrieveError(Exception):
    """Base class for retrieval failures."""


class CollectionMissingError(RetrieveError):
    """The expected Chroma collection does not exist yet."""


@dataclass(frozen=True)
class RetrievedChunk:
    id: str
    text: str
    url: str
    title: str
    heading: str
    distance: float


@dataclass(frozen=True)
class RetrievalResult:
    chunks: list[RetrievedChunk]
    top_distance: float | None
    confident: bool


def get_collection() -> chromadb.api.models.Collection.Collection:
    """Open the persistent Chroma collection populated by ingest.

    Raises CollectionMissingError with an actionable message if the
    collection isn't there — the user just needs to run ingest.
    """
    client = chromadb.PersistentClient(path=ingest.CHROMA_PATH)
    existing = {c.name for c in client.list_collections()}
    if ingest.COLLECTION_NAME not in existing:
        raise CollectionMissingError(
            f"collection '{ingest.COLLECTION_NAME}' not found at '{ingest.CHROMA_PATH}' "
            f"— run `python -m src.cli ingest` first"
        )
    return client.get_collection(ingest.COLLECTION_NAME)


def retrieve(question: str, k: int = DEFAULT_K) -> RetrievalResult:
    """Embed `question`, query the collection, return top-k with a gate flag."""
    collection = get_collection()
    query_vector = ingest.embed([question])
    result = collection.query(query_embeddings=query_vector, n_results=k)

    ids = result["ids"][0]
    docs = result["documents"][0]
    metas = result["metadatas"][0]
    dists = result["distances"][0]

    chunks: list[RetrievedChunk] = []
    for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
        chunks.append(
            RetrievedChunk(
                id=chunk_id,
                text=doc,
                url=str(meta.get("url", "")),
                title=str(meta.get("title", "")),
                heading=str(meta.get("heading", "")),
                distance=float(dist),
            )
        )

    top_distance = chunks[0].distance if chunks else None
    confident = top_distance is not None and top_distance < CONFIDENCE_DISTANCE_THRESHOLD

    logger.info(
        "retrieved %d chunks; top_distance=%s confident=%s",
        len(chunks),
        f"{top_distance:.3f}" if top_distance is not None else "n/a",
        confident,
    )

    return RetrievalResult(chunks=chunks, top_distance=top_distance, confident=confident)
