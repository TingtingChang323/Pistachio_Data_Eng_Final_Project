"""Settings shared by every dataset pipeline."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
S3_BUCKET = "pistachio-project"
S3_REGION = "us-east-1"
