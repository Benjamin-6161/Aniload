"""
AnimePahe Episode Downloader
Usage: 
Step 1: run "python3 download.py <anime_name> <quality> <episodes>"
Step 2: run "bash ~/open_kwik.sh"

Examples:
    python3 download.py Naruto 360p [1,2,3]
    python3 download.py "Naruto Shippuden" 1080p·eng [1,2,3,4,5]

Quality format:
    360p          -> 360p, Japanese (default)
    720p          -> 720p, Japanese (default)
    1080p         -> 1080p, Japanese (default)
    360p·eng      -> 360p, English dub
    720p·eng      -> 720p, English dub
    1080p·eng     -> 1080p, English dub

Workflow:
    1. Run this script — it navigates animepahe and collects kwik.cx URLs
    2. When done, run the helper:
           bash open_kwik.sh
    3. Browser opens each episode URL — click Download for each one
    4. Files save to your phone's Downloads folder
"""

import sys
import ast
import asyncio
import re
from pathlib import Path
from playwright.async_api import async_playwright
from curl_cffi import requests as cf_requests

BASE_URL = "https://animepahe.pw"
URLS_FILE = Path("/data/data/com.termux/files/home/anime_download/kwik_urls.txt")


# ── Argument Parsing ──────────────────────────────────────────────────────────

def parse_args():
    """Parse command line arguments."""
    if len(sys.argv) != 4:
        print("Usage: python3 download.py <anime_name> <quality> <episodes>")
        print('Example: python3 download.py Naruto 360p "[1,2,3]"')
        sys.exit(1)

    anime_name = sys.argv[1]
    quality_arg = sys.argv[2]
    episodes_arg = sys.argv[3]

    # Parse quality string e.g. "360p" or "360p·eng"
    if "·" in quality_arg:
        resolution, language = quality_arg.split("·", 1)
    else:
        resolution = quality_arg
        language = None  # Default (Japanese)

    # Parse episodes list e.g. "[1,2,3]"
    try:
        episodes = ast.literal_eval(episodes_arg)
        if not isinstance(episodes, list):
            raise ValueError
        episodes = [int(e) for e in episodes]
    except (ValueError, SyntaxError):
        print(f"Invalid episodes format: {episodes_arg}")
        print('Expected a list like "[1,2,3]"')
        sys.exit(1)

    return anime_name, resolution, language, episodes


# ── Quality Matching ──────────────────────────────────────────────────────────

def match_quality(item_text, resolution, language):
    """
    Check if a dropdown item text matches the desired resolution and language.

    Item text examples:
        "SCY · 360p (58MB)"            <- Japanese (no eng badge)
        "SCY · 360p (57MB)  eng"       <- English dub
        "df68 · 360p (46MB)"           <- no language option
    """
    item_lower = item_text.lower()
    has_eng = "eng" in item_lower

    if resolution.lower() not in item_lower:
        return False

    if language and language.lower() == "eng":
        return has_eng
    else:
        # Default: pick Japanese (no eng badge)
        return not has_eng


# ── Ad/Popup Blocking ─────────────────────────────────────────────────────────

AD_DOMAINS = [
    "doubleclick.net", "googlesyndication.com", "adnxs.com",
    "popads.net", "popcash.net", "trafficjunky.com", "exoclick.com",
    "juicyads.com", "adsterra.com", "propellerads.com",
]

async def block_ads(route):
    """Abort requests to known ad domains."""
    if any(domain in route.request.url for domain in AD_DOMAINS):
        await route.abort()
    else:
        await route.continue_()


# ── Browser Setup ─────────────────────────────────────────────────────────────

