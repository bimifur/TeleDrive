import asyncio
import io
import json
import os
import time
from typing import Protocol

from telethon import TelegramClient, errors, functions, types
from telethon.sessions import StringSession

from .db import Problem, dump, require


class StorageProvider(Protocol):
    key: str
    limit: int

    async def publish(self, tag: str, data: bytes) -> int: ...
    async def history(self, after: int) -> list: ...
    async def fetch(self, mid: int) -> bytes: ...
    async def send(self, file, size, name, tag, progress) -> int: ...
    def stream(self, part, start, end): ...
    async def delete(self, parts): ...


class Vault:
    def __init__(self, path):
        self.path = path

    def load(self):
        if not self.path.exists():
            return {}
        import win32crypt

        return json.loads(
            win32crypt.CryptUnprotectData(self.path.read_bytes(), None, None, None, 1)[
                1
            ]
        )

    def save(self, obj):
        import win32crypt

        tmp = self.path.with_suffix(".tmp")
        tmp.write_bytes(
            win32crypt.CryptProtectData(
                dump(obj).encode(), "TeleDrive", None, None, None, 1
            )
        )
        os.replace(tmp, self.path)


def error_name(ex):
    if isinstance(ex, Problem):
        return str(ex)
    if isinstance(ex, (errors.FloodWaitError, errors.FloodPremiumWaitError)):
        return "FloodWait " + str(ex.seconds)
    if isinstance(ex, (OSError, asyncio.TimeoutError)):
        return "Network or disk error"
    return type(ex).__name__


