from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlmodel import Session, select
from database import create_tables, get_session
from models import Node, Edge, PaperChunk
from routes import nodes, edges, sources, paper_agent, question_agent, experiments, whatif, compare, export, suggestions

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
    "http://localhost:5173",
    "https://research-graph-liard.vercel.app",
],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(nodes.router)
app.include_router(edges.router)
app.include_router(sources.router)
app.include_router(paper_agent.router)
app.include_router(question_agent.router)
app.include_router(experiments.router)
app.include_router(whatif.router)
app.include_router(compare.router)
app.include_router(export.router)
app.include_router(suggestions.router)

@app.on_event("startup")
def on_startup():
    create_tables()

@app.get("/")
def home():
    return {"message": "ResearchGraph backend is running"}

@app.get("/graph")
def get_graph(session: Session = Depends(get_session)):
    return {
        "nodes": session.exec(select(Node)).all(),
        "edges": session.exec(select(Edge)).all(),
    }