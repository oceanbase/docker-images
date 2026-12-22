#!/usr/bin/env bash
set -euo pipefail

# The 2.4.0 helper starts shared storage with only four syslog files.
# Pin the ob-operator revision that gives libpalf one slot on first startup.
revision=0b273f55f2dc52150bc9bdcd12eb0f55bd084672
checksum=510907fda7b73465ff39c6095449257dc1632c749bf2392a25fc7178e0fb766a
curl -fsSL --retry 3 "https://codeload.github.com/oceanbase/ob-operator/tar.gz/$revision" -o source.tar.gz
echo "$checksum  source.tar.gz" | sha256sum -c -
tar -xzf source.tar.gz --strip-components=1
CGO_ENABLED=0 GOOS=linux GOARCH="$TARGETARCH" go build -mod=readonly -trimpath \
    -o /out/oceanbase-helper ./cmd/oceanbase-helper
