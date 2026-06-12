#!/data/data/com.termux/files/usr/bin/bash
URLS_FILE="/data/data/com.termux/files/home/anime_download/kwik_urls.txt"

if [ ! -f "$URLS_FILE" ]; then
    echo "No URLs file found. Run download.py first."
    exit 1
fi

count=$(wc -l < "$URLS_FILE")
current=1

while IFS= read -r url; do
    echo ""
    echo "Opening episode $current of $count..."
    termux-open-url "$url"
    sleep 2
    echo "Click Download in Browser, then press Enter here to open the next episode..."
    read -r < /dev/tty
    current=$((current + 1))
done < "$URLS_FILE"

echo ""
echo "All done! Check your Downloads folder."
