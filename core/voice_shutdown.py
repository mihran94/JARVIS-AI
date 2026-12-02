"""How the voice threads are stopped, and how it is proven that they are gone.

WHAT THIS IS
    The shutdown rule for the voice workers, kept out of the widgets so
    that it can be tested on a machine with no display stack.

WHY IT EXISTS
    A ``QThread`` that is destroyed while it is still running aborts the
    whole process with *QThread: Destroyed while thread is still
    running*. Asking a thread to stop is **not** enough: the window can
    be destroyed before the worker has noticed the interruption. The
    worker therefore has to be *joined* — waited for — before the window
    that owns it goes away.

    The rule is two steps, always in this order:

    1. ask the worker to stop (``requestInterruption``), and
    2. wait for it, for a bounded time.

    A worker that is already gone counts as stopped. A worker that will
    not stop inside the bound is reported as still running, so the caller
    can keep the window alive instead of aborting the process.
"""
from __future__ import annotations

#: How long a shutdown waits for one voice worker, in milliseconds.
#:
#: It is longer than the longest recogniser timeout on purpose: the
#: worker is asked to stop, and the recogniser returns when it does.
SHUTDOWN_WAIT_MS = 11000


def stop_worker(worker, milliseconds: int = SHUTDOWN_WAIT_MS) -> bool:
    """Ask one worker to stop, wait for it, and say whether it is gone.

    Returns ``True`` when the worker is not running any more.
    """
    if worker is None:
        return True
    try:
        if not worker.isRunning():
            return True
    except Exception:
        # A worker object that cannot even be asked is not running.
        return True
    try:
        worker.requestInterruption()
    except Exception:
        pass
    try:
        worker.wait(int(milliseconds))
    except Exception:
        pass
    try:
        return not worker.isRunning()
    except Exception:
        return True


def stop_workers(workers, milliseconds: int = SHUTDOWN_WAIT_MS) -> bool:
    """Stop every worker in turn, and say whether all of them are gone."""
    results = [stop_worker(worker, milliseconds)
               for worker in (workers or ()) if worker is not None]
    return all(results) if results else True


def running_workers(workers) -> list:
    """The workers that are still running, in the order they were given."""
    alive = []
    for worker in (workers or ()):
        if worker is None:
            continue
        try:
            if worker.isRunning():
                alive.append(worker)
        except Exception:
            continue
    return alive


#: How long a *close* waits for the voice workers, in milliseconds.
#:
#: This is the short wait that happens while the window is being closed,
#: so that a worker that stops promptly is joined before the window can
#: be destroyed. A worker that takes longer is not waited for here; the
#: window stays alive and the full shutdown wait happens later.
CLOSE_JOIN_MS = 1500


__all__ = ['CLOSE_JOIN_MS', 'SHUTDOWN_WAIT_MS', 'running_workers', 'stop_worker',
           'stop_workers']