class Telegram:
    def __init__(self, home):
        self.vault = Vault(home / "session.dpapi")
        self.client = None
        self.user = None
        self.stage = "credentials"
        self.limit = 1900 * 1024**2
        self.ads = []
        self.ad_items = []
        self.ads_time = 0
        self.secret = {}
        self.channels = {}
        self.storage = None
        self.phone = None

    async def connect(self, secret):
        if self.client:
            await self.client.disconnect()
        self.secret = secret
        self.client = TelegramClient(
            StringSession(secret.get("session")),
            secret["api_id"],
            secret["api_hash"],
            device_model="TeleDrive Windows",
            app_version="0.1.0",
            flood_sleep_threshold=0,
            request_retries=2,
            connection_retries=2,
        )
        await asyncio.wait_for(self.client.connect(), 30)

    async def resume(self):
        secret = self.vault.load()
        if not secret.get("session"):
            return
        await self.connect(secret)
        await self.authorized()

    async def authorized(self):
        user = await self.client.get_me()
        if not user:
            self.forget()
            raise Problem("Session revoked")
        self.user = {
            "id": user.id,
            "name": user.first_name or user.username or str(user.id),
        }
        self.stage = "storage"
        self.secret.update(session=self.client.session.save())
        self.vault.save(self.secret)
        self.phone = None
        cfg = await self.client(functions.help.GetAppConfigRequest(hash=0))
        values = {
            v.key: v.value.value
            for v in getattr(getattr(cfg, "config", None), "value", [])
            if isinstance(v.value, types.JsonNumber)
        }
        count = int(
            values.get(
                "upload_max_fileparts_premium"
                if user.premium
                else "upload_max_fileparts_default",
                4000,
            )
        )
        self.limit = count * 524288
        require(self.limit > 0)
        if self.secret.get("pair"):
            await self.list_channels()
            await self.choose(*self.secret["pair"])

    async def login(self, step, p):
        if step == "credentials":
            require(
                0 < p.api_id < 2**31 and len(p.api_hash) == 32 and p.phone,
                "Invalid credentials",
            )
            await self.connect({"api_id": p.api_id, "api_hash": p.api_hash})
            self.phone = p.phone
            self.sent = await self.client.send_code_request(self.phone)
            self.stage = "code"
        elif step == "code" and self.stage == "code":
            try:
                await self.client.sign_in(
                    self.phone, p.code, phone_code_hash=self.sent.phone_code_hash
                )
            except errors.SessionPasswordNeededError:
                self.stage = "password"
                return
            await self.authorized()
        elif step == "password" and self.stage == "password":
            await self.client.sign_in(password=p.password)
            await self.authorized()
        else:
            raise Problem("Wrong state")

    def forget(self):
        self.vault.path.unlink(missing_ok=True)
        self.stage = "credentials"
        self.user = self.storage = self.phone = None
        self.ad_items = []
        self.secret = {}
        self.channels = {}
        self.ads = []
        self.ads_time = 0

    async def logout(self):
        if self.client:
            if self.user:
                require(await self.client.log_out(), "Logout failed")
            await self.client.disconnect()
        self.forget()

    @staticmethod
    def suitable(ch):
        return (
            isinstance(ch, types.Channel)
            and ch.broadcast
            and ch.creator
            and not ch.username
            and not getattr(ch, "usernames", [])
            and not ch.left
        )

    async def list_channels(self):
        self.channels = {
            d.entity.id: d.entity
            async for d in self.client.iter_dialogs()
            if self.suitable(d.entity)
        }
        return [{"id": i, "name": e.title} for i, e in self.channels.items()]

    async def choose(self, files, metadata):
        require(not files or files != metadata, "Different channels required")
        pair = []
        for id, title in [
            (files, "TeleDrive Storage"),
            (metadata, "TeleDrive Metadata"),
        ]:
            if id:
                require(id in self.channels, "Channel unavailable")
                ch = await self.client.get_entity(self.channels[id])
            else:
                result = await self.client(
                    functions.channels.CreateChannelRequest(
                        title=title, about="TeleDrive", broadcast=True
                    )
                )
                ch = result.chats[0]
                self.channels[ch.id] = ch
            require(self.suitable(ch), "Channel unavailable")
            full = await self.client(functions.channels.GetFullChannelRequest(ch))
            require(
                full.full_chat.participants_count == 1
                and not getattr(full.full_chat, "ttl_period", None),
                "Channel must be private, solo and without auto-delete",
            )
            pair.append(ch)
        self.files, self.meta = pair
        self.key = f"{self.user['id']}-{self.files.id}-{self.meta.id}"
        self.storage = [{"id": c.id, "name": c.title} for c in pair]
        self.ads_time = 0

    def remember(self):
        self.secret["pair"] = [self.files.id, self.meta.id]
        self.vault.save(self.secret)
        self.stage = "ready"

    async def sponsored(self):
        if time.monotonic() - self.ads_time < 300 and self.ads_time:
            return self.ads
        batch = await self.client(
            functions.messages.GetSponsoredMessagesRequest(peer=self.files)
        )
        self.ads = [
            {"text": m.message, "title": m.title, "url": m.url, "index": i}
            for i, m in enumerate(getattr(batch, "messages", []))
        ]
        self.ad_items = getattr(batch, "messages", [])
        self.ads_time = time.monotonic()
        return self.ads

    async def ad_event(self, index, click):
        m = self.ad_items[index]
        request = (
            functions.messages.ClickSponsoredMessageRequest
            if click
            else functions.messages.ViewSponsoredMessageRequest
        )
        await self.client(request(random_id=m.random_id))

    async def history(self, after):
        return [
            (m.id, m.raw_text or "")
            async for m in self.client.iter_messages(
                self.meta, min_id=after, reverse=True
            )
            if (m.raw_text or "").startswith("TeleDrive/")
        ]

    async def fetch(self, mid):
        m = await self.client.get_messages(self.meta, ids=mid)
        require(m and m.document, "Missing metadata")
        return await self.client.download_media(m, bytes)

    async def publish(self, tag, data):
        buf = io.BytesIO(data)
        buf.name = "catalog.json.gz"
        m = await self.client.send_file(
            self.meta,
            buf,
            caption=tag,
            force_document=True,
            parse_mode=None,
            silent=True,
        )
        return m.id

    async def send(self, file, size, name, tag, progress):
        handle = await self.client.upload_file(
            file,
            file_size=size,
            file_name=name,
            part_size_kb=512,
            progress_callback=progress,
        )
        m = await self.client.send_file(
            self.files,
            handle,
            force_document=True,
            caption=tag,
            parse_mode=None,
            attributes=[types.DocumentAttributeFilename(name)],
            silent=True,
        )
        require(m.document and m.document.size == size, "Incomplete upload")
        return m.id

    async def saved(self, before):
        return [
            {
                "id": m.id,
                "name": m.file.name or f"file-{m.id}{m.file.ext or ''}",
                "size": m.file.size,
            }
            async for m in self.client.iter_messages(
                "me",
                offset_id=before,
                limit=50,
                filter=types.InputMessagesFilterDocument(),
            )
            if m.document
        ]

    async def source(self, part):
        m = await self.client.get_messages(
            "me" if part.get("saved") else self.files, ids=part["mid"]
        )
        require(
            m
            and m.document
            and m.document.size == part["size"]
            and (part.get("saved") or m.raw_text == part["tag"]),
            "Missing document",
        )
        return m

    async def stream(self, part, start, end):
        m = await self.source(part)
        unit = 524288
        skip = start % unit
        remain = end - start
        it = self.client.iter_download(m, offset=start - skip, request_size=unit)
        try:
            async for data in it:
                chunk = bytes(data[skip : skip + remain])
                skip = 0
                yield chunk
                remain -= len(chunk)
                if remain <= 0:
                    break
            require(remain == 0, "Incomplete download")
        finally:
            await it.close()

    async def delete(self, parts):
        for part in parts:
            require(not part.get("saved") and part["tag"].startswith("TD-file/"))
            m = await self.client.get_messages(self.files, ids=part["mid"])
            if m:
                require(
                    m.raw_text == part["tag"]
                    and m.document
                    and m.document.size == part["size"],
                    "Wrong document",
                )
                await self.client.delete_messages(self.files, [m.id])
