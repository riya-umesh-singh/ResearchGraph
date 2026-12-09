import numpy as np
from sqlmodel import Session, select

from models import PaperChunk, Node
from agents.embedding_service import (
    EMBEDDING_DIMENSIONS,
    embed_batch,
    ensure_embeddings,
)


def retrieve_relevant_chunks(
    question: str,
    session: Session,
    top_k: int = 5
):
    # Make sure every stored paper chunk has an embedding (skips finished ones).
    ensure_embeddings(session)

    # Convert the research question into an embedding.
    response = embed_batch(question, "RETRIEVAL_QUERY")

    if not response.embeddings:
        raise RuntimeError("Could not generate question embedding")

    query_vector = np.array(
        response.embeddings[0].values,
        dtype=float
    )

    # Load stored paper chunks that have embeddings.
    all_chunks = session.exec(select(PaperChunk)).all()
    chunks = [
        chunk for chunk in all_chunks
        if chunk.embedding and len(chunk.embedding) == EMBEDDING_DIMENSIONS
    ]

    if not chunks:
        raise ValueError("No embedded paper chunks found")

    # Calculate cosine similarity.
    scored_chunks = []

    for chunk in chunks:
        chunk_vector = np.array(chunk.embedding, dtype=float)

        denominator = (
            np.linalg.norm(query_vector) *
            np.linalg.norm(chunk_vector)
        )

        if denominator == 0:
            continue

        similarity = float(
            np.dot(query_vector, chunk_vector) / denominator
        )

        scored_chunks.append((similarity, chunk))

    # Select the most relevant passages.
    scored_chunks.sort(key=lambda item: item[0], reverse=True)
    top_chunks = scored_chunks[:top_k]

    # Retrieve paper titles for the selected chunks.
    node_ids = list({chunk.node_id for _, chunk in top_chunks})

    nodes = session.exec(
        select(Node).where(Node.id.in_(node_ids))
    ).all()

    node_titles = {node.id: node.title for node in nodes}

    return [
        {
            "node_id": chunk.node_id,
            "source_title": node_titles.get(chunk.node_id, "Unknown source"),
            "page_number": chunk.page_number,
            "chunk_index": chunk.chunk_index,
            "text": chunk.text,
            "similarity": round(score, 4),
        }
        for score, chunk in top_chunks
    ]
