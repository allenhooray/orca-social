ARG BASE
FROM debian:bookworm-slim@${BASE}
ARG FLAVOR
ADD orca.tgz /opt/
ADD pi.tgz /opt/
RUN ln -s /opt/orca-server-*/runtimes/node-*/bin/node /usr/local/bin/node && \
    echo 'social:x:10001:10001:social:/sandbox:/bin/sh' >> /etc/passwd && \
    echo 'social:x:10001:' >> /etc/group
WORKDIR /app
COPY avatar.cjs entry.cjs model.cjs wire.cjs stream.cjs ./
ENV PATH="/opt/pi:/opt/orca-server-1.4.322-linux-${FLAVOR}/bin:/usr/local/bin:/usr/bin:/bin" PI_SKIP_VERSION_CHECK=1 HOME=/sandbox
USER 10001:10001
CMD ["node","entry.cjs"]
