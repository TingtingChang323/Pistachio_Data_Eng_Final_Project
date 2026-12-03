"""Editable defaults for the local ACP pipeline."""

from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
REPORT_MONTH = "2026-09"
RAW_DIR = REPO_ROOT / "data/raw/acp"
EXTRACT_DIR = REPO_ROOT / "data/extract/acp"
PDF_PATH = RAW_DIR / REPORT_MONTH / f"{REPORT_MONTH.replace('-', '_')}.pdf"
CLEAN_CSV_DIR = REPO_ROOT / "data/clean/acp" / REPORT_MONTH
QUALITY_LOG_PATH = REPO_ROOT / "data/quality/acp/quality_log.csv"
S3_BUCKET = "pistachio-project"
S3_REGION = "us-east-1"

# Pounds editions listed on https://acpistachios.org/industry-resources/shipment-reports/.
# When ACP posts a revised edition, it replaces the original here.
_UPLOADS = "https://acpistachios.wpenginepowered.com/wp-content/uploads"
REPORT_URLS = {
    "2025-09": f"{_UPLOADS}/2025/11/09-2025-Inventory-Shipment-Pounds-Revised.pdf",
    "2025-10": f"{_UPLOADS}/2025/12/10-2025-Inventory-Shipment-Pounds-Revised.pdf",
    "2025-11": f"{_UPLOADS}/2025/12/11-2025-Inventory-Shipment-Pounds.pdf",
    "2025-12": f"{_UPLOADS}/2026/01/12-2025-Inventory-Shipment-Pounds.pdf",
    "2026-01": f"{_UPLOADS}/2026/02/01-2026-Inventory-Shipment-Pounds.pdf",
    "2026-02": f"{_UPLOADS}/2026/03/02-2026-Inventory-Shipment-Pounds.pdf",
    "2026-03": f"{_UPLOADS}/2026/04/03-2026-Inventory-Shipment-Pounds.pdf",
    "2026-04": f"{_UPLOADS}/2026/05/04-2026-Inventory-Shipment-Pounds.pdf",
    "2026-05": f"{_UPLOADS}/2026/06/05-2026-Inventory-Shipment-Pounds.pdf",
    "2026-06": f"{_UPLOADS}/2026/07/06-2026-Inventory-Shipment-Pounds.pdf",
    "2026-07": f"{_UPLOADS}/2026/08/07-2026-Inventory-Shipment-Pounds.pdf",
    "2026-08": f"{_UPLOADS}/2026/09/08-2026-Inventory-Shipment-Pounds.pdf",
    "2026-09": f"{_UPLOADS}/2026/10/09-2026-Inventory-Shipment-Pounds.pdf",
    "2026-10": f"{_UPLOADS}/2026/11/10-2026-Inventory-Shipment-Pounds.pdf",
}


def pdf_path_for(report_month):
    """Locate a report month's original PDF, e.g. data/raw/acp/2026-09/2026_09.pdf."""
    return RAW_DIR / report_month / f"{report_month.replace('-', '_')}.pdf"
