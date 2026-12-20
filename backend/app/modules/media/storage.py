"""Private object storage for photos (D-20): an interface and its S3 adapter.

The bucket is private. Files are read only through short-lived presigned
links, handed out after the owning module has checked access.
"""

import logging
from functools import lru_cache
from typing import Any, Protocol

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import get_settings

logger = logging.getLogger("app.media.storage")

# How long a download link works (DESIGN.md §9).
LINK_SECONDS = 5 * 60


class StorageError(Exception):
    """The storage service could not be reached or refused the operation."""


class Storage(Protocol):
    def put(self, key: str, data: bytes, content_type: str) -> None: ...

    def delete(self, key: str) -> None: ...

    def download_url(self, key: str, content_type: str) -> str: ...


class S3Storage:
    """S3-compatible storage through boto3 (SeaweedFS locally and in CI)."""

    def __init__(
        self,
        *,
        bucket: str,
        region: str,
        endpoint_url: str | None,
        public_endpoint_url: str | None,
        access_key_id: str | None,
        secret_access_key: str | None,
    ) -> None:
        self._bucket = bucket
        options: dict[str, Any] = {
            "region_name": region,
            "aws_access_key_id": access_key_id,
            "aws_secret_access_key": secret_access_key,
            # Path-style addressing works with SeaweedFS and with AWS.
            "config": Config(
                signature_version="s3v4",
                s3={"addressing_style": "path"},
                # Cloudflare R2 does not accept every checksum boto3 adds by default.
                request_checksum_calculation="when_required",
                response_checksum_validation="when_required",
                connect_timeout=5,
                read_timeout=30,
                retries={"max_attempts": 3, "mode": "standard"},
            ),
        }
        self._client: Any = boto3.client("s3", endpoint_url=endpoint_url, **options)
        # Links are signed for the address the browser uses. Signing needs no
        # network call, so a second client is cheap.
        self._link_client: Any = (
            boto3.client("s3", endpoint_url=public_endpoint_url, **options)
            if public_endpoint_url
            else self._client
        )

    def put(self, key: str, data: bytes, content_type: str) -> None:
        try:
            self._client.put_object(
                Bucket=self._bucket, Key=key, Body=data, ContentType=content_type
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("upload failed") from exc

    def delete(self, key: str) -> None:
        try:
            self._client.delete_object(Bucket=self._bucket, Key=key)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("delete failed") from exc

    def download_url(self, key: str, content_type: str) -> str:
        try:
            url: str = self._link_client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key, "ResponseContentType": content_type},
                ExpiresIn=LINK_SECONDS,
            )
        except (BotoCoreError, ClientError) as exc:
            raise StorageError("link failed") from exc
        return url

    def ensure_bucket(self) -> None:
        """Create the bucket if it does not exist (local development and CI)."""
        try:
            self._client.head_bucket(Bucket=self._bucket)
        except ClientError:
            self._client.create_bucket(Bucket=self._bucket)


@lru_cache
def get_storage() -> Storage:
    """The app's storage, built once from the settings. Tests override this."""
    settings = get_settings()
    secret = settings.s3_secret_access_key
    return S3Storage(
        bucket=settings.s3_bucket,
        region=settings.s3_region,
        endpoint_url=settings.s3_endpoint_url,
        public_endpoint_url=settings.s3_public_endpoint_url,
        access_key_id=settings.s3_access_key_id,
        secret_access_key=secret.get_secret_value() if secret else None,
    )
