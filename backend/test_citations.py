from sqlmodel import Session, select
from database import engine
from models import Node

with Session(engine) as session:
    answers = session.exec(
        select(Node)
        .where(Node.type == "answer")
        .order_by(Node.created_at.desc())
    ).all()

    answer = next(
        (node for node in answers
         if node.title.startswith("Answer: How does self-attention affect")),
        None
    )

    if not answer:
        print("Answer node not found")
    else:
        print("ANSWER:", answer.title)
        print("SUMMARY:", answer.summary)
        print("\nSAVED CITATIONS:")

        citations = answer.citations or []
        print("Total citations:", len(citations))

        for citation in citations:
            print(
                f"\nReference: {citation['reference']}"
                f"\nSource: {citation['source_title']}"
                f"\nPage: {citation['page_number']}"
                f"\nSimilarity: {citation['similarity']}"
                f"\nText preview: {citation['text'][:250]}"
            )
