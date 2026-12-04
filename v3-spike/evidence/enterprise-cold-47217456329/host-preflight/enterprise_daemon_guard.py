#!/usr/bin/env python3
"""Read-only daemon identity guard held within the cooperative installation lease."""
import argparse
import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path
from enterprise_host_preflight import Refusal, require, private_path, validate_daemon
from enterprise_install_lease import installation_lease


def path_identity(root, uid):
    paths = [(root, 'dir'), (root / 'docker-data', 'dir'),
             (root / 'docker-client', 'dir'), (root / 'docker.sock', 'socket')]
    result = []
    for path, kind in paths:
        private_path(path, uid, kind)
        st = path.lstat()
        result.append((st.st_dev, st.st_ino, st.st_mode, st.st_uid))
    require(not any((root / 'docker-client').iterdir()), 'CLIENT_CONFIG_NOT_EMPTY')
    return tuple(result)


def read_info(root):
    executable = next((p for p in (Path('/usr/bin/docker'), Path('/usr/local/bin/docker')) if p.is_file()), None)
    require(executable is not None, 'DOCKER_CLI_MISSING')
    env = {'PATH':'/usr/bin:/bin:/usr/local/bin', 'HOME':str(root), 'LANG':'C', 'LC_ALL':'C'}
    result = subprocess.run([str(executable), '--config', str(root / 'docker-client'),
                             '--host', 'unix://' + str(root / 'docker.sock'),
                             'info', '--format', '{{json .}}'], cwd=root, env=env,
                            stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=True, text=True)
    require(len(result.stdout) <= 1024*1024, 'DOCKER_OUTPUT_TOO_LARGE')
    return json.loads(result.stdout)


def capture(root, uid, expected_id, expected_paths=None):
    before = path_identity(root, uid)
    if expected_paths is not None:
        require(before == expected_paths, 'DAEMON_PATHS_CHANGED')
    actual = validate_daemon(read_info(root), root)
    require(actual == expected_id, 'DAEMON_CHANGED')
    require(path_identity(root, uid) == before, 'DAEMON_PATHS_CHANGED_DURING_CHECK')
    return before


@contextlib.contextmanager
def guarded_session(root):
    uid = os.getuid()
    require(uid != 0, 'ROOT_USER_REFUSED')
    with installation_lease(root) as (observed, lease_check):
        expected_id = observed['daemon_id']
        lease_check()
        paths = capture(root, uid, expected_id)
        def recheck():
            lease_check()
            capture(root, uid, expected_id, paths)
            lease_check()
        recheck()
        yield observed, recheck
        recheck()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    report = {'classification':'ENTERPRISE_DAEMON_IDENTITY_CHECK_ONLY', 'installation_performed':False,
              'runtime_qualified':False, 'production_authorized':False, 'l4_ready':False}
    try:
        with guarded_session(args.root) as (observed, recheck):
            recheck()
            report.update(result='PASS_DAEMON_IDENTITY_GUARD', daemon_id=observed['daemon_id'])
    except Refusal as exc:
        report.update(result='REFUSED', reason=str(exc))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        report.update(result='REFUSED', reason='DAEMON_GUARD_CHECK_FAILED')
    print(json.dumps(report, sort_keys=True))
    return 0 if report['result'] == 'PASS_DAEMON_IDENTITY_GUARD' else 1


if __name__ == '__main__':
    sys.exit(main())
