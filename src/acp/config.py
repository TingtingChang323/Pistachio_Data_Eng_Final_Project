"""Paths and defaults for the ACP monthly inventory and shipment reports."""

from pathlib import Path

from src.common.settings import REPO_ROOT, S3_BUCKET, S3_REGION

DATA_DIR = REPO_ROOT / "data"
DATASET = "acp"
REPORT_MONTH = "2026-09"
SOURCE_PAGE = "https://acpistachios.org/industry-resources/shipment-reports/"
QUALITY_LOG_PATH = DATA_DIR / "quality" / DATASET / "quality_log.csv"

RAW_TABLES = {
    "inventory": "raw.acp_inventory",
    "shipments": "raw.acp_shipments",
    "export_destinations": "raw.acp_export_destinations",
}

# Pounds editions listed on SOURCE_PAGE.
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


def batch_dir(layer: str, report_month: str) -> Path:
    """Locate a data layer by report month, e.g. data/clean/acp/2026-09."""
    return DATA_DIR / layer / DATASET / report_month


def pdf_path(report_month: str) -> Path:
    """Locate a report month's original PDF, e.g. data/raw/acp/2026-09/2026_09.pdf."""
    return batch_dir("raw", report_month) / f"{report_month.replace('-', '_')}.pdf"
