import json
import re
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select
from database import get_session
from models import Node, Edge, Run

router = APIRouter()

SOURCE_TYPES = ("arxiv", "paper", "webpage", "github", "dataset")

def make_bib(sources):
    entries = []
    for i, n in enumerate(sources, start=1):
        fields = [f"  title = {{{n.title}}}"]
        match = re.search(r"arxiv\.org/abs/([^\s?#]+)", n.source_url or "")
        if match:
            fields.append(f"  eprint = {{{match.group(1)}}}")
            fields.append("  archivePrefix = {arXiv}")
        if n.source_url:
            fields.append(f"  url = {{{n.source_url}}}")
        entries.append(f"@misc{{ref{i},\n" + ",\n".join(fields) + "\n}")
    return "\n\n".join(entries)

def make_md(nodes, edges, runs):
    by_id = {n.id: n for n in nodes}
    sources = [n for n in nodes if n.type in SOURCE_TYPES]
    questions = [n for n in nodes if n.type == "question"]
    experiments = [n for n in nodes if n.type == "experiment"]
    notes = [n for n in nodes if n.type == "note"]

    out = ["# Research Synthesis", ""]

    out += ["## Sources", ""]
    for n in sources:
        out.append(f"### {n.title}")
        if n.source_url:
            out.append(n.source_url)
        out += ["", n.summary or "_No summary yet._", ""]

    out += ["## Questions and answers", ""]
    for q in questions:
        out.append(f"**Q: {q.title}**")
        out.append("")
        for e in edges:
            if e.source_id == q.id and e.relation == "question_to_answer" and e.target_id in by_id:
                out.append(by_id[e.target_id].summary or "")
        out.append("")

    out += ["## Experiments", ""]
    for exp in experiments:
        out += [f"### {exp.title}", exp.summary or "", ""]
        exp_runs = sorted((r for r in runs if r.experiment_node_id == exp.id), key=lambda r: r.created_at)
        out += ["| Settings | Status | Test accuracy | Train accuracy |", "|---|---|---|---|"]
        for r in exp_runs:
            settings = ", ".join(f"{k}={v}" for k, v in r.config.items()) or "default"
            out.append(f"| {settings} | {r.status} | {r.metrics.get('test_accuracy', '-')} | {r.metrics.get('train_accuracy', '-')} |")
        out.append("")

    out += ["## Notes and comparisons", ""]
    for n in notes:
        out += [f"### {n.title}", n.summary or "", ""]

    out += ["## Connections", ""]
    for e in edges:
        if e.source_id in by_id and e.target_id in by_id and e.status == "accepted":
            out.append(f"- {by_id[e.source_id].title} --({e.relation})--> {by_id[e.target_id].title}")

    out += ["", "## References", "", "```bibtex", make_bib(sources), "```"]
    return "\n".join(out)

@router.get("/export")
def export_workspace(format: str = "md", session: Session = Depends(get_session)):
    nodes = session.exec(select(Node)).all()
    edges = session.exec(select(Edge)).all()
    runs = session.exec(select(Run)).all()

    if format == "md":
        return {"filename": "research_synthesis.md", "content": make_md(nodes, edges, runs)}