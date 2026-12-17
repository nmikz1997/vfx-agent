FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends blender && rm -rf /var/lib/apt/lists/*
COPY crystal.py /opt/crystal.py
USER 65534:65534
ENV HOME=/tmp
WORKDIR /tmp
ENTRYPOINT ["blender","-b","--factory-startup","--disable-autoexec","-t","2","--python-exit-code","1","-P","/opt/crystal.py"]
