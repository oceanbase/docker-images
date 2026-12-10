#!/usr/bin/env bash
# Build the production Dockerfile from the reviewed upstream checkout.
set -euo pipefail
root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
source_dir=${1:?Usage: build.sh SOURCE_DIR IMAGE ARCH}
image=${2:?Image tag required}
arch=${3:?Architecture required (amd64 or arm64)}
version=${RELEASE_VERSION:-$(cat "$root/VERSION")}
revision=${RELEASE_REVISION:-$(cat "$root/SOURCE_REVISION")}
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
[[ "$revision" =~ ^[0-9a-f]{40}$ ]]
[[ "$arch" == amd64 || "$arch" == arm64 ]]
[[ "$(git -C "$source_dir" rev-parse HEAD)" == "$revision" ]]
# Reject local modifications to tracked source used by the build.
git -C "$source_dir" diff --quiet HEAD --
docker buildx build --platform "linux/$arch" --load \
  --file "$source_dir/docker/Dockerfile" \
  --build-arg "POWERCONTEXT_VERSION=$version" \
  --label "org.opencontainers.image.source=https://github.com/oceanbase/docker-images" \
  --label "org.opencontainers.image.url=https://github.com/oceanbase/powercontext/tree/$revision" \
  --label "org.opencontainers.image.version=$version" \
  --label "org.opencontainers.image.revision=$revision" \
  --tag "$image" "$source_dir"
[[ "$(docker image inspect "$image" --format '{{.Architecture}}')" == "$arch" ]]
docker run --rm --entrypoint python "$image" -c \
  'import os, sys; from importlib.metadata import version; assert version("powercontext") == sys.argv[1]; assert os.getuid() == 10001' "$version"
