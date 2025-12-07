import os
import json
import hashlib
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from glob import glob

from dotenv import load_dotenv
from langchain_community.document_loaders import PyPDFLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter
from langchain_community.vectorstores import FAISS
from langchain_classic.chains import ConversationalRetrievalChain
from langchain.memory import ConversationBufferMemory 
from langchain_core.prompts import PromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from sentence_transformers import SentenceTransformer

from .config import get_settings, BASE_DIR, DATA_DIR
from .ingest import ingest_if_needed, SentenceTransformerEmbeddings


logger = logging.getLogger(__name__)

# Globals guarded within this module
qa_chain = None
vectorstore = None
vectorstores_dict = {}  # Dict mapping PDF stem to (vectorstore, meta_data)


def _compute_pdf_hash(pdf_path: str) -> str:
    sha256 = hashlib.sha256()
    with open(pdf_path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            sha256.update(chunk)
    return sha256.hexdigest()


def scan_and_ingest_all_pdfs() -> Dict[str, tuple]:
    """
    Scan all PDFs in backend/data/ and ingest them if needed.
    
    Returns:
        Dict mapping PDF stem to (vectorstore, meta_data)
    """
    global vectorstores_dict
    
    settings = get_settings()
    load_dotenv()
    
    embedding_model_name = os.getenv("EMBEDDING_MODEL", settings.EMBEDDING_MODEL)
    base_index_dir = Path("backend/data/faiss_index_chain")
    base_index_dir.mkdir(parents=True, exist_ok=True)
    
    # Scan all PDFs in backend/data/
    pdf_files = glob(str(DATA_DIR / "*.pdf"))
    logger.info(f"Found {len(pdf_files)} PDF files in {DATA_DIR}")
    
    vectorstores_dict = {}
    
    # Initialize embeddings model (local, no API key needed)
    try:
        embeddings_model = SentenceTransformer(embedding_model_name)
        embeddings_wrapper = SentenceTransformerEmbeddings(embeddings_model)
        logger.info(f"Loaded embedding model: {embedding_model_name}")
    except Exception as e:
        logger.error(f"Failed to load embedding model {embedding_model_name}: {str(e)}")
        return {}
    
    for pdf_path in pdf_files:
        pdf_path = Path(pdf_path).resolve()
        pdf_stem = pdf_path.stem
        index_dir = base_index_dir / pdf_stem
        
        try:
            # Use ingest_if_needed to check and ingest if necessary
            ingested = ingest_if_needed(
                pdf_path=str(pdf_path),
                index_dir=index_dir,
                embedding_model_name=embedding_model_name,
                embeddings_model=embeddings_model,
            )
            
            # Load the vectorstore
            vs = FAISS.load_local(
                str(index_dir),
                embeddings_wrapper,
                allow_dangerous_deserialization=True,
            )
            
            # Load metadata
            meta_path = index_dir / "meta.json"
            meta_data = {}
            if meta_path.exists():
                with open(meta_path, "r", encoding="utf-8") as mf:
                    meta_data = json.load(mf)
            
            vectorstores_dict[pdf_stem] = (vs, meta_data)
            logger.info(f"Loaded FAISS index for {pdf_stem}")
            
        except Exception as e:
            logger.error(f"Failed to process {pdf_path}: {str(e)}")
            continue
    
    logger.info(f"Successfully loaded {len(vectorstores_dict)} FAISS indexes")
    return vectorstores_dict


def initialize_qa_chain() -> bool:
    global qa_chain, vectorstore, vectorstores_dict

    settings = get_settings()
    load_dotenv()

    try:
        gemini_api_key = os.getenv("GEMINI_API_KEY") or settings.GEMINI_API_KEY
        if not gemini_api_key:
            logger.warning("GEMINI_API_KEY not set. Please set it in backend/.env")
            qa_chain = None
            return False

        # Scan and ingest all PDFs
        logger.info("Scanning and ingesting all PDFs in backend/data/...")
        vectorstores_dict = scan_and_ingest_all_pdfs()
        
        if not vectorstores_dict:
            logger.warning("No FAISS indexes found. Cannot initialize QA chain.")
            qa_chain = None
            return False
        
        # Use the most recent index (by embed_time) as the primary vectorstore
        # This maintains backward compatibility
        most_recent_stem = None
        most_recent_time = None
        
        for stem, (vs, meta) in vectorstores_dict.items():
            embed_time_str = meta.get("embed_time", "")
            if embed_time_str:
                try:
                    embed_time = datetime.fromisoformat(embed_time_str)
                    if most_recent_time is None or embed_time > most_recent_time:
                        most_recent_time = embed_time
                        most_recent_stem = stem
                except Exception:
                    pass
        
        if most_recent_stem:
            vectorstore = vectorstores_dict[most_recent_stem][0]
            logger.info(f"Using most recent index: {most_recent_stem}")
        else:
            # Fallback to first available
            vectorstore = list(vectorstores_dict.values())[0][0]
            logger.info("Using first available index (no embed_time found)")
        
        gemini_model = os.getenv("GEMINI_MODEL") or settings.GEMINI_MODEL

        retriever = vectorstore.as_retriever(
            search_type="similarity",
            search_kwargs={"k": 5, "fetch_k": 30},
        )

        custom_prompt_template = (
            """Bạn là một trợ lý AI chuyên về Sổ tay sinh viên của Trường ĐH Giao thông vận tải.\n\n"""
            """Hãy sử dụng thông tin từ các đoạn văn bản sau để trả lời câu hỏi. Nếu thông tin không có trong các đoạn văn bản được cung cấp, hãy:\n\n"""
            """1. Suy luận từ thông tin có sẵn\n2. Kết nối các thông tin liên quan\n3. Đưa ra hướng dẫn chung dựa trên quy định thông thường\n4. Nếu thực sự không có thông tin, hãy nói rõ và gợi ý liên hệ phòng ban liên quan\n\n"""
            """Context: {context}\n\nCâu hỏi: {question}\n\nLịch sử chat: {chat_history}\n\nTrả lời bằng tiếng Việt một cách rõ ràng, chi tiết và hữu ích:"""
        )

        memory = ConversationBufferMemory(memory_key="chat_history", return_messages=True, output_key="answer")

        llm = ChatGoogleGenerativeAI(
            model=gemini_model,
            google_api_key=gemini_api_key,
            temperature=settings.TEMPERATURE,
            max_output_tokens=settings.MAX_TOKENS,
        )

        chain = ConversationalRetrievalChain.from_llm(
            llm=llm,
            retriever=retriever,
            memory=memory,
            return_source_documents=True,
            verbose=False,
        )
        chain.combine_docs_chain.llm_chain.prompt = PromptTemplate(
            template=custom_prompt_template,
            input_variables=["context", "question", "chat_history"],
        )

        qa_chain = chain
        logger.info("QA chain initialized successfully!")
        return True

    except Exception as e:
        logger.error(f"Error initializing QA chain: {str(e)}")
        qa_chain = None
        return False


def chain_ready() -> bool:
    return qa_chain is not None


def ask_question(question: str) -> Dict[str, Any]:
    if not qa_chain:
        raise RuntimeError("QA chain not initialized")
    result = qa_chain.invoke({"question": question})
    answer = result.get("answer", "Không thể tạo câu trả lời")
    sources: List[str] = []
    for doc in result.get("source_documents", []):
        page = doc.metadata.get("page")
        src = doc.metadata.get("source")
        if page is not None and src:
            sources.append(f"{src}#page={page}")
        elif page is not None:
            sources.append(f"Trang {page}")
    return {"answer": answer, "sources": sources}


def retrieve_debug(query: str) -> Dict[str, Any]:
    if not qa_chain:
        raise RuntimeError("QA chain not initialized")
    docs = qa_chain.retriever.get_relevant_documents(query)
    results = []
    for i, doc in enumerate(docs):
        results.append(
            {
                "rank": i + 1,
                "page": doc.metadata.get("page", "Unknown"),
                "content": (doc.page_content[:200] + "...") if len(doc.page_content) > 200 else doc.page_content,
            }
        )
    return {"query": query, "num_results": len(results), "results": results}


def retrieve_with_images(query: str, k: int = 3) -> Dict[str, Any]:
    """
    Retrieve documents from all FAISS indexes with priority based on embed_time.
    Returns top k results with metadata for image extraction.
    
    Args:
        query: Query text
        k: Number of top results to return
        
    Returns:
        Dict with query, num_results, and results (each with page, source, relevant_text)
    """
    global vectorstores_dict
    
    if not vectorstores_dict:
        raise RuntimeError("No FAISS indexes available")
    
    # Collect documents from all indexes
    all_docs_with_meta = []
    
    for stem, (vs, meta_data) in vectorstores_dict.items():
        try:
            # Get documents from this index
            docs = vs.similarity_search_with_score(query, k=k * 2)  # Get more to account for deduplication
            
            # Add metadata about which index and embed_time
            embed_time_str = meta_data.get("embed_time", "")
            embed_time = None
            if embed_time_str:
                try:
                    embed_time = datetime.fromisoformat(embed_time_str)
                except Exception:
                    pass
            
            for doc, score in docs:
                doc.metadata["_index_stem"] = stem
                doc.metadata["_embed_time"] = embed_time
                doc.metadata["_score"] = score
                all_docs_with_meta.append(doc)
        except Exception as e:
            logger.warning(f"Error retrieving from index {stem}: {str(e)}")
            continue
    
    # Sort by score (lower is better for distance) and prioritize newer embed_time
    def sort_key(doc):
        score = doc.metadata.get("_score", float("inf"))
        embed_time = doc.metadata.get("_embed_time")
        # Lower score is better, newer embed_time is better
        # Combine: prioritize newer embed_time, then lower score
        time_priority = 0 if embed_time is None else (datetime.now() - embed_time).total_seconds()
        return (time_priority, score)
    
    all_docs_with_meta.sort(key=sort_key)
    
    # Deduplicate by page content (keep first occurrence)
    seen_content = set()
    unique_docs = []
    for doc in all_docs_with_meta:
        content_hash = hash(doc.page_content[:100])  # Use first 100 chars as dedup key
        if content_hash not in seen_content:
            seen_content.add(content_hash)
            unique_docs.append(doc)
            if len(unique_docs) >= k:
                break
    
    # Format results
    results = []
    for i, doc in enumerate(unique_docs[:k]):
        page = doc.metadata.get("page")
        source = doc.metadata.get("source", "")
        if not source:
            source = doc.metadata.get("_index_stem", "unknown")
        
        results.append({
            "rank": i + 1,
            "page": page if page is not None else 0,
            "source": source,
            "relevant_text": doc.page_content,
            "index_stem": doc.metadata.get("_index_stem", ""),
        })
    
    return {
        "query": query,
        "num_results": len(results),
        "results": results,
    }
