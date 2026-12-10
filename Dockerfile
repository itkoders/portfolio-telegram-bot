FROM python:3.12-slim

WORKDIR /app
COPY bot.py .

ENV DB_PATH=/data/bot.db
VOLUME ["/data"]

CMD ["python", "-u", "bot.py"]
