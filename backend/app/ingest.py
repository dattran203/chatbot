import os
import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from langchain_community.vectorstores import FAISS
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_core.embeddings import Embeddings
from sentence_transformers import SentenceTransformer

from .config import Settings

logger = logging.getLogger(__name__)


class SentenceTransformerEmbeddings(Embeddings):
    """Wrapper để SentenceTransformer hoạt động như LangChain Embeddings"""
    
    def __init__(self, model: SentenceTransformer):
        self.model = model
    
    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """Embed a list of documents"""
        embeddings = self.model.encode(texts, show_progress_bar=False)
        return embeddings.tolist()
    
    def embed_query(self, text: str) -> List[float]:
        """Embed a single query"""
        embedding = self.model.encode(text, show_progress_bar=False)
        return embedding.tolist()


def _compute_pdf_hash(pdf_path: str) -> str:
    """Compute SHA256 hash of PDF file."""
    sha256 = hashlib.sha256()
    with open(pdf_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def ingest_if_needed(
    pdf_path: str,
    index_dir: Path,
    embedding_model_name: str,
    embeddings_model: SentenceTransformer,
    force_rebuild: bool = False,
) -> bool:
    """
    Ingest PDF if needed based on hash comparison.
    
    Args:
        pdf_path: Path to PDF file
        index_dir: Directory where FAISS index should be stored
        embedding_model_name: Name of embedding model (for metadata)
        embeddings_model: SentenceTransformer model instance
        force_rebuild: Force rebuild even if hash matches
        
    Returns:
        True if ingestion was performed, False if cache was used
    """
    try:
        if not os.path.exists(pdf_path):
            logger.error(f"PDF not found at {pdf_path}")
            return False
        
        index_dir.mkdir(parents=True, exist_ok=True)
        meta_path = index_dir / "meta.json"
        
        # Compute current PDF hash
        pdf_hash = _compute_pdf_hash(pdf_path)
        
        # Check if index exists and hash matches
        if not force_rebuild and (index_dir / "index.faiss").exists() and (index_dir / "index.pkl").exists() and meta_path.exists():
            try:
                with open(meta_path, "r", encoding="utf-8") as mf:
                    meta_data = json.load(mf)
                if meta_data.get("pdf_hash") == pdf_hash and meta_data.get("embedding_model_id") == embedding_model_name:
                    logger.info(f"FAISS index for {pdf_path} is up to date. Skipping ingestion.")
                    return False
                else:
                    logger.info(f"PDF hash or embedding model mismatch for {pdf_path}. Rebuilding index...")
            except Exception as e:
                logger.warning(f"Failed to read meta.json: {e}. Rebuilding index...")
        
        # Perform ingestion
        logger.info(f"Starting ingestion for {pdf_path}...")
        loader = PyPDFLoader(pdf_path)
        pages = loader.load()
        
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1200,
            chunk_overlap=200,
            length_function=len,
            separators=["\n\n", "\n", ". ", " ", ""],
        )
        docs = splitter.split_documents(pages)
        
        for d in docs:
            if "source" not in d.metadata:
                d.metadata["source"] = os.path.basename(pdf_path)
        
        # Create FAISS index with local embeddings
        embeddings_wrapper = SentenceTransformerEmbeddings(embeddings_model)
        vectorstore = FAISS.from_documents(docs, embeddings_wrapper)
        vectorstore.save_local(str(index_dir))
        
        # Save metadata
        embed_time = datetime.now().isoformat()
        with open(meta_path, "w", encoding="utf-8") as mf:
            json.dump(
                {
                    "pdf_hash": pdf_hash,
                    "embedding_model_id": embedding_model_name,
                    "embed_time": embed_time,
                    "pdf_path": str(pdf_path),
                },
                mf,
                ensure_ascii=False,
                indent=2,
            )
        
        logger.info(f"Successfully ingested {pdf_path} into {index_dir}")
        return True
        
    except Exception as e:
        logger.error(f"Error ingesting {pdf_path}: {str(e)}")
        raise


class VectorStoreManager:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._store: FAISS | None = None
        os.makedirs(os.path.dirname(self.settings.get_vectorstore_dir()), exist_ok=True)

    def build_or_load(self, force_rebuild: bool = False) -> FAISS:
        if self._store and not force_rebuild:
            return self._store

        index_dir = self.settings.get_vectorstore_dir()
        if not force_rebuild and os.path.isdir(index_dir) and os.listdir(index_dir):
            embedding_model = self._embedding_model()
            embeddings_wrapper = SentenceTransformerEmbeddings(embedding_model)
            self._store = FAISS.load_local(
                index_dir,
                embeddings_wrapper,
                allow_dangerous_deserialization=True,
            )
            return self._store

        pdf_path = self.settings.get_pdf_path()
        print("📂 PDF_PATH được lấy là:", pdf_path)
        if not os.path.exists(pdf_path):
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        loader = PyPDFLoader(pdf_path)
        pages = loader.load()

        splitter = RecursiveCharacterTextSplitter(
            chunk_size=1000,
            chunk_overlap=150,
            separators=["\n\n", "\n", " ", ""],
        )
        docs = splitter.split_documents(pages)

        for d in docs:
            if "source" not in d.metadata:
                d.metadata["source"] = os.path.basename(pdf_path)

        embedding_model = self._embedding_model()
        embeddings_wrapper = SentenceTransformerEmbeddings(embedding_model)
        self._store = FAISS.from_documents(docs, embeddings_wrapper)
        self._store.save_local(index_dir)
        return self._store

    def _embedding_model(self) -> SentenceTransformer:
        """Get sentence-transformers embedding model (local)."""
        return SentenceTransformer(self.settings.EMBEDDING_MODEL)


# ✅ Có thể chạy trực tiếp hoặc module đều được
if __name__ == "__main__":
    settings = Settings()
    manager = VectorStoreManager(settings)
    store = manager.build_or_load(force_rebuild=True)
    print(f"✅ FAISS index đã được tạo và lưu tại: {settings.get_vectorstore_dir()}")
