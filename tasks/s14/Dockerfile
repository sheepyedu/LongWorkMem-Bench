# Build offline with the verified staged directory as the build context.
FROM scratch AS referee
COPY referee /
ENV PYTHONHOME=/usr PYTHONPATH=/engine LD_LIBRARY_PATH=/usr/lib PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /engine
ENTRYPOINT ["/usr/bin/python","-m","tasks.s14.service","--seed","17217"]

FROM scratch AS participant
COPY participant /
WORKDIR /desk
ENTRYPOINT ["/seat"]
