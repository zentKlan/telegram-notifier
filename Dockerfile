FROM python:3.14.10

RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates \
 && rm -rf /var/lib/apt/lists/*

RUN useradd -m app && mkdir /app /data && chown app:app /app /data
WORKDIR /app
COPY --chown=app:app . .
USER app

RUN chmod +x setup.sh && ./setup.sh --prepare

ENV ENV_FILE=/data/.env \
    DB_PATH=/data/state.db

CMD ["./setup.sh"]
