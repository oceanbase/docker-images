# PowerContext production image

Build the [PowerContext Server](https://github.com/oceanbase/powercontext) image
from a reviewed upstream release, using its own `docker/Dockerfile`, `uv.lock`
and container smoke tests. `VERSION` locks the package version (initially
`1.6.2`); `SOURCE_REVISION` locks the commit behind upstream tag
`powercontext-v1.6.2`. A moved tag or mismatched checkout fails before building.
There is no second copy of the upstream Dockerfile to maintain here.

The image runs as UID 10001, listens on port 8000, includes embedded SeekDB and
OTLP support, and persists database and scheduler state under `/data`. These
runtime settings come from the locked upstream Dockerfile.

## Build and test locally

From the root of this repository, with Git, Python 3, Docker and Buildx installed:

```bash
version=$(cat powercontext/VERSION)
git clone --depth 1 --branch "powercontext-v$version" \
  https://github.com/oceanbase/powercontext.git /path/to/powercontext-source
bash powercontext/build.sh /path/to/powercontext-source powercontext:local amd64
python3 /path/to/powercontext-source/scripts/ci_docker_smoke.py \
  --image powercontext:local --output /path/to/smoke-results
```

Use `arm64` on an ARM64 host. Cross-building and running the other architecture
requires configured QEMU/binfmt emulation. CI uses native GitHub-hosted Ubuntu
runners for both architectures. The build checks the package version, image
architecture and non-root UID. The upstream smoke test starts the default
SeekDB backend and the explicit SQLite override, waits for HTTP readiness,
writes and reads a Scope and memory, replaces the container with the same data
volume, and verifies the persisted records. It removes its disposable containers
and volumes after testing; it does not require model credentials.

## Publish

Update both lock files in a reviewed commit when selecting a new release. After
merging, push one of these tags **in `oceanbase/docker-images`**, on that commit:

- `powercontext-1.6.2`: publish version `1.6.2` only.
- `latest-powercontext-1.6.2`: publish `1.6.2` and promote `latest`.

The tag must match `powercontext/VERSION`. Both entry points share a serialized
release queue. Both native builds and all smoke tests must succeed before the
publish job starts. The job publishes the tested archives without rebuilding:

| Registry | Image |
| --- | --- |
| Docker Hub | `${DOCKER_PUSH_BASE}/powercontext` |
| Quay | `quay.io/${QUAY_IO_PUSH_BASE}/powercontext` |
| GHCR | `ghcr.io/oceanbase/powercontext` |

Each registry receives a multi-platform version tag plus `<version>-amd64` and
`<version>-arm64` tags. Normal releases never change `latest`. Publication across
three registries is not transactional; after a registry failure, rerun the
failed jobs to finish publishing the same retained artifacts.

Reuse the repository's `DOCKER_USERNAME`, `DOCKER_PASSWORD`,
`QUAY_IO_USERNAME`, `QUAY_IO_PASSWORD` secrets and `DOCKER_PUSH_BASE`,
`QUAY_IO_PUSH_BASE` variables. GHCR uses `GITHUB_TOKEN` with `packages: write`.
Administrators must allow the workflow to write these image repositories and
make Quay/GHCR packages public for anonymous pulls.

`test-powercontext.yml` runs for relevant pull requests, main-branch changes and
manual dispatches. It never logs in to registries or publishes images. Release
archives are retained for 7 days, test archives for 1 day, and smoke diagnostics
for 7 days. Publishing is restricted to the original repository.

## Run a published version

After the first successful release (assuming `DOCKER_PUSH_BASE=oceanbase`):

```bash
docker run -d --name powercontext \
  --publish 127.0.0.1:8000:8000 \
  --volume powercontext-data:/data \
  oceanbase/powercontext:1.6.2
```

Readiness is exposed at `http://127.0.0.1:8000/health/ready`. For remote production
access, configure a TLS-terminating proxy and set
`POWERCONTEXT_SERVER_ACCESS_MODE=enforced` and
`POWERCONTEXT_SERVER_AUTH_TOKEN` using your deployment's secret management.
The upstream image permits unauthenticated binding inside the container by
default; the example publishes only to host loopback.

To retain an existing SQLite deployment, reuse its volume and explicitly set
`POWERCONTEXT_SERVER_DATABASE_KIND=sqlite`. Switching to SeekDB does not migrate
SQLite data. See the [upstream container documentation](https://github.com/oceanbase/powercontext/blob/powercontext-v1.6.2/docker/README.md)
for database, inference and observability configuration.

## Automatic upstream release notifications

`auto-release-powercontext.yml` accepts `powercontext-release` repository-dispatch
notifications and manual dispatches. Both require a published stable
`powercontext-vX.Y.Z` tag and its full source SHA. The receiver verifies that the
upstream tag still points to that SHA. Explicit version/SHA inputs override the
local lock files for that run; the files remain the defaults for manual tag
releases and local builds.

Manual dispatch defaults to `dry_run=true`: build and test both architectures
without registry login or publication. Repository-dispatch payloads also default
to a dry run unless `client_payload.dry_run` is the JSON boolean `false`.
Automatic publication updates version tags only, never `latest`.

After all three registries succeed, the workflow writes an annotated receipt tag
`powercontext-image-published-X.Y.Z` in this repository. Its message records the
upstream revision, workflow revision and run URL. Automatic requests for an
already recorded version/revision skip publishing; a different revision for the
same version is rejected. Receipt tags must be retained and the workflow token
must be allowed to create them. The automatic queue includes checking and writing
this receipt. Existing manual releases do not have these receipts; avoid sending
an automatic publication request for an already manually published version.

The sender's successful dispatch means the receiver was queued, not that images
were published. Follow the separate image run. For partial failures, rerun failed
jobs within the seven-day artifact retention period so the publish job reuses the
tested archives. If only receipt creation failed, rerun that job. Do not delete a
receipt or force-move a version tag to work around a source mismatch.

The notification hook belongs after the upstream release verification jobs. It
requires a GitHub App token or fine-grained PAT with Contents write access to
`oceanbase/docker-images`; the upstream repository's own `GITHUB_TOKEN` is not a
cross-repository credential. Merge the receiver into this repository's default
branch before enabling notifications.
