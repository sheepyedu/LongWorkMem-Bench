ARG BASE=omnitax-w10-seat:1
FROM ${BASE}
USER root
RUN mkdir -p /workspace /archive /office /opt/fedprocure-python \
    && chmod 755 /workspace /archive /office /opt/fedprocure-python
COPY packages/ /opt/fedprocure-python/
COPY rg /usr/local/bin/rg
ENV PYTHONPATH=/opt/fedprocure-python
WORKDIR /workspace
USER 65534:65534
