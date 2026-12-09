from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from database import get_session
from models import Node, Edge, Event, Run
from agents.llm import ask_llm

router = APIRouter()

@router.post("/nodes/{node_id}/compare")
def compare_runs(node_id: str, session: Session = Depends(get_session)):
    experiment = session.get(Node, node_id)
    if not experiment or experiment.type != "experiment":
        raise HTTPException(status_code=404, detail="Experiment node not found")

    runs = session.exec(select(Run).where(Run.experiment_node_id == node_id)).all()
    finished = sorted((r for r in runs if r.status == "success"), key=lambda r: r.created_at)
    if len(finished) < 2:
        raise HTTPException(status_code=400, detail="Need at least 2 finished runs to compare")

    before, after = finished[0], finished[-1]

    # Real differences, calculated by code (not by the AI)
    keys = set(before.config) | set(after.config)
    config_changes = {
        k: (before.config.get(k, "default"), after.config.get(k, "default"))
        for k in keys
        if before.config.get(k) != after.config.get(k)
    }
    metric_changes = {
        m: (before.metrics[m], after.metrics[m], round(after.metrics[m] - before.metrics[m], 4))
        for m in before.metrics
        if m in after.metrics
    }

    facts = "Settings that changed (before -> after):\n"
    facts += "\n".join(f"- {k}: {a} -> {b}" for k, (a, b) in config_changes.items()) or "- none"
    facts += "\n\nResults (before -> after, difference):\n"
    facts += "\n".join(f"- {m}: {a} -> {b} (difference {d})" for m, (a, b, d) in metric_changes.items())

    event = Event(
        agent_name="Result Comparer",
        task="Compare the first and latest successful runs",
        purpose="Explain how the changed setting affected the results",
        status="running",
        progress=20,
        related_node_ids=[node_id],
    )
    session.add(event)
    session.commit()
    session.refresh(event)

    prompt = (
        "You are a careful research assistant. Below are the exact numbers from two runs "
        "of the same small neural-network experiment (handwritten digits, scikit-learn). "
        "Write 3 short sentences in simple English: what changed, how the results changed, "
        "and a likely reason. Use only the numbers given. Clearly say the reason is a likely "
        "explanation, not something proven by these two runs.\n\n" + facts
    )

    try:
        explanation = ask_llm(prompt)
    except Exception as e:
        event.status = "failed"
        event.progress = 100
        event.evidence = f"The AI call failed: {e}"
        session.add(event)
        session.commit()
        raise HTTPException(status_code=502, detail="The AI call failed")

    note = Node(
        type="note",
        title="Comparison: " + ", ".join(f"{k} {a} -> {b}" for k, (a, b) in config_changes.items()),
        summary=facts + "\n\nExplanation:\n" + explanation,
        x=experiment.x,
        y=experiment.y + 250,
    )
    session.add(note)
    session.commit()
    session.refresh(note)

    session.add(Edge(source_id=note.id, target_id=experiment.id,
                     relation="related", created_by="Result Comparer"))
    event.status = "done"
    event.progress = 100
    event.evidence = "Differences were calculated from the saved runs. The explanation is the AI's likely reasoning, not proof."
    event.related_node_ids = [node_id, note.id]
    session.add(event)
    session.commit()
    session.refresh(event)
    session.refresh(note)
    return {"note": note, "event": event, "metric_changes": metric_changes, "config_changes": config_changes}