async def make_page(playwright):
    browser = await playwright.chromium.launch(
        executable_path="/usr/bin/chromium",
        headless=True,
        args=[
            "--no-sandbox",
            "--disable-setuid-sandbox",
            "--disable-dev-shm-usage",
            "--disable-gpu",
        ]
    )
    context = await browser.new_context(
        user_agent=(
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    )
    page = await context.new_page()
    await page.route("**/*", block_ads)
    return browser, context, page


# ── Step 1: Search for anime via API ─────────────────────────────────────────

async def navigate_to_anime(page, anime_name, cookies):
    """Load homepage to pass DDoS-Guard, then call search API."""
    print(f"[*] Searching for '{anime_name}'...")
    await page.goto(BASE_URL, wait_until="domcontentloaded", timeout=60000)

    # Wait for DDoS-Guard to finish setting cookies
    await page.wait_for_timeout(5000)

    # Grab DDoS-Guard cookies from the browser
    raw_cookies = await page.context.cookies()
    cookies.update({c["name"]: c["value"] for c in raw_cookies})

    # Create shared curl_cffi session for all animepahe API calls
    cf_session = cf_requests.Session()
    cf_session.impersonate = "chrome120"

    # Call search API directly
    search_url = f"{BASE_URL}/api?m=search&q={anime_name.replace(' ', '+')}"
    response = cf_session.get(
        search_url,
        headers={
            "Referer": BASE_URL,
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        },
        cookies=cookies,
        timeout=60,
    )

    if response.status_code != 200:
        print(f"[!] Search API failed with status {response.status_code}")
        sys.exit(1)

    data = response.json()
    results = data.get("data", [])

    # Find exact title match
    match = next((r for r in results if r.get("title") == anime_name), None)
    if not match:
        print(f"[!] No exact match for '{anime_name}'. Available:")
        for r in results:
            print(f"    - {r.get('title')}")
        sys.exit(1)

    print(f"[*] Found: {match['title']} ({match['episodes']} episodes)")
    return match["id"], match["session"], cf_session


# ── Step 2: Get episode session ID via API ────────────────────────────────────

def get_episode_session(anime_session, episode_num, cookies, cf_session):
    """Get the episode session ID from the release API."""
    print(f"[*] Looking up episode {episode_num}...")

    page_num = 1
    while True:
        r = cf_session.get(
            f"{BASE_URL}/api?m=release&id={anime_session}&sort=episode_asc&page={page_num}",
            headers={"Referer": BASE_URL},
            cookies=cookies,
            timeout=60,
        )

        if r.status_code != 200:
            print(f"[!] Episode API failed with status {r.status_code}")
            return None

        data = r.json()
        episodes = data.get("data", [])

        # Find matching episode number
        match = next((e for e in episodes if e["episode"] == episode_num), None)
        if match:
            print(f"[*] Found episode {episode_num}")
            return match["session"]

        # Paginate if needed
        if page_num >= data.get("last_page", 1):
            print(f"[!] Episode {episode_num} not found in {data['total']} episodes.")
            return None

        page_num += 1


# ── Step 3: Navigate to episode play page ────────────────────────────────────

async def navigate_to_episode(page, anime_session, episode_session):
    """Navigate directly to the episode play page."""
    play_url = f"{BASE_URL}/play/{anime_session}/{episode_session}"
    print(f"[*] Navigating to episode page...")
    await page.goto(play_url, wait_until="domcontentloaded", timeout=60000)


# ── Step 4: Get pahe.win URL from download dropdown ──────────────────────────

async def get_pahewin_url(page, resolution, language):
    """Open download dropdown and return the pahe.win URL for the desired quality."""
    print(f"[*] Looking for quality: {resolution}" + (f"·{language}" if language else "") + "...")

    # Use JS click to bypass any ad overlays
    await page.eval_on_selector("a#downloadMenu", "el => el.click()")
    await page.wait_for_selector("#pickDownload.show", timeout=60000)

    items = page.locator("#pickDownload a.dropdown-item")
    count = await items.count()

    for i in range(count):
        item = items.nth(i)
        text = await item.inner_text()
        if match_quality(text, resolution, language):
            href = await item.get_attribute("href")
            print(f"[*] Matched: {text.strip()} -> {href}")
            return href

    print(f"[!] No matching quality found. Available options:")
    for i in range(count):
        text = await items.nth(i).inner_text()
        print(f"    - {text.strip()}")
    return None


# ── Step 5: Get kwik.cx URL from pahe.win ────────────────────────────────────

async def get_kwik_url(context, pahewin_url):
    """Visit pahe.win and extract the kwik.cx URL directly from the button href."""
    print(f"[*] Opening pahe.win: {pahewin_url}")

    kwik_page = await context.new_page()
    await kwik_page.route("**/*", block_ads)
    await kwik_page.goto(pahewin_url, wait_until="domcontentloaded")
    await kwik_page.wait_for_selector("a.btn.redirect")

    # Wait for JS countdown to populate the real kwik.cx URL
    await kwik_page.wait_for_function(
        "document.querySelector('a.btn.redirect').href.includes('kwik.cx')",
        timeout=15000
    )

    kwik_url = await kwik_page.get_attribute("a.btn.redirect", "href")
    await kwik_page.close()

    print(f"[*] kwik.cx URL: {kwik_url}")
    return kwik_url


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    anime_name, resolution, language, episodes = parse_args()

    print(f"\nAnimePahe Downloader")
    print(f"{'='*40}")
    print(f"Anime    : {anime_name}")
    print(f"Quality  : {resolution}" + (f"·{language}" if language else " (Japanese)"))
    print(f"Episodes : {episodes}")
    print(f"{'='*40}\n")

    async with async_playwright() as playwright:
        browser, context, page = await make_page(playwright)

        try:
            # Shared cookies dict — populated after DDoS-Guard passes
            cookies = {}

            # Search for anime and get IDs
            anime_id, anime_session, cf_session = await navigate_to_anime(page, anime_name, cookies)

            # Collect kwik.cx URLs for all requested episodes
            kwik_urls = []

            for episode_num in episodes:
                print(f"\n--- Episode {episode_num} ---")

                # Get episode session ID from API
                episode_session = get_episode_session(anime_session, episode_num, cookies, cf_session)
                if not episode_session:
                    print(f"[!] Skipping episode {episode_num}")
                    continue

                # Navigate directly to episode play page
                await navigate_to_episode(page, anime_session, episode_session)

                # Get pahe.win URL from download dropdown
                pahewin_url = await get_pahewin_url(page, resolution, language)
                if not pahewin_url:
                    print(f"[!] Skipping episode {episode_num}")
                    continue

                # Get kwik.cx URL from pahe.win
                kwik_url = await get_kwik_url(context, pahewin_url)
                kwik_urls.append((episode_num, kwik_url))
                print(f"[*] Queued episode {episode_num}")

        finally:
            await browser.close()

    # Write URLs to file for the Termux helper script
    if kwik_urls:
        with open(URLS_FILE, "w") as f:
            for ep, url in kwik_urls:
                f.write(f"{url}\n")

        print(f"\n{'='*40}")
        print(f"[+] {len(kwik_urls)} episode(s) ready to download.")
        print(f"[*] Now run:")
        print(f"        bash open_kwik.sh")
        print(f"[*] Browser will open each episode — click Download for each one.")
        print(f"[*] Files will save to your phone's Downloads folder.")
        print(f"{'='*40}")
    else:
        print("\n[!] No episodes were queued.")


if __name__ == "__main__":
    asyncio.run(main())
