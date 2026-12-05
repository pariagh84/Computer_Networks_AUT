FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends iproute2 \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY common /app/common
COPY mailserver /app/mailserver
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HOST=0.0.0.0 PORT=2525 DATA_DIR=/data
VOLUME ["/data"]
EXPOSE 2525
CMD ["python", "-m", "mailserver.server"]
