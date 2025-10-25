#!/usr/bin/env bash
set -u
cd "$(dirname "$0")"
. .venv/bin/activate || true
mkdir -p logs
cycle_count=24
max_urls=75
for i in $(seq 1 $cycle_count); do
  while read -r NAME URL; do
    [ -z "$NAME" ] && continue
    python -m netchefs.cli ingest_sitemap "$URL" "$NAME" --max-urls $max_urls || true
  done < sitemaps.txt
  python -m netchefs.cli parse_recent_html 400 || true
  sleep 1800
done
