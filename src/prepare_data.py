
import json
import pymupdf
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
STORAGE = ROOT / "storage"

STORAGE.mkdir(exist_ok=True)

CHUNK_SIZE = 120
OVERLAP = 25

documents = []
chunks = []

# 1. Load scraped website data
for path in sorted(DATA.glob("*.json")):
    with path.open(encoding="utf-8") as f:
        doc = json.load(f)

    doc["source_type"] = "website"
    doc["page"] = None
    doc["filename"] = path.name
    documents.append(doc)

    print(f"[WEB LOADED] {path.name}")

# 2. Extract PDF text
for path in sorted((DATA / "pdfs").rglob("*.pdf")):

    try:
        with pymupdf.open(path) as pdf:

            for number, page in enumerate(pdf, 1):

                text = page.get_text(sort=True).strip()

                if text:
                    documents.append({
                        "title": path.stem.replace("_", " ").title(),
                        "source": "https://kjsit.somaiya.edu.in/en/handbook/",
                        "source_type": "pdf",
                        "category": "Policies",
                        "filename": path.name,
                        "page": number,
                        "content": text
                    })

            print(f"[PDF LOADED] {path.name}: {len(pdf)} pages")

    except Exception as error:
        print(f"[ERROR] {path.name}: {error}")

# 3. Clean and divide text into chunks
for doc in documents:

    text = " ".join(doc["content"].split())
    words = text.split()

    for start in range(0, len(words), CHUNK_SIZE - OVERLAP):

        end = start + CHUNK_SIZE
        chunk = " ".join(words[start:end])

        if chunk:
            chunks.append({
                **doc,
                "chunk_id": f"chunk_{len(chunks):04d}",
                "content": chunk
            })

        if end >= len(words):
            break

# 4. Save all chunks
output = STORAGE / "chunks.json"

with output.open("w", encoding="utf-8") as f:
    json.dump(chunks, f, indent=4, ensure_ascii=False)

print("\n--- DATA PREPARATION REPORT ---")
print("Website documents:", sum(d["source_type"] == "website" for d in documents))
print("PDF pages:", sum(d["source_type"] == "pdf" for d in documents))
print("Total chunks:", len(chunks))
print("Saved to:", output)

if chunks:
    print("\nSample chunk:")
    print(chunks[0]["content"])
