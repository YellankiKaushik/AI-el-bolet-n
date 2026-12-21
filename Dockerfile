FROM python:3.12.16-alpine3.24
WORKDIR /app
COPY requirements.txt /app/
RUN apk upgrade --no-cache \
    && pip install --no-cache-dir -r requirements.txt \
    && addgroup -S -g 10001 signal \
    && adduser -S -D -H -u 10001 -G signal signal \
    && mkdir -p /data && chown signal:signal /data
COPY *.py /app/
COPY static /app/static
COPY tools /app/tools
USER signal
ENV HOST=0.0.0.0 PORT=8787 DATABASE_PATH=/data/signal_daily.db PYTHONUNBUFFERED=1
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python tools/healthcheck.py
CMD ["python", "production.py"]
