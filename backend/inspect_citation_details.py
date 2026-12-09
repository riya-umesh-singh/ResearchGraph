from sqlmodel import Session, select
from database import engine
from models import Node

with Session(engine) as session:
    answers = session.exec(
        select(Node)
        .where(Node.type == "answer")
        .order_by(Node.created_at.desc())
    ).all()

    for answer in answers[:2]:
        print("\nANSWER:", answer.title)

        for citation in (answer.citations or []):
            print(
                f"\nReference: {citation['reference']}"
                f"\nSource: {citation['source_title']}"
                f"\nPage: {citation['page_number']}"
                f"\nSimilarity: {citation['similarity']}"
                f"\nText preview: {citation['text'][:250]}"
            )
