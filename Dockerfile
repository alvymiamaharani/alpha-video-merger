# ── build stage ──
FROM python:3.11-slim AS build

# install system deps (ffmpeg for moviepy)
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ffmpeg && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# copy requirements first for layer caching
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# copy source
COPY main.py .

# ── runtime stage ──
FROM python:3.11-slim

# copy ffmpeg binary from build stage
COPY --from=build /usr/bin/ffmpeg /usr/bin/ffmpeg
COPY --from=build /usr/lib/*/lib*.so* /usr/lib/
COPY --from=build /lib/*/lib*.so* /lib/

WORKDIR /app
COPY --from=build /usr/local/lib/python3.11/site-packages /usr/local/lib/python3.11/site-packages
COPY --from=build /app .

# expose port
EXPOSE 8000

# run
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
