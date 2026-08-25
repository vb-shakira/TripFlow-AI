"""Persistent policy RAG with Supabase Storage/pgvector and a local fallback."""
from __future__ import annotations

import os
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import httpx

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS_DIR = Path(os.getenv("TRIPFLOW_DOCUMENTS_DIR", str(ROOT / "documents")))
VECTOR_DIR = Path(os.getenv("TRIPFLOW_VECTOR_DIR", str(ROOT / "rag" / "vector_store")))
SUPPORTED_SUFFIXES = {".pdf", ".txt", ".md"}
CONTENT_TYPES = {".pdf": "application/pdf", ".txt": "text/plain", ".md": "text/markdown"}


def _tokens(text: str) -> set[str]:
    stop = {"the", "a", "an", "is", "are", "for", "of", "to", "in", "and", "when", "what"}
    return {word for word in re.findall(r"[a-z0-9]+", text.lower()) if len(word) > 2 and word not in stop}


class KnowledgeBase:
    _synchronised_runtimes: set[tuple[str, str, str]] = set()

    def __init__(self, documents_dir: Path | str = DOCUMENTS_DIR):
        self.documents_dir = Path(documents_dir)
        self.documents_dir.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _remote_config() -> tuple[str, str, str] | None:
        url = os.getenv("SUPABASE_URL", "").rstrip("/")
        key = os.getenv("SUPABASE_SECRET_KEY", "") or os.getenv("SUPABASE_SERVICE_ROLE_KEY", "")
        bucket = os.getenv("SUPABASE_STORAGE_BUCKET", "tripflow-knowledge")
        return (url, key, bucket) if url and key and bucket else None

    @staticmethod
    def _headers(key: str, **extra: str) -> dict[str, str]:
        headers = {"apikey": key, **extra}
        # New sb_secret keys authenticate through the apikey header. Legacy
        # service_role JWTs also need to be presented as a bearer token.
        if not key.startswith("sb_secret_"):
            headers["Authorization"] = f"Bearer {key}"
        return headers

    @staticmethod
    def _safe_name(filename: str) -> str:
        if not filename or Path(filename).name != filename:
            raise ValueError("Invalid document name.")
        name = "".join(c for c in filename if c.isalnum() or c in "._-")
        if not name or Path(name).suffix.lower() not in SUPPORTED_SUFFIXES:
            raise ValueError("Only PDF, TXT and Markdown are supported.")
        return name

    def _local_documents(self) -> list[Path]:
        return [path for path in sorted(self.documents_dir.iterdir())
                if path.is_file() and path.suffix.lower() in SUPPORTED_SUFFIXES]

    def _remote_document_rows(self, url: str, key: str) -> list[dict]:
        response = httpx.get(
            f"{url}/rest/v1/knowledge_documents",
            headers=self._headers(key),
            params={"select": "filename,status,content_type,size_bytes,updated_at", "order": "filename.asc"},
            timeout=20,
        )
        response.raise_for_status()
        return response.json()

    def _upsert_metadata(self, url: str, key: str, filename: str, status: str,
                         content_type: str, size_bytes: int) -> None:
        response = httpx.post(
            f"{url}/rest/v1/knowledge_documents?on_conflict=filename",
            headers=self._headers(key, Prefer="resolution=merge-duplicates,return=minimal"),
            json={"filename": filename, "status": status, "content_type": content_type,
                  "size_bytes": size_bytes, "updated_at": datetime.now(timezone.utc).isoformat()},
            timeout=20,
        )
        response.raise_for_status()

    def _upload_storage_object(self, url: str, key: str, bucket: str, filename: str,
                               content: bytes, content_type: str) -> None:
        response = httpx.post(
            f"{url}/storage/v1/object/{quote(bucket, safe='')}/{quote(filename, safe='')}",
            headers=self._headers(key, **{"Content-Type": content_type, "x-upsert": "true"}),
            content=content,
            timeout=45,
        )
        response.raise_for_status()

    def _download_storage_object(self, url: str, key: str, bucket: str, filename: str) -> bytes:
        response = httpx.get(
            f"{url}/storage/v1/object/{quote(bucket, safe='')}/{quote(filename, safe='')}",
            headers=self._headers(key),
            timeout=45,
        )
        response.raise_for_status()
        return response.content

    def _delete_storage_object(self, url: str, key: str, bucket: str, filename: str) -> None:
        response = httpx.request(
            "DELETE",
            f"{url}/storage/v1/object/{quote(bucket, safe='')}",
            headers=self._headers(key, **{"Content-Type": "application/json"}),
            json={"prefixes": [filename]},
            timeout=30,
        )
        response.raise_for_status()

    def _sync_remote_documents(self) -> list[str]:
        """Make active Supabase documents available in the current runtime.

        A metadata tombstone prevents a deleted bundled document from being
        restored when Vercel creates a fresh serverless filesystem.
        """
        config = self._remote_config()
        if not config:
            return [path.name for path in self._local_documents()]
        url, key, bucket = config
        runtime_key = (url, bucket, str(self.documents_dir.resolve()))
        first_sync = runtime_key not in self._synchronised_runtimes
        rows = self._remote_document_rows(url, key)
        statuses = {row["filename"]: row["status"] for row in rows}

        # On first connection, seed bundled/local documents once. A deleted
        # metadata row is intentionally never seeded again.
        for path in self._local_documents():
            status = statuses.get(path.name)
            if status is None:
                content_type = CONTENT_TYPES[path.suffix.lower()]
                content = path.read_bytes()
                self._upload_storage_object(url, key, bucket, path.name, content, content_type)
                self._upsert_metadata(url, key, path.name, "active", content_type, len(content))
            elif status == "deleted":
                path.unlink(missing_ok=True)

        rows = self._remote_document_rows(url, key)
        active = [row for row in rows if row.get("status") == "active"]
        for row in active:
            path = self.documents_dir / row["filename"]
            # The first sync always treats Supabase as authoritative. This
            # replaces a stale bundled copy after a Vercel cold start.
            if first_sync or not path.exists():
                path.write_bytes(self._download_storage_object(url, key, bucket, row["filename"]))
        self._synchronised_runtimes.add(runtime_key)
        return sorted(row["filename"] for row in active)

    def save_document(self, filename: str, content: bytes, content_type: str | None = None) -> dict:
        name = self._safe_name(filename)
        if len(content) > 4_000_000:
            raise ValueError("Maximum file size is 4 MB.")
        media_type = content_type or CONTENT_TYPES[Path(name).suffix.lower()]
        config = self._remote_config()
        if config:
            url, key, bucket = config
            try:
                self._upload_storage_object(url, key, bucket, name, content, media_type)
                self._upsert_metadata(url, key, name, "active", media_type, len(content))
            except Exception as exc:
                raise RuntimeError(f"Supabase upload failed: {exc}") from exc
        (self.documents_dir / name).write_bytes(content)
        return {"filename": name, **self.index()}

    def _pages(self) -> list[dict]:
        pages: list[dict] = []
        for path in self._local_documents():
            if path.suffix.lower() == ".pdf":
                try:
                    import fitz
                    with fitz.open(path) as doc:
                        pages.extend({"document": path.name, "page": i + 1, "text": page.get_text("text").strip()}
                                     for i, page in enumerate(doc) if page.get_text("text").strip())
                except Exception:
                    continue
            else:
                pages.append({"document": path.name, "page": 1,
                              "text": path.read_text(encoding="utf-8")})
        return pages

    @staticmethod
    def _chunks(pages: list[dict], size: int = 900, overlap: int = 120) -> list[dict]:
        chunks = []
        for page in pages:
            text = page["text"]
            for start in range(0, max(len(text), 1), max(size - overlap, 1)):
                chunk = text[start:start + size].strip()
                if chunk:
                    chunks.append({**page, "text": chunk})
        return chunks

    def _clear_remote_chunks(self, url: str, key: str) -> None:
        response = httpx.delete(
            f"{url}/rest/v1/knowledge_chunks",
            headers=self._headers(key, Prefer="return=minimal"),
            params={"chunk_id": "not.is.null"},
            timeout=30,
        )
        response.raise_for_status()

    def index(self) -> dict:
        sync_errors: list[str] = []
        config = self._remote_config()
        if config:
            try:
                self._sync_remote_documents()
            except Exception as exc:
                sync_errors.append(f"Supabase document sync: {exc}")
        chunks = self._chunks(self._pages())
        if not chunks:
            if config and not sync_errors:
                try:
                    self._clear_remote_chunks(config[0], config[1])
                except Exception as exc:
                    sync_errors.append(f"Supabase chunk cleanup: {exc}")
            return {"indexed": 0, "backend": "supabase-storage-pgvector" if config else "none",
                    "errors": sync_errors or (["No readable documents found."] if not config else [])}
        if config and not sync_errors:
            url, key, _ = config
            rows = [{"chunk_id": f"{c['document']}:{c['page']}:{i}", "document": c["document"],
                     "page": c["page"], "content": c["text"], "embedding": None}
                    for i, c in enumerate(chunks)]
            vectorised = False
            if os.getenv("OPENAI_API_KEY"):
                try:
                    from openai import OpenAI
                    vectors = OpenAI().embeddings.create(
                        model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
                        input=[c["text"] for c in chunks],
                    ).data
                    for i, vector in enumerate(vectors):
                        rows[i]["embedding"] = vector.embedding
                    vectorised = True
                except Exception as exc:
                    sync_errors.append(f"OpenAI embedding: {exc}")
            try:
                self._clear_remote_chunks(url, key)
                for start in range(0, len(rows), 100):
                    response = httpx.post(
                        f"{url}/rest/v1/knowledge_chunks?on_conflict=chunk_id",
                        headers=self._headers(key, Prefer="resolution=merge-duplicates,return=minimal"),
                        json=rows[start:start + 100], timeout=60,
                    )
                    response.raise_for_status()
                backend = "supabase-storage-pgvector-openai" if vectorised else "supabase-storage-text"
                return {"indexed": len(chunks), "backend": backend, "errors": sync_errors}
            except Exception as exc:
                sync_errors.append(f"Supabase chunk persistence: {exc}")
        if not os.getenv("OPENAI_API_KEY"):
            return {"indexed": len(chunks), "backend": "lexical", "errors": sync_errors}
        try:
            import chromadb
            from chromadb.utils.embedding_functions import OpenAIEmbeddingFunction
            VECTOR_DIR.mkdir(parents=True, exist_ok=True)
            client = chromadb.PersistentClient(path=str(VECTOR_DIR))
            embedding = OpenAIEmbeddingFunction(
                api_key=os.environ["OPENAI_API_KEY"],
                model_name=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
            )
            collection = client.get_or_create_collection("tripflow_knowledge", embedding_function=embedding)
            ids = [f"{c['document']}:{c['page']}:{i}" for i, c in enumerate(chunks)]
            collection.upsert(ids=ids, documents=[c["text"] for c in chunks],
                              metadatas=[{"document": c["document"], "page": c["page"]} for c in chunks])
            return {"indexed": len(chunks), "backend": "chroma-openai", "errors": sync_errors}
        except Exception as exc:
            return {"indexed": len(chunks), "backend": "lexical", "errors": [*sync_errors, str(exc)]}

    def retrieve(self, question: str, top_k: int = 3) -> list[dict]:
        config = self._remote_config()
        if config:
            try:
                self._sync_remote_documents()
            except Exception:
                # Retrieval still has a grounded lexical fallback if the
                # remote provider is temporarily unavailable.
                pass
        if os.getenv("OPENAI_API_KEY") and config:
            url, key, _ = config
            try:
                from openai import OpenAI
                vector = OpenAI().embeddings.create(
                    model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"), input=question,
                ).data[0].embedding
                response = httpx.post(
                    f"{url}/rest/v1/rpc/match_knowledge_chunks",
                    headers=self._headers(key),
                    json={"query_embedding": vector, "match_count": top_k}, timeout=30,
                )
                response.raise_for_status()
                return [{"document": r["document"], "page": r["page"], "text": r["content"]}
                        for r in response.json()]
            except Exception:
                pass
        chunks = self._chunks(self._pages())
        query_tokens = _tokens(question)
        scored = [(len(query_tokens & _tokens(chunk["text"])), chunk) for chunk in chunks]
        return [chunk for score, chunk in sorted(scored, key=lambda x: x[0], reverse=True)
                if score > 0][:top_k]

    def list_documents(self) -> list[str]:
        if self._remote_config():
            try:
                return self._sync_remote_documents()
            except Exception:
                pass
        return [path.name for path in self._local_documents()]

    def delete_document(self, filename: str) -> dict:
        name = self._safe_name(filename)
        config = self._remote_config()
        cleanup_errors: list[str] = []
        if config:
            url, key, bucket = config
            try:
                # Record the tombstone first so a failed later cleanup can
                # never make the document visible again on a cold start.
                self._upsert_metadata(url, key, name, "deleted", CONTENT_TYPES[Path(name).suffix.lower()], 0)
                self._delete_storage_object(url, key, bucket, name)
                response = httpx.delete(
                    f"{url}/rest/v1/knowledge_chunks",
                    headers=self._headers(key, Prefer="return=minimal"),
                    params={"document": f"eq.{name}"}, timeout=30,
                )
                response.raise_for_status()
            except Exception as exc:
                raise RuntimeError(f"Supabase deletion failed: {exc}") from exc
        path = self.documents_dir / name
        if not path.is_file() and not config:
            raise FileNotFoundError(name)
        path.unlink(missing_ok=True)

        try:
            import chromadb
            client = chromadb.PersistentClient(path=str(VECTOR_DIR))
            collection = client.get_collection("tripflow_knowledge")
            collection.delete(where={"document": name})
        except Exception:
            pass

        result = self.index()
        result["deleted"] = name
        result["errors"] = [*cleanup_errors, *result.get("errors", [])]
        return result
