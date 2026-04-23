"""
Mercari Profile Scraper - Extracts listed (non-sold) items from a Mercari JP user profile.
Uses Playwright for browser automation to handle the JavaScript-rendered page.
"""

import os
import re
import sys
import time
import logging
from dataclasses import dataclass

from playwright.sync_api import sync_playwright, Page, Browser

logger = logging.getLogger(__name__)

# Set Playwright browser path for PyInstaller bundles
if getattr(sys, "frozen", False):
    _browsers_path = os.path.join(sys._MEIPASS, "ms-playwright")
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = _browsers_path

BASE_URL = "https://jp.mercari.com"


@dataclass
class MercariItem:
    title: str
    price: int  # JPY
    url: str


def _extract_items_from_page(page: Page) -> list[MercariItem]:
    """Extract visible items from the current page state."""
    items = []
    item_cells = page.query_selector_all('[data-testid="item-cell"]')

    for cell in item_cells:
        try:
            link_el = cell.query_selector('[data-testid="thumbnail-link"]')
            if not link_el:
                continue

            href = link_el.get_attribute("href")
            if not href or "/item/" not in href:
                continue

            # Check if item is sold - sold items have a sticker with aria-label="売り切れ"
            sticker = cell.query_selector('[data-testid="thumbnail-sticker"]')
            if sticker:
                aria_label = sticker.get_attribute("aria-label") or ""
                if "売り切れ" in aria_label:
                    continue

            # Extract title and JPY price from the thumbnail's aria-label
            # Format: "商品名の画像 10,000円 US$65.90" or "商品名の画像 10,000円"
            thumbnail_div = cell.query_selector(".merItemThumbnail")
            aria_label = thumbnail_div.get_attribute("aria-label") if thumbnail_div else ""

            # Extract JPY price from aria-label
            price_match = re.search(r"([\d,]+)円", aria_label or "")
            price = int(price_match.group(1).replace(",", "")) if price_match else 0

            # Extract title from aria-label: "タイトルの画像 価格"
            title_match = re.match(r"(.+?)の画像", aria_label or "")
            title = title_match.group(1).strip() if title_match else ""

            # Fallback: get title from item name element
            if not title:
                name_el = cell.query_selector('[data-testid="thumbnail-item-name"]')
                if name_el:
                    title = name_el.inner_text().strip()

            if not title:
                continue

            item_url = f"{BASE_URL}{href}" if href.startswith("/") else href

            items.append(MercariItem(title=title, price=price, url=item_url))

        except Exception as e:
            logger.warning(f"Error extracting item: {e}")
            continue

    return items


