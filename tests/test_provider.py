import io
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from app.db import Problem
from app.telegram import Telegram, errors, types
from app.transfers import Slice


async def test_telegram_login_and_wait(tmp_path):
    service = Telegram(tmp_path)
    service.client = AsyncMock()
    service.connect = AsyncMock()
    service.authorized = AsyncMock()
    p = SimpleNamespace(
        phone="+0000000", api_id=1, api_hash="a" * 32, code="0000", password="isolated"
    )
    service.client.send_code_request.return_value = SimpleNamespace(
        phone_code_hash="only-in-memory"
    )
    await service.login("credentials", p)
    assert service.stage == "code"
    service.client.sign_in.side_effect = [errors.SessionPasswordNeededError(None), None]
    await service.login("code", p)
    assert service.stage == "password"
    await service.login("password", p)
    service.authorized.assert_awaited_once()
    service.client.send_code_request.side_effect = errors.FloodWaitError(
        None, capture=7
    )
    with pytest.raises(errors.FloodWaitError):
        await service.login("credentials", p)
    assert not service.vault.path.exists()


async def test_send_and_delete_guard(tmp_path):
    service = Telegram(tmp_path)
    service.files = object()
    service.client = AsyncMock()

    async def upload(file, **kwargs):
        assert file.read(524288) == b"bytes"
        return types.InputFile(
            id=123, parts=1, name=kwargs["file_name"], md5_checksum=""
        )

    service.client.upload_file.side_effect = upload
    m = SimpleNamespace(id=12, raw_text="unrelated", document=SimpleNamespace(size=5))
    service.client.send_file.return_value = m
    assert (
        await service.send(
            Slice(io.BytesIO(b"bytes"), 5), 5, "file.txt", "TD-file/id/0", None
        )
        == 12
    )
    service.client.get_messages.return_value = m
    part = {"mid": 12, "tag": "TD-file/id/0", "size": 5}
    with pytest.raises(Problem):
        await service.delete([part])
    service.client.delete_messages.assert_not_awaited()
    m.raw_text = "TD-file/id/0"
    await service.delete([part])
    service.client.delete_messages.assert_awaited_once_with(service.files, [12])


async def test_part_offsets(tmp_path):
    service = Telegram(tmp_path)
    service.source = AsyncMock()
    body = b"x" * 524288 + b"abcdef"

    class Source:
        def iter_download(self, m, offset, request_size):
            assert offset % request_size == 0
            self.offset = offset
            return self

        def __aiter__(self):
            return self

        async def __anext__(self):
            if self.offset >= len(body):
                raise StopAsyncIteration
            piece = body[self.offset : self.offset + 524288]
            self.offset += len(piece)
            return piece

        async def close(self):
            pass

    service.client = Source()
    assert b"".join([b async for b in service.stream({}, 524285, 524291)]) == b"xxxabc"


def test_image_preview():
    from app.media import resize
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (800, 500)).save(buf, "PNG")
    assert Image.open(io.BytesIO(resize(buf.getvalue()))).size == (360, 225)
