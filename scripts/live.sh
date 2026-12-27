#!/usr/bin/env bash
# One command to run the website AND keep it up to date with GitHub:
#
#     bash scripts/live.sh
#
# 1. scripts/auto-pull.sh runs in the background and pulls new commits from GitHub.
# 2. `docker compose up --build --watch` runs the website and applies every changed file:
#      - Python code      -> copied into the containers, which restart (a few seconds)
#      - React code       -> the frontend image is rebuilt (about 30 seconds)
#      - requirements.txt -> the backend image is rebuilt
# Press Ctrl+C to stop everything.
cd "$(dirname "$0")/.." || exit 1

[ -f .env ] || cp .env.example .env

# The example values are public on GitHub: replace them with random ones, once.
random_text() { head -c "$1" /dev/urandom | od -An -tx1 | tr -d ' \n'; }
if grep -q '^SECRET_KEY=change-me-to-a-long-random-string' .env; then
  sed -i "s/^SECRET_KEY=change-me-to-a-long-random-string/SECRET_KEY=$(random_text 32)/" .env
  echo "Created a private SECRET_KEY in .env (everyone has to log in again)."
fi
if grep -q '^ADMIN_PASSWORD=change-me-please' .env; then
  sed -i "s/^ADMIN_PASSWORD=change-me-please/ADMIN_PASSWORD=$(random_text 8)/" .env
  echo "Created a new admin password: see ADMIN_PASSWORD in the .env file."
fi

bash scripts/auto-pull.sh "${1:-15}" &
PULL_PID=$!
trap 'kill "$PULL_PID" 2>/dev/null' EXIT INT TERM

docker compose up --build --watch
