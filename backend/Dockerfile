FROM python:3.11-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app ./app
ENV DATABASE_URL=sqlite:////data/qadam.db RECORDINGS_DIR=/data/recordings
# Take the client's address from Caddy's X-Forwarded-For, so login and registration limits count per visitor, not
# per proxy. Safe because the backend is reachable only through Caddy (prod: 127.0.0.1:8000 and the compose network).
ENV FORWARDED_ALLOW_IPS=*
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
