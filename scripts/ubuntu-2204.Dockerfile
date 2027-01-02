# Compilação do AppImage na base do Ubuntu 22.04 / Linux Mint 21 (glibc 2.35).
# Um programa compilado num Linux só abre nele e nos mais novos. Ver docs/RELEASE.md.
FROM ubuntu:22.04
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends \
      build-essential ca-certificates curl git file patchelf ccache xz-utils desktop-file-utils \
      zlib1g-dev libbz2-dev liblzma-dev libsqlite3-dev libssl-dev libffi-dev uuid-dev \
      libreadline-dev libncurses-dev \
      libgl1 libegl1 libglib2.0-0 libdbus-1-3 libfontconfig1 libfreetype6 \
      libxkbcommon0 libxkbcommon-x11-0 libx11-xcb1 libxcb-cursor0 libxcb-icccm4 libxcb-util1 \
      libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0 libxcb-xkb1 \
      libwayland-client0 libwayland-cursor0 libwayland-egl1 \
    && rm -rf /var/lib/apt/lists/*
# O mesmo Python do ambiente atual, conferido pelo hash. Sem --enable-shared, o
# Nuitka o embute no executável: pacote menor e abertura mais rápida.
RUN curl -fsSLo /tmp/p.tar.xz https://www.python.org/ftp/python/3.13.11/Python-3.13.11.tar.xz \
    && echo "16ede7bb7cdbfa895d11b0642fa0e523f291e6487194d53cf6d3b338c3a17ea2  /tmp/p.tar.xz" | sha256sum -c \
    && mkdir /tmp/p && tar -xJf /tmp/p.tar.xz -C /tmp/p --strip-components=1 && cd /tmp/p \
    && ./configure --prefix=/opt/python \
    && make -j12 && make install && rm -rf /tmp/p /tmp/p.tar.xz
COPY requirements/linux-py313-build.lock /opt/build.lock
RUN /opt/python/bin/python3.13 -m venv /opt/venv \
    && /opt/venv/bin/pip install --no-cache-dir --require-hashes -r /opt/build.lock \
    && /opt/venv/bin/pip check
