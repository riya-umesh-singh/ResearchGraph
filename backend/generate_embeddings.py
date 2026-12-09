from sqlmodel import Session
from database import engine
from agents.embedding_service import generate_paper_embeddings

PAPER_NODE_ID = "096e249b-f04d-4f21-81a9-0b6fb4b49456"

with Session(engine) as session:
    result = generate_paper_embeddings(PAPER_NODE_ID, session)
    print(result)