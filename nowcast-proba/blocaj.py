"""Un singur scriitor pe un dosar local (EXPERIMENTAL). Blocajul aparține procesului: dacă procesul moare, sistemul îl eliberează.
Nu coordonează mașini diferite: între rulări GitHub Actions ordinea o dau grupul `concurrency` și verificarea versiunii de bază la publicare."""
import contextlib, fcntl, os, time


class Ocupat(OSError):
    """alt proces scrie"""


@contextlib.contextmanager
def scriitor(dosar, asteptare=10.0):
    os.makedirs(dosar, exist_ok=True)
    with open(os.path.join(dosar, ".blocaj"), "a") as f:
        lim = time.monotonic() + asteptare
        while True:
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); break
            except BlockingIOError:
                if time.monotonic() >= lim:
                    raise Ocupat("alt scriitor lucrează în %s" % dosar) from None
                time.sleep(.02)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def scrie_atomic(p, b):
    """fișierul apare întreg sau deloc; numele provizoriu este unic, deci două procese nu își strică fișierele"""
    os.makedirs(os.path.dirname(p), exist_ok=True)
    t = "%s.%d-%s.tmp" % (p, os.getpid(), os.urandom(4).hex())
    try:
        with open(t, "wb") as f:
            f.write(b); f.flush(); os.fsync(f.fileno())
        os.replace(t, p)
        d = os.open(os.path.dirname(p), os.O_RDONLY)
        try:
            os.fsync(d)
        finally:
            os.close(d)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(t)
        raise
