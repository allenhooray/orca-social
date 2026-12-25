ARG BASE
FROM debian:bookworm-slim@sha256:$BASE AS prepare
ADD orca.tgz /opt/
ADD pi.tgz /opt/
RUN set -eu; \
    mkdir -p /rootfs/usr/local/bin /rootfs/etc; \
    cd /; \
    cp -a --parents bin lib etc/passwd etc/group etc/nsswitch.conf etc/shells \
      usr/bin/sh usr/bin/dash usr/bin/bash usr/bin/dirname usr/bin/env usr/bin/readlink \
      usr/bin/realpath usr/bin/basename usr/bin/uname usr/bin/true usr/bin/false usr/bin/pwd \
      usr/lib/*-linux-gnu/ld-linux* usr/lib/*-linux-gnu/libc.so.6 usr/lib/*-linux-gnu/libdl.so.2 \
      usr/lib/*-linux-gnu/libpthread.so.0 usr/lib/*-linux-gnu/libm.so.6 usr/lib/*-linux-gnu/libgcc_s.so.1 \
      usr/lib/*-linux-gnu/libstdc++.so.6* usr/lib/*-linux-gnu/libtinfo.so.6* usr/lib/*-linux-gnu/librt.so.1 \
      usr/lib/*-linux-gnu/libresolv.so.2 usr/lib/*-linux-gnu/libutil.so.1 usr/lib/*-linux-gnu/libnss_files.so.2 \
      usr/lib/*-linux-gnu/libnss_dns.so.2 usr/share/common-licenses usr/share/doc \
      opt/orca-server-* opt/pi/pi opt/pi/package.json opt/pi/photon_rs_bg.wasm \
      opt/pi/README.md opt/pi/theme opt/pi/native opt/pi/assets opt/pi/export-html /rootfs; \
    if test -L lib64; then cp -a --parents lib64 usr/lib64/ld-linux* /rootfs; \
    else cp -a --parents usr/lib/ld-linux* /rootfs; fi; \
    ln -s /opt/orca-server-*/runtimes/node-*/bin/node /rootfs/usr/local/bin/node; \
    ln -s /opt/orca-server-*/bin/orca-ide /rootfs/usr/local/bin/orca-ide; \
    echo 'social:x:10001:10001:social:/sandbox:/bin/sh' >> /rootfs/etc/passwd; \
    echo 'social:x:10001:' >> /rootfs/etc/group
FROM scratch
COPY --from=prepare /rootfs/ /
WORKDIR /app
COPY --chmod=0555 entry.cjs model.cjs stream.cjs wire.cjs avatar.cjs /app/
ENV PATH="/opt/pi:/usr/local/bin:/usr/bin:/bin" PI_SKIP_VERSION_CHECK=1 HOME=/sandbox
USER 10001:10001
CMD ["node","entry.cjs"]
