"""Bounded, request-scoped validation of synthetic document images.

Multipart parsers can spool to disk before an UploadFile reaches application
code. Callers must account for that deployment behavior; raw body streaming
avoids parser spooling. No function here promises physical memory zeroization.
"""

from collections.abc import AsyncIterable
from collections.abc import Callable
from dataclasses import dataclass, field
from io import BytesIO
import asyncio
from threading import BoundedSemaphore, Event

from fastapi import UploadFile
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import MAX_IMAGE_BYTES, MAX_IMAGE_PIXELS, SUPPORTED_IMAGE_MIME_TYPES
from app.services.admission import AdmissionController

_FORMAT_BY_MIME = {
    "image/jpeg": ("JPEG", b"\xff\xd8\xff"),
    "image/png": ("PNG", b"\x89PNG\r\n\x1a\n"),
    "image/webp": ("WEBP", b"RIFF"),
}
_IMAGE_WORKERS = BoundedSemaphore(2)
_IMAGE_SUBMISSIONS = AdmissionController(2, 4, 30)


class MediaValidationError(ValueError):
    """Safe image rejection without input contents, names or paths."""


@dataclass(frozen=True, repr=False)
class ValidatedImage:
    """Validated original bytes kept only in the caller's request scope."""

    content: bytes = field(repr=False)
    mime_type: str
    width: int
    height: int


def _decode_image(content: bytes, mime_type: str) -> ValidatedImage:
    """Check magic bytes, dimensions, file structure and decoded pixels."""
    expected_format, magic = _FORMAT_BY_MIME[mime_type]
    if not content.startswith(magic):
        raise MediaValidationError("Invalid image content.")
    if mime_type == "image/webp" and content[8:12] != b"WEBP":
        raise MediaValidationError("Invalid image content.")
    try:
        with BytesIO(content) as source:
            with Image.open(source) as image:
                if (
                    image.format != expected_format
                    or image.width <= 0 or image.height <= 0
                    or image.width * image.height > MAX_IMAGE_PIXELS
                    or getattr(image, "n_frames", 1) != 1
                ):
                    raise MediaValidationError("Invalid image content.")
                image.verify()
        with BytesIO(content) as source:
            with Image.open(source) as image:
                image.load()
                return ValidatedImage(content, mime_type, image.width, image.height)
    except (
        OSError, ValueError, SyntaxError, EOFError,
        UnidentifiedImageError, Image.DecompressionBombError,
    ):
        raise MediaValidationError("Invalid image content.") from None


async def _run_image_worker(operation: Callable[[], ValidatedImage]) -> ValidatedImage:
    """Keep CPU capacity until work ends and skip cancelled queued jobs."""
    async with _IMAGE_SUBMISSIONS.slot():
        cancelled = Event()

        def run() -> ValidatedImage | None:
            with _IMAGE_WORKERS:
                if cancelled.is_set():
                    return None
                return operation()

        worker = asyncio.create_task(asyncio.to_thread(run))
        try:
            result = await asyncio.shield(worker)
        except asyncio.CancelledError:
            cancelled.set()
            try:
                await asyncio.shield(worker)
            except Exception:
                pass
            raise
        if result is None:
            raise MediaValidationError("Image processing unavailable.")
        return result


async def read_image_stream(
    chunks: AsyncIterable[bytes], mime_type: str, *, content_length: int | None = None
) -> ValidatedImage:
    """Read an image with a hard byte cap before decoding any pixels."""
    if type(mime_type) is not str or mime_type not in SUPPORTED_IMAGE_MIME_TYPES:
        raise MediaValidationError("Unsupported image type.")
    if content_length is not None and (
        type(content_length) is not int or content_length < 0
        or content_length > MAX_IMAGE_BYTES
    ):
        raise MediaValidationError("Image exceeds the allowed size.")
    buffer = bytearray()
    try:
        async for chunk in chunks:
            if type(chunk) is not bytes or len(chunk) > MAX_IMAGE_BYTES - len(buffer):
                raise MediaValidationError("Image exceeds the allowed size.")
            buffer.extend(chunk)
        if not buffer:
            raise MediaValidationError("Invalid image content.")
        content = bytes(buffer)
        return await _run_image_worker(lambda: _decode_image(content, mime_type))
    finally:
        buffer.clear()


def _prepare_png(image: ValidatedImage) -> ValidatedImage:
    """Apply EXIF orientation and encode pixels as metadata-free PNG."""
    try:
        with BytesIO(image.content) as source, Image.open(source) as decoded:
            oriented = ImageOps.exif_transpose(decoded)
            if oriented.mode == "P":
                oriented = oriented.convert("RGBA")
            elif oriented.mode not in {"1", "L", "LA", "RGB", "RGBA"}:
                oriented = oriented.convert(
                    "RGBA" if "A" in oriented.getbands() else "RGB"
                )
            oriented.info.clear()
            with BytesIO() as output:
                oriented.save(output, format="PNG")
                content = output.getvalue()
            if len(content) > MAX_IMAGE_BYTES:
                raise MediaValidationError("Prepared image exceeds the allowed size.")
            return ValidatedImage(content, "image/png", oriented.width, oriented.height)
    except (OSError, ValueError, SyntaxError, EOFError, UnidentifiedImageError):
        raise MediaValidationError("Image preparation failed.") from None


async def prepare_image(image: ValidatedImage) -> ValidatedImage:
    """Strip metadata and normalize orientation without lossy re-encoding."""
    if type(image) is not ValidatedImage:
        raise MediaValidationError("Invalid image content.")
    return await _run_image_worker(lambda: _prepare_png(image))


async def read_upload_image(upload: UploadFile) -> ValidatedImage:
    """Read a multipart upload and close its possibly spooled temp file."""
    async def chunks() -> AsyncIterable[bytes]:
        while part := await upload.read(64_000):
            yield part

    try:
        return await read_image_stream(chunks(), upload.content_type or "")
    except OSError:
        raise MediaValidationError("Image upload unavailable.") from None
    finally:
        try:
            await upload.close()
        except OSError:
            raise MediaValidationError("Image upload unavailable.") from None
