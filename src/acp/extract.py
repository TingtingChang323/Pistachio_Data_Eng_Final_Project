"""Download an ACP report PDF if needed, register it in a manifest, and optionally archive it on S3."""

import argparse
import calendar
import hashlib
import json
import re
import urllib.request
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

import pdfplumber

from .config import REPORT_MONTH, REPORT_URLS, S3_BUCKET, S3_REGION, SOURCE_PAGE, batch_dir, pdf_path

MONTH_NAMES = tuple(calendar.month_name)[1:]


def month_name(report_month):
    """Return the English month name printed in the report, e.g. 2026-09 -> September."""
    return MONTH_NAMES[int(report_month[5:7]) - 1]


def build_manifest(filename, pdf_bytes, source_url=None, retrieved_at=None):
    """Read report metadata and record the identity of the untouched PDF."""
    with pdfplumber.open(BytesIO(pdf_bytes)) as pdf:
        heading = pdf.pages[0].extract_text()
    summary = re.search(rf"\b({'|'.join(MONTH_NAMES)}) (\d{{4}}) Year to Date Summary - Pounds\b", heading)
    crop_year = re.search(r"\b(\d{4})-(\d{4}) Crop Year\b", heading)
    if not summary or not crop_year:
        raise ValueError("Unrecognized ACP report heading or crop year")
    month_number = MONTH_NAMES.index(summary[1]) + 1
    month = f"{summary[2]}-{month_number:02d}"
    # A crop year runs September through August.
    start_year = int(summary[2]) if month_number >= 9 else int(summary[2]) - 1
    if crop_year.groups() != (str(start_year), str(start_year + 1)):
        raise ValueError(f"Report month {month} is outside crop year {'-'.join(crop_year.groups())}")
    return {
        "report_month": month, "crop_year": "/".join(crop_year.groups()),
        "source_page": SOURCE_PAGE, "source_url": source_url,
        "source_file": filename, "source_size_bytes": len(pdf_bytes),
        "source_sha256": hashlib.sha256(pdf_bytes).hexdigest(),
        "retrieved_at": retrieved_at,
    }


def download(url: str, path: Path) -> None:
    """Save a PDF atomically, refusing anything that is not a PDF."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=60) as response:
        content = response.read()
    if not content.startswith(b"%PDF"):
        raise ValueError(f"{url} did not return a PDF")
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(".part")
    partial.write_bytes(content)
    partial.rename(path)


def modified_at(path: Path) -> str:
    """Return the file's modification time in UTC, recorded as its download time."""
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return modified.isoformat(timespec="seconds")


def upload_pdf(pdf_bytes: bytes, filename: str, report_month: str) -> str:
    """Archive the original PDF on S3 and describe the result."""
    from src.common.s3 import upload_raw_object

    result = upload_raw_object(
        pdf_bytes,
        bucket=S3_BUCKET,
        region=S3_REGION,
        key=f"raw/acp/{report_month}/{filename}",
        content_type="application/pdf",
    )
    status = "Uploaded" if result.created else "Skipped (identical PDF)"
    version = f" (VersionId: {result.version_id})" if result.version_id else ""
    return f"{status}: {result.uri}{version}"


def register(report_month: str, *, upload_s3: bool = False) -> Path:
    """Write the month's manifest, downloading the PDF first when it is missing."""
    path = pdf_path(report_month)
    source_url = REPORT_URLS.get(report_month)
    if not path.exists():
        if source_url is None:
            raise ValueError(f"{path} is missing and REPORT_URLS has no link for {report_month}")
        print(f"Downloading {source_url}")
        download(source_url, path)

    pdf_bytes = path.read_bytes()
    manifest = build_manifest(path.name, pdf_bytes, source_url, modified_at(path))
    if manifest["report_month"] != report_month:
        raise ValueError(f"{path} is the {manifest['report_month']} report, not {report_month}")

    manifest_path = batch_dir("extract", report_month) / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(manifest_path)

    if upload_s3:
        print(upload_pdf(pdf_bytes, path.name, report_month))
    return manifest_path


def main():
    """Register one report month."""
    from botocore.exceptions import BotoCoreError, ClientError

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-month", default=REPORT_MONTH, help="Report month, YYYY-MM")
    parser.add_argument("--upload-s3", action="store_true", help="Archive the original PDF on S3")
    args = parser.parse_args()
    try:
        register(args.report_month, upload_s3=args.upload_s3)
    except (OSError, ValueError, BotoCoreError, ClientError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
