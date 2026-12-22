"""
Secure attachment storage abstraction.

Validates file extensions, magic/MIME hints, size limits, and prevents path
traversal by never trusting client-supplied filenames on disk.
"""
import hashlib
import os
import re
import uuid
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Tuple

from app.config import settings

ALLOWED_EXTENSIONS = {
    ".png": ("image/png", "gel_image"),
    ".jpg": ("image/jpeg", "photo"),
    ".jpeg": ("image/jpeg", "photo"),
    ".gif": ("image/gif", "photo"),
    ".webp": ("image/webp", "photo"),
    ".pdf": ("application/pdf", "protocol_doc"),
    ".csv": ("text/csv", "csv_data"),
    ".tsv": ("text/tab-separated-values", "csv_data"),
    ".txt": ("text/plain", "document"),
    ".md": ("text/markdown", "document"),
    ".json": ("application/json", "document"),
    ".gb": ("text/plain", "sequence_file"),
    ".gbk": ("text/plain", "sequence_file"),
    ".fa": ("text/plain", "sequence_file"),
    ".fasta": ("text/plain", "sequence_file"),
}


class AttachmentValidationError(ValueError):
    """Raised when an uploaded attachment violates security or policy rules."""


def sanitize_original_filename(filename: str) -> str:
    """Strip directory components and unsafe characters while keeping display readability."""
    if not filename:
        raise AttachmentValidationError("Filename cannot be empty.")
    # Check raw filename for traversal attempts
    if ".." in filename or "/" in filename or "\\" in filename:
        base = os.path.basename(filename.replace("\\", "/"))
        if not base or base in (".", ".."):
            raise AttachmentValidationError("Invalid filename.")
    else:
        base = filename
    # Replace control/unsafe characters
    safe = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip()
    if not safe or safe.startswith("."):
        raise AttachmentValidationError("Filename is invalid or hidden.")
    return safe[:200]


def validate_upload(filename: str, content: bytes, max_bytes: int | None = None) -> Tuple[str, str, str, str]:
    """
    Validate uploaded bytes and return (safe_display_name, canonical_mime, attachment_kind, sha256_hex).
    """
    limit = max_bytes if max_bytes is not None else settings.ELN_MAX_UPLOAD_BYTES
    if not content:
        raise AttachmentValidationError("Uploaded file is empty.")
    if len(content) > limit:
        raise AttachmentValidationError(
            f"File size ({len(content)} bytes) exceeds maximum limit ({limit} bytes)."
        )
    safe_name = sanitize_original_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_EXTENSIONS.keys()))
        raise AttachmentValidationError(
            f"File extension '{ext or '(none)'}' is not allowed. Allowed types: {allowed}"
        )
    canonical_mime, kind = ALLOWED_EXTENSIONS[ext]

    # Basic binary signature check for PNG/PDF/JPEG to avoid trivial extension spoofing
    if ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AttachmentValidationError("File content does not match PNG signature.")
    if ext in (".jpg", ".jpeg") and not content.startswith(b"\xff\xd8\xff"):
        raise AttachmentValidationError("File content does not match JPEG signature.")
    if ext == ".pdf" and not content.startswith(b"%PDF-"):
        raise AttachmentValidationError("File content does not match PDF signature.")

    sha256_hex = hashlib.sha256(content).hexdigest()
    return safe_name, canonical_mime, kind, sha256_hex


class StorageBackend(ABC):
    @abstractmethod
    def save(self, original_filename: str, content: bytes) -> str:
        """Persist bytes safely and return unique stored key/filename."""

    @abstractmethod
    def resolve_path(self, stored_filename: str) -> Path:
        """Resolve stored key to a verified filesystem path."""

    @abstractmethod
    def delete(self, stored_filename: str) -> None:
        """Remove stored object if present."""


class LocalFilesystemStorage(StorageBackend):
    def __init__(self, base_dir: str | None = None):
        self.base_dir = Path(base_dir or settings.ELN_UPLOAD_DIR).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def save(self, original_filename: str, content: bytes) -> str:
        ext = Path(sanitize_original_filename(original_filename)).suffix.lower()
        stored_name = f"{uuid.uuid4().hex}{ext}"
        dest = self.resolve_path(stored_name)
        dest.write_bytes(content)
        return stored_name

    def resolve_path(self, stored_filename: str) -> Path:
        if not stored_filename or "/" in stored_filename or "\\" in stored_filename or ".." in stored_filename:
            raise AttachmentValidationError("Invalid stored attachment key.")
        target = (self.base_dir / stored_filename).resolve()
        # Strict containment check prevents any path traversal escape
        if self.base_dir not in target.parents:
            raise AttachmentValidationError("Attachment path escapes storage root.")
        return target

    def delete(self, stored_filename: str) -> None:
        path = self.resolve_path(stored_filename)
        if path.exists() and path.is_file():
            path.unlink()


def get_storage_backend() -> StorageBackend:
    return LocalFilesystemStorage(settings.ELN_UPLOAD_DIR)
