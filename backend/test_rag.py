from sqlmodel import Session
from database import engine
from agents.semantic_search import retrieve_relevant_chunks
from agents.llm import ask_llm

s = Session(engine)

question = "How does self-attention affect the computational complexity of the Transformer?"

results = retrieve_relevant_chunks(question, s, top_k=5)

source_text = ""

for i, item in enumerate(results):
    source_text += (
        f"\n[{i+1}] Source: {item['source_title']}\n"
        f"Page: {item['page_number']}\n"
        f"Passage: {item['text']}\n"
    )

prompt = f"""
You are an academic research assistant.

Answer using ONLY the retrieved passages below.
Cite supporting passages using reference numbers such as [1] or [2].
Do not invent information or citations.
If evidence is insufficient, clearly state that.

Retrieved passages:
{source_text}

Question: {question}
"""

print("\nQUESTION:", question)
print("\nRETRIEVED PASSAGES:", len(results))
print("\nGENERATED ANSWER:\n")

answer = ask_llm(prompt)
print(answer)

s.close()
