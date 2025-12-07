from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.websockets import WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import json
import os
import logging
from fastapi import File, UploadFile, Depends, status
from fastapi.security import OAuth2PasswordRequestForm
import shutil
from pathlib import Path

# Import từ module auth vừa tạo
from .auth import Token, create_access_token, get_current_admin, verify_password, ADMIN_USER, ADMIN_HASH, ACCESS_TOKEN_EXPIRE_MINUTES
from datetime import timedelta
logger = logging.getLogger(__name__)

from .config import Settings, get_settings, DATA_DIR
from .rag_simple import initialize_rag, rag_ready, query_with_images
                                                                                                        
class ChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None


class ChatResponse(BaseModel):
    answer: str
    sources: List[str]
    session_id: str
    images: Optional[List[Dict[str, Any]]] = None


class RetrieverTestRequest(BaseModel):
    query: str
    k: Optional[int] = None


settings: Settings = get_settings()
app = FastAPI(title="Student Handbook Support Chatbot", version="0.1.0")

# CORS for local dev and typical ports
origins = [
    "http://localhost",
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "*",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# RAG system will be initialized on startup


@app.get("/health")
def health() -> Dict[str, Any]:
    return {
        "status": "ok",
        "model_provider": settings.MODEL_PROVIDER,
        "rag_ready": rag_ready(),
    }


@app.on_event("startup")
async def on_startup() -> None:
    initialize_rag()


@app.post("/reinitialize")
def reinitialize() -> Dict[str, Any]:
    ok = initialize_rag()
    return {"status": "reinitialized", "ok": ok}


@app.post("/test-retriever")
def test_retriever(req: RetrieverTestRequest) -> Dict[str, Any]:
    if not rag_ready():
        raise HTTPException(status_code=503, detail="RAG system not initialized")
    try:
        result = query_with_images(req.query, k=req.k or settings.TOP_K, top_images=0)
        return {
            "query": req.query,
            "k": req.k or settings.TOP_K,
            "answer": result["answer"],
            "sources": result["sources"],
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty")

    if not rag_ready():
        raise HTTPException(status_code=503, detail="RAG system not initialized. Check GEMINI_API_KEY and PDF_PATH.")
    
    try:
        result = query_with_images(req.message, k=settings.TOP_K, top_images=3)
        session_id = req.session_id or os.urandom(8).hex()
        return ChatResponse(
            answer=result["answer"],
            sources=result["sources"],
            session_id=session_id,
            images=result["images"],
        )
    except Exception as e:
        logger.error(f"Error in chat: {str(e)}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Internal server error: {str(e)}")




@app.websocket("/ws/chat")
async def ws_chat(ws: WebSocket):
    await ws.accept()
    try:
        data = await ws.receive_text()
        try:
            payload = json.loads(data)
            message = (payload.get("message") or "").strip()
            session_id = payload.get("session_id") or os.urandom(8).hex()
        except Exception:
            await ws.send_text(json.dumps({"type": "error", "error": "Invalid JSON"}))
            await ws.close()
            return
        if not message:
            await ws.send_text(json.dumps({"type": "error", "error": "Message cannot be empty"}))
            await ws.close()
            return

        if not rag_ready():
            await ws.send_text(json.dumps({"type": "error", "error": "RAG system not initialized"}))
            await ws.close()
            return
        
        try:
            result = query_with_images(message, k=settings.TOP_K, top_images=3)
            await ws.send_text(json.dumps({
                "type": "meta",
                "session_id": session_id,
                "sources": result["sources"],
                "images": result["images"],
            }))
            await ws.send_text(json.dumps({"type": "token", "text": result["answer"]}))
            await ws.send_text(json.dumps({"type": "done"}))
        except Exception as e:
            logger.error(f"Error in ws_chat: {str(e)}", exc_info=True)
            await ws.send_text(json.dumps({"type": "error", "error": str(e)}))
            await ws.close()
            return
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_text(json.dumps({"type": "error", "error": str(e)}))
        except Exception:
            pass
        finally:
            await ws.close()


# --- 1. API Đăng nhập (Lấy Token) ---
@app.post("/token", response_model=Token)
async def login_for_access_token(form_data: OAuth2PasswordRequestForm = Depends()):
    # Kiểm tra user/pass
    if form_data.username != ADMIN_USER or not verify_password(form_data.password, ADMIN_HASH):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sai tên đăng nhập hoặc mật khẩu",
            headers={"WWW-Authenticate": "Bearer"},
        )
    
    # Tạo token
    access_token_expires = timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        data={"sub": form_data.username}, expires_delta=access_token_expires
    )
    return {"access_token": access_token, "token_type": "bearer"}

# --- 2. API Upload PDF (Chỉ Admin mới dùng được) ---
@app.post("/upload-pdf")
async def upload_pdf(
    file: UploadFile = File(...), 
    current_user: str = Depends(get_current_admin) # <--- Dòng này yêu cầu phải có Token
):
    try:
        # Lưu file vào thư mục data
        file_location = DATA_DIR / file.filename
        with open(file_location, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        # Gọi hàm ingest lại dữ liệu (từ rag_simple.py hoặc ingest.py)
        # Lưu ý: Bạn cần export hàm re-initialize từ rag_simple.py
        from .rag_simple import initialize_rag
        initialize_rag() 
        
        return {"message": f"Đã tải lên {file.filename} và cập nhật dữ liệu thành công."}
            
    except Exception as e:
        logger.error(f"Upload failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))