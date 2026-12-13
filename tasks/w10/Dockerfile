ARG BASE=python:3.12-slim
FROM ${BASE}
RUN mkdir -p /desk /home/operator /contract /gate \
    && chmod 755 /desk /home/operator /contract /gate \
    && find / -xdev -type f -perm /6000 -exec chmod a-s {} +
WORKDIR /desk
USER 65534:65534
