"""
Google Sheets integration for Mercari Inventory Tracker.
Uses gspread with service account authentication.
"""

import logging
from pathlib import Path

import gspread
from google.oauth2.service_account import Credentials

from scraper import MercariItem

logger = logging.getLogger(__name__)

SCOPES = [
    "https://www.googleapis.com/auth/spreadsheets",
    "https://www.googleapis.com/auth/drive",
]

SHEET_NAME = "mercari"
HEADERS = ["商品名", "URL", "販売価格", "仕入金額"]


def _to_numeric(val):
    """Convert a string value to a numeric type if possible."""
    if isinstance(val, (int, float)):
        return val
    if not isinstance(val, str) or not val.strip():
        return ""
    cleaned = val.replace(",", "").replace("¥", "").replace("￥", "").replace(" ", "").replace("\u3000", "").strip()
    if not cleaned:
        return ""
    try:
        return int(cleaned)
    except ValueError:
        try:
            return float(cleaned)
        except ValueError:
            return val


def _get_client(credentials_path: str) -> gspread.Client:
    """Create an authenticated gspread client from a service account JSON key."""
    creds = Credentials.from_service_account_file(credentials_path, scopes=SCOPES)
    return gspread.authorize(creds)


def update_sheet(
    spreadsheet_url: str,
    credentials_path: str,
    items: list[MercariItem],
    progress_callback=None,
) -> int:
    """
    Update Google Sheet with scraped Mercari items.

    Behavior:
    - Opens the spreadsheet by URL
    - Finds or creates the "mercari" worksheet
    - Keeps existing rows whose URL still appears in the scraped items (preserves 仕入金額)
    - Adds new items that weren't in the sheet before
    - Removes rows for items no longer listed (sold)

    Args:
        spreadsheet_url: Full URL of the Google Spreadsheet.
        credentials_path: Path to the service account JSON key file.
        items: List of MercariItem objects to write.
        progress_callback: Optional callback for progress updates.

    Returns:
        Number of items written.
    """
    def notify(msg: str):
        if progress_callback:
            progress_callback(msg)
        logger.info(msg)

    notify("Google Sheets に接続中...")

    client = _get_client(credentials_path)

    # Open spreadsheet by URL
    spreadsheet = client.open_by_url(spreadsheet_url)

    # Find or create the "mercari" worksheet
    try:
        worksheet = spreadsheet.worksheet(SHEET_NAME)
    except gspread.exceptions.WorksheetNotFound:
        worksheet = spreadsheet.add_worksheet(title=SHEET_NAME, rows=1000, cols=10)

    notify("既存データを読み込み中...")

    # Read existing data - detect columns by header name to handle extra columns (e.g. "No.")
    existing_rows = worksheet.get_all_values()
    existing_by_url: dict[str, str] = {}  # URL -> purchase_price
    if existing_rows:
        header = existing_rows[0]
        col_map = {h.strip(): i for i, h in enumerate(header)}
        url_idx = col_map.get("URL")
        purchase_idx = col_map.get("仕入金額")

        if url_idx is not None and len(existing_rows) > 1:
            for row in existing_rows[1:]:
                url_val = row[url_idx] if url_idx < len(row) else ""
                purchase_val = ""
                if purchase_idx is not None and purchase_idx < len(row):
                    purchase_val = row[purchase_idx]
                if url_val:
                    existing_by_url[url_val] = purchase_val

    logger.info(f"既存データ: {len(existing_by_url)} 件 (仕入金額あり: {sum(1 for v in existing_by_url.values() if v)} 件)")

    # Build new rows: keep existing rows (preserve 仕入金額), add new items
    scraped_urls = {item.url for item in items}
    new_rows = [HEADERS]
    kept = 0
    added = 0

    for item in items:
        if item.url in existing_by_url:
            # Keep existing purchase price (preserves manually entered 仕入金額)
            purchase_price = _to_numeric(existing_by_url[item.url])
            new_rows.append([item.title, item.url, item.price, purchase_price])
            kept += 1
        else:
            # New item
            new_rows.append([item.title, item.url, item.price, ""])
            added += 1

    removed = len(existing_by_url) - kept

    notify(f"更新中... 既存 {kept} 件 / 新規 {added} 件 / 削除 {removed} 件")

    # Clear and rewrite
    worksheet.clear()

    # Batch update for efficiency
    worksheet.update(
        range_name=f"A1:D{len(new_rows)}",
        values=new_rows,
    )

    # Format header row (bold)
    worksheet.format("A1:D1", {
        "textFormat": {"bold": True},
        "backgroundColor": {"red": 0.9, "green": 0.9, "blue": 0.95},
    })

    # Format price columns as number
    worksheet.format(f"C2:C{len(new_rows)}", {
        "numberFormat": {"type": "NUMBER", "pattern": "#,##0"},
    })
    worksheet.format(f"D2:D{len(new_rows)}", {
        "numberFormat": {"type": "NUMBER", "pattern": "#,##0"},
    })

    total = len(new_rows) - 1
    notify(f"完了: {total} 件 (既存 {kept} / 新規 {added} / 削除 {removed})")

    return total
