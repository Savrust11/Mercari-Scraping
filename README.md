# Mercari Inventory Tracker (Mercari 在庫管理ツール)

Automatically scrapes listed items from a Mercari JP seller profile and exports them to Google Sheets.  
Built with **Playwright** (headless Chromium), **Flask** (local GUI), and **gspread** (Sheets API).

![screenshot](https://img.shields.io/badge/platform-macOS-lightgrey)

## Features

- Scrapes all **listed (non-sold)** items from a Mercari profile page
- Writes product name, URL, and price to Google Sheets
- Preserves manually-entered purchase cost (仕入金額) column across runs
- Removes delisted/sold items automatically
- Real-time progress bar with stop-and-save support
- Builds into a standalone macOS executable (no Python required to run)

---

## Quick Start (Run from Source)

### Prerequisites

- Python 3.10+
- A Google Cloud service account with Sheets & Drive API enabled

### 1. Clone & install dependencies

```bash
git clone <this-repo>
cd MERCARI_EXTRACTION

python -m venv .venv
source .venv/bin/activate   # macOS / Linux
# .venv\Scripts\activate    # Windows

pip install -r requirements.txt
playwright install chromium
```

### 2. Set up Google credentials

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create a project (or use an existing one)
3. Enable **Google Sheets API** and **Google Drive API**
4. Create a **Service Account** → download the JSON key
5. Rename the key to `credentials.json` and place it in the project root  
   (see `credentials.json.example` for the expected format)
6. Share your Google Spreadsheet with the service account email (`client_email` in the JSON) as **Editor**

### 3. Configure your URLs

Edit the two constants at the top of `app.py`:

```python
PROFILE_URL = "https://jp.mercari.com/user/profile/YOUR_USER_ID"
SHEET_URL   = "https://docs.google.com/spreadsheets/d/YOUR_SHEET_ID/edit"
```

### 4. Run

```bash
python app.py
```

A browser window opens automatically at `http://127.0.0.1:5847`.  
Click **抽出開始** to start scraping → data is written to your Google Sheet.

---

## Build Standalone Executable (macOS)

```bash
python build.py
```

This creates a single-file executable at `dist/MercariInventory`.

### To distribute / run on another Mac

1. Copy `dist/MercariInventory` to the target machine
2. Place `credentials.json` **next to** the executable
3. Run:

```bash
chmod +x MercariInventory
./MercariInventory
```

The GUI opens in the default browser — no Python installation needed.

---

## Google Sheet Format

Each run updates the `mercari` worksheet:

| Column | Header | Description |
|--------|--------|-------------|
| A | 商品名 | Product title |
| B | URL | Mercari item page link |
| C | 販売価格 | Listing price (JPY) |
| D | 仕入金額 | Purchase cost — enter manually; preserved across runs |

- **New items** are appended at the bottom
- **Delisted items** (no longer on profile) are removed
- **仕入金額** values you entered are kept as long as the item URL still exists

---

## Project Structure

```
app.py              # Flask web app + pipeline orchestration
scraper.py          # Playwright-based Mercari scraper
sheets.py           # Google Sheets read/write logic
build.py            # PyInstaller build script
templates/
  index.html        # Single-page GUI
credentials.json    # ⚠️ YOUR key (git-ignored, never commit)
credentials.json.example  # Template showing expected format
requirements.txt    # Python dependencies
```

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `credentials.json が見つかりません` | Place `credentials.json` next to the executable or in the project root |
| `Playwright browsers not found` | Run `playwright install chromium` |
| Scraping is slow / stuck | Each "load more" page takes time; you can click **停止して保存** to save what's been scraped so far |
| Sheet not updating | Make sure the service account email has **Editor** access to the spreadsheet |

## ファイル構成
```
├── app.py          # メインアプリ (Flask GUI)
├── scraper.py      # Mercariスクレイパー
├── sheets.py       # Google Sheets連携
├── build.py        # PyInstallerビルドスクリプト
├── templates/
│   └── index.html  # GUI (HTML/CSS/JS)
└── requirements.txt
```
