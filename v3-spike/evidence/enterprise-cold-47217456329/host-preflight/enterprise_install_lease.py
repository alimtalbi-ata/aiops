#!/usr/bin/env python3
"""Cooperative, fail-closed installer lease. No Docker mutation or installation."""
import argparse
import contextlib
import fcntl
import json
import os
import stat
import sys
from pathlib import Path
from enterprise_host_preflight import Refusal, require, preflight

LOCK = '.enterprise-install.lock'


def same_inode(a, b):
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


def check_lock(st, uid):
    require(stat.S_ISREG(st.st_mode) and st.st_uid == uid and st.st_nlink == 1
            and stat.S_IMODE(st.st_mode) == 0o600 and st.st_size == 0, 'UNSAFE_LEASE_FILE')


@contextlib.contextmanager
def _lease(root, uid):
    """Low-level filesystem primitive, including for fixture tests. No daemon access."""
    require(root.is_absolute() and root.resolve(strict=True) == root, 'LEASE_ROOT_NOT_CANONICAL')
    dfd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    fd = None
    try:
        initial = os.fstat(dfd)
        require(initial.st_uid == uid and initial.st_mode & 0o077 == 0, 'LEASE_ROOT_NOT_PRIVATE')
        fd = os.open(LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC | os.O_NONBLOCK,
                     0o600, dir_fd=dfd)
        check_lock(os.fstat(fd), uid)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise Refusal('INSTALLER_BUSY') from exc

        def recheck():
            current = os.stat(root, follow_symlinks=False)
            require(same_inode(initial, current) and current.st_uid == uid
                    and current.st_mode & 0o077 == 0, 'LEASE_ROOT_CHANGED')
            locked = os.fstat(fd)
            check_lock(locked, uid)
            named = os.stat(LOCK, dir_fd=dfd, follow_symlinks=False)
            require(same_inode(locked, named), 'LEASE_FILE_REPLACED')

        recheck()
        yield recheck
        recheck()
    finally:
        if fd is not None:
            os.close(fd)
        os.close(dfd)
        # Never unlink a lock file: another cooperating process may already hold it.


@contextlib.contextmanager
def installation_lease(root):
    uid = os.getuid()
    require(uid != 0, 'ROOT_USER_REFUSED')
    require(root.name == 'aiops-v3-enterprise-lab', 'DEDICATED_ROOT_NAME_REQUIRED')
    with _lease(root, uid) as recheck:
        observed = preflight(root)
        require(observed.get('result') == 'PASS_READ_ONLY', 'PREFLIGHT_NOT_PASS')
        recheck()
        yield observed, recheck
        recheck()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    args = parser.parse_args()
    report = {'classification':'ENTERPRISE_INSTALL_LEASE_CHECK_ONLY', 'installation_performed':False,
              'runtime_qualified':False, 'production_authorized':False, 'l4_ready':False}
    try:
        with installation_lease(args.root) as (observed, recheck):
            recheck()
            report.update(result='PASS_COOPERATIVE_LEASE_CHECK', daemon_id=observed['daemon_id'])
    except Refusal as exc:
        report.update(result='REFUSED', reason=str(exc))
    except (OSError, ValueError, TypeError, KeyError):
        report.update(result='REFUSED', reason='LEASE_OR_HOST_CHECK_FAILED')
    print(json.dumps(report, sort_keys=True))
    return 0 if report['result'] == 'PASS_COOPERATIVE_LEASE_CHECK' else 1


if __name__ == '__main__':
    sys.exit(main())
