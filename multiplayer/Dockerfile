FROM python:3.13-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py game.py fly_classes.py progression.py pickups.py encounters.py music.py zhukov.py krios.py java-core-questions.txt java-core-questions-en.txt ./
COPY static ./static
RUN mkdir -p /app/music
ENV MUSIC_DIR=/app/music
USER nobody
EXPOSE 8080
# Rooms live in memory, so run exactly one worker process.
CMD ["sh", "-c", "uvicorn app:app --host 0.0.0.0 --port ${PORT:-8080} --workers 1 --ws-max-size 16384 --proxy-headers --forwarded-allow-ips '*'"]
