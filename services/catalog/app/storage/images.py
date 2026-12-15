"""Product pictures on a remote file store (nginx WebDAV). Browsers read them through the frontend's /media/
proxy without credentials; only this service holds the write password."""
import logging

import httpx

from app.core.config import get_settings
from app.exceptions.errors import UpstreamUnavailable

log = logging.getLogger(__name__)


class ImageStore:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        s = get_settings()
        self.http = httpx.Client(base_url=s.images_store_url.rstrip("/"), transport=transport,
                                 auth=(s.images_store_user, s.images_store_password),
                                 timeout=httpx.Timeout(10.0, connect=3.0))

    def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            r = self.http.put(f"/{key}", content=data, headers={"Content-Type": content_type})
            r.raise_for_status()
        except Exception as exc:   # tunnel down, wrong password, disk full...
            log.warning("image upload failed: %s", exc)
            raise UpstreamUnavailable("image storage unavailable") from exc

    def delete(self, key: str) -> None:
        try:
            self.http.delete(f"/{key}")
        except Exception as exc:   # an orphan file is harmless; the product row is the truth
            log.warning("image delete failed: %s", exc)
