import os
import time
from dotenv import load_dotenv
from google import genai

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
MODEL = "gemini-3.5-flash"

def ask_llm(prompt: str, tries: int = 4) -> str:
    wait = 3
    for attempt in range(tries):
        try:
            response = client.models.generate_content(model=MODEL, contents=prompt)
            return response.text.strip()
        except Exception as e:
            busy = "503" in str(e) or "UNAVAILABLE" in str(e) or "429" in str(e)
            if busy and attempt < tries - 1:
                time.sleep(wait)
                wait *= 2
                continue
            raise