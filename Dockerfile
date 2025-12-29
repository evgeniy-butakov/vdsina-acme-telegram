FROM python:3.12-slim

RUN apt-get update && apt-get install -y --no-install-recommends       certbot openssl cron ca-certificates bash     && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY dns_hook.py /app/dns_hook.py
COPY notify.py /app/notify.py
COPY check_expiry.py /app/check_expiry.py
COPY deploy_hook.sh /app/deploy_hook.sh
COPY crontab.txt /app/crontab.txt
COPY run.sh /app/run.sh

RUN chmod +x /app/run.sh /app/deploy_hook.sh
VOLUME ["/etc/letsencrypt"]
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["/app/run.sh"]
