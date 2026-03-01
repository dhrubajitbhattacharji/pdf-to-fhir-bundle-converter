import base64
from typing import List, Optional


def pdf_to_single_image_b64(pdf_path: str, page_num: int = 0) -> Optional[str]:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return None

    doc = fitz.open(pdf_path)
    if doc.page_count == 0 or page_num >= doc.page_count:
        return None
    page = doc.load_page(page_num)
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    png_bytes = pix.tobytes("png")
    return base64.b64encode(png_bytes).decode("ascii")


def extract_text_per_page(pdf_path: str) -> List[str]:
    try:
        from pypdf import PdfReader
    except ImportError:
        return []

    reader = PdfReader(pdf_path)
    pages = []
    for page in reader.pages:
        text = page.extract_text() or ""
        pages.append(text.strip())
    return pages
