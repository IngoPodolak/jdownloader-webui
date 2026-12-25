ARG BUILD_FROM=jlesage/jdownloader-2:v26.09.1
FROM ${BUILD_FROM}

RUN add-pkg python3
COPY rootfs /
RUN chmod 755 /etc/services.d/linkbruecke/run /etc/cont-env.d/DARK_MODE /etc/cont-init.d/56-ha-options.sh
