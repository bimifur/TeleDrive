import asyncio
import io
import re

from fastapi.responses import Response, StreamingResponse
from PIL import Image, ImageOps

from .db import require
from .transfers import content

FORMATS = {
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "mp4": "video/mp4",
    "webm": "video/webm",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "gif": "image/gif",
    "webp": "image/webp",
    "pdf": "application/pdf",
}


def preview(remote, data, ext, range_header):
    size = data["size"]
    start, end = 0, size
    headers = {
        "Accept-Ranges": "bytes",
        "Content-Security-Policy": "default-src 'none'; sandbox",
    }
    if range_header:
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", range_header)
        if not m or not any(m.groups()):
            return Response(status_code=416)
        a, b = m.groups()
        if a:
            start = int(a)
            if b:
                end = min(end, int(b) + 1)
        else:
            start = max(0, size - int(b))
        if start >= end:
            return Response(
                status_code=416, headers={"Content-Range": f"bytes */{size}"}
            )
        headers["Content-Range"] = f"bytes {start}-{end - 1}/{size}"
    headers["Content-Length"] = str(end - start)
    return StreamingResponse(
        content(remote, data, start, end),
        status_code=206 if range_header else 200,
        media_type=FORMATS.get(ext, "text/plain"),
        headers=headers,
    )


def resize(raw):
    with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "GIF", "WEBP"]) as img:
        require(img.width * img.height < 50000000, "Image too large")
        img.thumbnail((360, 260))
        out = io.BytesIO()
        ImageOps.exif_transpose(img).convert("RGB").save(out, "WEBP", quality=78)
        return out.getvalue()


class Cache:
    def __init__(self, path):
        self.path = path
        path.mkdir(exist_ok=True)
        self.slots = asyncio.Semaphore(2)

    def trim(self, limit):
        files = sorted(
            self.path.glob("*.webp"), key=lambda f: f.stat().st_mtime, reverse=True
        )
        used = 0
        for f in files:
            size = f.stat().st_size
            if used + size > limit:
                f.unlink(missing_ok=True)
            else:
                used += size
        return used

    async def thumb(self, remote, data, limit):
        async with self.slots:
            path = self.path / (data["id"] + ".webp")
            if path.exists():
                path.touch()
                return path.read_bytes()
            require(data["size"] <= 25 * 1024**2, "Image too large")
            raw = b"".join([d async for d in content(remote, data)])
            result = await asyncio.to_thread(resize, raw)
            if limit:
                path.write_bytes(result)
                self.trim(limit)
            return result
