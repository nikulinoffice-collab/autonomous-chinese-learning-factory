FROM python:3.12-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg fonts-noto-cjk tzdata && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir '.[studio,directed]' && useradd --create-home factory
COPY tools/fetch_mandarin.py /tmp/fetch_mandarin.py
RUN python /tmp/fetch_mandarin.py
COPY tools/pack_yunxi.py /tmp/pack_yunxi.py
RUN python -m venv /tmp/packer && /tmp/packer/bin/pip install --no-cache-dir onnx==1.17.0 numpy==1.26.4 protobuf==5.29.6 && /tmp/packer/bin/python /tmp/pack_yunxi.py && rm -rf /tmp/packer
ENV MALLOC_ARENA_MAX=2 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
COPY tools/measure_yunxi.py /tmp/measure_yunxi.py
RUN MALLOC_MMAP_THRESHOLD_=65536 MALLOC_TRIM_THRESHOLD_=65536 python /tmp/measure_yunxi.py
USER factory
RUN python -m acl_factory.lesson_audit
ENV PYTHONUNBUFFERED=1
CMD ["python","-m","acl_factory.autonomous"]
