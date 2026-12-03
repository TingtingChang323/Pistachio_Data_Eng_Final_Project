"""Run extract, ingestion, and clean for several ACP report months in order.

Each month's PDF is downloaded from config.REPORT_URLS when it is not already in
data/raw/acp/YYYY-MM/. The run stops at the first month that fails, so later
months are never published on top of a failed one.

    python -m src.acp.run_months 2025-09 2025-10 --upload-s3
    python -m src.acp.run_months --all --upload-s3
"""

import argparse
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

from .config import REPO_ROOT, REPORT_URLS, pdf_path_for


def download(url, path):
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


def retrieved_at(path):
    """Use the PDF's modification time as its download time, in UTC."""
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    return modified.isoformat(timespec="seconds")


def run_step(module, *args):
    """Run one existing ACP command; a non-zero exit raises CalledProcessError."""
    subprocess.run([sys.executable, "-m", f"src.acp.{module}", *args], cwd=REPO_ROOT, check=True)


def run_month(month, upload_s3):
    """Publish one report month: raw PDF, manifest, raw tables, clean tables, and CSVs."""
    pdf = pdf_path_for(month)
    if not pdf.exists():
        print(f"Downloading {REPORT_URLS[month]}")
        download(REPORT_URLS[month], pdf)

    extract_args = [str(pdf), "--source-url", REPORT_URLS[month], "--retrieved-at", retrieved_at(pdf)]
    if upload_s3:
        extract_args.append("--upload-s3")
    run_step("extract", *extract_args)
    run_step("ingestion", str(pdf))
    run_step("clean", month, "--csv-dir", str(REPO_ROOT / "data/clean/acp" / month))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("months", nargs="*", metavar="YYYY-MM", help="Report months, run in the order given")
    parser.add_argument("--all", action="store_true", help="Run every month in config.REPORT_URLS")
    parser.add_argument("--upload-s3", action="store_true", help="Archive each original PDF in S3")
    args = parser.parse_args()

    months = sorted(REPORT_URLS) if args.all else args.months
    if not months:
        parser.error("Give report months or --all.")
    unknown = [month for month in months if month not in REPORT_URLS]
    if unknown:
        parser.error(f"No source URL in config.REPORT_URLS for: {', '.join(unknown)}")

    for month in months:
        print(f"===== ACP {month}", flush=True)
        try:
            run_month(month, args.upload_s3)
        except (subprocess.CalledProcessError, OSError, ValueError) as error:
            sys.exit(f"Stopped at {month}: {error}")
    print(f"Finished {len(months)} month(s): {', '.join(months)}")


if __name__ == "__main__":
    main()
