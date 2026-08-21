FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        git \
        sudo \
        python3 \
        python3.12-venv \
        python3.12-dev \
        python3-pip \
        build-essential \
        libpq-dev \
        postgresql \
        postgresql-contrib \
    && rm -rf /var/lib/apt/lists/*

# ubuntu:24.04 already has user ubuntu (uid 1000). Passwordless sudo matches
# the Cloud Agent VM so install/start scripts can use sudo.
RUN echo "ubuntu ALL=(ALL) NOPASSWD:ALL" >/etc/sudoers.d/ubuntu \
    && chmod 0440 /etc/sudoers.d/ubuntu

USER ubuntu
WORKDIR /workspace
