set -e
cd ~/Projects/netchefs-ci
pwd
ls -1 docker-compose.yml .env
docker compose up -d
DB=$(docker compose ps -q db)
echo "$DB"
docker compose exec db psql -U postgres -tc "SELECT 1 FROM pg_roles WHERE rolname='netchefs';" | grep -q 1 || docker compose exec db psql -U postgres -c "CREATE ROLE netchefs LOGIN PASSWORD 'netchefs';"
docker compose exec db psql -U postgres -tc "SELECT 1 FROM pg_database WHERE datname='netchefs';" | grep -q 1 || docker compose exec db psql -U postgres -c "CREATE DATABASE netchefs OWNER netchefs;"
docker compose exec db psql -U netchefs -d netchefs -c "select 1;"
sed -i.bak '' 's#^DATABASE_URL=.*#DATABASE_URL=postgresql+psycopg://netchefs:netchefs@localhost:5432/netchefs#' .env || true
python -m netchefs.cli init-db
python -m netchefs.cli ping-db
