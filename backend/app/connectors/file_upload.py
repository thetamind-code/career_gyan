from datetime import datetime

from ..processing.ingest import iter_frames, preview
from .base import BaseIngestionConnector, RawAccount, RawContent, register


@register("file", "instagram", "facebook", "youtube")
class FileUploadConnector:
    """Fully implemented: CSV/XLSX, all three platforms. Live fetch methods do not apply to files."""
    source = "file"

    def read(self, path: str):
        return iter_frames(path)

    def preview(self, path: str, override: dict | None = None) -> dict:
        return preview(path, override)

    def fetch_account_content(self, platform: str, creator: str, since: datetime) -> list[RawContent]:
        raise NotImplementedError("File uploads are pushed, not fetched.")

    fetch_search_content = fetch_account_content

    def fetch_account_profile(self, platform: str, creator: str) -> RawAccount:
        raise NotImplementedError("File uploads are pushed, not fetched.")


_: type[BaseIngestionConnector] | None = None
