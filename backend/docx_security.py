from __future__ import annotations

import io
import re
import zipfile
from pathlib import PurePosixPath

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from fastapi import UploadFile

from .config import Settings


DOCX_MEDIA_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document"
)
_MAIN_DOCUMENT_CONTENT_TYPE = (
    "application/vnd.openxmlformats-officedocument."
    "wordprocessingml.document.main+xml"
)
_OFFICE_DOCUMENT_RELATIONSHIP = (
    "http://schemas.openxmlformats.org/officeDocument/"
    "2006/relationships/officeDocument"
)
_REQUIRED_PARTS = {
    "[Content_Types].xml",
    "_rels/.rels",
    "word/document.xml",
}


class UploadTooLargeError(ValueError):
    pass


async def read_upload_limited(upload: UploadFile, max_bytes: int) -> bytes:
    declared_size = getattr(upload, "size", None)
    if isinstance(declared_size, int) and declared_size > max_bytes:
        raise UploadTooLargeError(
            f"The uploaded DOCX exceeds the {max_bytes}-byte limit."
        )

    content = bytearray()
    while True:
        chunk = await upload.read(64 * 1024)
        if not chunk:
            break
        if len(content) + len(chunk) > max_bytes:
            raise UploadTooLargeError(
                f"The uploaded DOCX exceeds the {max_bytes}-byte limit."
            )
        content.extend(chunk)
    if not content:
        raise ValueError("The uploaded DOCX is empty.")
    return bytes(content)


def _safe_part_name(name: str) -> str:
    if "\\" in name:
        raise ValueError("The DOCX contains an invalid ZIP part path.")
    path = PurePosixPath(name)
    if (
        path.is_absolute()
        or ".." in path.parts
        or not name
        or re.match(r"^[A-Za-z]:", name)
    ):
        raise ValueError("The DOCX contains an unsafe ZIP part path.")
    return str(path)


def _validate_content_types(archive: zipfile.ZipFile) -> None:
    root = ElementTree.fromstring(archive.read("[Content_Types].xml"))
    document_override = next(
        (
            element
            for element in root
            if element.tag.endswith("Override")
            and element.attrib.get("PartName") == "/word/document.xml"
        ),
        None,
    )
    if (
        document_override is None
        or document_override.attrib.get("ContentType")
        != _MAIN_DOCUMENT_CONTENT_TYPE
    ):
        raise ValueError(
            "The ZIP package is not a standard DOCX main document."
        )


def _validate_root_relationships(archive: zipfile.ZipFile) -> None:
    root = ElementTree.fromstring(archive.read("_rels/.rels"))
    valid_relationship = any(
        element.tag.endswith("Relationship")
        and element.attrib.get("Type") == _OFFICE_DOCUMENT_RELATIONSHIP
        and element.attrib.get("Target", "").lstrip("/")
        == "word/document.xml"
        for element in root
    )
    if not valid_relationship:
        raise ValueError(
            "The DOCX package is missing its main document relationship."
        )


def validate_docx_package(content: bytes, settings: Settings) -> None:
    if not content.startswith(b"PK"):
        raise ValueError("The uploaded file is not a ZIP-based DOCX package.")
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            entries = archive.infolist()
            if len(entries) > settings.docx_max_entries:
                raise ValueError("The DOCX contains too many ZIP entries.")

            normalized_names: set[str] = set()
            total_uncompressed = 0
            total_compressed = 0
            for entry in entries:
                name = _safe_part_name(entry.filename)
                if name in normalized_names:
                    raise ValueError("The DOCX contains duplicate ZIP parts.")
                normalized_names.add(name)
                if entry.flag_bits & 0x1:
                    raise ValueError(
                        "Encrypted DOCX ZIP entries are not supported."
                    )
                total_uncompressed += entry.file_size
                total_compressed += entry.compress_size
                if total_uncompressed > settings.docx_max_uncompressed_bytes:
                    raise ValueError(
                        "The DOCX expands beyond the configured safety limit."
                    )
                if (
                    entry.file_size > 1024 * 1024
                    and entry.file_size / max(entry.compress_size, 1)
                    > settings.docx_max_compression_ratio
                ):
                    raise ValueError(
                        "The DOCX contains a suspiciously compressed ZIP entry."
                    )

            if not _REQUIRED_PARTS.issubset(normalized_names):
                raise ValueError(
                    "The ZIP package is missing required DOCX parts."
                )
            if any(
                name.casefold().endswith("vbaproject.bin")
                for name in normalized_names
            ):
                raise ValueError("Macro-enabled Word packages are not accepted.")
            if (
                total_uncompressed > 1024 * 1024
                and total_uncompressed / max(total_compressed, 1)
                > settings.docx_max_compression_ratio
            ):
                raise ValueError(
                    "The DOCX has a suspicious overall compression ratio."
                )

            _validate_content_types(archive)
            _validate_root_relationships(archive)
            if archive.testzip() is not None:
                raise ValueError("The DOCX ZIP package failed its CRC check.")
    except (
        zipfile.BadZipFile,
        zipfile.LargeZipFile,
        DefusedXmlException,
        ElementTree.ParseError,
        KeyError,
        RuntimeError,
    ) as exc:
        raise ValueError(
            "The uploaded file is not a valid DOCX package."
        ) from exc
