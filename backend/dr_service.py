"""Core disaster recovery service managing primary & backup S3 buckets in Floci.

SIMULATED BEHAVIORS (clearly marked for academic evaluation):
1. Primary failure injection (`simulate_failure`) is simulated by flipping an
   in-memory health flag to FAILED and deleting all objects in primary-records.
2. Recovery time (`recovery_time_seconds`) is measured locally with a high-resolution
   wall-clock timer around the S3 restore copy operations.
3. All records use 100% synthetic customer names and amounts.
"""

from datetime import datetime, timezone
import random
import time
from typing import Any
import uuid

from config import BACKUP_BUCKET, PRIMARY_BUCKET
from s3_client import LoggedS3Client, utc_now_iso

# Synthetic customer names for generating demo records (no real PII)
SYNTHETIC_CUSTOMERS = [
    "Acme Logistics",
    "Northwind Traders",
    "BlueSky Retail",
    "Vertex Manufacturing",
    "Summit Health Systems",
    "Horizon Financial",
    "Cedar Creek Energy",
    "Silverline Media",
    "Oakridge Foods",
    "Beacon Software",
    "Metro Transit Co",
    "Harborview Imports",
]


class ServiceUnavailableError(Exception):
    """Raised when an operation is blocked because primary storage is FAILED."""


class NoBackupAvailableError(Exception):
    """Raised when restore is requested before any backup snapshot exists."""


