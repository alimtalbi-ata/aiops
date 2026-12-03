#!/usr/bin/env python3
"""Read-only preflight for a separately provisioned disposable Enterprise LAB daemon.
No daemon provisioning, registry writes, image pulls, startup or cleanup.
A PASS does not authorize an install; recheck all conditions before any later mutation.
"""
import argparse
import json
import os
import re
import stat
import subprocess
import sys
from pathlib import Path


class Refusal(ValueError):
    pass


def require(condition, code):
    if not condition:
        raise Refusal(code)


def private_path(path, uid, kind):
    require(path.is_absolute() and path.resolve(strict=True) == path, 'PATH_NOT_CANONICAL')
    st = path.lstat()
    require(st.st_uid == uid and st.st_mode & 0o077 == 0, 'PATH_NOT_PRIVATE')
    require((stat.S_ISDIR(st.st_mode) if kind == 'dir' else stat.S_ISSOCK(st.st_mode)), 'PATH_TYPE')


def validate_daemon(info, root):
    require(isinstance(info, dict), 'DAEMON_INFO_INVALID')
    require(info.get('DockerRootDir') == str(root / 'docker-data'), 'DAEMON_ROOT_MISMATCH')
    security = info.get('SecurityOptions')
    require(isinstance(security, list) and 'name=rootless' in security, 'DAEMON_NOT_ROOTLESS')
    require(info.get('OSType') == 'linux' and info.get('Architecture') in ('x86_64', 'amd64'), 'DAEMON_PLATFORM')
    identity = info.get('ID')
    require(isinstance(identity, str) and re.fullmatch(r'[A-Za-z0-9:-]{8,128}', identity), 'DAEMON_ID_INVALID')
    return identity


def validate_inventory(containers, images, volumes, networks):
    require(not containers.strip(), 'DAEMON_CONTAINERS_PRESENT')
    require(not images.strip(), 'DAEMON_IMAGES_PRESENT')
    require(not volumes.strip(), 'DAEMON_VOLUMES_PRESENT')
    rows = [json.loads(line) for line in networks.splitlines() if line.strip()]
    require(len(rows) == 3 and {row.get('Name') for row in rows} == {'bridge', 'host', 'none'}, 'DAEMON_NETWORKS_PRESENT')
    require({row['Name']: row.get('Driver') for row in rows} == {'bridge':'bridge','host':'host','none':'null'}, 'DAEMON_NETWORK_DRIVER')


def preflight(root):
    uid = os.getuid()
    require(uid != 0, 'ROOT_USER_REFUSED')
    require(root.name == 'aiops-v3-enterprise-lab', 'DEDICATED_ROOT_NAME_REQUIRED')
    private_path(root, uid, 'dir')
    private_path(root / 'docker-data', uid, 'dir')
    sock = root / 'docker.sock'
    private_path(sock, uid, 'socket')
    # Never inherit DOCKER_HOST/CONTEXT, DOCKER_CONFIG, COMPOSE_* or proxy variables.
    # Root is required to contain an explicitly isolated empty Docker client config directory.
    cfg = root / 'docker-client'
    private_path(cfg, uid, 'dir')
    require(not any(cfg.iterdir()), 'CLIENT_CONFIG_NOT_EMPTY')
    executable = next((p for p in (Path('/usr/bin/docker'), Path('/usr/local/bin/docker')) if p.is_file()), None)
    require(executable is not None, 'DOCKER_CLI_MISSING')
    env = {'PATH':'/usr/bin:/bin:/usr/local/bin', 'HOME':str(root), 'LANG':'C', 'LC_ALL':'C'}
    def docker(*args):
        output = subprocess.run([str(executable), '--config', str(cfg), '--host', 'unix://' + str(sock), *args],
                                env=env, cwd=root, stdin=subprocess.DEVNULL, capture_output=True,
                                timeout=30, check=True, text=True).stdout
        require(len(output) <= 1024*1024, 'DOCKER_OUTPUT_TOO_LARGE')
        return output
    info = json.loads(docker('info', '--format', '{{json .}}'))
    identity = validate_daemon(info, root)
    validate_inventory(docker('container','ls','--all','--quiet'), docker('image','ls','--all','--quiet'),
                       docker('volume','ls','--quiet'), docker('network','ls','--format','{{json .}}'))
    version = docker('compose','version','--short').strip()
    require(re.fullmatch(r'v?\d+\.\d+\.\d+(?:[-+][A-Za-z0-9.]+)?', version), 'COMPOSE_VERSION_INVALID')
    # Detect daemon substitution while collecting the read-only snapshot.
    require(validate_daemon(json.loads(docker('info','--format','{{json .}}')), root) == identity, 'DAEMON_CHANGED')
    return {'classification':'ENTERPRISE_LAB_HOST_PREFLIGHT_ONLY', 'result':'PASS_READ_ONLY',
            'daemon_id':identity, 'compose_version':version, 'rootless':True, 'platform':'linux/amd64',
            'empty_inventory_observed':True, 'installation_performed':False, 'runtime_qualified':False,
            'l4_ready':False, 'production_authorized':False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, help='absolute private dedicated aiops-v3-enterprise-lab directory')
    args = parser.parse_args()
    try:
        report = preflight(args.root)
    except Refusal as exc:
        report = {'classification':'ENTERPRISE_LAB_HOST_PREFLIGHT_ONLY','result':'REFUSED','reason':str(exc),
                  'installation_performed':False,'runtime_qualified':False,'l4_ready':False,'production_authorized':False}
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        report = {'classification':'ENTERPRISE_LAB_HOST_PREFLIGHT_ONLY','result':'REFUSED','reason':'HOST_OR_DAEMON_CHECK_FAILED',
                  'installation_performed':False,'runtime_qualified':False,'l4_ready':False,'production_authorized':False}
    print(json.dumps(report, sort_keys=True))
    return 0 if report['result'] == 'PASS_READ_ONLY' else 1


if __name__ == '__main__':
    sys.exit(main())
