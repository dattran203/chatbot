import base64
import logging
from pathlib import Path
from typing import Optional

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

logger = logging.getLogger(__name__)


def get_page_image_base64(pdf_path: str, page_number: int, zoom: float = 2.0) -> Optional[str]:
    """
    Extract a page from PDF as base64-encoded PNG image.
    
    Args:
        pdf_path: Path to PDF file
        page_number: Page number (0-indexed)
        zoom: Zoom factor for rendering (higher = better quality, default 2.0)
        
    Returns:
        Base64-encoded PNG image string, or None if error
    """
    if fitz is None:
        logger.error("PyMuPDF (fitz) is not installed. Please install it: pip install PyMuPDF")
        return None
    
    try:
        if not Path(pdf_path).exists():
            logger.error(f"PDF file not found: {pdf_path}")
            return None
        
        # Open PDF
        doc = fitz.open(pdf_path)
        
        if page_number < 0 or page_number >= len(doc):
            logger.error(f"Page number {page_number} is out of range (0-{len(doc)-1})")
            doc.close()
            return None
        
        # Get page
        page = doc[page_number]
        
        # Create transformation matrix for zoom
        mat = fitz.Matrix(zoom, zoom)
        
        # Render page to pixmap
        pix = page.get_pixmap(matrix=mat)
        
        # Convert to PNG bytes
        img_bytes = pix.tobytes("png")
        
        # Encode to base64
        img_base64 = base64.b64encode(img_bytes).decode("utf-8")
        
        # Cleanup
        pix = None
        doc.close()
        
        return img_base64
        
    except Exception as e:
        logger.error(f"Error extracting page image from {pdf_path}, page {page_number}: {str(e)}")
        return None









