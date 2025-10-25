#!/usr/bin/env bash
set -euo pipefail
log(){ echo "$(date '+%F %T') | $*"; }
CYCLES=${CYCLES:-4}
PER_SOURCE_MAX=${PER_SOURCE_MAX:-200}
PARSE_LIMIT=${PARSE_LIMIT:-800}
SITES=(
  "GreatBritishChefs https://www.greatbritishchefs.com/sitemap.xml"
  "TheStaffCanteen https://www.thestaffcanteen.com/sitemap.xml"
  "FineDiningLovers https://www.finedininglovers.com/sitemap.xml"
  "MichelinGuide https://guide.michelin.com/sitemap.xml"
)
for cycle in $(seq 1 "$CYCLES"); do
  log "CYCLE $cycle start (per_source_max=$PER_SOURCE_MAX, parse_limit=$PARSE_LIMIT)"
  for pair in "${SITES[@]}"; do
    NAME=$(awk '{print $1}' <<<"$pair")
    URL=$(awk '{print $2}' <<<"$pair")
    log "ingest_sitemap -> $NAME $URL"
    python -m netchefs.cli ingest_sitemap "$URL" "$NAME" --max-urls "$PER_SOURCE_MAX" || log "WARN ingest_sitemap failed for $NAME"
  done
  log "collect recent HTML doc ids (limit=$PARSE_LIMIT)"
  DOCS=$(docker compose exec -T db psql -U netchefs -d netchefs -tAc "
    select d.id
    from source_documents d
    join sources s on s.id=d.source_id
    where s.name in ('GreatBritishChefs','TheStaffCanteen','FineDiningLovers','MichelinGuide')
      and d.content_type like 'text/html%'
    order by d.id desc
    limit $PARSE_LIMIT
  ")
  COUNT=0
  for d in $DOCS; do
    python -m netchefs.cli parse_html_document "$d" >/dev/null 2>&1 || true
    COUNT=$((COUNT+1))
    if (( COUNT % 100 == 0 )); then log "parsed $COUNT / $PARSE_LIMIT"; fi
  done
  log "parsed total: $COUNT"
  log "tag premium recipes"
  python - <<'PY'
from netchefs.db.base import SessionLocal
from netchefs.db import models
PREMIUM=('GreatBritishChefs','TheStaffCanteen','FineDiningLovers','MichelinGuide')
with SessionLocal() as db:
    def tag(name):
        t=db.query(models.DietaryTag).filter_by(name=name).one_or_none()
        if not t:
            t=models.DietaryTag(name=name); db.add(t); db.commit(); db.refresh(t)
        return t
    michelin=tag('michelin_style'); fine=tag('fine_dining')
    q=(db.query(models.Recipe)
         .join(models.SourceDocument, models.Recipe.source_document_id==models.SourceDocument.id)
         .join(models.Source, models.Source.id==models.SourceDocument.source_id)
         .filter(models.Source.name.in_(PREMIUM)))
    rows=q.all(); added=0
    for r in rows:
        for t in (michelin,fine):
            link=db.query(models.RecipeDietaryTag).filter_by(recipe_id=r.id,dietary_tag_id=t.id).one_or_none()
            if not link:
                db.add(models.RecipeDietaryTag(recipe_id=r.id,dietary_tag_id=t.id)); added+=1
    db.commit()
    print(f"premium_recipes_seen:{len(rows)} tag_links_added:{added}")
PY
  log "DB counts:"
  docker compose exec -T db psql -U netchefs -d netchefs -c \
"select count(*) as source_documents from source_documents; select count(*) as recipes from recipes;" | sed 's/^/  /'
  log "CYCLE $cycle done"
done
