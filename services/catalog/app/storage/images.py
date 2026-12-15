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
                                 timeout=httpx.Timeout(10.0, connect=3.0),
                                 # Uploads are rare and the path crosses an SSH tunnel: a kept-alive connection
                                 # that went stale while idle would hang the next upload, so never reuse one.
                                 limits=httpx.Limits(max_keepalive_connections=0))

    def put(self, key: str, data: bytes, content_type: str) -> None:
        last: Exception | None = None
        for attempt in (1, 2):   # PUT of the same bytes under the same name is idempotent, so one retry is safe
            try:
                r = self.http.put(f"/{key}", content=data, headers={"Content-Type": content_type})
                r.raise_for_status()
                return
            except httpx.TransportError as exc:   # tunnel hiccup: try once more
                last = exc
            except Exception as exc:              # wrong password, disk full...: retrying will not help
                last = exc
                break
        log.warning("image upload failed: %s", last)
        raise UpstreamUnavailable("image storage unavailable") from last

    def delete(self, key: str) -> None:
        try:
            self.http.delete(f"/{key}")
        except Exception as exc:   # an orphan file is harmless; the product row is the truth
            log.warning("image delete failed: %s", exc)
