from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select
from database import get_session
from models import Edge

router = APIRouter()

class EdgeUpdate(SQLModel):
    relation: Optional[str] = None
    status: Optional[str] = None

@router.post("/edges")
def create_edge(edge: Edge, session: Session = Depends(get_session)):
    session.add(edge)
    session.commit()
    session.refresh(edge)
    return edge

@router.get("/edges")
def list_edges(session: Session = Depends(get_session)):
    return session.exec(select(Edge)).all()

@router.patch("/edges/{edge_id}")
def update_edge(edge_id: str, patch: EdgeUpdate, session: Session = Depends(get_session)):
    edge = session.get(Edge, edge_id)
    if not edge:
        raise HTTPException(status_code=404, detail="Edge not found")
    for key, value in patch.model_dump(exclude_unset=True).items():
        setattr(edge, key, value)
    session.add(edge)
    session.commit()
    session.refresh(edge)
    return edge