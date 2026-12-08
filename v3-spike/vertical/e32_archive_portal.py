"""Optional immutable E32 historical page; no Core/Policy/Worker access."""
import hashlib
import os
import stat

ROUTE = "/archives/e32-cache"
DIGEST = "f629e2658b4ecef4bef97f0d335dac3989ac3d27fea154e980b77bea56aaf770"
SIZE = 6017
FILE = "/audit/e32-cache-archive.html"
LINK = b'<nav aria-label="Historical archive"><a href="/archives/e32-cache">E32 Cache | Historical LAB archive</a></nav>'


def checked(raw):
    if type(raw) is not bytes or len(raw) != SIZE or hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("unverified E32 archive page")
    return raw


def deployment_page():
    """Only deployment-owned private regular file, no caller-selected path."""
    mode = os.getenv("AIOPS_V3_GAMMA_E32_ARCHIVE_LAB", "0")
    if mode == "0":
        return None
    if mode != "1" or os.getenv("AIOPS_V3_GAMMA_CONTAINER_LAB") != "1" or os.getuid() != 1000:
        raise ValueError("explicit nonroot LAB archive profile required")
    fd = os.open(FILE, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as f:
        info = os.fstat(f.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1 or info.st_size != SIZE:
            raise ValueError("private immutable archive file required")
        return checked(f.read(SIZE + 1))


def with_link(operator, page):
    if page is None:
        return operator
    checked(page)
    if operator.count(b"</header>") != 1:
        raise ValueError("operator header mismatch")
    return operator.replace(b"</header>", LINK + b"</header>", 1)


def dispatch(handler, page):
    if handler.path != ROUTE:
        return False
    host = "127.0.0.1:%d" % handler.server.server_port
    if (handler.headers.get("Host") != host or handler.headers.get("Origin", "http://" + host) != "http://" + host
            or handler.headers.get("Content-Length", "0") != "0" or handler.headers.get("Transfer-Encoding") is not None):
        handler.reply(403, b'{"policy":"DENY","production_authorized":false}')
    elif page is None:
        handler.reply(404, b'{"error":"NOT_FOUND","policy":"DENY"}')
    else:
        handler.reply(200, checked(page), "text/html; charset=utf-8")
    return True
