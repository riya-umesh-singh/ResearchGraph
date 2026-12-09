
import re
import xml.etree.ElementTree as ET
from io import BytesIO

import httpx
from pypdf import PdfReader
from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import SQLModel, Session, select

from database import get_session
from models import Node, PaperChunk
from agents.embedding_service import ensure_embeddings

router = APIRouter()


class SourceInput(SQLModel):
    url: str


def clean(text: str) -> str:
    return re.sub(r"\s+", " ", text or "").strip()


def split_into_chunks(text: str, chunk_size: int = 1200, overlap: int = 200):
    chunks = []
    start = 0

    while start < len(text):
        end = min(start + chunk_size, len(text))

        if end < len(text):
            boundary = text.rfind(" ", start, end)
            if boundary > start + 800:
                end = boundary

        chunk = text[start:end].strip()

        if chunk:
            chunks.append(chunk)

        if end >= len(text):
            break

        start = max(end - overlap, start + 1)

    return chunks


@router.post("/sources")
def add_source(data: SourceInput, session: Session = Depends(get_session)):
    match = re.search(
        r"arxiv\.org/(?:abs|pdf)/([^\s?#]+?)(?:\.pdf)?$",
        data.url.strip()
    )

    if not match:
        raise HTTPException(
            status_code=400,
            detail="Please give an arXiv link, like https://arxiv.org/abs/1706.03762"
        )

    arxiv_id = match.group(1)

    try:
        response = httpx.get(
            "https://export.arxiv.org/api/query",
            params={"id_list": arxiv_id},
            follow_redirects=True,
            timeout=20,
        )
        response.raise_for_status()

        ns = {"a": "http://www.w3.org/2005/Atom"}
        entry = ET.fromstring(response.text).find("a:entry", ns)

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve paper metadata from arXiv"
        )

    if entry is None or entry.find("a:title", ns) is None:
        raise HTTPException(status_code=404, detail="Paper not found on arXiv")

    title = clean(entry.find("a:title", ns).text)
    abstract = clean(entry.find("a:summary", ns).text)

    # Download the complete research paper.
    try:
        pdf_response = httpx.get(
            f"https://arxiv.org/pdf/{arxiv_id}.pdf",
            follow_redirects=True,
            timeout=60,
        )
        pdf_response.raise_for_status()

        if not pdf_response.content.startswith(b"%PDF"):
            raise ValueError("The downloaded file is not a PDF")

        reader = PdfReader(BytesIO(pdf_response.content))

    except Exception:
        raise HTTPException(
            status_code=502,
            detail="Could not download or read the research paper PDF"
        )

    # Extract text page by page and create chunks.
    extracted_chunks = []

    try:
        for page_number, page in enumerate(reader.pages, start=1):
            page_text = clean(page.extract_text() or "")

            if not page_text:
                continue

            page_chunks = split_into_chunks(page_text)

            for chunk in page_chunks:
                extracted_chunks.append({
                    "text": chunk,
                    "page_number": page_number
                })

    except Exception:
        raise HTTPException(
            status_code=422,
            detail="Could not extract text from the research paper"
        )

    if not extracted_chunks:
        raise HTTPException(
            status_code=422,
            detail="No extractable text found in this PDF"
        )

    # Create the graph node.
    count = len(session.exec(select(Node)).all())

    node = Node(
        type="arxiv",
        title=title,
        abstract=abstract,
        summary=abstract,
        source_url=f"https://arxiv.org/abs/{arxiv_id}",
        x=300 * (count % 4),
        y=200 * (count // 4),
    )

    session.add(node)

    # Store extracted paper chunks.
    for index, chunk in enumerate(extracted_chunks):
        paper_chunk = PaperChunk(
            node_id=node.id,
            chunk_index=index,
            text=chunk["text"],
            page_number=chunk["page_number"],
        )
        session.add(paper_chunk)

    session.commit()
    session.refresh(node)

    # Embed the new chunks now so questions work right away.
    # If Google is busy, the paper is still added and chunks are embedded at the first question.
    try:
        ensure_embeddings(session)
        embeddings_ready = True
    except Exception:
        embeddings_ready = False

    return {
        "paper": node,
        "total_pages": len(reader.pages),
        "total_chunks": len(extracted_chunks),
        "embeddings_ready": embeddings_ready,
        "message": "Research paper added and PDF text extracted successfully"
    }
