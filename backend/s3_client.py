"""Logged boto3 S3 wrapper for local Floci emulation.

Every S3 API call goes through this wrapper so the console can display
an accurate audit trail via GET /logs.
"""

from datetime import datetime, timezone
import json
from threading import Lock
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError


def utc_now_iso() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


class LoggedS3Client:
    """Thin wrapper around boto3 S3 client that logs every API operation."""

    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        region_name: str,
    ) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            region_name=region_name,
            # Path-style addressing works reliably out of the box with Floci
            config=Config(s3={"addressing_style": "path"}),
        )
        self._logs: list[dict[str, str]] = []
        self._log_lock = Lock()

    def _record_log(self, operation: str, bucket: str, key: str = "-") -> None:
        """Append an AWS API call entry to the in-memory log."""
        entry = {
            "operation": operation,
            "bucket": bucket,
            "key": key,
            "timestamp": utc_now_iso(),
        }
        with self._log_lock:
            self._logs.append(entry)

    def get_logs(self) -> list[dict[str, str]]:
        """Return all recorded AWS API calls in chronological order."""
        with self._log_lock:
            return list(self._logs)

    def clear_logs(self) -> None:
        """Clear recorded API logs (used by test/demo reset)."""
        with self._log_lock:
            self._logs.clear()

    def ensure_bucket_exists(self, bucket: str) -> None:
        """Create the bucket in Floci if it does not already exist."""
        self._record_log("HeadBucket", bucket)
        try:
            self._client.head_bucket(Bucket=bucket)
        except ClientError:
            self._record_log("CreateBucket", bucket)
            self._client.create_bucket(Bucket=bucket)

    def list_keys(self, bucket: str, prefix: str = "") -> list[str]:
        """List all object keys under the given prefix in a bucket."""
        keys: list[str] = []
        continuation_token: str | None = None

        while True:
            kwargs: dict[str, Any] = {"Bucket": bucket, "Prefix": prefix}
            if continuation_token:
                kwargs["ContinuationToken"] = continuation_token

            self._record_log("ListObjectsV2", bucket, prefix or "*")
            response = self._client.list_objects_v2(**kwargs)

            for item in response.get("Contents", []):
                keys.append(item["Key"])

            if response.get("IsTruncated"):
                continuation_token = response.get("NextContinuationToken")
            else:
                break

        return keys

    def put_json(self, bucket: str, key: str, payload: dict[str, Any]) -> None:
        """Serialize a dictionary to JSON and upload it to S3."""
        body = json.dumps(payload, indent=2).encode("utf-8")
        self._record_log("PutObject", bucket, key)
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=body,
            ContentType="application/json",
        )

    def get_json(self, bucket: str, key: str) -> dict[str, Any]:
        """Download and parse a JSON object from S3."""
        self._record_log("GetObject", bucket, key)
        response = self._client.get_object(Bucket=bucket, Key=key)
        raw = response["Body"].read().decode("utf-8")
        return json.loads(raw)

    def copy_object(
        self,
        source_bucket: str,
        source_key: str,
        dest_bucket: str,
        dest_key: str,
    ) -> None:
        """Copy an object from source_bucket/source_key to dest_bucket/dest_key."""
        self._record_log("CopyObject", dest_bucket, f"{source_bucket}/{source_key} -> {dest_key}")
        self._client.copy_object(
            Bucket=dest_bucket,
            Key=dest_key,
            CopySource={"Bucket": source_bucket, "Key": source_key},
        )

    def delete_object(self, bucket: str, key: str) -> None:
        """Delete a single object from S3."""
        self._record_log("DeleteObject", bucket, key)
        self._client.delete_object(Bucket=bucket, Key=key)

    def delete_all_objects(self, bucket: str, prefix: str = "") -> int:
        """Delete all objects matching prefix in the given bucket."""
        keys = self.list_keys(bucket, prefix=prefix)
        for key in keys:
            self.delete_object(bucket, key)
        return len(keys)
