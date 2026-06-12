# AnimePahe Downloader

A command-line tool that automates finding and downloading anime episodes from AnimePahe. It handles all the navigation, ads, and popups automatically — you only need to click Download once per episode in a browser at the end.

---

## Project Structure

```
anime_download/
├── download.py       # Main script — run this first
├── open_kwik.sh      # Helper script — run this after 
├── kwik_urls.txt     # Auto-generated list of episode download URLs
├── downloads/        # Downloaded episodes saved here
├── requirements.txt
└── README.md
```

---

## How It Works

AnimePahe uses multiple layers of bot protection:

- **DDoS-Guard** on animepahe.pw — handled by loading the site in a headless Chromium browser
- **Ads and popups** on episode pages — blocked by a domain blocklist
- **Cloudflare** on kwik.cx (the download host) — bypassed by opening URLs in your real browser

The workflow is split into two stages:

**Stage 1 — `download.py`** (runs in proot):
1. Loads animepahe.pw to get past DDoS-Guard and collect session cookies
2. Calls the animepahe search API to find the anime and get its ID
3. Calls the episode release API to get each episode's session ID
4. Navigates to each episode's play page using a headless browser
5. Opens the download dropdown and finds the matching quality
6. Opens pahe.win to get the kwik.cx URL for each episode
7. Saves all kwik.cx URLs to `kwik_urls.txt`

**Stage 2 — `open_kwik.sh`** (runs in termux local):
1. Reads each URL from `kwik_urls.txt`
2. Opens it in browser using `termux-open-url`
3. Waits for you to click Download in browser
4. Moves to the next episode when you press Enter

---

## Requirements

### System
- Termux with proot-distro (Debian/Ubuntu)
- Firefox/Chrome for Android installed on your phone

### Python dependencies
Install inside proot:
```bash
pip install -r requirements.txt
playwright install chromium
```

### System packages
Install inside proot:
```bash
apt install chromium
```

---

## Setup

1. Clone or copy the project folder to:
   ```
   /data/data/com.termux/files/home/anime_download/
   ```

2. Inside proot, install dependencies:
   ```bash
   pip install -r requirements.txt
   pip install playwright
   playwright install chromium
   apt install chromium
   ```

3. Make the helper script executable (run in native Termux):
   ```bash
   chmod +x /data/data/com.termux/files/home/anime_download/open_kwik.sh
   ```

---

## Usage

### Step 1 — Run the main script (inside proot)

```bash
python3 download.py <anime_name> <quality> <episodes>
```

**Arguments:**

| Argument | Type | Description |
|---|---|---|
| `anime_name` | string | Exact anime title as it appears on AnimePahe. Use quotes for titles with spaces. |
| `quality` | string | Resolution and optionally language (see Quality Format below). |
| `episodes` | list | Python-style list of episode numbers to download. Square brackets with episode numbers seperated by commas and no spaces|

**Quality Format:**

| Argument | Result |
|---|---|
| `360p` | 360p, Japanese audio (default) |
| `720p` | 720p, Japanese audio (default) |
| `1080p` | 1080p, Japanese audio (default) |
| `360p·eng` | 360p, English dub |
| `720p·eng` | 720p, English dub |
| `1080p·eng` | 1080p, English dub |

**Examples:**

```bash
# Download episodes 1-5 of Naruto in 360p
python3 download.py Naruto 360p "[1,2,3,4,5]"

# Download episodes 10 and 11 of Naruto Shippuden in 720p
python3 download.py "Naruto Shippuden" 720p "[10,11]"

# Download episode 1 of an anime with English dub in 1080p
python3 download.py "Sword Art Online" 1080p·eng "[1]"
```

When the script finishes it will print:
```
[+] 2 episode(s) ready to download.
[*] Now switch to native Termux and run:
        bash open_kwik.sh
```

### Step 2 — Open episodes in browser (native Termux)

Switch to your native Termux session, cd to project directory and run:

```bash
bash open_kwik.sh
```

For each episode:
1. Browser opens the kwik.cx download page automatically
2. Pass the Cloudflare "Verify you are human" check if it appears
3. Click the green **Download** button
4. Press **Enter** in Termux to move to the next episode

Downloaded files are saved to your phone's **Downloads** folder.

---

## Troubleshooting

**"No exact match found for anime name"**
The name must match exactly as it appears on AnimePahe, including capitalisation and punctuation. The script will print the available options so you can copy the correct name.

**"No matching quality found"**
Not all anime have all resolutions or language options. The script will print what is available for that episode.

**"Episode X not found"**
The episode number doesn't exist for that anime, or the API returned an error. Check the total episode count shown at the start.

**Search API returns 403**
The DDoS-Guard cookies expired mid-session. Re-run the script.

**Browser opens but Cloudflare blocks the download page**
This is rare. Simply refresh the page in browser, pass the check again, and click Download.
