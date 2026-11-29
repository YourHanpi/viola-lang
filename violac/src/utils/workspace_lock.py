# -*- coding: utf-8 -*-
"""Cross-process, cross-platform serialization for a compiler workspace.

The compiler cache is shared by all sessions using the same workspace, including
Windows/WSL sessions. Per-file locks live inside __viola_cache__ and are removed by
--clear-cache, so they cannot protect workspace-wide operations such as clearing the
cache or replacing $generic_indexes. This lock is an O_EXCL sentinel beside the cache
directory and remains visible to both Windows and WSL on a shared filesystem.
"""
import json
import os
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Iterator, Optional

from .file_marks import _process_is_alive

LOCK_FILENAME: str = ".viola_compile.lock"
HEARTBEAT_INTERVAL_S: float = 15.0
# A foreign OS PID cannot safely be checked in this process's PID namespace. Its
# heartbeat normally keeps the lock fresh; one hour is a conservative abandoned-lock
# fallback. Same-namespace PID reuse falls back after six hours.
STALE_LOCK_AFTER_S: float = 3600.0
STALE_REAPER_AFTER_S: float = 300.0
_NAMESPACE: str = f"{os.name}:{sys.platform}"


def _read_state(path: str) -> Optional[tuple[dict, float]]:
    try:
        with open(path, "r", encoding="utf-8") as lock_file:
            state = json.load(lock_file)
            modified: float = os.fstat(lock_file.fileno()).st_mtime
        if not isinstance(state, dict):
            return None
        return state, modified
    except (OSError, UnicodeError, ValueError):
        return None


def _is_stale(path: str) -> bool:
    state_and_mtime = _read_state(path)
    if state_and_mtime is None:
        try:
            age = time.time() - os.path.getmtime(path)
        except OSError:
            return True
        return age > STALE_LOCK_AFTER_S

    state, modified = state_and_mtime
    age = max(0.0, time.time() - modified)
    try:
        owner_pid = int(state.get("pid", 0))
    except (TypeError, ValueError):
        owner_pid = 0
    owner_namespace = state.get("namespace")

    if owner_namespace == _NAMESPACE and owner_pid > 0:
        alive = _process_is_alive(owner_pid)
        if alive is False:
            return True
        if alive is True:
            # A healthy long-running compile keeps the heartbeat fresh. Apply the
            # six-hour PID-reuse fallback only after the heartbeat has gone stale;
            # otherwise a legitimate compile lasting >6 hours could lose its lock.
            if age <= STALE_LOCK_AFTER_S:
                return False
            try:
                started: float = float(state.get("started", modified))
            except (TypeError, ValueError):
                started = modified
            return time.time() - started > STALE_LOCK_AFTER_S * 6.0
    return age > STALE_LOCK_AFTER_S


def _reap_if_stale(path: str) -> bool:
    """Remove an abandoned lock under a second exclusive sentinel."""
    reaper_path = path + ".reap"
    try:
        fd = os.open(reaper_path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        # A reaper killed during its tiny critical section must not block builds forever.
        try:
            if time.time() - os.path.getmtime(reaper_path) > STALE_REAPER_AFTER_S:
                os.remove(reaper_path)
        except OSError:
            pass
        return False
    except OSError:
        return False

    removed = False
    try:
        os.write(fd, f"{os.getpid()}\n".encode("ascii"))
        if _is_stale(path):
            try:
                os.remove(path)
                removed = True
            except OSError:
                pass
    finally:
        os.close(fd)
        try:
            os.remove(reaper_path)
        except OSError:
            pass
    return removed


def _acquire(path: str, token: str) -> None:
    owner = {
        "pid": os.getpid(),
        "namespace": _NAMESPACE,
        "started": time.time(),
        "token": token,
    }
    payload: bytes = (json.dumps(owner, sort_keys=True) + "\n").encode("utf-8")
    while True:
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
        except FileExistsError:
            _reap_if_stale(path)
            time.sleep(0.1)
            continue
        except OSError:
            raise
        try:
            os.write(fd, payload)
        finally:
            os.close(fd)
        return


def _heartbeat(path: str, token: str, stop: threading.Event) -> None:
    while not stop.wait(HEARTBEAT_INTERVAL_S):
        state_and_mtime = _read_state(path)
        if state_and_mtime is None or state_and_mtime[0].get("token") != token:
            return
        try:
            os.utime(path, None)
        except OSError:
            return


@contextmanager
def workspace_compile_lock(workspace: str) -> Iterator[None]:
    """Hold an exclusive lock for the full compile/build operation on a workspace."""
    workspace_path: str = os.path.abspath(workspace)
    lock_path: str = os.path.join(workspace_path, LOCK_FILENAME)
    token: str = uuid.uuid4().hex
    _acquire(lock_path, token)

    stop = threading.Event()
    heartbeat = threading.Thread(
        target=_heartbeat, args=(lock_path, token, stop), name="viola-workspace-lock",
        daemon=True)
    heartbeat.start()
    try:
        yield
    finally:
        stop.set()
        heartbeat.join(timeout=HEARTBEAT_INTERVAL_S + 1.0)
        state_and_mtime = _read_state(lock_path)
        if state_and_mtime is not None and state_and_mtime[0].get("token") == token:
            try:
                os.remove(lock_path)
            except OSError:
                pass
