FROM golang:1.25-bookworm
RUN sed -i "s|http://deb.debian.org|https://deb.debian.org|g" /etc/apt/sources.list.d/debian.sources && apt-get -o Acquire::Retries=1 update && apt-get install -y --no-install-recommends linux-perf \
    && rm -rf /var/lib/apt/lists/*
ENTRYPOINT ["perf"]
