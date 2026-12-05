"""End-to-end automated tests for the AI-Assisted Disaster Recovery Console backend.

Runs the 4 required disaster recovery scenarios against the live FastAPI backend
connected to the local Floci S3 emulator, and writes `test_results.csv` with columns:
test_name, expected, actual, pass_fail.
"""

import csv
import os
from pathlib import Path

import pytest
import requests

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
CSV_OUTPUT_PATH = Path(__file__).resolve().parent.parent / "test_results.csv"

# Collects rows across tests and writes test_results.csv at session end
TEST_RESULTS: list[dict[str, str]] = []


def record_result(test_name: str, expected: str, actual: str, passed: bool) -> None:
    """Store a scenario outcome for CSV export."""
    TEST_RESULTS.append(
        {
            "test_name": test_name,
            "expected": expected,
            "actual": actual,
            "pass_fail": "PASS" if passed else "FAIL",
        }
    )


def write_csv_report() -> None:
    """Write recorded scenario results to test_results.csv."""
    with CSV_OUTPUT_PATH.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["test_name", "expected", "actual", "pass_fail"]
        )
        writer.writeheader()
        writer.writerows(TEST_RESULTS)


@pytest.fixture(scope="session", autouse=True)
def finalize_csv_report():
    """Ensure test_results.csv is written after all tests execute."""
    TEST_RESULTS.clear()
    yield
    write_csv_report()


@pytest.fixture(autouse=True)
def reset_backend():
    """Reset S3 buckets and backend state before each scenario."""
    resp = requests.post(f"{BACKEND_URL}/reset", timeout=15)
    assert resp.status_code == 200, f"Reset failed: {resp.text}"


def test_scenario_1_normal_backup_and_healthy_restore():
    """Scenario 1: Generate 10 records, take backup, restore from healthy state -> 0 lost."""
    test_name = "Scenario 1: Normal backup and restore from healthy state"
    expected = "10 records restored, 0 records lost, state HEALTHY"
    passed = False
    actual = ""

    try:
        gen_resp = requests.post(f"{BACKEND_URL}/records/generate?count=10", timeout=15)
        assert gen_resp.status_code == 200, gen_resp.text
        assert gen_resp.json()["created"] == 10

        backup_resp = requests.post(f"{BACKEND_URL}/backup", timeout=15)
        assert backup_resp.status_code == 200, backup_resp.text
        assert backup_resp.json()["record_count"] == 10

        restore_resp = requests.post(f"{BACKEND_URL}/restore", timeout=15)
        assert restore_resp.status_code == 200, restore_resp.text
        data = restore_resp.json()

        records_resp = requests.get(f"{BACKEND_URL}/records", timeout=15)
        assert records_resp.status_code == 200, records_resp.text
        primary_count = records_resp.json()["count"]

        status_resp = requests.get(f"{BACKEND_URL}/status", timeout=15)
        assert status_resp.status_code == 200, status_resp.text
        state = status_resp.json()["state"]

        actual = (
            f"restored={data['records_restored']}, "
            f"lost={data['records_lost']['count']}, "
            f"primary_count={primary_count}, "
            f"recovery_time={data['recovery_time_seconds']}s, "
            f"state={state}"
        )

        assert data["records_restored"] == 10
        assert data["records_lost"]["count"] == 0
        assert data["records_lost"]["ids"] == []
        assert primary_count == 10
        assert state == "HEALTHY"
        passed = True
    except Exception as exc:
        if not actual:
            actual = f"Error: {exc}"
        raise
    finally:
        record_result(test_name, expected, actual, passed)


