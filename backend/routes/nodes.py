from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select
from database import get_session
from models import Node

router = APIRouter()

class NodeUpdate(SQLModel):
    title: Optional[str] = None
    summary: Optional[str] = None
    importance: Optional[str] = None
    x: Optional[float] = None
    y: Optional[float] = None

@router.post("/nodes")
def create_node(node: Node, session: Session = Depends(get_session)):
    session.add(node)
    session.commit()
    session.refresh(node)
    return node

@router.get("/nodes")
def list_nodes(session: Session = Depends(get_session)):
    return session.exec(select(Node)).all()

@router.patch("/nodes/{node_id}")
def update_node(node_id: str, patch: NodeUpdate, session: Session = Depends(get_session)):
    node = session.get(Node, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(node, key, value)
    session.add(node)
    session.commit()
    session.refresh(node)
    return node

@router.delete("/nodes/{node_id}")
def delete_node(node_id: str, session: Session = Depends(get_session)):
    node = session.get(Node, node_id)
    if not node:
        raise HTTPException(status_code=404, detail="Node not found")
    session.delete(node)
    session.commit()
    return {"ok": True}