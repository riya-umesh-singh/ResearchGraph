import time
from sqlmodel import Session, select
from google.genai import types

from models import PaperChunk
from agents.llm import client

EMBEDDING_MODEL = "gemini-embedding-001"
EMBEDDING_DIMENSIONS = 768
BATCH_SIZE = 10


def embed_batch(texts, task_type="RETRIEVAL_DOCUMENT"):
    """Embed text with Gemini. Retries a few times when Google is busy."""
    wait = 2
    for attempt in range(4):
        try:
            return client.models.embed_content(
                model=EMBEDDING_MODEL,
                contents=texts,
                config=types.EmbedContentConfig(
                    task_type=task_type,
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )
        except Exception as e:
            busy = "503" in str(e) or "UNAVAILABLE" in str(e) or "429" in str(e)
            if busy and attempt < 3:
                time.sleep(wait)
                wait *= 2
                continue
            raise


def generate_paper_embeddings(node_id: str, session: Session):
    chunks = session.exec(
        select(PaperChunk)
        .where(PaperChunk.node_id == node_id)
        .order_by(PaperChunk.chunk_index)
    ).all()

    if not chunks:
        raise ValueError("No paper chunks found")

    pending_chunks = [chunk for chunk in chunks if not chunk.embedding]

    if not pending_chunks:
        return {
            "total_chunks": len(chunks),
            "generated": 0,
            "message": "All chunks already have embeddings"
        }

    generated = 0

    for start in range(0, len(pending_chunks), BATCH_SIZE):
        batch = pending_chunks[start:start + BATCH_SIZE]
        texts = [chunk.text for chunk in batch]

        response = embed_batch(texts, "RETRIEVAL_DOCUMENT")

        if not response.embeddings or len(response.embeddings) != len(batch):
            raise RuntimeError("Embedding count does not match chunk count")

        for chunk, result in zip(batch, response.embeddings):
            vector = result.values

            if not vector or len(vector) != EMBEDDING_DIMENSIONS:
                raise RuntimeError("Unexpected embedding dimensions")

            chunk.embedding = list(vector)
            session.add(chunk)

        session.commit()
        generated += len(batch)

        print(f"Generated embeddings: {generated}/{len(pending_chunks)}")

        if start + BATCH_SIZE < len(pending_chunks):
            time.sleep(1)

    return {
        "total_chunks": len(chunks),
        "generated": generated,
        "message": "Paper embeddings generated successfully"
    }


def ensure_embeddings(session: Session):
    """Embed every paper chunk that does not have an embedding yet.

    Safe to call any time: papers that are already embedded are skipped.
    """
    all_chunks = session.exec(select(PaperChunk)).all()
    node_ids = sorted({chunk.node_id for chunk in all_chunks if not chunk.embedding})

    generated = 0
    for node_id in node_ids:
        generated += generate_paper_embeddings(node_id, session)["generated"]

    return generated
