ARG BASE=omnitax-w10-seat:1
FROM ${BASE}
USER root
RUN mkdir -p /workspace /archive /office /opt/dealcraft-python \
    && chmod 755 /workspace /archive /office /opt/dealcraft-python
COPY packages/ /opt/dealcraft-python/
COPY rg /usr/local/bin/rg
ENV PYTHONPATH=/opt/dealcraft-python
WORKDIR /workspace
USER 65534:65534
