FROM scratch AS participant
COPY participant/ /
WORKDIR /work
ENV PATH=/usr/local/bin:/bin HOME=/tmp
CMD ["/bin/bash"]

FROM scratch AS host-sim
COPY host-sim/ /
WORKDIR /opt/c8
ENV PATH=/usr/local/bin:/bin HOME=/tmp
ENTRYPOINT ["/usr/local/bin/python","-m","tasks.w11.office"]
