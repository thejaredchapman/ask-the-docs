#!/usr/bin/env python3
"""
Ingest — chunk, embed, and index documentation into FAISS.

Usage:
  python ingest.py --docs-dir ./docs --repo my-service
  python ingest.py --docs-dir ./docs --repo my-service --append   # add to existing index
  python ingest.py --docs-dir ./docs  # auto-detect repo name from directory

Supported file types: .md, .mdx, .rst, .txt, .py (docstrings extracted)
"""

import argparse
import json
import sys
import textwrap
from pathlib import Path

import numpy as np
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()


# ── Chunking ──────────────────────────────────────────────────────────────────

def chunk_text(text: str, size: int = 800, overlap: int = 150) -> list[str]:
    """Split text into overlapping character-level chunks."""
    if len(text) <= size:
        return [text.strip()] if text.strip() else []
    chunks = []
    start = 0
    while start < len(text):
        end = start + size
        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)
        start += size - overlap
    return chunks


def extract_text(path: Path) -> str:
    """Extract text from a file. For Python files, extract docstrings + comments."""
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        return ""

    if path.suffix == ".py":
        # Keep docstrings and comments, strip bare code for cleaner context
        lines = []
        in_docstring = False
        docstring_char = None
        for line in content.splitlines():
            stripped = line.strip()
            if not in_docstring and (stripped.startswith('"""') or stripped.startswith("'''")):
                in_docstring = True
                docstring_char = stripped[:3]
                lines.append(line)
                if stripped.count(docstring_char) >= 2 and len(stripped) > 3:
                    in_docstring = False
            elif in_docstring:
                lines.append(line)
                if docstring_char and docstring_char in stripped[1:]:
                    in_docstring = False
            elif stripped.startswith("#"):
                lines.append(line)
            elif stripped.startswith("def ") or stripped.startswith("class "):
                lines.append(line)
        return "\n".join(lines)

    return content


def walk_docs(docs_dir: Path, extensions: tuple = (".md", ".mdx", ".rst", ".txt", ".py")) -> list[Path]:
    """Recursively find all supported files in a directory."""
    return [p for p in docs_dir.rglob("*") if p.is_file() and p.suffix in extensions]


# ── Embedding ─────────────────────────────────────────────────────────────────

def embed_batch(texts: list[str], client: OpenAI, model: str, batch_size: int = 100) -> list[np.ndarray]:
    """Embed texts in batches, return L2-normalized vectors."""
    vectors = []
    for i in range(0, len(texts), batch_size):
        batch = texts[i: i + batch_size]
        response = client.embeddings.create(model=model, input=batch)
        for item in sorted(response.data, key=lambda x: x.index):
            vec = np.array(item.embedding, dtype=np.float32)
            norm = np.linalg.norm(vec)
            if norm > 0:
                vec = vec / norm
            vectors.append(vec)
        print(f"  Embedded {min(i + batch_size, len(texts))}/{len(texts)} chunks...", end="\r")
    print()
    return vectors


# ── Index ─────────────────────────────────────────────────────────────────────

def load_existing(index_path: Path, meta_path: Path):
    import faiss
    if index_path.exists() and meta_path.exists():
        index = faiss.read_index(str(index_path))
        with open(meta_path) as f:
            metadata = json.load(f)
        return index, metadata
    return None, []


def save_index(index, metadata: list[dict], index_path: Path, meta_path: Path) -> None:
    import faiss
    index_path.parent.mkdir(parents=True, exist_ok=True)
    faiss.write_index(index, str(index_path))
    with open(meta_path, "w") as f:
        json.dump(metadata, f, indent=2)


# ── Main ──────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest docs into FAISS index")
    parser.add_argument("--docs-dir", required=True, help="Directory of docs to index")
    parser.add_argument("--repo", default=None, help="Repo name tag (defaults to directory name)")
    parser.add_argument("--data-dir", default="data", help="Output directory for FAISS index")
    parser.add_argument("--chunk-size", type=int, default=800)
    parser.add_argument("--chunk-overlap", type=int, default=150)
    parser.add_argument("--embed-model", default="text-embedding-3-small")
    parser.add_argument("--append", action="store_true", help="Append to existing index instead of overwriting")
    args = parser.parse_args()

    try:
        import faiss
    except ImportError:
        print("Error: faiss-cpu not installed. Run: pip install faiss-cpu")
        sys.exit(1)

    docs_dir = Path(args.docs_dir).expanduser().resolve()
    data_dir = Path(args.data_dir).expanduser().resolve()
    repo = args.repo or docs_dir.name

    index_path = data_dir / "index.faiss"
    meta_path  = data_dir / "metadata.json"

    print(f"Ingesting: {docs_dir}  →  repo='{repo}'")
    files = walk_docs(docs_dir)
    if not files:
        print("No supported files found.")
        sys.exit(0)
    print(f"Found {len(files)} files")

    # Build chunks + metadata
    chunks: list[str] = []
    metadata: list[dict] = []

    for path in files:
        text = extract_text(path)
        if not text.strip():
            continue
        file_chunks = chunk_text(text, size=args.chunk_size, overlap=args.chunk_overlap)
        rel_path = path.relative_to(docs_dir)
        for chunk in file_chunks:
            chunks.append(chunk)
            metadata.append({"text": chunk, "source": str(rel_path), "repo": repo})

    print(f"Generated {len(chunks)} chunks from {len(files)} files")

    if not chunks:
        print("No content extracted — check file types and content.")
        sys.exit(0)

    client = OpenAI()
    print(f"Embedding with {args.embed_model}...")
    vectors = embed_batch(chunks, client, args.embed_model)

    dimension = len(vectors[0])
    matrix = np.vstack(vectors)

    if args.append:
        existing_index, existing_meta = load_existing(index_path, meta_path)
        if existing_index is not None:
            existing_index.add(matrix)
            combined_meta = existing_meta + metadata
            save_index(existing_index, combined_meta, index_path, meta_path)
            print(f"Appended {len(chunks)} chunks (total: {existing_index.ntotal})")
        else:
            index = faiss.IndexFlatIP(dimension)
            index.add(matrix)
            save_index(index, metadata, index_path, meta_path)
            print(f"Created new index with {index.ntotal} chunks")
    else:
        index = faiss.IndexFlatIP(dimension)
        index.add(matrix)
        save_index(index, metadata, index_path, meta_path)
        print(f"Indexed {index.ntotal} chunks → {data_dir}")


if __name__ == "__main__":
    main()
