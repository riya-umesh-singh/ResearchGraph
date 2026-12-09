import numpy as np
from fastapi import APIRouter, Depends
from sqlmodel import Session, select
from database import get_session
from models import Node, Edge, Event, PaperChunk
from agents.embedding_service import EMBEDDING_DIMENSIONS, ensure_embeddings

router = APIRouter()

# A pair of papers is suggested when their overall similarity is at least this.
# Raise it (for example 0.75) to get fewer, stronger suggestions.
MIN_SIMILARITY = 0.5


def unit_rows(vectors):
    matrix = np.array(vectors, dtype=float)
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    norms[norms == 0] = 1
    return matrix / norms


@router.post("/suggestions/generate")
def generate_suggestions(session: Session = Depends(get_session)):
    event = Event(
        agent_name="Link Suggester",
        task="Suggest links between papers",
        purpose="Compare the text of every pair of papers and propose links for you to accept or reject",
        status="running",
        progress=10,
    )
    session.add(event)
    session.commit()
    session.refresh(event)

    # Papers added while Google was busy may still lack embeddings. Try to fill them in.
    try:
        ensure_embeddings(session)
    except Exception:
        pass

    nodes = {n.id: n for n in session.exec(select(Node)).all()}
    chunks_by_paper = {}
    for chunk in session.exec(select(PaperChunk)).all():
        if chunk.node_id in nodes and chunk.embedding and len(chunk.embedding) == EMBEDDING_DIMENSIONS:
            chunks_by_paper.setdefault(chunk.node_id, []).append(chunk)

    # Never suggest a pair that already has a link, whatever its status.
    # That also means a link you rejected is not suggested again.
    linked_pairs = {frozenset((e.source_id, e.target_id)) for e in session.exec(select(Edge)).all()}

    paper_ids = sorted(chunks_by_paper, key=lambda pid: nodes[pid].created_at)
    created = []
    compared_pairs = 0
    skipped_existing = 0
    best_similarity = None

    for i in range(len(paper_ids)):
        for j in range(i + 1, len(paper_ids)):
            a_id, b_id = paper_ids[i], paper_ids[j]
            compared_pairs += 1

            a_chunks, b_chunks = chunks_by_paper[a_id], chunks_by_paper[b_id]
            a_vecs = unit_rows([c.embedding for c in a_chunks])
            b_vecs = unit_rows([c.embedding for c in b_chunks])

            # Overall similarity: compare the average meaning of each paper.
            a_mean, b_mean = a_vecs.mean(axis=0), b_vecs.mean(axis=0)
            denominator = np.linalg.norm(a_mean) * np.linalg.norm(b_mean)
            overall = float(np.dot(a_mean, b_mean) / denominator) if denominator else 0.0

            if best_similarity is None or overall > best_similarity:
                best_similarity = overall

            if frozenset((a_id, b_id)) in linked_pairs:
                skipped_existing += 1
                continue
            if overall < MIN_SIMILARITY:
                continue

            # Evidence: the two passages (one from each paper) that are closest in meaning.
            matrix = a_vecs @ b_vecs.T
            ai, bi = np.unravel_index(int(np.argmax(matrix)), matrix.shape)
            closest = float(matrix[ai, bi])
            a_page = a_chunks[ai].page_number
            b_page = b_chunks[bi].page_number

            edge = Edge(
                source_id=a_id,
                target_id=b_id,
                relation="related",
                status="suggested",
                confidence=round(overall, 4),
                reason=(
                    f"Overall text similarity {overall * 100:.1f}%. "
                    f"Closest passages: page {a_page} of \"{nodes[a_id].title}\" and "
                    f"page {b_page} of \"{nodes[b_id].title}\" ({closest * 100:.1f}% similar)."
                ),
                created_by="Link Suggester",
            )
            session.add(edge)
            created.append(edge)

    event.status = "done"
    event.progress = 100
    event.related_node_ids = paper_ids
    if len(paper_ids) < 2:
        event.evidence = "Fewer than two embedded papers, so there was nothing to compare yet."
    else:
        event.evidence = (
            f"Compared {compared_pairs} pair(s) of papers using their stored text embeddings. "
            f"Suggested {len(created)} new link(s); you decide whether to accept or reject each one."
        )
    session.add(event)
    session.commit()
    for edge in created:
        session.refresh(edge)
    session.refresh(event)

    return {
        "created": created,
        "compared_pairs": compared_pairs,
        "skipped_existing": skipped_existing,
        "best_similarity": round(best_similarity, 4) if best_similarity is not None else None,
        "event": event,
    }
