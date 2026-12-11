ARG PLAYWRIGHT_BASE=mcr.microsoft.com/playwright:v1.58.2-noble
FROM ${PLAYWRIGHT_BASE} AS workstation
WORKDIR /opt/ruleshift
COPY playwright-core-1.58.2.tgz /tmp/playwright.tgz
RUN echo "50e358de81526d5b20ce75a89c96bdc50ae653f077bbc834ada26d92046ce713  /tmp/playwright.tgz" | sha256sum -c - \
    && mkdir -p node_modules/playwright-core \
    && tar xzf /tmp/playwright.tgz -C node_modules/playwright-core --strip-components=1 \
    && rm /tmp/playwright.tgz
COPY browser.cjs preview.cjs /opt/ruleshift/
RUN printf '#!/bin/sh\nexec node /opt/ruleshift/preview.cjs "$@"\n' > /usr/local/bin/ruleshift-preview \
    && chmod 755 /usr/local/bin/ruleshift-preview
WORKDIR /workspace

FROM workstation AS grader
COPY inspect.cjs /opt/ruleshift/
ENTRYPOINT ["node", "/opt/ruleshift/inspect.cjs"]

FROM workstation AS participant
