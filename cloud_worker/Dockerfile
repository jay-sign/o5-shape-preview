FROM nvidia/cuda:12.4.1-runtime-ubuntu22.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    MUJOCO_GL=egl \
    O5_TUNNEL=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip ffmpeg curl ca-certificates libegl1 libgl1 libglvnd0 libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Install cloudflared for optional zero-firewall tunnel (--tunnel)
RUN curl -fsSL -o /usr/local/bin/cloudflared \
    https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64 \
    && chmod +x /usr/local/bin/cloudflared

WORKDIR /app
COPY . /app

RUN pip3 install --no-cache-dir \
    numpy scipy matplotlib pillow imageio imageio-ffmpeg requests \
    mujoco bpy torch

EXPOSE 8420
CMD ["python3", "-m", "cloud_worker", "--tunnel"]
