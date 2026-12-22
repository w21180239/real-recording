# Recorder image. BASE: any Debian 12+ image, such as your own app's.
ARG BASE=debian:trixie-slim
FROM debian:bookworm-slim AS pace
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY <<"PACE_C" /pace.c
@pace.c@
PACE_C
RUN gcc -O2 -shared -fPIC -o /pace.so /pace.c
FROM ${BASE}
USER root
RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      xvfb openbox ffmpeg chromium xclip nodejs dmz-cursor-theme \
      fonts-dejavu-core fonts-liberation fonts-noto-cjk python3 python3-venv \
      dbus-daemon at-spi2-core python3-gi gir1.2-atspi-2.0 \
 && rm -rf /var/lib/apt/lists/*
RUN /usr/bin/python3 -m venv /opt/real-recording \
 && /opt/real-recording/bin/pip install --no-cache-dir \
      playwright==1.66.0 python-xlib==0.33 numpy==2.5.5 opencv-python-headless==5.1.0.95 av==19.1.0
RUN useradd --create-home viewer && mkdir -p /work && chown viewer /work
COPY --from=pace /pace.so /opt/real-recording/pace.so
ENV XCURSOR_THEME=DMZ-White XCURSOR_SIZE=24 LANG=C.UTF-8
WORKDIR /work
ENTRYPOINT []
