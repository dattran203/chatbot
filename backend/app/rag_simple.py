"""
RAG đơn giản không dùng LangChain chain, chỉ dùng FAISS + Gemini trực tiếp
"""
import os
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional
from glob import glob

from dotenv import load_dotenv
import google.generativeai as genai
from langchain_community.vectorstores import FAISS
from sentence_transformers import SentenceTransformer

from .config import get_settings, DATA_DIR
from .ingest import ingest_if_needed, SentenceTransformerEmbeddings
from .pdf_image_extractor import get_page_image_base64

logger = logging.getLogger(__name__)

# Globals
vectorstores_dict = {}  # Dict mapping PDF stem to (vectorstore, meta_data)
gemini_model = None
embeddings_model = None


def initialize_rag() -> bool:
    """Initialize RAG system: load FAISS indexes and Gemini model"""
    global vectorstores_dict, gemini_model, embeddings_model
    
    settings = get_settings()
    load_dotenv()
    
    try:
        # Initialize Gemini
        gemini_api_key = os.getenv("GEMINI_API_KEY") or settings.GEMINI_API_KEY
        if not gemini_api_key:
            logger.warning("GEMINI_API_KEY not set. Please set it in backend/.env")
            return False
        
        gemini_model_name = os.getenv("GEMINI_MODEL") or settings.GEMINI_MODEL
        genai.configure(api_key=gemini_api_key)
        gemini_model = genai.GenerativeModel(gemini_model_name)
        logger.info(f"Initialized Gemini model: {gemini_model_name}")
        
        # Initialize embeddings
        embedding_model_name = os.getenv("EMBEDDING_MODEL", settings.EMBEDDING_MODEL)
        embeddings_model = SentenceTransformer(embedding_model_name)
        embeddings_wrapper = SentenceTransformerEmbeddings(embeddings_model)
        logger.info(f"Loaded embedding model: {embedding_model_name}")
        
        # Scan and ingest all PDFs
        logger.info("Scanning and ingesting all PDFs in backend/data/...")
        base_index_dir = Path("backend/data/faiss_index_chain")
        base_index_dir.mkdir(parents=True, exist_ok=True)
        
        pdf_files = glob(str(DATA_DIR / "*.pdf"))
        logger.info(f"Found {len(pdf_files)} PDF files in {DATA_DIR}")
        
        vectorstores_dict = {}
        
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
        return len(vectorstores_dict) > 0
        
    except Exception as e:
        logger.error(f"Error initializing RAG: {str(e)}")
        return False


def rag_ready() -> bool:
    """Check if RAG system is ready"""
    return gemini_model is not None and len(vectorstores_dict) > 0


