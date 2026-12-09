
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select

from database import get_session
from models import Node, Edge, Event
from agents.llm import ask_llm
from agents.semantic_search import retrieve_relevant_chunks

router = APIRouter()


class QuestionInput(SQLModel):
    text: str


@router.post("/questions")
def ask_question(
    data: QuestionInput,
    session: Session = Depends(get_session)
):
    # Count existing nodes to position the question node.
    count = len(session.exec(select(Node)).all())

    # Create the question node.
    question = Node(
        type="question",
        title=data.text,
        x=300 * (count % 4),
        y=200 * (count // 4) + 400,
    )

    session.add(question)

    # Create an Agent Activity event.
    event = Event(
        agent_name="Question Agent",
        task=f"Answer: {data.text}",
        purpose="Answer using the most relevant passages retrieved from research papers",
        status="running",
        progress=10,
        related_node_ids=[question.id],
    )

    session.add(event)
    session.commit()
    session.refresh(question)
    session.refresh(event)

    try:
        # Retrieve the five most relevant paper passages.
        results = retrieve_relevant_chunks(
            question=data.text,
            session=session,
            top_k=5
        )

        if not results:
            raise ValueError("No relevant paper passages found")

        # Prepare passages with source titles and page numbers.
        source_text = "\n\n".join(
            f"[{i + 1}] Source: {item['source_title']}\n"
            f"Page: {item['page_number']}\n"
            f"Passage: {item['text']}"
            for i, item in enumerate(results)
        )

        # Generate an answer using only retrieved passages.
        prompt = (
            "You are an academic research assistant. "
            "Answer the question using ONLY the retrieved passages below. "
            "Cite supporting passages using their reference numbers, "
            "such as [1] or [2]. "
            "Do not invent information or citations. "
            "If the passages do not contain enough information, "
            "clearly state that. "
            "Keep the answer clear and under 5 sentences.\n\n"
            f"Retrieved passages:\n{source_text}\n\n"
            f"Question: {data.text}"
        )

        answer_text = ask_llm(prompt)

        # Store the retrieved passages as permanent citations.
        citations = [
            {
                "reference": index + 1,
                "source_node_id": item["node_id"],
                "source_title": item["source_title"],
                "page_number": item["page_number"],
                "chunk_index": item["chunk_index"],
                "similarity": item["similarity"],
                "text": item["text"],
            }
            for index, item in enumerate(results)
        ]

        # Create the answer node with its citations.
        answer = Node(
            type="answer",
            title="Answer: " + data.text[:60],
            summary=answer_text,
            citations=citations,
            x=question.x + 300,
            y=question.y,
        )

        session.add(answer)
        session.commit()
        session.refresh(answer)

        # Connect question to answer.
        session.add(
            Edge(
                source_id=question.id,
                target_id=answer.id,
                relation="question_to_answer",
                created_by="Question Agent"
            )
        )

        # Connect answer to the actual source papers.
        source_ids = list({
            item["node_id"] for item in results
        })

        for source_id in source_ids:
            session.add(
                Edge(
                    source_id=answer.id,
                    target_id=source_id,
                    relation="derived_from",
                    created_by="Question Agent"
                )
            )

        # Mark the event as completed.
        event.status = "done"
        event.progress = 100
        event.evidence = (
            f"Retrieved {len(results)} relevant passages from "
            f"{len(source_ids)} source paper(s)."
        )
        event.related_node_ids = [question.id, answer.id]

        session.add(event)
        session.commit()
        session.refresh(event)

        return {
            "question": question,
            "answer": answer,
            "event": event
        }

    except Exception as e:
        # Record failures in Agent Activity.
        event.status = "failed"
        event.progress = 100
        event.evidence = (
            f"The question-answering process failed: {e}"
        )

        session.add(event)
        session.commit()

        raise HTTPException(
            status_code=502,
            detail="The research question could not be answered"
        )
