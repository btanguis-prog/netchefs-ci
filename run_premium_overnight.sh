#!/usr/bin/env bash
set -u

cd "$(dirname "$0")"
. .venv/bin/activate || true
mkdir -p logs

LOCKDIR="/tmp/netchefs_premium.lock"
if mkdir "$LOCKDIR" 2>/dev/null; then
  trap 'r=$?; rm -rf "$LOCKDIR"; exit $r' INT TERM EXIT
else
  echo "$(date '+%F %T') | another instance is running; exiting" >> logs/premium.log
  exit 0
fi

log(){ echo "$(date '+%F %T') | $*"; }

# Resolve db container ID each time to avoid stale exec sessions
db_count() {
  local sql="$1" retries=3 delay=2 out=""
  for _ in $(seq 1 $retries); do
    CID=$(docker compose ps -q db 2>/dev/null || true)
    if [ -n "$CID" ]; then
      out=$(docker exec -i "$CID" psql -U netchefs -d netchefs -tAc "$sql" 2>/dev/null | tr -d '[:space:]')
      if [ -n "$out" ]; then
        echo "$out"; return 0
      fi
    fi
    sleep "$delay"
  done
  echo 0
}

cycle_count=24        # 12 hours at 30-min cycles
max_urls=60           # per-source per-cycle cap
sleep_secs=1800       # 30 minutes

while true; do
  for i in $(seq 1 $cycle_count); do
    log "cycle $i start (max_urls=$max_urls)" | tee -a logs/premium.log

    while read -r NAME URL; do
      [ -z "$NAME" ] && continue
      log "ingest_sitemap -> $NAME $URL" | tee -a logs/premium.log
      python -m netchefs.cli ingest_sitemap "$URL" "$NAME" --max-urls "$max_urls" \
        >> logs/premium.log 2>&1 || echo "$(date '+%F %T') | WARN ingest_sitemap failed for $NAME" >> logs/premium.log
    done <<EOF
GreatBritishChefs https://www.greatbritishchefs.com/sitemap.xml
TheStaffCanteen   https://www.thestaffcanteen.com/sitemap.xml
FineDiningLovers  https://www.finedininglovers.com/sitemap.xml
MichelinGuide     https://guide.michelin.com/sitemap.xml
EOF

    log "parse_recent_html 400" | tee -a logs/premium.log
    python -m netchefs.cli parse_recent_html 400 >> logs/premium.log 2>&1 || \
      echo "$(date '+%F %T') | WARN parse_recent_html failed" >> logs/premium.log

    DOCS=$(db_count "select count(*) from source_documents;")
    RECS=$(db_count "select count(*) from recipes;")
    log "totals docs=$DOCS recipes=$RECS" | tee -a logs/premium.log

    sleep "$sleep_secs"
  done
done
