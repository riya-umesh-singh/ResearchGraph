from sqlmodel import Session
from database import engine
from agents.semantic_search import retrieve_relevant_chunks

question = "How do quantum computers perform Shor's algorithm?"

with Session(engine) as session:
    results = retrieve_relevant_chunks(question, session, top_k=5)

    print("QUESTION:", question)

    for item in results:
        print(
            "\nSimilarity:", item["similarity"],
            "\nSource:", item["source_title"],
            "\nPage:", item["page_number"],
            "\nPassage:", item["text"][:150]
        )
