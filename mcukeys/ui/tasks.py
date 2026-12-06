"""A single background worker used for all blocking device I/O."""

from __future__ import annotations

import queue
import threading
import traceback
from collections.abc import Callable
from tkinter import TclError

from ..log import LogBus


class TaskRunner:
    """Serializes device work on a daemon thread.

    Callbacks are executed on the Tk main thread by :meth:`poll`, which the
    application schedules with ``root.after``.
    """

    def __init__(self, root, log: LogBus) -> None:
        self.root = root
        self.log = log
        self._jobs: queue.Queue = queue.Queue()
        self._results: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="mcukeys-worker", daemon=True)
        self._thread.start()
        self._stopped = False
        self._poll()

    def submit(
        self,
        function: Callable[[], object],
        on_done: Callable[[object], None] | None = None,
        on_error: Callable[[BaseException], None] | None = None,
    ) -> None:
        if self._stopped:
            return
        self._jobs.put((function, on_done, on_error))

    def _run(self) -> None:
        while True:
            job = self._jobs.get()
            if job is None:
                return
            function, on_done, on_error = job
            try:
                result = function()
            except BaseException as exc:  # noqa: BLE001 - delivered to the UI
                self.log.add("debug", f"Worker error: {exc}")
                self._results.put((on_error, exc, False))
            else:
                self._results.put((on_done, result, True))

    def _poll(self) -> None:
        if self._stopped:
            return
        try:
            while True:
                callback, value, ok = self._results.get_nowait()
                if callback is not None:
                    try:
                        callback(value)
                    except TclError:
                        pass
                    except Exception:
                        self.log.add("error", "UI callback failed:\n" + traceback.format_exc())
                elif not ok:
                    self.log.add("error", f"Unhandled background error: {value}")
        except queue.Empty:
            pass
        try:
            self.root.after(40, self._poll)
        except TclError:
            self._stopped = True

    def stop(self) -> None:
        self._stopped = True
        self._jobs.put(None)
