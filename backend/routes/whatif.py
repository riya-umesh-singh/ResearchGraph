from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select
from database import get_session
from models import Node, Event, Run

router = APIRouter()

class WhatIfInput(SQLModel):
    changes: dict

def describe(config: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in config.items()) or "default settings"

@router.post("/nodes/{node_id}/whatif")
def what_if(node_id: str, data: WhatIfInput, session: Session = Depends(get_session)):
    experiment = session.get(Node, node_id)
    if not experiment or experiment.type != "experiment":
        raise HTTPException(status_code=404, detail="Experiment node not found")
    if not data.changes:
        raise HTTPException(status_code=400, detail="Tell me what to change, for example learning_rate")

    runs = session.exec(select(Run).where(Run.experiment_node_id == node_id)).all()
    if any(r.status == "queued" for r in runs):
        raise HTTPException(status_code=400, detail="Another run is still waiting for approval")
    finished = [r for r in runs if r.status == "success"]
    if not finished:
        raise HTTPException(status_code=400, detail="Run the experiment once before asking what-if")

    last = max(finished, key=lambda r: r.created_at)
    new_config = {**last.config, **data.changes}

    run = Run(experiment_node_id=node_id, config=new_config)
    session.add(run)

    event = Event(
        agent_name="Experiment Agent",
        task="What-if: re-run the experiment with a changed setting",
        purpose=f"See how changing {describe(data.changes)} affects the result",
        status="awaiting_approval",
        progress=0,
        proposed_action=f"Re-run with {describe(new_config)} (changed: {describe(data.changes)})",
        evidence="Waiting for your approval. No code has been run yet.",
        related_node_ids=[node_id],
    )
    session.add(event)
    session.commit()
    session.refresh(run)
    session.refresh(event)
    return {"event": event, "run": run}