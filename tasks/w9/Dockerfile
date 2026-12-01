FROM longworkmem-office:1
COPY wheels /tmp/wheels
RUN python3 -m pip install --no-index --find-links=/tmp/wheels pandas==2.2.3 && rm -rf /tmp/wheels && soffice --version
WORKDIR /work

