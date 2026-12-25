FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c
ADD orca.tgz /opt/
ADD codex.tgz /opt/
ENV PATH="/opt/orca-server-1.4.322-linux-arm64/bin:/opt/package/vendor/aarch64-unknown-linux-musl/bin:/usr/local/bin:/usr/bin:/bin" \
    HOME=/sandbox ORCA_USER_DATA_PATH=/sandbox/orca CODEX_HOME=/sandbox/codex
RUN ln -s /opt/orca-server-*/runtimes/node-*/bin/node /usr/local/bin/node && \
    echo 'trial:x:10001:10001:trial:/sandbox:/bin/sh' >> /etc/passwd && \
    echo 'trial:x:10001:' >> /etc/group
COPY probe.cjs /opt/probe.cjs
USER 10001:10001
WORKDIR /sandbox
CMD ["orca-ide","serve","--bind","127.0.0.1","--port","6768","--no-pairing","--refuse-public"]
