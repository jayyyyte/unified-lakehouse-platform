"""Only one process at a time may change the live source.

E4, `test-domain` and the web demo all change rows and put them back from the same journal, so two of
them together would restore each other's rows in the middle of a run. A bound loopback port is the
lock: the operating system frees it when the process ends, however it ends.
"""
import socket

PORT = 47653
_held = []                      # a socket that is garbage collected would release the lock


def hold(name, port=PORT):
    lock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            lock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        lock.bind(("127.0.0.1", port))
        lock.listen(1)
    except OSError as exc:
        lock.close()
        raise SystemExit(f"{name}: another MOSAIC process (e4, test-domain or demo) is changing the source. "
                         "Stop it first.") from exc
    _held.append(lock)
    return lock
