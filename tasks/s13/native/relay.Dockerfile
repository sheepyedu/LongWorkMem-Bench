ARG BASE_IMAGE=longworkmem-s12:provider-relay
FROM ${BASE_IMAGE}
USER root
RUN mv /service/relay.py /service/base_relay.py
COPY relay.py /service/relay.py
USER 65534:65534
