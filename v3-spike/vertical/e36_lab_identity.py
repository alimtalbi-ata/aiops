"""Resolve E36's token from the existing private E17 LAB lifecycle state.

Never inspect container environment, generate a replacement, or print credentials.
"""
import json
import os
from pathlib import Path
import re
import stat
import subprocess

from e36_backend import REFERENCE, docker

PROJECT = "v3-lab-enterprise"
CORE = PROJECT + "-core-1"


class IdentityUnavailable(RuntimeError):
    """Fixed, redacted failure reported to the operator."""


def require(condition):
    if not condition:
        raise IdentityUnavailable("E36_LAB_IDENTITY_UNAVAILABLE")


def private_dir(path, uid):
    info = path.lstat()
    require(path.is_absolute() and path.resolve() == path
            and stat.S_ISDIR(info.st_mode) and info.st_uid == uid
            and stat.S_IMODE(info.st_mode) == 0o700)


def private_read(path, uid):
    # No symlink traversal of the final file; inspect the opened descriptor.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == uid
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1
                and info.st_size <= 4096)
        data = stream.read(4097)
        require(len(data) <= 4096)
        return data.decode("utf-8")


def token_from_state(bundle, daemon, uid):
    require(bundle.name == "bundle" and bundle.parent.name == "base-" + PROJECT)
    require(bundle.is_absolute() and bundle.resolve() == bundle and bundle.is_dir())
    state = bundle.parent
    private_dir(state.parent, uid)
    private_dir(state, uid)
    binding = json.loads(private_read(state / "binding.json", uid))
    require(isinstance(binding, dict) and binding.get("project") == PROJECT
            and binding.get("daemon") == daemon
            and re.fullmatch(r"[a-f0-9]{40}", str(binding.get("source_sha", "")))
            and re.fullmatch(r"(?:sha256:)?[a-f0-9]{64}", str(binding.get("bom_sha256", ""))))
    # The lifecycle writes exactly two assignments; never source the shell file.
    lines = private_read(state / "lab.env", uid).splitlines()
    require(len(lines) == 2)
    require(re.fullmatch(r"V3_DB_PASSWORD=[a-f0-9]{48}", lines[0]))
    match = re.fullmatch(r"V3_LAB_TOKEN=([a-f0-9]{64})", lines[1])
    require(match is not None)
    return match.group(1)


def resolve():
    try:
        uid = os.getuid()
        require(uid != 0)
        socket = Path(f"/run/user/{uid}/docker.sock")
        info = socket.stat()
        require(stat.S_ISSOCK(info.st_mode) and info.st_uid == uid)
        endpoint = docker("context", "inspect", "rootless", "--format", "{{.Endpoints.docker.Host}}")
        require(endpoint == "unix://" + str(socket))
        require("name=rootless" in docker("info", "--format", "{{json .SecurityOptions}}"))
        daemon = docker("info", "--format", "{{.ID}}")
        require(bool(daemon))
        dirs = []
        for container, role in ((REFERENCE, "gamma"), (CORE, "core")):
            labels = json.loads(docker("inspect", "--format", "{{json .Config.Labels}}", container))
            require(labels.get("com.docker.compose.project") == PROJECT
                    and labels.get("com.docker.compose.service") == role)
            dirs.append(labels.get("com.docker.compose.project.working_dir"))
        require(isinstance(dirs[0], str) and dirs[0] == dirs[1])
        return token_from_state(Path(dirs[0]), daemon, uid)
    except (OSError, ValueError, TypeError, AttributeError, KeyError, subprocess.SubprocessError, IdentityUnavailable):
        raise IdentityUnavailable("E36_LAB_IDENTITY_UNAVAILABLE") from None
