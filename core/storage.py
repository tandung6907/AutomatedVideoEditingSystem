"""Object Storage abstraction (S3 / Cloudflare R2 / MinIO presigned URLs with local fallback)."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings

logger = logging.getLogger(__name__)


class StorageService:
    """Unified storage service supporting local disk and S3-compatible object storage (R2/MinIO/AWS)."""

    def __init__(self, settings: Settings | None = None, s3_client: Any | None = None) -> None:
        self.settings = settings or get_settings()
        self._s3_client = s3_client

    @property
    def is_s3_enabled(self) -> bool:
        return (
            self.settings.storage_backend.strip().lower() == "s3"
            and bool(self.settings.s3_bucket.strip())
        )

    def _get_client(self) -> Any:
        if self._s3_client is not None:
            return self._s3_client
        try:
            import boto3  # type: ignore[import-not-found]
        except ImportError as exc:
            raise RuntimeError(
                "Thiếu thư viện 'boto3' để kết nối Object Storage (S3/R2/MinIO). Hãy cài boto3."
            ) from exc

        kwargs: dict[str, Any] = {
            "service_name": "s3",
            "region_name": self.settings.s3_region or "auto",
        }
        if self.settings.s3_endpoint_url.strip():
            kwargs["endpoint_url"] = self.settings.s3_endpoint_url.strip()
        if self.settings.s3_access_key_id.strip():
            kwargs["aws_access_key_id"] = self.settings.s3_access_key_id.strip()
        if self.settings.s3_secret_access_key.strip():
            kwargs["aws_secret_access_key"] = self.settings.s3_secret_access_key.strip()
        self._s3_client = boto3.client(**kwargs)
        return self._s3_client

    def generate_presigned_upload_url(
        self,
        object_key: str,
        *,
        content_type: str = "video/mp4",
        expires_sec: int = 900,
    ) -> dict[str, Any]:
        """Generate a direct-upload presigned PUT URL (S3/R2/MinIO) or local upload fallback info."""
        if not self.is_s3_enabled:
            return {
                "backend": "local",
                "method": "POST",
                "upload_url": "/api/videos/upload",
                "object_key": object_key,
                "expires_in_sec": expires_sec,
            }

        client = self._get_client()
        url = client.generate_presigned_url(
            ClientMethod="put_object",
            Params={
                "Bucket": self.settings.s3_bucket.strip(),
                "Key": object_key,
                "ContentType": content_type,
            },
            ExpiresIn=max(60, int(expires_sec)),
        )
        return {
            "backend": "s3",
            "method": "PUT",
            "upload_url": url,
            "bucket": self.settings.s3_bucket.strip(),
            "object_key": object_key,
            "expires_in_sec": expires_sec,
        }

    def generate_presigned_download_url(
        self,
        object_key: str,
        *,
        expires_sec: int = 900,
    ) -> dict[str, Any]:
        if not self.is_s3_enabled:
            return {
                "backend": "local",
                "download_url": f"/api/media/stream?path={object_key}",
                "object_key": object_key,
                "expires_in_sec": expires_sec,
            }
        client = self._get_client()
        url = client.generate_presigned_url(
            ClientMethod="get_object",
            Params={
                "Bucket": self.settings.s3_bucket.strip(),
                "Key": object_key,
            },
            ExpiresIn=max(60, int(expires_sec)),
        )
        return {
            "backend": "s3",
            "download_url": url,
            "bucket": self.settings.s3_bucket.strip(),
            "object_key": object_key,
            "expires_in_sec": expires_sec,
        }

    def upload_file(self, local_path: Path, object_key: str) -> str:
        if not self.is_s3_enabled:
            return str(local_path)
        client = self._get_client()
        client.upload_file(str(local_path), self.settings.s3_bucket.strip(), object_key)
        return f"s3://{self.settings.s3_bucket.strip()}/{object_key}"

    def download_file(self, object_key: str, local_path: Path) -> Path:
        """Download an object from S3/R2/MinIO to a local path (no-op when local backend)."""
        if not self.is_s3_enabled:
            return local_path
        local_path.parent.mkdir(parents=True, exist_ok=True)
        client = self._get_client()
        client.download_file(self.settings.s3_bucket.strip(), object_key, str(local_path))
        return local_path

    def delete_object(self, object_key: str) -> bool:
        if not self.is_s3_enabled:
            return False
        client = self._get_client()
        client.delete_object(Bucket=self.settings.s3_bucket.strip(), Key=object_key)
        return True
