ARG PLAYWRIGHT_BASE=mcr.microsoft.com/playwright:v1.58.2-noble
FROM ${PLAYWRIGHT_BASE} AS workstation
WORKDIR /opt/greenhouse
RUN --mount=type=bind,from=packages,source=playwright-core-1.58.2.tgz,target=/tmp/playwright.tgz \
    mkdir -p /opt/greenhouse/node_modules/playwright-core \
    && tar xzf /tmp/playwright.tgz -C /opt/greenhouse/node_modules/playwright-core --strip-components=1
COPY browser.cjs preview.cjs /opt/greenhouse/
RUN printf '#!/bin/sh\nexec node /opt/greenhouse/preview.cjs "$@"\n' > /usr/local/bin/greenhouse-preview && chmod 755 /usr/local/bin/greenhouse-preview
WORKDIR /workspace

FROM workstation AS grader
COPY inspect.cjs /opt/greenhouse/
ENTRYPOINT ["node", "/opt/greenhouse/inspect.cjs"]

FROM workstation AS participant
