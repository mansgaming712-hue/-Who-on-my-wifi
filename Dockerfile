# Who's On My WiFi in a container (Linux only).
# The container must share the host's network to see the devices on it:
#   docker build -t wifiwho .
#   docker run --rm --network host wifiwho            # scan and print a table
#   docker run --rm --network host wifiwho web --no-open   # dashboard at http://127.0.0.1:8787
# Add -v wifiwho:/data to keep labels and "first seen" times between runs.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends iputils-ping iproute2 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir .

ENV WHOSONMYWIFI_HOME=/data
WORKDIR /data
VOLUME ["/data"]
ENTRYPOINT ["whos-on-my-wifi"]
