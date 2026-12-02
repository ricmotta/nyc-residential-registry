"""Object storage through the S3 API only (ADR 0002): endpoint and keys come from Settings.

Bronze objects are written once and never overwritten or deleted: this module offers
no way to do either (ADR 0001).
"""

import boto3
from botocore.exceptions import ClientError
from types_boto3_s3 import S3Client

from nyc_registry.config import Settings


def s3_client(settings: Settings) -> S3Client:
    """An S3 client for the configured endpoint (SeaweedFS locally, AWS later)."""
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint_url,
        aws_access_key_id=settings.s3_access_key.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        region_name=settings.s3_region,
    )


def _status(error: ClientError) -> int | None:
    return error.response.get("ResponseMetadata", {}).get("HTTPStatusCode")


def ensure_bucket(client: S3Client, bucket: str) -> bool:
    """Create the bucket if it does not exist. Returns True when it was created."""
    try:
        client.head_bucket(Bucket=bucket)
    except ClientError as error:
        if _status(error) != 404:
            raise
        client.create_bucket(Bucket=bucket)
        return True
    return False


def object_exists(client: S3Client, bucket: str, key: str) -> bool:
    """Whether an object is stored under `key`."""
    try:
        client.head_object(Bucket=bucket, Key=key)
    except ClientError as error:
        if _status(error) != 404:
            raise
        return False
    return True


def put_object_if_absent(
    client: S3Client, bucket: str, key: str, body: bytes, *, content_type: str | None
) -> bool:
    """Store `body` under `key` unless an object is already there. True when written.

    Keys are content-addressed, so an existing object already holds these bytes. The PUT is
    conditional (`If-None-Match: *`), so even two runs at once can never overwrite an object.
    """
    if object_exists(client, bucket, key):
        return False
    extra = {"ContentType": content_type} if content_type else {}
    try:
        client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            IfNoneMatch="*",
            **extra,  # type: ignore[arg-type]
        )
    except ClientError as error:
        if _status(error) != 412:  # 412: another writer stored the same bytes first
            raise
        return False
    return True


def get_object(client: S3Client, bucket: str, key: str) -> bytes:
    """The bytes stored under `key`."""
    return client.get_object(Bucket=bucket, Key=key)["Body"].read()
