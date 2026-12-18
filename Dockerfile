FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir '.[studio,directed]' && useradd --create-home factory
COPY tools/fetch_mandarin.py /tmp/fetch_mandarin.py
RUN python /tmp/fetch_mandarin.py
COPY tools/fetch_joe.py /tmp/fetch_joe.py
RUN python /tmp/fetch_joe.py
USER factory
ENV PYTHONUNBUFFERED=1
CMD ["python","-m","acl_factory.autonomous"]
