#!/usr/bin/env python3
"""Playwright test: check if the Overview page auto-refreshes."""
import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()

        # Track ALL console logs including errors
        all_logs = []
        def on_console(msg):
            txt = f"[{msg.type}] {msg.text}"
            all_logs.append(txt)
            print(txt)

        page.on("console", on_console)

        # Track page errors
        def on_page_error(error):
            print(f"[PAGE ERROR] {error}")

        page.on("pageerror", on_page_error)

        # Track navigations
        def on_navigation(frame):
            if frame == page.main_frame:
                print(f"[NAV] -> {frame.url}")

        page.on("framenavigated", on_navigation)

        # Track requests
        req_count = {"api": 0, "ws": 0}
        def on_request(request):
            if "/api/" in request.url:
                req_count["api"] += 1
            if "/ws" in request.url:
                req_count["ws"] += 1

        page.on("request", on_request)

        print("=== Loading page ===")
        await page.goto("http://127.0.0.1:8765", wait_until="networkidle", timeout=15000)
        print(f"URL: {page.url}")

        # Wait for content to appear
        print("\n=== Waiting 10s ===")
        await asyncio.sleep(10)

        # Check DOM
        body_html = await page.evaluate("document.body.innerHTML.substring(0, 2000)")
        print(f"\n=== Body HTML (first 2000 chars) ===")
        print(body_html)

        # Check all elements
        h1_list = await page.query_selector_all("h1")
        print(f"\nh1 elements: {len(h1_list)}")
        for h in h1_list:
            print(f"  h1: {await h.text_content()}")

        h2_list = await page.query_selector_all("h2")
        print(f"h2 elements: {len(h2_list)}")
        for h in h2_list:
            print(f"  h2: {await h.text_content()}")

        buttons = await page.query_selector_all("button")
        print(f"buttons: {len(buttons)}")

        print(f"\nAPI requests: {req_count['api']}")
        print(f"WS requests: {req_count['ws']}")
        print(f"Total console logs: {len(all_logs)}")

        # Check for errors
        errors = [l for l in all_logs if 'error' in l.lower() or 'fail' in l.lower()]
        if errors:
            print(f"\n=== Errors ===")
            for e in errors:
                print(f"  {e}")

        await browser.close()

asyncio.run(main())
