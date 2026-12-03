ARG GO_BASE=golang:1.25.14-bookworm
ARG PYTHON_BASE=python:3.12-slim
FROM ${GO_BASE} AS build
WORKDIR /src
COPY participant/go.mod .
COPY participant/services/gateway-edge/src services/gateway-edge/src
COPY participant/services/async-dispatcher/src services/async-dispatcher/src
RUN CGO_ENABLED=0 go build -trimpath -buildvcs=false -o /dist/gateway ./services/gateway-edge/src && CGO_ENABLED=0 go build -trimpath -buildvcs=false -o /dist/dispatcher ./services/async-dispatcher/src

FROM build AS partner-build
COPY host/partner/ host/partner/
RUN CGO_ENABLED=0 go build -trimpath -buildvcs=false -o /dist/partner ./host/partner

FROM ${PYTHON_BASE} AS service
ENV PYTHONPATH=/opt/archcourt PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY participant/ /opt/archcourt/
RUN chmod -R a+rX /opt/archcourt
COPY --from=build /dist/ /usr/local/bin/
WORKDIR /opt/archcourt
USER 65534:65534

FROM build AS observation-build
COPY host/observation/ host/observation/
RUN CGO_ENABLED=0 go build -trimpath -buildvcs=false -o /dist/observe ./host/observation

FROM scratch AS observation
COPY --from=observation-build /dist/observe /observe
USER 65534:65534
ENTRYPOINT ["/observe"]

FROM scratch AS partner
COPY --from=partner-build /dist/partner /partner
USER 65534:65534
ENTRYPOINT ["/partner"]

FROM service AS seat-tools
USER 0:0
COPY desk/tooling /desk-tools
RUN python /desk-tools/provision.py /desk-tools/cache --extract /seat-root

FROM service AS desk
COPY --from=seat-tools /seat-root/ /
COPY --from=build /usr/bin/git /usr/bin/git
COPY --from=build /usr/share/git-core/templates /usr/share/git-core/templates
COPY --from=build /usr/share/doc/git/copyright /usr/share/doc/git/copyright
COPY --from=build /usr/local/go /usr/local/go
ENV PATH=/usr/local/go/bin:${PATH} HOME=/tmp/engineer GOPROXY=off GOTOOLCHAIN=local
USER 0:0
RUN mkdir -p /work /tmp/engineer && cp -a /opt/archcourt/. /work/ && chown -R 65534:65534 /work /tmp/engineer
COPY desk/arch-cli /usr/local/bin/arch-cli
COPY --chown=65534:65534 desk/build.sh /work/build.sh
COPY desk/DELIVERY.md /work/DELIVERY.md
WORKDIR /work
USER 65534:65534