class DisasterRecoveryService:
    """Coordinates record generation, S3 snapshots, failure simulation, and recovery."""

    def __init__(self, s3: LoggedS3Client) -> None:
        self.s3 = s3
        self.state: str = "HEALTHY"  # HEALTHY | FAILED | RESTORING
        self.last_backup_time: str | None = None
        self.latest_snapshot: str | None = None
        self.primary_record_count: int = 0
        self.backup_record_count: int = 0
        self.last_recovery_report: dict[str, Any] | None = None

        # Tracks IDs created in primary storage after the most recent backup.
        # Because simulated failure wipes the primary bucket, keeping this list
        # lets restore() report exact data loss (count + missing record IDs).
        self.records_created_after_backup: list[str] = []

    def initialize(self) -> None:
        """Ensure required S3 buckets exist on startup and sync initial counts."""
        self.s3.ensure_bucket_exists(PRIMARY_BUCKET)
        self.s3.ensure_bucket_exists(BACKUP_BUCKET)
        self._sync_counts_from_s3()

    def _sync_counts_from_s3(self) -> None:
        """Refresh cached record counts and latest snapshot info from S3."""
        primary_keys = self.s3.list_keys(PRIMARY_BUCKET, prefix="records/")
        self.primary_record_count = len(primary_keys)

        latest_manifest_key = self._find_latest_manifest_key()
        if latest_manifest_key:
            manifest = self.s3.get_json(BACKUP_BUCKET, latest_manifest_key)
            self.latest_snapshot = manifest.get("snapshot_prefix")
            self.last_backup_time = manifest.get("snapshot_time")
            self.backup_record_count = len(manifest.get("record_ids", []))
        else:
            self.latest_snapshot = None
            self.last_backup_time = None
            self.backup_record_count = 0

    def _find_latest_manifest_key(self) -> str | None:
        """Return the S3 key of the newest snapshot manifest, or None if none exist."""
        keys = self.s3.list_keys(BACKUP_BUCKET, prefix="snapshots/")
        manifest_keys = sorted(k for k in keys if k.endswith("/manifest.json"))
        if not manifest_keys:
            return None
        return manifest_keys[-1]

    def generate_records(self, count: int) -> list[dict[str, Any]]:
        """Generate N synthetic records in the primary S3 bucket."""
        if self.state != "HEALTHY":
            raise ServiceUnavailableError(
                f"Primary storage is {self.state}. Cannot generate records until restored."
            )

        created_records: list[dict[str, Any]] = []
        for _ in range(count):
            record_id = f"REC-{uuid.uuid4().hex[:8].upper()}"
            record = {
                "id": record_id,
                "customer_name": random.choice(SYNTHETIC_CUSTOMERS),
                "amount": round(random.uniform(25.0, 2500.0), 2),
                "created_at": utc_now_iso(),
            }
            key = f"records/{record_id}.json"
            self.s3.put_json(PRIMARY_BUCKET, key, record)
            self.records_created_after_backup.append(record_id)
            created_records.append(record)

        self.primary_record_count += len(created_records)
        return created_records

    def list_primary_records(self) -> list[dict[str, Any]]:
        """List all record JSON objects currently stored in primary-records."""
        if self.state != "HEALTHY":
            raise ServiceUnavailableError(
                f"Primary storage is {self.state}. Cannot read primary records."
            )

        keys = sorted(self.s3.list_keys(PRIMARY_BUCKET, prefix="records/"))
        records = [self.s3.get_json(PRIMARY_BUCKET, key) for key in keys]
        self.primary_record_count = len(records)
        return records

    def list_latest_backup_records(self) -> dict[str, Any]:
        """List all records contained in the latest snapshot in backup-records."""
        manifest_key = self._find_latest_manifest_key()
        if not manifest_key:
            return {
                "snapshot": None,
                "snapshot_time": None,
                "records": [],
                "count": 0,
            }

        manifest = self.s3.get_json(BACKUP_BUCKET, manifest_key)
        snapshot_prefix = manifest["snapshot_prefix"]
        record_keys = sorted(
            self.s3.list_keys(BACKUP_BUCKET, prefix=f"{snapshot_prefix}/records/")
        )
        records = [self.s3.get_json(BACKUP_BUCKET, key) for key in record_keys]
        return {
            "snapshot": snapshot_prefix,
            "snapshot_time": manifest.get("snapshot_time"),
            "records": records,
            "count": len(records),
        }

    def take_backup(self) -> dict[str, Any]:
        """Copy all current primary records into a timestamped backup snapshot."""
        if self.state != "HEALTHY":
            raise ServiceUnavailableError(
                f"Primary storage is {self.state}. Cannot take backup while primary is down."
            )

        # Include microseconds in the prefix so rapid consecutive backups sort uniquely
        snapshot_ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        snapshot_prefix = f"snapshots/{snapshot_ts}"
        snapshot_time = utc_now_iso()

        primary_keys = sorted(self.s3.list_keys(PRIMARY_BUCKET, prefix="records/"))
        record_ids: list[str] = []

        for src_key in primary_keys:
            filename = src_key.split("/")[-1]
            record_id = filename.removesuffix(".json")
            dest_key = f"{snapshot_prefix}/records/{filename}"
            self.s3.copy_object(PRIMARY_BUCKET, src_key, BACKUP_BUCKET, dest_key)
            record_ids.append(record_id)

        manifest = {
            "snapshot_prefix": snapshot_prefix,
            "snapshot_time": snapshot_time,
            "record_count": len(record_ids),
            "record_ids": record_ids,
        }
        self.s3.put_json(BACKUP_BUCKET, f"{snapshot_prefix}/manifest.json", manifest)

        self.last_backup_time = snapshot_time
        self.latest_snapshot = snapshot_prefix
        self.backup_record_count = len(record_ids)
        self.primary_record_count = len(record_ids)
        # All current primary records are now safely captured in this snapshot
        self.records_created_after_backup.clear()

        return {
            "snapshot": snapshot_prefix,
            "snapshot_time": snapshot_time,
            "record_count": len(record_ids),
            "record_ids": record_ids,
        }

    def simulate_failure(self) -> dict[str, Any]:
        """SIMULATED FAILURE INJECTION: mark primary FAILED and wipe primary bucket."""
        deleted_count = self.s3.delete_all_objects(PRIMARY_BUCKET, prefix="records/")
        self.state = "FAILED"
        self.primary_record_count = 0

        return {
            "state": self.state,
            "deleted_objects": deleted_count,
            "unbacked_up_records_at_risk": len(self.records_created_after_backup),
            "message": "Simulated primary storage failure: all objects in primary-records were deleted.",
        }

    def restore(self) -> dict[str, Any]:
        # CODE WALKTHROUGH (for evaluation):
        # 1. Verify a backup snapshot exists in `backup-records`; if not, raise a clear
        #    error without altering system state so the console never gets stuck.
        # 2. Start the recovery timer (simulated RTO measurement) and transition state
        #    to RESTORING so status checks reflect active recovery.
        # 3. Read the latest snapshot's `manifest.json` to get the backed-up record IDs.
        # 4. Clear any leftover objects in `primary-records`, then copy every record from
        #    `snapshots/<timestamp>/records/<id>.json` back to `records/<id>.json`.
        # 5. Compute data loss from `records_created_after_backup` (any IDs written after
        #    the last snapshot that are missing from the restored manifest).
        # 6. Clear the unbacked-up tracker, mark state HEALTHY, stop the timer, and save
        #    the recovery report (recovery_time_seconds, records_restored, records_lost, snapshot).
        manifest_key = self._find_latest_manifest_key()
        if not manifest_key:
            raise NoBackupAvailableError(
                "No backup snapshot exists in backup-records. Take a backup before restoring."
            )

        previous_state = self.state
        # SIMULATED RECOVERY TIMER: measures local S3 copy duration in seconds
        start_time = time.perf_counter()
        self.state = "RESTORING"

        try:
            manifest = self.s3.get_json(BACKUP_BUCKET, manifest_key)
            snapshot_prefix: str = manifest["snapshot_prefix"]
            snapshot_record_ids: list[str] = manifest.get("record_ids", [])

            # Ensure primary bucket reflects only the restored snapshot cleanly
            self.s3.delete_all_objects(PRIMARY_BUCKET, prefix="records/")

            for record_id in snapshot_record_ids:
                src_key = f"{snapshot_prefix}/records/{record_id}.json"
                dest_key = f"records/{record_id}.json"
                self.s3.copy_object(BACKUP_BUCKET, src_key, PRIMARY_BUCKET, dest_key)

            snapshot_id_set = set(snapshot_record_ids)
            lost_ids = [
                rid for rid in self.records_created_after_backup if rid not in snapshot_id_set
            ]

            self.records_created_after_backup.clear()
            self.primary_record_count = len(snapshot_record_ids)
            self.backup_record_count = len(snapshot_record_ids)
            self.latest_snapshot = snapshot_prefix
            self.last_backup_time = manifest.get("snapshot_time")
            self.state = "HEALTHY"

            elapsed_seconds = round(time.perf_counter() - start_time, 4)

            report = {
                "recovery_time_seconds": elapsed_seconds,
                "records_restored": len(snapshot_record_ids),
                "records_lost": {
                    "count": len(lost_ids),
                    "ids": lost_ids,
                },
                "snapshot": snapshot_prefix,
                "snapshot_time": manifest.get("snapshot_time"),
                "restored_at": utc_now_iso(),
            }
            self.last_recovery_report = report
            return report
        except Exception:
            self.state = previous_state
            raise

    def get_status(self) -> dict[str, Any]:
        """Return current system health, backup metadata, counts, and recovery report."""
        return {
            "state": self.state,
            "last_backup_time": self.last_backup_time,
            "latest_snapshot": self.latest_snapshot,
            "primary_record_count": self.primary_record_count,
            "backup_record_count": self.backup_record_count,
            "unbacked_up_count": len(self.records_created_after_backup),
            "last_recovery_report": self.last_recovery_report,
        }

    def reset_for_testing(self) -> dict[str, str]:
        """Clear both S3 buckets and reset state (used by automated tests and demos)."""
        self.s3.delete_all_objects(PRIMARY_BUCKET)
        self.s3.delete_all_objects(BACKUP_BUCKET)
        self.s3.clear_logs()
        self.state = "HEALTHY"
        self.last_backup_time = None
        self.latest_snapshot = None
        self.primary_record_count = 0
        self.backup_record_count = 0
        self.last_recovery_report = None
        self.records_created_after_backup.clear()
        return {"status": "reset"}
