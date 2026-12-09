import json
import subprocess
import sys
from pathlib import Path
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select
from database import get_session
from models import Node, Edge, Event, Run

router = APIRouter()

SCRIPT = Path(__file__).resolve().parent.parent / "experiments" / "digits_experiment.py"
BACKEND_DIR = SCRIPT.parent.parent

class ExperimentInput(SQLModel):
    config: dict = {}
    paper_node_id: Optional[str] = None

class DecisionInput(SQLModel):
    decision: str
    note: Optional[str] = None

def describe(config: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in config.items()) or "default settings"

@router.post("/experiments")
def propose_experiment(data: ExperimentInput, session: Session = Depends(get_session)):
    count = len(session.exec(select(Node)).all())
    node = Node(
        type="experiment",
        title="Digits classifier experiment",
        summary="A small neural network that reads handwritten digits (scikit-learn digits dataset), trained on CPU.",
        x=300 * (count % 4),
        y=200 * (count // 4) + 800,
    )
    session.add(node)
    session.commit()
    session.refresh(node)

    if data.paper_node_id:
        session.add(Edge(source_id=node.id, target_id=data.paper_node_id,
                         relation="derived_from", created_by="Experiment Agent"))

    run = Run(experiment_node_id=node.id, config=data.config)
    session.add(run)

    event = Event(
        agent_name="Experiment Agent",
        task="Run the digits experiment",
        purpose="Train a small model and record its settings and results",
        status="awaiting_approval",
        progress=0,
        proposed_action=f"Run experiments/digits_experiment.py with {describe(data.config)}",
        evidence="Waiting for your approval. No code has been run yet.",
        related_node_ids=[node.id],
    )
    session.add(event)
    session.commit()
    session.refresh(run)
    session.refresh(event)
    return {"node": node, "event": event, "run": run}

@router.post("/events/{event_id}/decision")
def decide_event(event_id: str, data: DecisionInput, session: Session = Depends(get_session)):
    event = session.get(Event, event_id)
    if not event:
        raise HTTPException(status_code=404, detail="Event not found")
    if event.status != "awaiting_approval":
        raise HTTPException(status_code=400, detail="This event is not waiting for approval")
    if data.decision not in ("approve", "reject"):
        raise HTTPException(status_code=400, detail="Decision must be approve or reject for now")

    node_id = event.related_node_ids[0]
    run = session.exec(
        select(Run).where(Run.experiment_node_id == node_id, Run.status == "queued")
    ).first()
    if not run:
        raise HTTPException(status_code=404, detail="No queued run found")

    if data.decision == "reject":
        run.status = "rejected"
        event.status = "rejected"
        event.progress = 100
        event.evidence = "You rejected this action. Nothing was run."
        session.add(run)
        session.add(event)
        session.commit()
        session.refresh(event)
        session.refresh(run)
        return {"event": event, "run": run, "result": None}

    # Approved: really run the script
    experiment = session.get(Node, node_id)
    existing_results = len(session.exec(
        select(Edge).where(Edge.source_id == experiment.id, Edge.relation == "experiment_to_result")
    ).all())
    args = [sys.executable, str(SCRIPT)] + [f"{k}={json.dumps(v)}" for k, v in run.config.items()]

    error = None
    metrics = {}
    stdout = ""
    try:
        proc = subprocess.run(args, capture_output=True, text=True, timeout=120, cwd=str(BACKEND_DIR))
        stdout = proc.stdout
        if proc.returncode != 0:
            error = proc.stderr.strip()[-600:] or "The script failed with no message"
        else:
            lines = [l for l in proc.stdout.strip().splitlines() if l.strip()]
            metrics = json.loads(lines[-1])
    except subprocess.TimeoutExpired:
        error = "The experiment took longer than 120 seconds and was stopped"
    except Exception as e:
        error = f"Could not read the experiment result: {e}"

    run.stdout = stdout
    if error:
        run.status = "failed"
        run.error = error
        result = Node(
            type="failure",
            title=f"Failed run ({describe(run.config)})",
            summary=error,
            x=experiment.x + 300,
            y=experiment.y + 130 * existing_results,
        )
    else:
        run.status = "success"
        run.metrics = metrics
        result = Node(
            type="result",
            title=f"Result: test accuracy {metrics['test_accuracy']} ({describe(run.config)})",
            summary=(
                f"Settings: {describe(run.config)}\n"
                f"Test accuracy: {metrics['test_accuracy']}\n"
                f"Train accuracy: {metrics['train_accuracy']}\n"
                f"Training time: {metrics['train_seconds']} seconds"
            ),
            x=experiment.x + 300,
            y=experiment.y + 130 * existing_results,
        )
    session.add(run)
    session.add(result)
    session.commit()
    session.refresh(result)

    session.add(Edge(source_id=experiment.id, target_id=result.id,
                     relation="experiment_to_result", created_by="Experiment Agent"))

    event.status = "failed" if error else "done"
    event.progress = 100
    event.evidence = (f"The run failed: {error}" if error
                      else f"Ran with {describe(run.config)}. Test accuracy: {metrics['test_accuracy']}.")
    event.related_node_ids = [node_id, result.id]
    session.add(event)
    session.commit()
    session.refresh(event)
    session.refresh(run)
    session.refresh(result)
    return {"event": event, "run": run, "result": result}

@router.get("/nodes/{node_id}/runs")
def list_runs(node_id: str, session: Session = Depends(get_session)):
    return session.exec(select(Run).where(Run.experiment_node_id == node_id)).all()