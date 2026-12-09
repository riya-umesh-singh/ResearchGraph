from sqlmodel import Session
from database import engine
from agents.semantic_search import retrieve_relevant_chunks

question = "Why does the Transformer use self-attention instead of recurrence?"

with Session(engine) as session:
    results = retrieve_relevant_chunks(
        question=question,
        session=session,
        top_k=5
    )

    print("\nQuestion:", question)
    print("\nTop 5 relevant passages:\n")

    for index, result in enumerate(results, start=1):
        print(f"\n--- Result {index} ---")
        print("Source:", result["source_title"])
        print("Page:", result["page_number"])
        print("Similarity:", result["similarity"])
        print("Text:", result["text"][:500])