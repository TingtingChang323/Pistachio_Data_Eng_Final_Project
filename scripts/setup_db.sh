#!/usr/bin/env bash
# One-time setup for the shared database (AWS RDS). Safe to rerun.
#
#   scripts/setup_db.sh            # as `team` (read-only; enough for the app)
#   scripts/setup_db.sh postgres   # as `postgres` (writes raw and clean tables)
#
# 1. Creates .env from .env.example (keeps an existing .env, but sets PGUSER).
# 2. Downloads the RDS certificate bundle to ~/.postgresql/.
# 3. Asks for the password once and stores it in ~/.pgpass (chmod 600) if no line matches yet.
# 4. Tests the connection.
set -euo pipefail

cd "$(dirname "$0")/.."
user="${1:-team}"
host="pistachio-db.cefceqasov05.us-east-1.rds.amazonaws.com"
port=5432
database=pistachio
cert="$HOME/.postgresql/rds-global-bundle.pem"

if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example"
fi
if grep -q '^PGUSER=' .env; then
  sed -i.bak "s/^PGUSER=.*/PGUSER=$user/" .env && rm -f .env.bak
else
  echo "PGUSER=$user" >> .env
fi

if [ ! -s "$cert" ]; then
  mkdir -p "$(dirname "$cert")"
  curl -fsSL -o "$cert" https://truststore.pki.rds.amazonaws.com/global/global-bundle.pem
  echo "Downloaded the RDS certificate bundle to $cert"
fi

touch "$HOME/.pgpass"
chmod 600 "$HOME/.pgpass"   # libpq ignores a .pgpass that others can read
if ! grep -q "^$host:$port:$database:$user:" "$HOME/.pgpass"; then
  read -r -s -p "Password for $user (ask the database owner): " password
  echo
  password="${password//\\/\\\\}"   # .pgpass escapes backslashes and colons
  password="${password//:/\\:}"
  printf '%s:%s:%s:%s:%s\n' "$host" "$port" "$database" "$user" "$password" >> "$HOME/.pgpass"
  echo "Saved the password to ~/.pgpass"
fi

python -m src.common.database
