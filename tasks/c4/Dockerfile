ARG BASE=mcr.microsoft.com/playwright:v1.58.2-noble
FROM ${BASE}
COPY playwright-core-1.58.2.tgz typescript-5.9.3.tgz /opt/packages/
RUN mkdir -p /opt/modules/playwright-core /opt/modules/typescript && tar xzf /opt/packages/playwright-core-1.58.2.tgz -C /opt/modules/playwright-core --strip-components=1 && tar xzf /opt/packages/typescript-5.9.3.tgz -C /opt/modules/typescript --strip-components=1 && ln -s /opt/modules/typescript/bin/tsc /usr/local/bin/tsc && rm -r /opt/packages
ENV NODE_PATH=/opt/modules
COPY browser.cjs /opt/arcade/browser.cjs
RUN printf '#!/bin/sh\nexec node /opt/arcade/browser.cjs "$@"\n' > /usr/local/bin/arcade-browser && chmod 755 /usr/local/bin/arcade-browser

