# The same resulting image is used by Operator and Compose.
FROM --platform=$BUILDPLATFORM public.ecr.aws/docker/library/golang:1.25@sha256:699337d620559a59b4a2bb298ad59611e535d2ee755a34cf2d2a98f37578dc80 AS helper
ARG TARGETARCH
WORKDIR /src
RUN --mount=type=bind,source=oceanseek/helper/build.sh,target=/tmp/build-helper.sh \
    bash /tmp/build-helper.sh

FROM alibaba-cloud-linux-3-registry.cn-hangzhou.cr.aliyuncs.com/alinux3/alinux3@sha256:e5791e41fc76bcd6de81842fd808f07a12913869315f150c7b07f9ed28cef9e7
USER root
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
RUN --mount=type=bind,source=oceanseek/install-runtime.sh,target=/tmp/install-runtime.sh \
    bash /tmp/install-runtime.sh
COPY --from=helper /out/oceanbase-helper /home/admin/oceanbase/bin/oceanbase-helper
COPY oceanseek/helper/LICENSE /usr/share/licenses/oceanbase-helper/LICENSE
ARG VERSION
RUN set -eu; \
    test -n "$VERSION"; \
    arch=$(rpm --eval '%{_arch}'); \
    mirror="https://mirrors.oceanbase.com/community/stable/el/7/$arch"; \
    yum install -y \
        "$mirror/oblogservice-ce-${VERSION}.el7.$arch.rpm"; \
    test "$(rpm -q --qf '%{VERSION}-%{RELEASE}' oblogservice-ce)" = "${VERSION}.el7"; \
    test -x /home/admin/oblogservice/bin/oblogservice; \
    test -x /home/admin/oceanbase/bin/oceanbase-helper; \
    ln -s /home/admin/oceanbase/bin/oceanbase-helper /home/admin/oblogservice/bin/oceanbase-helper; \
    command -v tar; \
    command -v pgrep; \
    command -v ps; \
    yum clean all
# Pin the final image timezone after RPM installation for both deployers.
ENV TZ=Asia/Shanghai
RUN ln -snf /usr/share/zoneinfo/Asia/Shanghai /etc/localtime
RUN dependencies="$(ldd /home/admin/oblogservice/bin/oblogservice)" \
    && printf '%s\n' "${dependencies}" \
    && [[ "${dependencies}" != *"not found"* ]]
WORKDIR /home/admin/oblogservice
EXPOSE 50051 50052
ENTRYPOINT []
CMD ["/home/admin/oblogservice/bin/oceanbase-helper", "logservice", "start"]
