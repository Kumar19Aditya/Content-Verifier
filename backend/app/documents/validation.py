"""Upload checks: size, type, and content.

- Size: streamed to disk with a hard limit; empty files are refused.
- Type: the extension must be .pdf or .docx, the declared content type must fit, and the
  file's own bytes must match (PDF header, DOCX zip structure).
- Content: encrypted PDFs and PDFs with active content (JavaScript, launch actions,
  embedded files) are refused. DOCX files with macros, too many parts, or a suspicious
  compression ratio (zip bomb) are refused.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from fastapi import UploadFile

from app.errors import AppError

FileKind = Literal["pdf", "docx"]
CHUNK = 1024 * 1024

EXTENSIONS: dict[str, FileKind] = {".pdf": "pdf", ".docx": "docx"}
ALLOWED_TYPES: dict[FileKind, set[str]] = {
    "pdf": {"application/pdf", "application/x-pdf"},
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"},
}
GENERIC_TYPES = {"", "application/octet-stream", "binary/octet-stream"}
MIME: dict[FileKind, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}
# PDF dictionary keys and action types that carry active content.
PDF_ACTIVE_KEYS = {"JS", "JavaScript", "Launch", "EmbeddedFile", "EmbeddedFiles", "RichMedia"}
PDF_ACTIVE_ACTIONS = {"JavaScript", "Launch", "ImportData", "RichMediaExecute"}
MAX_DOCX_ENTRIES = 2_000
MAX_COMPRESSION_RATIO = 100


@dataclass(frozen=True)
class ValidatedFile:
    temp_path: Path
    sha256: str
    size: int
    kind: FileKind
    mime: str
    original_name: str


def _reject(code: str, message: str, status: int = 422) -> AppError:
    return AppError(status, code, message)


def safe_filename(name: str) -> str:
    name = Path(name.replace("\\", "/")).name
    name = re.sub(r"[^\w.\- ()]+", "_", name).strip(" .")
    return name[:200] or "upload"


async def receive_upload(
    upload: UploadFile, temp_dir: Path, max_bytes: int, max_docx_uncompressed: int
) -> ValidatedFile:
    original = safe_filename(upload.filename or "")
    kind = EXTENSIONS.get(Path(original).suffix.lower())
    if kind is None:
        raise _reject("unsupported_type", "Only PDF and DOCX files can be uploaded.", 415)
    declared = (upload.content_type or "").split(";")[0].strip().lower()
    if declared not in ALLOWED_TYPES[kind] and declared not in GENERIC_TYPES:
        raise _reject(
            "unsupported_type",
            f"The file is named .{kind} but was sent as '{declared}'.",
            415,
        )

    await asyncio.to_thread(temp_dir.mkdir, parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4().hex}.part"
    digest = hashlib.sha256()
    size = 0
    try:
        with temp_path.open("wb") as fh:
            while block := await upload.read(CHUNK):
                size += len(block)
                if size > max_bytes:
                    raise _reject(
                        "file_too_large",
                        f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit.",
                        413,
                    )
                digest.update(block)
                fh.write(block)
        if size == 0:
            raise _reject("empty_file", "The file is empty.")
        check_content(temp_path, kind, max_docx_uncompressed)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    return ValidatedFile(
        temp_path=temp_path,
        sha256=digest.hexdigest(),
        size=size,
        kind=kind,
        mime=MIME[kind],
        original_name=original,
    )


def check_content(
    path: Path, kind: FileKind, max_docx_uncompressed: int = 200 * 1024 * 1024
) -> None:
    if kind == "pdf":
        _check_pdf(path)
    else:
        _check_docx(path, max_docx_uncompressed)


def _check_pdf(path: Path) -> None:
    data = path.read_bytes()
    if b"%PDF-" not in data[:1024]:
        raise _reject("invalid_content", "The file is not a valid PDF (no PDF header).")
    if b"%%EOF" not in data[-2048:]:
        raise _reject("invalid_content", "The PDF is incomplete (no end-of-file marker).")
    if b"/Encrypt" in data:
        raise _reject("encrypted_file", "The PDF is encrypted. Upload an unencrypted copy.")
    found = _pdf_active_content(path)
    if found:
        raise _reject(
            "active_content", f"The PDF contains active content ({found}), which is not allowed."
        )


def _pdf_active_content(path: Path) -> str | None:
    """Parse every PDF object (including compressed object streams) and look for JavaScript,
    launch actions, embedded files, or rich media. A raw byte search is not enough: compressed
    image data can contain the same bytes by chance."""
    from pdfminer.pdfdocument import PDFDocument
    from pdfminer.pdfparser import PDFParser
    from pdfminer.pdftypes import PDFStream, resolve1
    from pdfminer.psparser import PSLiteral

    def check(obj: object) -> str | None:
        attrs = obj.attrs if isinstance(obj, PDFStream) else obj
        if not isinstance(attrs, dict):
            return None
        for key in attrs:
            if key in PDF_ACTIVE_KEYS:
                return str(key)
        action = resolve1(attrs.get("S"))
        if isinstance(action, PSLiteral) and action.name in PDF_ACTIVE_ACTIONS:
            return str(action.name)
        return None

    try:
        with path.open("rb") as fh:
            document = PDFDocument(PDFParser(fh))
            for xref in document.xrefs:
                for objid in xref.get_objids():
                    try:
                        obj = document.getobj(objid)
                    except Exception:  # noqa: S112  # a damaged object; extraction reports it
                        continue
                    found = check(obj)
                    if found:
                        return found
    except Exception as exc:
        raise _reject("invalid_content", f"The PDF structure cannot be read: {exc}") from exc
    return None


def _check_docx(path: Path, max_uncompressed: int) -> None:
    if not zipfile.is_zipfile(path):
        raise _reject("invalid_content", "The file is not a valid DOCX (not a zip package).")
    try:
        with zipfile.ZipFile(path) as zf:
            infos = zf.infolist()
            names = {i.filename for i in infos}
            if len(infos) > MAX_DOCX_ENTRIES:
                raise _reject("invalid_content", "The DOCX has too many parts.")
            if "[Content_Types].xml" not in names or "word/document.xml" not in names:
                raise _reject("invalid_content", "The file is not a valid Word document.")
            total = sum(i.file_size for i in infos)
            if total > max_uncompressed:
                raise _reject("invalid_content", "The DOCX expands to an unsafe size.")
            for info in infos:
                if (
                    info.compress_size
                    and info.file_size / info.compress_size > MAX_COMPRESSION_RATIO
                ):
                    raise _reject("invalid_content", "The DOCX has a suspicious compression ratio.")
            content_types = zf.read("[Content_Types].xml").decode("utf-8", errors="replace")
            if "macroEnabled" in content_types or any(
                n.lower().endswith("vbaproject.bin") for n in names
            ):
                raise _reject("active_content", "Documents with macros are not allowed.")
    except zipfile.BadZipFile as exc:
        raise _reject("invalid_content", "The DOCX package is damaged.") from exc


def store_file(validated: ValidatedFile, upload_dir: Path) -> Path:
    """Move the checked file to content-addressed storage: <sha256>.<ext>."""
    upload_dir.mkdir(parents=True, exist_ok=True)
    final = upload_dir / f"{validated.sha256}.{validated.kind}"
    if final.exists():
        validated.temp_path.unlink(missing_ok=True)
    else:
        validated.temp_path.replace(final)
    return final


def validate_local_file(
    path: Path, temp_dir: Path, max_bytes: int, max_docx_uncompressed: int
) -> ValidatedFile:
    """Run the same checks as an HTTP upload on a file already on disk (CLI uploads)."""
    original = safe_filename(path.name)
    kind = EXTENSIONS.get(path.suffix.lower())
    if kind is None:
        raise _reject("unsupported_type", "Only PDF and DOCX files can be uploaded.", 415)
    data = path.read_bytes()
    if len(data) > max_bytes:
        raise _reject("file_too_large", "The file is larger than the upload limit.", 413)
    if not data:
        raise _reject("empty_file", "The file is empty.")
    temp_dir.mkdir(parents=True, exist_ok=True)
    temp_path = temp_dir / f"{uuid.uuid4().hex}.part"
    temp_path.write_bytes(data)
    try:
        check_content(temp_path, kind, max_docx_uncompressed)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise
    return ValidatedFile(
        temp_path=temp_path,
        sha256=hashlib.sha256(data).hexdigest(),
        size=len(data),
        kind=kind,
        mime=MIME[kind],
        original_name=original,
    )
