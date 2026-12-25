FROM debian:bookworm-slim@sha256:8fc23199a66929a35c183c2592c022cd5a99f07fd512fc0e1b9cee4b7329fe2c AS base
RUN echo 'social:x:10001:10001:social:/sandbox:/bin/sh' >> /etc/passwd && \
    echo 'social:x:10001:' >> /etc/group && mkdir /bus /state && chown 10001:10001 /bus /state
ENV HOME=/sandbox
WORKDIR /app
USER 10001:10001

FROM base AS server
ADD build/orca.tgz /opt/
USER root
RUN ln -s /opt/orca-server-*/runtimes/node-*/bin/node /usr/local/bin/node
USER 10001:10001

FROM base AS gateway
COPY --from=server /opt/orca-server-1.4.322-linux-arm64/runtimes/node-*/bin/node /usr/local/bin/node
COPY wire.cjs gateway.cjs client.cjs ./
CMD ["node","gateway.cjs"]

FROM server AS avatar
ADD build/pi.tgz /opt/
ENV PATH="/opt/pi:/opt/orca-server-1.4.322-linux-arm64/bin:/usr/local/bin:/usr/bin:/bin" PI_SKIP_VERSION_CHECK=1
COPY wire.cjs avatar.cjs model.cjs ./
CMD ["node","avatar.cjs"]
