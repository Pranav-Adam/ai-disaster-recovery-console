# AI-Assisted Disaster Recovery Console

## Project Overview

This Cloud Computing Lab project demonstrates backup, simulated primary storage failure, and data recovery using two local S3 buckets. The application measures recovery time and reports the number and IDs of records lost after the most recent backup.

**Note:** Floci emulates AWS S3 locally. No real AWS account, IAM configuration, paid cloud resources or real customer data are required. All records are synthetic.

## Technology Stack

| Technology | Purpose |
| --- | --- |
| React + Vite | Frontend dashboard |
| Python + FastAPI | Backend REST API |
| Floci | Local AWS S3 emulator |
| Docker Desktop | Runs the Floci container |
| boto3 | S3 API operations |
| pytest | Automated disaster recovery testing |

## Application Architecture

```text
React dashboard (127.0.0.1:5173)
             |
             v
FastAPI backend (127.0.0.1:8000)
             |
             v
Floci / Docker (localhost:4566)
             |
       +-----+------+
       |            |
primary-records  backup-records
```

## Prerequisites

Install the following software on your Windows computer:

- [Docker Desktop](https://www.docker.com/products/docker-desktop/)
- [Python 3.11 or later](https://www.python.org/downloads/) — select **Add Python to PATH** during installation.
- [Node.js (supported LTS version)](https://nodejs.org/en/download) — includes npm.
- [Visual Studio Code](https://code.visualstudio.com/download) — recommended editor.

An internet connection is required for the initial Docker image and dependency downloads. Ensure ports `4566`, `8000` and `5173` are available.

## Step 1: Extract the ZIP and Open the Project

1. Right-click `ai-disaster-recovery-console.zip` and select **Extract All**.
2. Open VS Code and choose **File > Open Folder**.
3. Select the extracted `ai-disaster-recovery-console` folder containing `docker-compose.yml`.
4. Open the integrated PowerShell terminal using **Terminal > New Terminal**.

Check the installed software:

```powershell
docker --version
docker compose version
python --version
node --version
npm.cmd --version
```

Each command should display a version number. If a command is not recognized, install the corresponding software and reopen VS Code.

## Step 2: Start Floci (Local AWS S3)

Open Docker Desktop and make sure its engine is running. In the terminal at the project root, execute:

```powershell
docker compose up -d
```

Verify the container:

```powershell
docker compose ps
```

The `floci-s3-emulator` container should show a running status and expose port `4566`. If necessary, inspect its logs:

```powershell
docker compose logs floci
```

Keep Docker Desktop running throughout the demonstration.

## Step 3: Configure Environment Variables

From the project root, create a `.env` file if one does not already exist:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Check that `.env` contains the following local settings:

```dotenv
AWS_ENDPOINT_URL=http://localhost:4566
AWS_ACCESS_KEY_ID=test
AWS_SECRET_ACCESS_KEY=test
AWS_DEFAULT_REGION=us-east-1
PRIMARY_BUCKET=primary-records
BACKUP_BUCKET=backup-records
BACKEND_URL=http://localhost:8000
VITE_API_BASE_URL=http://localhost:8000
```

These values are already the application's defaults. Do not replace them with real AWS credentials or an AWS cloud endpoint. No change to the local region is necessary. If the terminal already has AWS environment variables set, ensure the local settings take precedence before running the backend. Vite uses its built-in localhost API fallback with this setup; if customizing its API URL, set `VITE_API_BASE_URL` in `frontend/.env` and restart Vite.

## Step 4: Run the Backend (Terminal 1)

From the project root, enter the backend folder:

```powershell
cd backend
```

Create a fresh Python virtual environment (the ZIP may contain a virtual environment from another computer; do not reuse it):

```powershell
python -m venv .venv-local
```

Install the required Python packages:

```powershell
.\.venv-local\Scripts\python.exe -m pip install -r requirements.txt
```

Start the FastAPI server:

```powershell
.\.venv-local\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000 --reload
```

Expected terminal output:

```text
INFO: Uvicorn running on http://127.0.0.1:8000
INFO: Waiting for application startup.
INFO: Application startup complete.
```

During startup, the backend initializes the two S3 buckets in Floci.

Verify the backend in your browser:

- Swagger API documentation: <http://127.0.0.1:8000/docs>
- System status: <http://127.0.0.1:8000/status>
- S3 API logs: <http://127.0.0.1:8000/logs>

**Important:** Opening `http://127.0.0.1:8000/` or `/favicon.ico` may return `404 Not Found`. This is normal because the backend does not define these routes. The frontend runs separately on port 5173.

**Keep Terminal 1 running.** Using the virtual environment's Python directly avoids PowerShell activation-policy errors.

## Step 5: Run the Frontend (Terminal 2)

Open another VS Code terminal by clicking the **+** icon. Make sure the new terminal is at the project root (not inside `backend`).

```powershell
cd frontend
npm.cmd ci
npm.cmd run dev
```

`npm.cmd ci` installs dependencies from the included `package-lock.json`. If the lockfile is missing, use `npm.cmd install` instead, then run `npm.cmd run dev`.

Expected terminal output:

```text
VITE v5.x.x ready
Local: http://127.0.0.1:5173/
```

Open the application in your browser:

**<http://127.0.0.1:5173/>**

If Vite selects a different port, open the Local URL printed in the terminal.

**Keep Terminal 2 running.** Both backend and frontend must remain active, along with Floci in Docker.

## Step 6: Demonstrate Disaster Recovery

Perform the following operations in the dashboard. Use synthetic records only; Reset Demo removes existing local demo records and backups.

| Step | Dashboard action | Expected result |
| --- | --- | --- |
| 1 | Reset Demo | Empty primary and backup storage |
| 2 | Set count to 10; click Generate Records | 10 primary records |
| 3 | Take Backup | Snapshot of 10 records |
| 4 | Set count to 5; click Generate Records | 15 primary records, 10 backed up |
| 5 | Simulate Primary Failure | Primary records deleted; state FAILED |
| 6 | Restore | 10 records recovered; state HEALTHY |

### Expected Recovery Report

| Parameter | Expected value |
| --- | --- |
| Total records generated | 15 |
| Records backed up | 10 |
| Records restored | 10 |
| Records lost | 5 |
| Recovery percentage (calculated) | 66.67% |
| Data loss percentage (calculated) | 33.33% |
| Recovery time | Measured during execution |
| Final system state | HEALTHY |

The five records created after the last backup are lost because they were not included in the snapshot. The dashboard reports the actual recovery time and missing record IDs. The measured time is a local simulation result, not a production recovery guarantee.

## Project Output and Screenshot Explanation

The following screenshots show actual results captured from the local disaster recovery prototype using synthetic records. They demonstrate two recovery scenarios: partial recovery when records are missing from the latest backup, and complete recovery when all records have been backed up.

### Screenshot 1 — Partial Recovery with Data Loss

![Partial recovery showing 10 restored records and 5 lost records](screenshots/01.PNG)

In this scenario, 10 records are backed up before 5 additional records are generated. A simulated primary storage failure deletes the primary records. The Restore operation recovers the 10 records available in the latest backup snapshot, but the 5 newer records are not recoverable because they were not backed up.

| Observed parameter | Result |
| --- | --- |
| Primary storage state after restore | HEALTHY |
| Primary records after restore | 10 |
| Backup records | 10 |
| Records restored | 10 |
| Actual data loss | 5 records |
| Measured recovery time | 0.0651 seconds (65.1 ms) |
| Recovery percentage (calculated) | 66.67% |
| Data loss percentage (calculated) | 33.33% |

The Last Recovery Report also lists the five missing record IDs. This demonstrates that backup timing determines how much data can be recovered. The HEALTHY state means the primary storage is operational again; it does not mean that previously lost records have been recovered.

### Screenshot 2 — Simulated Primary Storage Failure

![Simulated primary storage failure with zero primary records and 15 backup records](screenshots/02.PNG)

In the second scenario, the latest backup contains all 15 records. Clicking **Simulate Primary Failure** deletes the objects in the `primary-records` bucket and changes the primary storage state to FAILED. The `backup-records` bucket remains unaffected, retaining all 15 backed-up records.

| Observed parameter | Result |
| --- | --- |
| Primary storage state | FAILED |
| Primary records | 0 |
| Backup records | 15 |
| Primary read/write operations | Blocked (HTTP 503) |
| Recovery action | Click Restore |

The failure notification confirms that the primary objects were deleted. The Last Recovery Report still displays 10 restored records, 5 lost records and 0.0651 seconds from the **previous** recovery shown in Screenshot 1. These values are not the recovery results of the current failure; the new recovery report is generated after clicking Restore.

This demonstrates that the backup remains available even when primary storage is unavailable. The failure is intentionally simulated by the application, rather than caused by an actual AWS outage.

### Screenshot 3 — Complete Recovery with Zero Data Loss

![Complete recovery showing 15 restored records and zero data loss](screenshots/03.PNG)

After the failure shown in Screenshot 2, clicking **Restore** retrieves the 15 records from the latest backup snapshot and recreates them in the primary bucket. The success notification confirms the restore, and both the primary and backup record tables contain 15 records.

| Observed parameter | Result |
| --- | --- |
| Primary records after restore | 15 |
| Backup records | 15 |
| Records restored | 15 |
| Actual data loss | 0 records |
| Measured recovery time | 0.09 seconds (90 ms) |
| Recovery percentage (calculated) | 100% |
| Data loss percentage (calculated) | 0% |

This demonstrates successful recovery without data loss when the latest backup contains every record that existed before the failure. The latest snapshot identifier matches the backup shown in Screenshot 2.

### Recovery Scenarios — Results Comparison

| Parameter | Scenario 1: Partial recovery | Scenario 2: Complete recovery |
| --- | --- | --- |
| Records before failure | 15 | 15 |
| Records in latest backup | 10 | 15 |
| Records restored | 10 | 15 |
| Records lost | 5 | 0 |
| Recovery percentage | 66.67% | 100% |
| Data loss percentage | 33.33% | 0% |
| Measured recovery time | 0.0651 s | 0.09 s |
| Supporting screenshots | 01.PNG | 02.PNG and 03.PNG |

### Conclusion

The prototype successfully demonstrates backup, simulated primary storage failure and recovery using Floci's local S3 emulation. The results show that records created after the last backup can be lost, whereas a complete and up-to-date backup enables zero-data-loss recovery in this simulation. More frequent backups can reduce potential data loss.

The measured restore durations are local experimental results, not guaranteed production Recovery Time Objectives (RTOs). RTO is the maximum acceptable recovery duration; RPO is the maximum acceptable data loss expressed in time. The record-loss counts shown here are observed data-loss outcomes, not time-based RPO measurements. Actual recovery times may vary across runs and computers.

## Step 7: Run Automated Tests (Optional — Terminal 3)

Keep Floci and the backend running. Open a third terminal at the project root and execute:

```powershell
.\backend\.venv-local\Scripts\python.exe -m pytest tests\test_disaster_recovery.py -v
```

The test suite covers:

1. Normal backup and restore without data loss.
2. Primary failure and restore with five unbacked-up records lost.
3. Block record operations during failure (HTTP 503).
4. Restore without an available backup (HTTP 400).

Expected result: all four tests pass. The tests generate or overwrite `test_results.csv` in the project root. Actual results depend on your execution.

**Warning:** Tests reset both demo buckets before each scenario. Do not run them while preserving demonstration data.

## Troubleshooting

| Problem | Solution |
| --- | --- |
| Docker daemon connection error | Start Docker Desktop and check `docker compose ps`. |
| Backend startup fails to connect to S3 | Confirm Floci is running on port 4566; inspect `docker compose logs floci`. |
| Python module not found | Install dependencies using the `.venv-local` Python command in Step 4. |
| PowerShell blocks npm.ps1 | Use `npm.cmd` as shown in Step 5. |
| Backend `/` returns 404 | Open `/docs` or `/status` instead. |
| Dashboard cannot connect to backend | Confirm the backend terminal is running and `/status` responds. Check that the API URL is `http://localhost:8000`. |
| Port already in use | Stop the conflicting application or old project instance before restarting. |
| HTTP 503 during failure simulation | Expected while primary storage is FAILED; restore from the backup. |
| HTTP 400 when restoring | Take a backup before attempting recovery. |

## Step 8: Stop the Application

1. Press **Ctrl+C** in the frontend terminal.
2. Press **Ctrl+C** in the backend terminal.
3. Open a terminal at the project root and execute:

```powershell
docker compose down
```

The Compose file does not define a persistent volume. Do not rely on retaining demo data after removing the container. Backend failure tracking is also held in memory; keep the backend running throughout a failure/restore demonstration.

## Running Again Later

After the first successful installation, open Docker Desktop, start Floci again from the project root with `docker compose up -d`, then run the Uvicorn command from `backend` and `npm.cmd run dev` from `frontend` in separate terminals. Reinstall dependencies only if needed.

## Important URLs

| Component | URL |
| --- | --- |
| React dashboard | http://127.0.0.1:5173 |
| FastAPI Swagger | http://127.0.0.1:8000/docs |
| Backend status | http://127.0.0.1:8000/status |
| S3 API audit logs | http://127.0.0.1:8000/logs |
| Floci S3 endpoint | http://localhost:4566 |

---

This is a local educational prototype. Simulated failure deletes primary objects and blocks operations through the backend's in-memory health state. Recovery restores the latest snapshot, and recovery time measures local restore operations. It is not a production disaster recovery system.
