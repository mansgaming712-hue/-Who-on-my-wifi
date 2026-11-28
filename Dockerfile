# Who's On My WiFi in a container (Linux only), running as a normal user, never root.
# The container must share the host's network to see the devices on it:
#   docker build -t whos-on-my-wifi:local .
#   docker run --rm --network host whos-on-my-wifi:local                    # scan and print a table
#   docker run --rm --network host whos-on-my-wifi:local web --no-open      # dashboard at http://127.0.0.1:8787
# Add -v wifiwho-data:/data to keep labels, history and "first seen" times between runs.
# For an always-on monitor with a dashboard, use compose.yaml (see README, "Docker Compose").

FROM python:3.12-slim-bookworm AS build
WORKDIR /src
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip wheel --no-cache-dir --no-deps --wheel-dir /wheels .

FROM python:3.12-slim-bookworm
# ping (iputils) works for a normal user through ICMP datagram sockets when the host allows it
# (net.ipv4.ping_group_range); without it, devices are still found through the ARP table.
RUN apt-get update \
 && apt-get install -y --no-install-recommends iputils-ping iproute2 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 wifiwho \
 && useradd --system --uid 10001 --gid wifiwho --home-dir /data --shell /usr/sbin/nologin wifiwho \
 && mkdir -p /data /config \
 && chown wifiwho:wifiwho /data \
 && chmod 0700 /data
COPY --from=build /wheels /wheels
RUN pip install --no-cache-dir /wheels/*.whl && rm -rf /wheels

ENV WHOSONMYWIFI_HOME=/data \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
WORKDIR /data
VOLUME ["/data"]
USER 10001:10001
ENTRYPOINT ["whos-on-my-wifi"]
