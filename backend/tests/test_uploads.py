"""Synthetic image tests for bounded request-scoped ingestion."""

import asyncio
from threading import Event, Lock
from collections.abc import AsyncIterator
from io import BytesIO

import pytest
from fastapi import UploadFile
from PIL import Image, PngImagePlugin
from starlette.datastructures import Headers

from app.ai.provider import ImageRequest
from app.utils import uploads
from app.utils.uploads import (
    MediaValidationError, prepare_image, read_image_stream, read_upload_image,
)


def synthetic_image(image_format: str = "PNG") -> bytes:
    """Encode a tiny synthetic image without personal content."""
    with BytesIO() as stream:
        with Image.new("RGB", (10, 10), color="white") as image:
            image.save(stream, format=image_format)
        return stream.getvalue()


async def chunks(content: bytes) -> AsyncIterator[bytes]:
    """Yield small chunks to exercise bounded accumulation."""
    for offset in range(0, len(content), 7):
        yield content[offset:offset + 7]


@pytest.mark.parametrize("image_format,mime", [
    ("PNG", "image/png"), ("JPEG", "image/jpeg"), ("WEBP", "image/webp"),
])
def test_accepts_supported_synthetic_images(image_format: str, mime: str) -> None:
    """Decode and validate supported formats without storing a file."""
    content = synthetic_image(image_format)
    result = asyncio.run(read_image_stream(chunks(content), mime))
    assert result.mime_type == mime
    assert (result.width, result.height) == (10, 10)
    assert result.content == content
    assert content.hex() not in repr(result)


@pytest.mark.parametrize("mime,content", [
    ("application/pdf", b"%PDF"),
    ("image/jpeg", b"\x89PNG\r\n\x1a\n"),
    ("image/png", b"\x89PNG\r\n\x1a\ncorrupt"),
])
def test_rejects_unsupported_mismatched_or_corrupt_images(
    mime: str, content: bytes
) -> None:
    """Use controlled errors without including raw bytes or filenames."""
    with pytest.raises(MediaValidationError) as error:
        asyncio.run(read_image_stream(chunks(content), mime))
    assert content.hex() not in str(error.value)


def test_rejects_declared_and_actual_oversize() -> None:
    """Check declared size before reading and actual bytes while streaming."""
    with pytest.raises(MediaValidationError):
        asyncio.run(read_image_stream(
            chunks(b""), "image/png", content_length=uploads.MAX_IMAGE_BYTES + 1
        ))
    with pytest.raises(MediaValidationError):
        asyncio.run(read_image_stream(
            chunks(b"x" * (uploads.MAX_IMAGE_BYTES + 1)), "image/png"
        ))


def test_rejects_pixel_bomb_before_full_decode(monkeypatch: pytest.MonkeyPatch) -> None:
    """Reject dimensions exceeding the configured pixel cap."""
    monkeypatch.setattr(uploads, "MAX_IMAGE_PIXELS", 50)
    with pytest.raises(MediaValidationError):
        asyncio.run(read_image_stream(chunks(synthetic_image()), "image/png"))


def test_multipart_file_is_closed_on_success_and_failure() -> None:
    """Close UploadFile, including its possible temporary spool, on every path."""
    for content, success in ((synthetic_image(), True), (b"invalid", False)):
        file = BytesIO(content)
        upload = UploadFile(
            file=file, filename="synthetic.png",
            headers=Headers({"content-type": "image/png"}),
        )
        if success:
            asyncio.run(read_upload_image(upload))
        else:
            with pytest.raises(MediaValidationError):
                asyncio.run(read_upload_image(upload))
        assert file.closed


def test_image_provider_request_excludes_sensitive_bytes_from_repr() -> None:
    """Require validated image objects and safe request representations."""
    image = asyncio.run(read_image_stream(chunks(synthetic_image()), "image/png"))
    request = ImageRequest(image, "si", "F04")
    assert "content" not in repr(request)
    assert image.content.hex() not in repr(request)
    with pytest.raises(ValueError):
        ImageRequest(object())


