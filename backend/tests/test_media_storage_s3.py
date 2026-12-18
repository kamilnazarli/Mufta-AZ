"""The S3 adapter against a real S3-compatible server (SeaweedFS in CI).

Runs only when S3_TEST_ENDPOINT_URL is set, e.g. http://localhost:8333,
with S3_TEST_ACCESS_KEY_ID and S3_TEST_SECRET_ACCESS_KEY.
"""

import os
import urllib.request
import uuid

import pytest

from app.modules.media.storage import S3Storage, StorageError


@pytest.fixture
def s3() -> S3Storage:
    endpoint = os.environ.get("S3_TEST_ENDPOINT_URL")
    if not endpoint:
        pytest.skip("S3_TEST_ENDPOINT_URL is not set: needs an S3-compatible server")
    storage = S3Storage(
        bucket=f"mufta-test-{uuid.uuid4().hex[:8]}",
        region="us-east-1",
        endpoint_url=endpoint,
        public_endpoint_url=None,
        access_key_id=os.environ.get("S3_TEST_ACCESS_KEY_ID"),
        secret_access_key=os.environ.get("S3_TEST_SECRET_ACCESS_KEY"),
    )
    storage.ensure_bucket()
    return storage


def test_put_link_and_delete(s3: S3Storage) -> None:
    key = f"media/{uuid.uuid4()}"
    s3.put(key, b"\xff\xd8 not really a jpeg", "image/jpeg")

    url = s3.download_url(key, "image/jpeg")
    assert "X-Amz-Signature=" in url and "X-Amz-Expires=300" in url
    with urllib.request.urlopen(url) as response:  # noqa: S310 (test server URL)
        assert response.read() == b"\xff\xd8 not really a jpeg"
        assert response.headers["Content-Type"] == "image/jpeg"

    s3.delete(key)
    with pytest.raises(urllib.error.HTTPError) as gone:
        urllib.request.urlopen(s3.download_url(key, "image/jpeg"))  # noqa: S310
    # S3 answers 403 or 404 for a missing key, depending on the server and policy.
    assert gone.value.code in (403, 404)


def test_bucket_is_private(s3: S3Storage) -> None:
    key = f"media/{uuid.uuid4()}"
    s3.put(key, b"secret", "image/png")
    unsigned = s3.download_url(key, "image/png").split("?")[0]
    with pytest.raises(urllib.error.HTTPError) as refused:
        urllib.request.urlopen(unsigned)  # noqa: S310
    assert refused.value.code == 403
    s3.delete(key)


def test_unreachable_server_raises_storage_error() -> None:
    storage = S3Storage(
        bucket="mufta-test",
        region="us-east-1",
        endpoint_url="http://127.0.0.1:9",
        public_endpoint_url=None,
        access_key_id="x",
        secret_access_key="y",
    )
    with pytest.raises(StorageError):
        storage.put("media/x", b"x", "image/png")
