"""Build and query a local FAISS index for CampusCopilot AI.

Usage (from project root):
    python src/retrieval.py build
    python src/retrieval.py search "What are the library timings?"
    python src/retrieval.py smoke-test

The index and original college data stay local.
"""
import argparse
import hashlib
import json
from functools import lru_cache
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

ROOT = Path(__file__).resolve().parents[1]
STORAGE = ROOT / "storage"
CHUNKS_FILE = STORAGE / "chunks.json"
INDEX_FILE = STORAGE / "campus.index"
CONFIG_FILE = STORAGE / "index_config.json"
MODEL_NAME = "intfloat/multilingual-e5-small"


def load_chunks():
    if not CHUNKS_FILE.is_file():
        raise FileNotFoundError("Run python src/prepare_data.py first.")
    raw = CHUNKS_FILE.read_bytes()
    chunks = json.loads(raw)
    if not isinstance(chunks, list) or not chunks:
        raise ValueError("Knowledge base must contain a non-empty list of chunks.")
    for chunk in chunks:
        if not isinstance(chunk, dict) or any(
            not isinstance(chunk.get(key), str) or not chunk[key].strip()
            for key in ("chunk_id", "title", "content", "source")
        ):
            raise ValueError("Malformed chunk: required metadata is missing.")
    if len({c["chunk_id"] for c in chunks}) != len(chunks):
        raise ValueError("Duplicate chunk IDs.")
    return chunks, hashlib.sha256(raw).hexdigest()


@lru_cache(maxsize=1)
def load_model(name=MODEL_NAME):
    return SentenceTransformer(name, device="cpu")


def encode(model, texts, progress=False):
    vectors = model.encode(
        texts, batch_size=16, normalize_embeddings=True,
        convert_to_numpy=True, show_progress_bar=progress
    )
    vectors = np.ascontiguousarray(vectors, dtype=np.float32)
    if vectors.ndim != 2 or not np.isfinite(vectors).all():
        raise ValueError("Invalid embedding matrix.")
    if not np.allclose(np.linalg.norm(vectors, axis=1), 1.0, atol=1e-4):
        raise ValueError("Embeddings are not unit-normalized.")
    return vectors


def build_index():
    chunks, checksum = load_chunks()
    print("Loading embedding model:", MODEL_NAME, flush=True)
    model = load_model(MODEL_NAME)
    texts = [f"passage: {c['title']} {c['content']}" for c in chunks]
    embeddings = encode(model, texts, progress=True)
    index = faiss.IndexFlatIP(embeddings.shape[1])
    index.add(embeddings)
    STORAGE.mkdir(parents=True, exist_ok=True)
    tmp_index = INDEX_FILE.with_suffix(".tmp")
    faiss.write_index(index, str(tmp_index))
    index_checksum = hashlib.sha256(tmp_index.read_bytes()).hexdigest()
    config = {
        "model": MODEL_NAME,
        "dimension": index.d,
        "total_vectors": index.ntotal,
        "chunks_checksum": checksum,
        "index_checksum": index_checksum,
    }
    tmp_config = CONFIG_FILE.with_suffix(".tmp")
    tmp_config.write_text(json.dumps(config, indent=2), encoding="utf-8")
    tmp_index.replace(INDEX_FILE)
    tmp_config.replace(CONFIG_FILE)
    print("\n--- INDEX REPORT ---")
    print("Embedding shape:", embeddings.shape)
    print("Total vectors:", index.ntotal)
    print("Dimensions:", index.d)
    print("Index saved to:", INDEX_FILE)
    return config


class Retriever:
    """Load the index and model once, then reuse them for multiple questions."""

    def __init__(self):
        self.chunks, checksum = load_chunks()
        if not CONFIG_FILE.is_file() or not INDEX_FILE.is_file():
            raise FileNotFoundError("Run python src/retrieval.py build first.")
        config = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        if config.get("chunks_checksum") != checksum:
            raise ValueError("Knowledge base changed. Rebuild the index.")
        if config.get("model") != MODEL_NAME:
            raise ValueError("Embedding model changed. Rebuild the index.")
        if config.get("index_checksum") != hashlib.sha256(INDEX_FILE.read_bytes()).hexdigest():
            raise ValueError("Index integrity check failed. Rebuild the index.")
        self.index = faiss.read_index(str(INDEX_FILE))
        if (self.index.ntotal != len(self.chunks)
                or self.index.ntotal != config.get("total_vectors")
                or self.index.d != config.get("dimension")
                or self.index.metric_type != faiss.METRIC_INNER_PRODUCT):
            raise ValueError("Index does not match configuration. Rebuild the index.")
        self.model = load_model(config["model"])

    def search(self, query, top_k=5):
        query = query.strip()
        if not query:
            raise ValueError("Question cannot be empty.")
        if not isinstance(top_k, int) or top_k < 1:
            raise ValueError("top_k must be a positive integer.")
        vector = encode(self.model, ["query: " + query])
        if vector.shape[1] != self.index.d:
            raise ValueError("Query dimensions do not match index.")
        scores, ids = self.index.search(vector, min(top_k, self.index.ntotal))
        return [
            {**self.chunks[int(idx)], "score": float(score)}
            for score, idx in zip(scores[0], ids[0]) if idx >= 0
        ]


def search(query, top_k=5):
    return Retriever().search(query, top_k)


def show_results(retriever, question, top_k=5):
    print("\nQuestion:", question)
    for rank, result in enumerate(retriever.search(question, top_k), 1):
        print(f"\n--- RESULT {rank} ---")
        print("Chunk ID:", result["chunk_id"])
        print("Title:", result["title"])
        print("Similarity:", round(result["score"], 4))
        print("Source:", result["source"])
        print("Filename:", result.get("filename"))
        print("PDF page:", result.get("page"))
        print("Content:", result["content"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("build")
    query = commands.add_parser("search")
    query.add_argument("question")
    query.add_argument("--top-k", type=int, default=5)
    commands.add_parser("smoke-test")
    args = parser.parse_args()
    if args.command in (None, "build"):
        build_index()
    elif args.command == "search":
        show_results(Retriever(), args.question, args.top_k)
    elif args.command == "smoke-test":
        retriever = Retriever()
        questions = [
            "What are the library timings?",
            "What is the process for campus placement?",
            "College mein attendance ka rule kya hai?",
            "How does the institute conduct term tests?",
            "Library se book kaise borrow kar sakte hain?",
        ]
        for question in questions:
            show_results(retriever, question, 3)
        print("\nSmoke test completed. Manually verify relevance and policy dates.")
        print("Similarity scores are not probabilities or answer accuracy.")


if __name__ == "__main__":
    main()
