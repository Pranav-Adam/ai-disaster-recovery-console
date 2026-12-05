"""Configuration settings for the AI-Assisted Disaster Recovery Console backend.

All AWS settings point to the local Floci S3 emulator using dummy credentials.
No real AWS resources or secrets are used.
"""

import os
from dotenv import load_dotenv

# Load environment variables from .env if present (falls back to safe local defaults)
load_dotenv()

AWS_ENDPOINT_URL: str = os.getenv("AWS_ENDPOINT_URL", "http://localhost:4566")
AWS_ACCESS_KEY_ID: str = os.getenv("AWS_ACCESS_KEY_ID", "test")
AWS_SECRET_ACCESS_KEY: str = os.getenv("AWS_SECRET_ACCESS_KEY", "test")
AWS_DEFAULT_REGION: str = os.getenv("AWS_DEFAULT_REGION", "us-east-1")

PRIMARY_BUCKET: str = os.getenv("PRIMARY_BUCKET", "primary-records")
BACKUP_BUCKET: str = os.getenv("BACKUP_BUCKET", "backup-records")