def scrape_mercari_profile(
    profile_url: str,
    max_pages: int = 100,
    progress_callback=None,
    stop_event=None,
) -> list[MercariItem]:
    """
    Scrape all listed (non-sold) items from a Mercari JP user profile.

    Args:
        profile_url: Full URL to the Mercari user profile page.
        max_pages: Maximum number of "load more" clicks.
        progress_callback: Optional callback function(message: str) for progress updates.
        stop_event: Optional threading.Event; when set, scraping stops and returns items found so far.

    Returns:
        List of MercariItem objects.
    """
    all_items: list[MercariItem] = []
    seen_urls: set[str] = set()

    def should_stop() -> bool:
        return stop_event is not None and stop_event.is_set()

    def notify(msg: str):
        if progress_callback:
            progress_callback(msg)
        logger.info(msg)

    def accumulate(items: list[MercariItem]):
        """Add new items to all_items, deduplicating by URL."""
        for item in items:
            if item.url not in seen_urls:
                seen_urls.add(item.url)
                all_items.append(item)

    notify("ブラウザを起動中...")

    with sync_playwright() as p:
        browser: Browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            locale="ja-JP",
            extra_http_headers={"Accept-Language": "ja-JP,ja;q=0.9"},
        )
        page = context.new_page()

        notify("ページを読み込み中...")
        page.goto(profile_url, wait_until="domcontentloaded", timeout=60000)

        # Wait for item cells to appear
        try:
            page.wait_for_selector('[data-testid="item-cell"]', timeout=15000)
        except Exception:
            pass
        time.sleep(3)

        # Click "もっとみる" / "もっと見る" button repeatedly to load all items
        no_change_count = 0
        prev_total = 0

        for page_num in range(max_pages):
            # Check if stop was requested
            if should_stop():
                notify("停止リクエストを受信しました...")
                break

            # Extract and accumulate items - scroll through current content
            # to handle virtual/lazy rendering
            page_height = page.evaluate("document.body.scrollHeight")
            vp_height = page.evaluate("window.innerHeight")
            step = max(vp_height, 500)
            pos = 0
            while pos < page_height:
                if should_stop():
                    break
                page.evaluate(f"window.scrollTo(0, {pos})")
                time.sleep(0.15)
                accumulate(_extract_items_from_page(page))
                pos += step

            if should_stop():
                notify("停止リクエストを受信しました...")
                break

            notify(f"読み込み中... {len(all_items)} 件の商品を検出 (ページ {page_num + 1})")

            # Check if total accumulated count changed
            if len(all_items) == prev_total:
                no_change_count += 1
                if no_change_count >= 3:
                    break
            else:
                no_change_count = 0
            prev_total = len(all_items)

            # Scroll to bottom to trigger any lazy loading
            page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
            time.sleep(1)

            if should_stop():
                notify("停止リクエストを受信しました...")
                break

            # Try to find and click the "load more" button
            load_more = None
            for selector in [
                'button:has-text("もっとみる")',
                'button:has-text("もっと見る")',
                '[data-testid*="pager"] button',
            ]:
                try:
                    btn = page.query_selector(selector)
                    if btn and btn.is_visible():
                        load_more = btn
                        break
                except Exception:
                    continue

            if not load_more and not should_stop():
                # Retry after a short wait - button may still be loading
                time.sleep(2)
                for selector in [
                    'button:has-text("もっとみる")',
                    'button:has-text("もっと見る")',
                    '[data-testid*="pager"] button',
                ]:
                    try:
                        btn = page.query_selector(selector)
                        if btn and btn.is_visible():
                            load_more = btn
                            break
                    except Exception:
                        continue

            if should_stop():
                notify("停止リクエストを受信しました...")
                break

            if not load_more:
                break

            try:
                # Scroll to the button and click
                load_more.scroll_into_view_if_needed()
                time.sleep(0.5)

                prev_dom_count = len(page.query_selector_all('[data-testid="item-cell"]'))
                load_more.click()

                # Wait dynamically for new items to appear (up to 15 seconds)
                loaded = False
                for _ in range(30):
                    if should_stop():
                        break
                    time.sleep(0.5)
                    new_dom_count = len(page.query_selector_all('[data-testid="item-cell"]'))
                    if new_dom_count > prev_dom_count:
                        loaded = True
                        break

                # Extra settle time for rendering
                if loaded:
                    time.sleep(1)
                else:
                    time.sleep(3)
            except Exception as e:
                logger.warning(f"Error clicking load more: {e}")
                break

        # Final pass: scroll through the entire page to extract lazily-rendered items
        if not should_stop():
            notify("全アイテムを読み取り中（スクロール中）...")
        page.evaluate("window.scrollTo(0, 0)")
        time.sleep(1)

        scroll_height = page.evaluate("document.body.scrollHeight")
        viewport_height = page.evaluate("window.innerHeight")
        scroll_step = max(viewport_height // 2, 300)
        current_scroll = 0

        while current_scroll < scroll_height:
            if stop_event and stop_event.is_set():
                break

            page.evaluate(f"window.scrollTo(0, {current_scroll})")
            time.sleep(0.3)

            accumulate(_extract_items_from_page(page))
            current_scroll += scroll_step

        # Final extraction at the very bottom
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        time.sleep(1)
        accumulate(_extract_items_from_page(page))

        notify(f"スクレイピング完了: {len(all_items)} 件の出品中商品を取得")

        browser.close()

    return all_items
