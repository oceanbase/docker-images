"""Validate a stable upstream release and record successful image publication."""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UPSTREAM = 'oceanbase/powercontext'
TARGET = 'oceanbase/docker-images'


def api(path, data=None, missing_ok=False):
    request = urllib.request.Request(
        'https://api.github.com/repos/' + path,
        data=None if data is None else json.dumps(data).encode(),
        headers={
            'Authorization': 'Bearer ' + os.environ['GH_TOKEN'],
            'Accept': 'application/vnd.github+json',
            'Content-Type': 'application/json',
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        if missing_ok and error.code == 404:
            return None
        raise


def validate(version, revision):
    if not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
        raise ValueError('Only stable X.Y.Z versions are accepted')
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise ValueError('A full lowercase source SHA is required')


def receipt_name(version):
    return 'powercontext-image-published-' + version


def check_receipt(version, revision):
    ref = api(TARGET + '/git/ref/tags/' + receipt_name(version), missing_ok=True)
    if ref is None:
        return False
    if ref['object']['type'] != 'tag':
        raise ValueError('Unexpected publication receipt ref type')
    tag = api(TARGET + '/git/tags/' + ref['object']['sha'])
    record = json.loads(tag['message'])
    if record.get('version') != version or record.get('source_revision') != revision:
        raise ValueError('Published version has a different source revision; refusing overwrite')
    return True


def resolve():
    event = json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_text())
    if os.environ['GITHUB_EVENT_NAME'] == 'repository_dispatch':
        values = event['client_payload']
        # Real publication requires an explicit JSON boolean false.
        dry_run = values.get('dry_run', True)
        if not isinstance(dry_run, bool):
            raise ValueError('dry_run must be a JSON boolean')
    else:
        values = event['inputs']
        raw = values.get('dry_run', 'true')
        if raw not in ('true', 'false', True, False):
            raise ValueError('Invalid dry_run input')
        dry_run = raw is True or raw == 'true'
    tag = values['release_tag']
    if not isinstance(tag, str) or not tag.startswith('powercontext-v'):
        raise ValueError('Expected powercontext-vX.Y.Z')
    version = tag.removeprefix('powercontext-v')
    revision = values['source_revision']
    validate(version, revision)
    quoted = urllib.parse.quote(tag, safe='')
    release = api(UPSTREAM + '/releases/tags/' + quoted)
    if (release['draft'] or release['prerelease'] or not release['published_at']
            or release['tag_name'] != tag):
        raise ValueError('Expected a published stable upstream release')
    commit = api(UPSTREAM + '/commits/' + quoted)['sha']
    if commit != revision:
        raise ValueError('Upstream tag does not match the notified source revision')
    published = check_receipt(version, revision)
    with open(os.environ['GITHUB_OUTPUT'], 'a') as output:
        output.write(f'version={version}\nrevision={revision}\n')
        output.write(f'dry_run={str(dry_run).lower()}\npublished={str(published).lower()}\n')
    print(f'{tag}: source verified; dry_run={dry_run}; already published={published}')


def record_receipt():
    version = os.environ['RELEASE_VERSION']
    revision = os.environ['RELEASE_REVISION']
    validate(version, revision)
    if check_receipt(version, revision):
        return
    record = {
        'version': version,
        'source_revision': revision,
        'workflow_revision': os.environ['GITHUB_SHA'],
        'run_url': f'https://github.com/{TARGET}/actions/runs/{os.environ["GITHUB_RUN_ID"]}',
    }
    tag = api(TARGET + '/git/tags', {
        'tag': receipt_name(version), 'message': json.dumps(record, sort_keys=True),
        'object': os.environ['GITHUB_SHA'], 'type': 'commit',
    })
    api(TARGET + '/git/refs', {'ref': 'refs/tags/' + receipt_name(version), 'sha': tag['sha']})
    print('Recorded successful publication: ' + receipt_name(version))


if __name__ == '__main__':
    if os.environ['GITHUB_REPOSITORY'] != TARGET:
        raise SystemExit('Only the original image repository may run this workflow')
    if sys.argv[1:] == ['resolve']:
        resolve()
    elif sys.argv[1:] == ['receipt']:
        record_receipt()
    else:
        raise SystemExit('Usage: auto-release.py resolve|receipt')
