import hashlib
import uuid
from dataclasses import dataclass
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
from werkzeug.utils import secure_filename


class PDFValidationError(Exception):
    """Base error for invalid PDF uploads."""


class ScannedPDFError(PDFValidationError):
    """Raised when a PDF appears to be scanned/image-only with no readable text."""


@dataclass
class ProcessedPDF:
    original_filename: str
    stored_filename: str
    file_path: str
    file_size: int
    file_hash: str
    extracted_text: str
    page_count: int


def validate_and_extract_pdf(
    file_storage,
    storage_dir: Path,
    max_size_bytes: int = 5 * 1024 * 1024,
) -> ProcessedPDF:
    """Validate an uploaded PDF file, extract readable text via PyMuPDF, and save privately."""
    if file_storage is None or not getattr(file_storage, "filename", ""):
        raise PDFValidationError("Please choose a PDF file to upload.")

    original_filename = secure_filename(file_storage.filename) or "resume.pdf"
    if not original_filename.lower().endswith(".pdf"):
        raise PDFValidationError("Only PDF (.pdf) resume files are accepted.")

    raw_bytes = file_storage.read()
    file_storage.seek(0)

    if not raw_bytes:
        raise PDFValidationError("Uploaded PDF file is empty.")

    file_size = len(raw_bytes)
    if file_size > max_size_bytes:
        limit_mb = round(max_size_bytes / (1024 * 1024), 1)
        raise PDFValidationError(f"PDF file exceeds the maximum allowed size of {limit_mb} MB.")

    if not raw_bytes.lstrip().startswith(b"%PDF-"):
        raise PDFValidationError("Invalid file signature. Please upload a valid PDF document.")

    try:
        doc = fitz.open(stream=raw_bytes, filetype="pdf")
    except Exception as exc:
        raise PDFValidationError("Could not read the uploaded PDF. The file may be corrupted.") from exc

    try:
        page_count = doc.page_count
        if page_count == 0:
            raise PDFValidationError("The uploaded PDF contains zero pages.")

        text_chunks: list[str] = []
        total_images = 0
        for page in doc:
            text_chunks.append(page.get_text("text") or "")
            total_images += len(page.get_images(full=False))
    finally:
        doc.close()

    extracted_text = "\n".join(text_chunks).strip()
    non_ws_chars = len("".join(extracted_text.split()))

    if non_ws_chars == 0:
        if total_images > 0:
            raise ScannedPDFError(
                "This appears to be a scanned or image-only PDF with no selectable text. "
                "Please export your resume as a text-based PDF and try again."
            )
        raise PDFValidationError("The uploaded PDF contains no readable text.")

    if non_ws_chars < 35 and total_images > 0:
        raise ScannedPDFError(
            "This PDF appears to be mostly scanned images with insufficient readable text. "
            "Please upload a text-selectable PDF resume."
        )

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}.pdf"
    dest_path = storage_dir / stored_filename
    dest_path.write_bytes(raw_bytes)

    return ProcessedPDF(
        original_filename=original_filename,
        stored_filename=stored_filename,
        file_path=str(dest_path),
        file_size=file_size,
        file_hash=file_hash,
        extracted_text=extracted_text,
        page_count=page_count,
    )


def save_private_verification_doc(
    file_storage,
    storage_dir: Path,
    max_size_bytes: int = 5 * 1024 * 1024,
) -> dict | None:
    """Validate and privately store an optional company verification document (PDF/PNG/JPG)."""
    if file_storage is None or not getattr(file_storage, "filename", ""):
        return None

    original_filename = secure_filename(file_storage.filename)
    if not original_filename:
        return None

    ext = Path(original_filename).suffix.lower()
    allowed_exts = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
    if ext not in allowed_exts:
        raise ValueError("Verification documents must be PDF, PNG, or JPG files.")

    raw_bytes = file_storage.read()
    file_storage.seek(0)
    if not raw_bytes:
        raise ValueError("Verification document is empty.")
    if len(raw_bytes) > max_size_bytes:
        raise ValueError("Verification document exceeds the 5 MB size limit.")

    if ext == ".pdf" and not raw_bytes.lstrip().startswith(b"%PDF-"):
        raise ValueError("Uploaded PDF verification document has an invalid signature.")
    if ext == ".png" and not raw_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Uploaded PNG verification document has an invalid signature.")
    if ext in {".jpg", ".jpeg"} and not raw_bytes.startswith(b"\xff\xd8\xff"):
        raise ValueError("Uploaded JPG verification document has an invalid signature.")

    file_hash = hashlib.sha256(raw_bytes).hexdigest()
    storage_dir.mkdir(parents=True, exist_ok=True)
    stored_filename = f"{uuid.uuid4().hex}{ext}"
    dest_path = storage_dir / stored_filename
    dest_path.write_bytes(raw_bytes)

    return {
        "original_filename": original_filename,
        "stored_filename": stored_filename,
        "file_path": str(dest_path),
        "mime_type": allowed_exts[ext],
        "file_size": len(raw_bytes),
        "file_hash": file_hash,
    }
