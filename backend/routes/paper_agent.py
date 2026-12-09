from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from database import get_session
from models import Node, Event
from agents.llm import ask_llm

router = APIRouter()

@router.post("/nodes/{node_id}/summarize")
def summarize_node(node_id: str, session: Session = Depends(get_session)):
    node = session.get(Node, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")

    event = Event(
        agent_name="Paper Agent",
        task=f"Summarize: {node.title}",
        purpose="Give the researcher a short plain-language summary",
        status="running",
        progress=10,
        related_node_ids=[node.id],
    )
    session.add(event)
    session.commit()
    session.refresh(event)

    prompt = (
        "You are a research assistant. Using ONLY the title and abstract below, "
        "write a summary in 3 short sentences in simple English. "
        "Do not add facts that are not in the text.\n\n"
        f"Title: {node.title}\n\nAbstract: {node.summary or ''}"
    )

    try:
        text = ask_llm(prompt)
    except Exception as e:
        event.status = "failed"
        event.progress = 100
        event.evidence = f"The AI call failed: {e}"
        session.add(event)
        session.commit()
        raise HTTPException(status_code=502, detail="The AI call failed")

    node.summary = text
    event.status = "done"
    event.progress = 100
    event.evidence = "Summary written using only the title and abstract saved on this node."
    session.add(node)
    session.add(event)
    session.commit()
    session.refresh(node)
    session.refresh(event)
    return {"node": node, "event": event}

@router.get("/events")
def list_events(session: Session = Depends(get_session)):
    return session.exec(select(Event)).all()