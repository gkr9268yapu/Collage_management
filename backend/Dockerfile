# The server program in a container (used by deploy/docker-compose.yml).
# 1. build the website (portal/) into plain files
FROM node:24-slim AS website
WORKDIR /src/portal
COPY --from=portal package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY --from=portal index.html tsconfig.json vite.config.ts scale.ts ./
COPY --from=portal src ./src
COPY --from=portal public ./public
# the website uses the same answer fonts as the app
COPY --from=fonts . /src/mobile/assets/answer_fonts
RUN npx vite build

# 2. the server itself
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONUTF8=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini .
COPY app ./app
COPY migrations ./migrations
COPY scripts ./scripts
# migration 0001 creates the tables from docs/schema.sql (it looks for it two folders above /app/migrations)
COPY --from=docs schema.sql /docs/schema.sql
# the finished website; the server shows it at /portal/
COPY --from=website /src/portal/dist /portal/dist

# run as a normal user, not root; uploaded files live in /app/uploads (a Docker volume)
RUN useradd --create-home --uid 1000 mit && mkdir -p /app/uploads && chown mit /app/uploads
USER mit

EXPOSE 8000
# bring the database tables up to date, then start the server (behind Caddy, which adds https)
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*' --workers 2"]
