FROM scratch AS participant
COPY participant/ /
ENV PATH=/usr/local/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /work
ENTRYPOINT ["/bin/sh"]

FROM scratch AS host-sim
COPY host-sim/ /
ENV PATH=/usr/local/bin:/bin OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 NUMBA_NUM_THREADS=1
WORKDIR /opt/c8
ENTRYPOINT ["/usr/local/bin/python", "-m", "host.service"]
