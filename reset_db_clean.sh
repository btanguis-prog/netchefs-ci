set -euo pipefail
cd ~/Projects/netchefs-ci

# Stop and delete any old containers/volumes
docker compose down -v || true

# Overwrite docker-compose.yml with a clean config (Postgres 16 on host port 55432)
cat > docker-compose.yml <<'YML'
services:
  db:
    image: postgres:16
    environment:
      POSTGRES_PASSWORD: postgres
    ports:
      - "55432:5432"
    volumes:
      - dbdata:/var/lib/postgresql/data
  adminer:
    image: adminer:4
    restart: always
    ports:
      - "8080:8080"
volumes:
  dbdata:
YML

# Start fresh DB
docker compose up -d

# Wait for DB to accept connections
i=0
until docker compose exec -T db pg_isready -U postgres >/dev/null 2>&1; do
  i=$((i+1)); if [ $i -gt 60 ]; then echo "DB not ready"; exit 1; fi
  sleep 1
done

# Create role + database for the app
docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 -c "CREATE ROLE netchefs LOGIN PASSWORD 'netchefs';"
docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1 -c "CREATE DATABASE netchefs OWNER netchefs;"

# Show roles/databases for sanity
docker compose exec -T db psql -U postgres -c "\du"
docker compose exec -T db psql -U postgres -c "\l"

# Point app to the new port/creds
sed -i.bak '' 's#^DATABASE_URL=.*#DATABASE_URL=postgresql+psycopg://netchefs:netchefs@localhost:55432/netchefs#' .env || true
grep DATABASE_URL .env || echo "DATABASE_URL=postgresql+psycopg://netchefs:netchefs@localhost:55432/netchefs" >> .env

# Initialize tables and ping
python -m netchefs.cli init-db
python -m netchefs.cli ping-db
