ARG PLAYWRIGHT_BASE=mcr.microsoft.com/playwright:v1.58.2-noble
FROM ${PLAYWRIGHT_BASE} AS workstation
WORKDIR /opt/greenhouse
COPY playwright-core-1.58.2.tgz /tmp/playwright.tgz
RUN echo "50e358de81526d5b20ce75a89c96bdc50ae653f077bbc834ada26d92046ce713  /tmp/playwright.tgz" | sha256sum -c - \
    && mkdir -p /opt/greenhouse/node_modules/playwright-core \
    && tar xzf /tmp/playwright.tgz -C /opt/greenhouse/node_modules/playwright-core --strip-components=1 \
    && rm /tmp/playwright.tgz
COPY browser.cjs preview.cjs /opt/greenhouse/
RUN printf '#!/bin/sh\nexec node /opt/greenhouse/preview.cjs "$@"\n' > /usr/local/bin/greenhouse-preview && chmod 755 /usr/local/bin/greenhouse-preview
WORKDIR /workspace

FROM workstation AS grader
COPY inspect.cjs /opt/greenhouse/
ENTRYPOINT ["node", "/opt/greenhouse/inspect.cjs"]

FROM workstation AS participant
