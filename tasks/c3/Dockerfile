FROM python:3.12-slim AS base
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1

FROM base AS dependencies
COPY . /build/
RUN if [ -d /build/wheels ]; then \
        set -- --no-index --find-links=/build/wheels; \
    fi; \
    pip install --no-cache-dir --only-binary=:all: --prefix=/install "$@" -r /build/requirements.txt

FROM base
COPY --from=dependencies /install/ /usr/local/
WORKDIR /workspace
COPY starter/ .
