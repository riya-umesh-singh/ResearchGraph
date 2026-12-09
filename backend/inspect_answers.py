from sqlmodel import Session, select
from database import engine
from models import Node

with Session(engine) as session:
    answers = session.exec(
        select(Node)
        .where(Node.type == "answer")
        .order_by(Node.created_at.desc())
    ).all()

    print("TOTAL ANSWER NODES:", len(answers))

    for answer in answers[:10]:
        citations = answer.citations or []

        print("\nTITLE:", answer.title)
        print("CITATIONS:", len(citations))
        print("SUMMARY:", (answer.summary or "")[:200])

