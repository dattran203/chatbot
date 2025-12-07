import os
from dataclasses import dataclass
from glob import glob
from pathlib import Path
from dotenv import load_dotenv
from typing import List

# BASE_DIR = thư mục backend
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"

# load .env nếu có
load_dotenv(dotenv_path=BASE_DIR / ".env")
load_dotenv()  # fallback cwd


@dataclass
class Settings:
    # --- Cấu hình Mô hình Ngôn ngữ Lớn (LLM) ---
    MODEL_PROVIDER: str = os.getenv("MODEL_PROVIDER", "gemini")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-pro")
    
    # --- Cấu hình Embeddings (Local) ---
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")

    # --- Cấu hình Đường dẫn Dữ liệu ---
    # Đường dẫn file PDF chính (fallback)
    PDF_PATH: str = os.getenv("PDF_PATH", str(DATA_DIR / "so_tay_sinh_vien_k65.pdf"))
    # Thư mục chứa tất cả các FAISS Index
    VECTORSTORE_DIR: str = os.getenv("VECTORSTORE_DIR", str(DATA_DIR / "faiss_index"))
    CACHE_DIR: str = os.getenv("CACHE_DIR", str(DATA_DIR / "cache"))

    # --- Cấu hình API Server ---
    HOST: str = os.getenv("HOST", "0.0.0.0")
    PORT: int = int(os.getenv("PORT", "8000"))
    TOP_K: int = int(os.getenv("TOP_K", "5"))
    MAX_TOKENS: int = int(os.getenv("MAX_TOKENS", "512"))
    TEMPERATURE: float = float(os.getenv("TEMPERATURE", "0.2"))
    
    # --- Phương thức hỗ trợ cho Ingestion (MỚI) ---
    def get_all_pdf_paths(self) -> List[Path]:
        """
        Trả về danh sách tất cả các đường dẫn tuyệt đối của file PDF trong DATA_DIR.
        Sử dụng cho logic tự động Ingestion đa nguồn.
        """
        # Trả về danh sách các đối tượng Path đã được resolved
        return [Path(p).resolve() for p in glob(str(DATA_DIR / "*.pdf"))]
    

    def get_pdf_path(self) -> str:
        """
        Trả về đường dẫn tuyệt đối của file PDF ưu tiên (dùng cho các chức năng cũ 
        hoặc khi chỉ cần 1 file PDF).
        """
        # Nếu PDF_PATH tồn tại thì dùng
        if self.PDF_PATH and os.path.exists(self.PDF_PATH):
            return str(Path(self.PDF_PATH).resolve())
        # Nếu không thì tìm file PDF mới nhất trong data
        candidates = list(sorted(
            glob(str(DATA_DIR / "*.pdf")),
            key=lambda p: os.path.getmtime(p),
            reverse=True
        ))
        if candidates:
            return str(Path(candidates[0]).resolve())
        # Trả về đường dẫn mặc định nếu không tìm thấy gì (có thể dẫn đến lỗi nếu file không tồn tại)
        return str(Path(self.PDF_PATH).resolve())

    def get_vectorstore_dir(self) -> str:
        """
        Trả về đường dẫn thư mục FAISS dành cho file PDF ưu tiên.
        """
        base_dir = Path(self.VECTORSTORE_DIR)
        
        try:
            # Lấy tên stem của PDF ưu tiên để đặt tên thư mục con
            pdf_path = Path(self.get_pdf_path())
            stem = pdf_path.stem
            return str((base_dir / stem).resolve())
        except Exception:
            # Fallback nếu get_pdf_path không tìm thấy file nào
            return str((base_dir / "default_index").resolve())


def get_settings() -> Settings:
    return Settings()


# Export BASE_DIR and DATA_DIR for use in other modules
__all__ = ["Settings", "get_settings", "BASE_DIR", "DATA_DIR"]