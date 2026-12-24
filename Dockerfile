FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    OPENCV_OPENCL_RUNTIME=disabled OPENCV_FOR_THREADS_NUM=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MALLOC_ARENA_MAX=2
WORKDIR /srv
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 lens && useradd --no-create-home --uid 10001 --gid lens lens
COPY backend/requirements.txt backend/
RUN python -m pip install --disable-pip-version-check --no-cache-dir -r backend/requirements.txt && python -m pip check
COPY backend/models/face/manifest.json backend/models/face/
COPY backend/scripts/download_face_models.py backend/scripts/
RUN python backend/scripts/download_face_models.py
COPY backend/app/ backend/app/
COPY sample_data/demo_library/ sample_data/demo_library/
RUN chown lens:lens sample_data/demo_library/.specimen_version
COPY deploy/railway/*.py backend/
WORKDIR /srv/backend
# Return large native image buffers promptly instead of retaining the high-water mark.
ENV MALLOC_TRIM_THRESHOLD_=65536 MALLOC_MMAP_THRESHOLD_=131072
CMD ["python", "hosted.py"]