def test_scenario_2_failure_with_unbacked_up_records():
    """Scenario 2: 10 backed-up + 5 unbacked-up -> simulate failure -> restore -> 5 lost."""
    test_name = "Scenario 2: Failure simulation and restore with partial data loss"
    expected = "10 records in primary after restore, records_lost=5 with exact IDs, recovery_time_seconds reported"
    passed = False
    actual = ""

    try:
        r1 = requests.post(f"{BACKEND_URL}/records/generate?count=10", timeout=15)
        assert r1.status_code == 200, r1.text

        b1 = requests.post(f"{BACKEND_URL}/backup", timeout=15)
        assert b1.status_code == 200, b1.text

        # Create 5 records AFTER the backup (these will be lost on failure)
        r2 = requests.post(f"{BACKEND_URL}/records/generate?count=5", timeout=15)
        assert r2.status_code == 200, r2.text
        unbacked_ids = [rec["id"] for rec in r2.json()["records"]]

        fail_resp = requests.post(f"{BACKEND_URL}/failure/simulate", timeout=15)
        assert fail_resp.status_code == 200, fail_resp.text
        assert fail_resp.json()["state"] == "FAILED"

        restore_resp = requests.post(f"{BACKEND_URL}/restore", timeout=15)
        assert restore_resp.status_code == 200, restore_resp.text
        data = restore_resp.json()

        records_resp = requests.get(f"{BACKEND_URL}/records", timeout=15)
        assert records_resp.status_code == 200, records_resp.text
        primary_count = records_resp.json()["count"]

        logs_resp = requests.get(f"{BACKEND_URL}/logs", timeout=15)
        assert logs_resp.status_code == 200, logs_resp.text
        log_count = logs_resp.json()["count"]

        actual = (
            f"primary_count={primary_count}, "
            f"restored={data['records_restored']}, "
            f"lost_count={data['records_lost']['count']}, "
            f"lost_ids={data['records_lost']['ids']}, "
            f"recovery_time={data['recovery_time_seconds']}s, "
            f"aws_calls={log_count}"
        )

        assert primary_count == 10
        assert data["records_restored"] == 10
        assert data["records_lost"]["count"] == 5
        assert set(data["records_lost"]["ids"]) == set(unbacked_ids)
        assert isinstance(data["recovery_time_seconds"], float)
        assert data["recovery_time_seconds"] >= 0
        assert data["snapshot"]
        assert log_count > 0
        passed = True
    except Exception as exc:
        if not actual:
            actual = f"Error: {exc}"
        raise
    finally:
        record_result(test_name, expected, actual, passed)


def test_scenario_3_block_writes_when_primary_failed():
    """Scenario 3: While primary is FAILED, attempt to create a record -> HTTP 503."""
    test_name = "Scenario 3: Block record creation while primary is FAILED"
    expected = "HTTP 503 with clear error message"
    passed = False
    actual = ""

    try:
        fail_resp = requests.post(f"{BACKEND_URL}/failure/simulate", timeout=15)
        assert fail_resp.status_code == 200, fail_resp.text

        create_resp = requests.post(f"{BACKEND_URL}/records/generate?count=1", timeout=15)
        list_resp = requests.get(f"{BACKEND_URL}/records", timeout=15)

        create_detail = create_resp.json().get("detail", "")
        actual = (
            f"generate_status={create_resp.status_code}, "
            f"list_status={list_resp.status_code}, "
            f"detail={create_detail}"
        )

        assert create_resp.status_code == 503
        assert list_resp.status_code == 503
        assert "FAILED" in create_detail
        passed = True
    except Exception as exc:
        if not actual:
            actual = f"Error: {exc}"
        raise
    finally:
        record_result(test_name, expected, actual, passed)


def test_scenario_4_restore_without_backup_returns_clear_error():
    """Scenario 4: Attempt to restore when no backup exists -> clear error, no crash."""
    test_name = "Scenario 4: Restore when no backup exists"
    expected = "HTTP 400 clear error message, backend remains responsive and HEALTHY"
    passed = False
    actual = ""

    try:
        restore_resp = requests.post(f"{BACKEND_URL}/restore", timeout=15)
        detail = restore_resp.json().get("detail", "")

        status_resp = requests.get(f"{BACKEND_URL}/status", timeout=15)
        assert status_resp.status_code == 200
        state = status_resp.json()["state"]

        actual = f"status_code={restore_resp.status_code}, detail={detail}, state={state}"

        assert restore_resp.status_code == 400
        assert "No backup" in detail
        assert state == "HEALTHY"
        passed = True
    except Exception as exc:
        if not actual:
            actual = f"Error: {exc}"
        raise
    finally:
        record_result(test_name, expected, actual, passed)


if __name__ == "__main__":
    # Allow running directly as a plain script: python tests/test_disaster_recovery.py
    raise SystemExit(pytest.main([__file__, "-v"]))
