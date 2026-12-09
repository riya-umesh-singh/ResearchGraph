import uuid
from datetime import datetime, timezone
from typing import Optional
from sqlalchemy import Column, JSON
from sqlmodel import SQLModel, Field

def new_id() -> str:
    return str(uuid.uuid4())

def now_utc() -> datetime:
    return datetime.now(timezone.utc)

class Node(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    workspace_id: str = "default"
    type: str = "note"
    title: str
    source_url: Optional[str] = None
    abstract: Optional[str] = None
    citations: Optional[list] = Field(
    default=None,
    sa_column=Column(JSON)
    )
    summary: Optional[str] = None
    importance: str = "medium"
    x: float = 0
    y: float = 0
    created_at: datetime = Field(default_factory=now_utc)

class Edge(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    workspace_id: str = "default"
    source_id: str
    target_id: str
    relation: str = "related"
    status: str = "accepted"
    confidence: Optional[float] = None
    reason: Optional[str] = None
    created_by: str = "user"

class Event(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    workspace_id: str = "default"
    agent_name: str
    task: str
    purpose: str
    status: str = "running"
    progress: int = 0
    evidence: Optional[str] = None
    confidence: Optional[float] = None
    proposed_action: Optional[str] = None
    related_node_ids: list = Field(default_factory=list, sa_column=Column(JSON))
    created_at: datetime = Field(default_factory=now_utc)

class Run(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    experiment_node_id: str
    config: dict = Field(default_factory=dict, sa_column=Column(JSON))
    metrics: dict = Field(default_factory=dict, sa_column=Column(JSON))
    status: str = "queued"
    error: Optional[str] = None
    stdout: Optional[str] = None
    created_at: datetime = Field(default_factory=now_utc)


class PaperChunk(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    workspace_id: str = "default"
    node_id: str = Field(foreign_key="node.id", index=True)
    chunk_index: int
    text: str
    page_number: Optional[int] = None
    embedding: Optional[list[float]] = Field(
        default=None,
        sa_column=Column(JSON)
    )
    created_at: datetime = Field(default_factory=now_utc)