def query_with_images(query: str, k: int = 5, top_images: int = 3) -> Dict[str, Any]:
    """
    Query RAG system and return both text answer and images.
    
    Args:
        query: User question
        k: Number of documents to retrieve for context
        top_images: Number of top images to return
        
    Returns:
        Dict with answer, sources, and images (with base64)
    """
    global vectorstores_dict, gemini_model
    
    if not rag_ready():
        raise RuntimeError("RAG system not initialized")
    
    # Step 1: Retrieve relevant documents from all indexes
    all_docs_with_meta = []
    
    for stem, (vs, meta_data) in vectorstores_dict.items():
        try:
            # Get documents from this index
            docs = vs.similarity_search_with_score(query, k=k * 2)
            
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
    
    # Sort by score and prioritize newer embed_time
    def sort_key(doc):
        score = doc.metadata.get("_score", float("inf"))
        embed_time = doc.metadata.get("_embed_time")
        time_priority = 0 if embed_time is None else (datetime.now() - embed_time).total_seconds()
        return (time_priority, score)
    
    all_docs_with_meta.sort(key=sort_key)
    
    # Deduplicate and get top k
    seen_content = set()
    unique_docs = []
    for doc in all_docs_with_meta:
        content_hash = hash(doc.page_content[:100])
        if content_hash not in seen_content:
            seen_content.add(content_hash)
            unique_docs.append(doc)
            if len(unique_docs) >= k:
                break
    
    top_docs = unique_docs[:k]
    
    # Step 2: Build context from retrieved documents
    context_blocks = []
    sources = []
    image_metadata = []  # Store metadata for image extraction
    
    logger.info(f"Processing {len(top_docs)} top documents for context and images")
    
    for doc in top_docs:
        page = doc.metadata.get("page")
        source = doc.metadata.get("source", "")
        index_stem = doc.metadata.get("_index_stem", "")
        
        if not source:
            source = index_stem or "unknown"
        
        ref = f"{source}#page={page}" if page is not None else source
        context_blocks.append(f"[Source: {ref}]\n{doc.page_content}")
        
        if ref not in sources:
            sources.append(ref)
        
        # Store metadata for image extraction (top images only)
        if len(image_metadata) < top_images:
            page_num = page if page is not None else 0
            image_metadata.append({
                "page": page_num,
                "source": source,
                "index_stem": index_stem,
                "relevant_text": doc.page_content,
            })
            logger.debug(f"Added image metadata: index_stem={index_stem}, page={page_num}, source={source}")
    
    context = "\n\n".join(context_blocks)
    
    # Step 3: Generate answer using Gemini
    prompt = f"""Bạn là một trợ lý AI chuyên về Sổ tay sinh viên của Trường ĐH Giao thông vận tải.

Hãy sử dụng thông tin từ các đoạn văn bản sau để trả lời câu hỏi. Nếu thông tin không có trong các đoạn văn bản được cung cấp, hãy:

1. Suy luận từ thông tin có sẵn
2. Kết nối các thông tin liên quan
3. Đưa ra hướng dẫn chung dựa trên quy định thông thường
4. Nếu thực sự không có thông tin, hãy nói rõ và gợi ý liên hệ phòng ban liên quan

Context:
{context}

Câu hỏi: {query}

Trả lời bằng tiếng Việt một cách rõ ràng, chi tiết và hữu ích:"""
    
    try:
        response = gemini_model.generate_content(prompt)
        answer = response.text or "Không thể tạo câu trả lời"
    except Exception as e:
        logger.error(f"Error generating answer: {str(e)}")
        answer = f"Lỗi khi tạo câu trả lời: {str(e)}"
    
    # Step 4: Extract images for top results
    images = []
    logger.info(f"Extracting images for {len(image_metadata)} top documents")
    
    for img_meta in image_metadata:
        page = img_meta["page"]
        index_stem = img_meta["index_stem"]
        
        # Find PDF path - prioritize metadata, then stem matching
        pdf_path = None
        
        # First: Try to get from metadata (most reliable)
        if index_stem and index_stem in vectorstores_dict:
            vs, meta = vectorstores_dict[index_stem]
            if meta:
                pdf_path = meta.get("pdf_path")
                if pdf_path:
                    pdf_path = str(Path(pdf_path).resolve())
                    if os.path.exists(pdf_path):
                        logger.debug(f"Found PDF from metadata: {pdf_path}")
                    else:
                        pdf_path = None  # Path in metadata is invalid
        
        # Second: Try to find PDF in data directory by stem name
        if not pdf_path and index_stem:
            pdf_candidates = list(DATA_DIR.glob(f"{index_stem}.pdf"))
            if pdf_candidates:
                pdf_path = str(pdf_candidates[0].resolve())
                logger.debug(f"Found PDF by stem: {pdf_path}")
        
        # Third: Try variations with wildcards
        if not pdf_path and index_stem:
            for pattern in [f"*{index_stem}*.pdf", f"{index_stem}*.pdf"]:
                pdf_candidates = list(DATA_DIR.glob(pattern))
                if pdf_candidates:
                    pdf_path = str(pdf_candidates[0].resolve())
                    logger.debug(f"Found PDF by pattern {pattern}: {pdf_path}")
                    break
        
        # Last resort: first PDF in directory (only if we have no stem info)
        if not pdf_path:
            pdf_candidates = list(DATA_DIR.glob("*.pdf"))
            if pdf_candidates:
                pdf_path = str(pdf_candidates[0].resolve())
                logger.debug(f"Using first available PDF: {pdf_path}")
        
        if pdf_path and os.path.exists(pdf_path):
            try:
                logger.info(f"Extracting image from {pdf_path}, page {page}")
                image_base64 = get_page_image_base64(pdf_path, page)
                if image_base64:
                    images.append({
                        "page": page,
                        "source": img_meta["source"],
                        "relevant_text": img_meta["relevant_text"],
                        "image_base64": image_base64,
                    })
                    logger.info(f"Successfully extracted image for page {page} from {Path(pdf_path).name}")
                else:
                    logger.warning(f"get_page_image_base64 returned None for {pdf_path}, page {page}")
            except Exception as e:
                logger.error(f"Error extracting image from {pdf_path}, page {page}: {str(e)}", exc_info=True)
        else:
            logger.warning(f"PDF not found for index_stem: {index_stem}, page: {page}. Available PDFs: {list(DATA_DIR.glob('*.pdf'))}")
    
    logger.info(f"Extracted {len(images)} images successfully out of {len(image_metadata)} requested")
    
    return {
        "answer": answer.strip(),
        "sources": sources,
        "images": images,
    }