def test_image_preparation_removes_exif_and_applies_orientation() -> None:
    """Strip metadata using lossless PNG pixels and honor camera orientation."""
    with BytesIO() as stream:
        image = Image.new("RGB", (4, 2), "white")
        exif = Image.Exif()
        exif[274] = 6
        image.save(stream, format="JPEG", exif=exif)
        original = stream.getvalue()
    validated = asyncio.run(read_image_stream(chunks(original), "image/jpeg"))
    prepared = asyncio.run(prepare_image(validated))
    assert prepared.mime_type == "image/png"
    assert (prepared.width, prepared.height) == (2, 4)
    with Image.open(BytesIO(prepared.content)) as decoded:
        assert not decoded.getexif()


def test_preparation_removes_png_text_and_xmp() -> None:
    """Keep synthetic text and XMP metadata out of provider-bound pixels."""
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("Comment", "synthetic-private-comment")
    metadata.add_itxt("XML:com.adobe.xmp", "synthetic-private-xmp")
    with BytesIO() as stream:
        Image.new("RGBA", (3, 2), (255, 255, 255, 120)).save(
            stream, format="PNG", pnginfo=metadata
        )
        original = stream.getvalue()
    validated = asyncio.run(read_image_stream(chunks(original), "image/png"))
    prepared = asyncio.run(prepare_image(validated))
    assert b"synthetic-private" not in prepared.content
    with Image.open(BytesIO(prepared.content)) as decoded:
        assert decoded.mode == "RGBA"
        assert decoded.getpixel((0, 0))[3] == 120
        assert "Comment" not in decoded.info
        assert "XML:com.adobe.xmp" not in decoded.info


def test_preparation_does_not_retain_embedded_color_profile() -> None:
    """Prevent Pillow from copying source ICC metadata into provider bytes."""
    with BytesIO() as stream:
        Image.new("RGB", (3, 2), "white").save(
            stream, format="PNG", icc_profile=b"synthetic-private-profile"
        )
        original = stream.getvalue()
    validated = asyncio.run(read_image_stream(chunks(original), "image/png"))
    prepared = asyncio.run(prepare_image(validated))
    assert b"synthetic-private-profile" not in prepared.content
    with Image.open(BytesIO(prepared.content)) as decoded:
        assert "icc_profile" not in decoded.info


def test_cancelled_image_worker_keeps_capacity_until_it_finishes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A cancelled waiter cannot free a running worker's CPU slot early."""
    entered = Event()
    release = Event()
    lock = Lock()
    calls = 0

    def blocked_decode(content: bytes, mime_type: str) -> uploads.ValidatedImage:
        nonlocal calls
        with lock:
            calls += 1
            if calls == 2:
                entered.set()
        release.wait(5)
        return uploads.ValidatedImage(content, mime_type, 1, 1)

    monkeypatch.setattr(uploads, "_decode_image", blocked_decode)

    async def run() -> None:
        first = asyncio.create_task(read_image_stream(chunks(b"one"), "image/png"))
        second = asyncio.create_task(read_image_stream(chunks(b"two"), "image/png"))
        assert await asyncio.to_thread(entered.wait, 2)
        first.cancel()
        third = asyncio.create_task(read_image_stream(chunks(b"three"), "image/png"))
        await asyncio.sleep(0)
        assert calls == 2
        third.cancel()
        with pytest.raises(asyncio.CancelledError):
            await third
        release.set()
        with pytest.raises(asyncio.CancelledError):
            await first
        await second
        assert calls == 2

    asyncio.run(run())


def test_upload_file_is_closed_on_cancellation() -> None:
    """Ensure request cancellation does not leave an upload handle open."""
    class InterruptedUpload:
        content_type = "image/png"
        closed = False

        async def read(self, _size: int) -> bytes:
            raise asyncio.CancelledError

        async def close(self) -> None:
            self.closed = True

    upload = InterruptedUpload()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(read_upload_image(upload))
    assert upload.closed
