ARG BASE_IMAGE=longworkmem-s12:codex-0.172.0
FROM ${BASE_IMAGE}
USER root
RUN python -c "import json,pathlib; p=pathlib.Path('/etc/s12-model-catalog.json'); d=json.loads(p.read_text()); d['models'][0]['base_instructions']='Use the six published research-desk tools.'; p.write_text(json.dumps(d))"
USER 65534:65534
