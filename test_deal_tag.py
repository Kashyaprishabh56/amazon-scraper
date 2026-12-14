#!/usr/bin/env python3
"""
Test script for extract_deal_tag function.
Run this locally after saving an Amazon product page as HTML.
"""

import re
from pathlib import Path
from playwright.sync_api import sync_playwright

# Copy the updated extract_deal_tag function here
def extract_deal_tag(page):
    deal_selectors = [
        ".dealBadgeTextColor",
        "#dealBadge_feature_div",
        ".promoPriceBlockMessage",
        "[data-cy='dealBadge']",
        ".a-badge-label-inner",
        "#dealBadge_feature_div .a-badge-text",
        ".lightningDealBadge",
        "[data-testid='deal-badge']",
        ".deal-badge-text",
        "#promoPriceBlock .promoPriceBlockMessage",
        ".a-badge-text",
        "[data-asin] .dealBadgeTextColor"
    ]

    allowed_keywords = [
        "limited time deal",
        "mega deal",
        "deal of the day",
        "prime day deal",
        "deal",
        "ends in",
        "ends ",
        "great indian festival",
        "great indian sale",
        "festival deal",
        "festival offer",
        "special festival",
        "diwali deal",
        "diwali offer",
        "holiday deal",
        "festive deal",
        "festive offer"
    ]

    blocked_patterns = [
        r"^-\d+%$",
        r"^save\s*[₹$€£]?\s*\d",
        r"^\d+%\s*off$"
    ]

    for sel in deal_selectors:
        try:
            locator = page.locator(sel)
            count = locator.count()
            for i in range(min(count, 5)):
                raw_text = (locator.nth(i).inner_text(timeout=2000) or "").strip()
                if not raw_text:
                    raw_text = (locator.nth(i).text_content(timeout=2000) or "").strip()
                if not raw_text:
                    continue

                normalized = " ".join(raw_text.split())
                lowered = normalized.lower()

                if any(re.fullmatch(pattern, lowered) for pattern in blocked_patterns):
                    continue

                if any(keyword in lowered for keyword in allowed_keywords):
                    return normalized
        except:
            continue

    return "Not found"


def test_with_url(url):
    """Test with live URL (requires internet)"""
    print(f"Testing: {url}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(url, timeout=45000, wait_until="domcontentloaded")
            page.wait_for_timeout(2000)
            deal_tag = extract_deal_tag(page)
            print(f"  Deal Tag: {deal_tag}")
        except Exception as e:
            print(f"  Error: {e}")
        finally:
            browser.close()


def test_with_html_file(html_path):
    """Test with saved HTML file"""
    print(f"Testing HTML file: {html_path}")
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page()
        try:
            page.goto(f"file://{html_path.absolute()}")
            page.wait_for_timeout(1000)
            deal_tag = extract_deal_tag(page)
            print(f"  Deal Tag: {deal_tag}")
        except Exception as e:
            print(f"  Error: {e}")
        finally:
            browser.close()


if __name__ == "__main__":
    # Option 1: Test with live URL (uncomment and add URL)
    # test_with_url("https://www.amazon.in/dp/B0179V3H5W")

    # Option 2: Test with saved HTML file
    # Save a product page as HTML in browser (Ctrl+S -> Webpage, HTML Only)
    # Then update this path:
    html_file = Path("saved_page.html")
    if html_file.exists():
        test_with_html_file(html_file)
    else:
        print("No saved HTML file found. Either:")
        print("1. Save an Amazon product page as HTML and name it 'saved_page.html'")
        print("2. Or uncomment the test_with_url line and add a URL")
        print("\nTesting first URL live...")
        test_with_url("https://www.amazon.in/dp/B0179V3H5W")