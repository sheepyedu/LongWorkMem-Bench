FROM d12-blender:4.2.5
LABEL org.longworkmem.task="D17"
COPY site/ /opt/d17/
RUN ln -s /opt/blender/4.2/python/bin/python3.11 /usr/local/bin/python3 && blender --version | grep '^Blender 4[.]2[.]5 LTS$' && PYTHONPATH=/opt/d17 python3 -c 'import PIL.Image,numpy; assert PIL.__version__=="11.1.0"'
WORKDIR /workspace
