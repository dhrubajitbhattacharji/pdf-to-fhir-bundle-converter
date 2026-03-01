import re
import uuid
from typing import Optional


def safe_id(value: Optional[str]) -> str:
    if value:
        return re.sub(r"[^A-Za-z0-9\-.]", "-", value)[:64]
    return str(uuid.uuid4())


def clean_date(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    value = value.strip()
    if value.upper() == "YYYY-MM-DD":
        return None
    # Already valid FHIR date
    if re.match(r"^\d{4}-\d{2}-\d{2}$", value):
        return value
    # Already valid FHIR dateTime
    if re.match(r"^\d{4}-\d{2}-\d{2}T", value):
        return value
    # DD/MM/YYYY or DD-MM-YYYY
    m = re.match(r"^(\d{1,2})[/\-](\d{1,2})[/\-](\d{4})$", value)
    if m:
        day, month, year = m.group(1), m.group(2), m.group(3)
        return f"{year}-{month.zfill(2)}-{day.zfill(2)}"
    # DD-Mon-YYYY (e.g., 03-Apr-2023)
    month_map = {
        "jan": "01", "feb": "02", "mar": "03", "apr": "04",
        "may": "05", "jun": "06", "jul": "07", "aug": "08",
        "sep": "09", "oct": "10", "nov": "11", "dec": "12",
    }
    m = re.match(r"^(\d{1,2})[/\-]([A-Za-z]{3})[/\-](\d{4})", value)
    if m:
        day, mon, year = m.group(1), m.group(2).lower(), m.group(3)
        if mon in month_map:
            return f"{year}-{month_map[mon]}-{day.zfill(2)}"
    return None


def clean_string(value) -> Optional[str]:
    if value is None:
        return None
    value = str(value).strip()
    if not value:
        return None
    if value.lower() in {"n/a", "na", "null", "none", "unknown"}:
        return None
    return value


def chunk_text(text: str, chunk_chars: int = 6000, overlap: int = 500) -> list:
    if not text:
        return []
    chunks = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_chars, length)
        chunks.append(text[start:end])
        if end == length:
            break
        start = max(end - overlap, 0)
    return chunks
