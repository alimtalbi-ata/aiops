"""Offline LAB release pointer only; never starts services or authorizes production."""
import fcntl
import json
import os
import tempfile
from oci_transport import require, valid_digest

def switch(root, expected, target, *, rollback=False):
    """CAS a private pointer. Digests identify admitted BOMs; caller verifies admission.
    This is metadata only, not a transactional Docker deployment.
    """
    require(root.is_absolute() and root.resolve() == root and root.is_dir()
            and root.stat().st_uid == os.getuid()
            and root.stat().st_mode & 0o777 == 0o700, 'private LAB root required')
    require(type(rollback) is bool and valid_digest(target)
            and (expected is None or valid_digest(expected)), 'invalid release identity')
    fd = os.open(root / '.release.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'r+') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        path = root / 'release-pointer.json'
        require(not path.is_symlink(), 'unsafe pointer')
        old = None
        if path.exists():
            require(path.is_file() and path.stat().st_size <= 4096, 'invalid pointer')
            old = json.loads(path.read_bytes())
            require(set(old) == {'active', 'previous', 'production_authorized'}
                    and old['production_authorized'] is False
                    and valid_digest(old['active'])
                    and (old['previous'] is None or valid_digest(old['previous'])), 'invalid pointer')
        active = old['active'] if old else None
        require(active == expected and target != active, 'stale or identical release')
        if rollback:
            require(old is not None and target == old['previous'], 'not previous release')
        result = dict(active=target, previous=active, production_authorized=False)
        tmp = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', dir=root, prefix='.pointer-', delete=False) as out:
                tmp = out.name
                json.dump(result, out, sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            os.replace(tmp, path)
            directory = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            if tmp and os.path.exists(tmp):
                os.unlink(tmp)
        return result
