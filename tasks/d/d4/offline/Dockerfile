# Preload the verified Blender 4.2.5 image from tasks/d/d1. No package downloads.
FROM lwm-d1-blender:4.2.5
LABEL org.longworkmem.task="D12"
RUN blender --version | grep '^Blender 4[.]2[.]5 LTS$'
WORKDIR /workspace
