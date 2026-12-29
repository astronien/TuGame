"""ProcessPoolExecutor for Android, in place of the standard library's (this file replaces it in the runtime of the on-device port only).

The standard one needs POSIX semaphores (multiprocessing.synchronize), which Android does not have: Python for Android is built without _multiprocessing.
This one forks its workers and talks to each over a pair of pipes, as nxnative/dm/gfx/tools/forkpool.py does, but hands the work out item by item: a worker
that finishes takes the next one, results arrive as they are made, and the interface is the standard class's (submit, map with chunksize, initializer).

- All workers are forked at the first submit, from the calling thread, so they inherit the parent's modules and globals (the fork start method).
- One thread of the parent per worker sends an item, waits for its result and sets the future.
- An exception in a worker, SystemExit included, is raised in the parent by the future (the tools' red lines rely on it); a worker that dies breaks the pool.
- $TUPY_MAX_WORKERS bounds the workers of every pool, whatever it was asked for.
- max_tasks_per_child and mp_context are accepted and have no effect.

After CPython's Lib/concurrent/futures/process.py (Copyright 2009 Brian Quinlan, licensed to PSF under a Contributor Agreement)."""
import gc, itertools, os, pickle, queue, signal, struct, sys, threading, traceback, weakref
from concurrent.futures import _base
from functools import partial

EXTRA_QUEUED_CALLS = 1


class BrokenProcessPool(_base.BrokenExecutor):
    """A worker of the pool died (killed for memory, or an initializer that failed)"""


class _RemoteTraceback(Exception):
    def __init__(self, tb): self.tb = tb
    def __str__(self): return self.tb


class _ExceptionWithTraceback:
    def __init__(self, exc, tb):
        text = ''.join(traceback.format_exception(type(exc), exc, tb))
        self.exc = exc; self.exc.__traceback__ = None
        self.tb = f'\n"""\n{text}"""'
    def __reduce__(self): return _rebuild_exc, (self.exc, self.tb)


def _rebuild_exc(exc, tb):
    exc.__cause__ = _RemoteTraceback(tb)
    return exc


# ---- frames: a pickle behind its length ----
def _send(fd, data):
    for part in (struct.pack('<Q', len(data)), data):
        view = memoryview(part)
        while view: view = view[os.write(fd, view[:1 << 20]):]


def _recv(fd):   # the bytes of one frame, None when the other end is gone
    head = _read(fd, 8)
    return None if head is None else _read(fd, struct.unpack('<Q', head)[0])


def _read(fd, n):
    buf = bytearray(n); view = memoryview(buf); at = 0
    while at < n:
        got = os.readv(fd, [view[at:at + (1 << 20)]])
        if not got: return None
        at += got
    return buf


# ---- the worker ----
def _worker(r, w, initializer, initargs):
    signal.signal(signal.SIGTERM, signal.SIG_DFL)   # a handler of the parent that ends its children is not a worker's
    try: os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    except OSError: pass
    if initializer is not None:
        try: initializer(*initargs)
        except BaseException:
            print('Exception in initializer:', file=sys.stderr); traceback.print_exc(); _flush(); os._exit(1)
    while (frame := _recv(r)) is not None:
        fn, args, kwargs = pickle.loads(frame); del frame
        try: out = pickle.dumps((True, fn(*args, **kwargs)), pickle.HIGHEST_PROTOCOL)
        except BaseException as e:
            err = _ExceptionWithTraceback(e, e.__traceback__)
            try: out = pickle.dumps((False, err), pickle.HIGHEST_PROTOCOL)
            except Exception: out = pickle.dumps((False, RuntimeError(err.tb)), pickle.HIGHEST_PROTOCOL)   # an exception that does not pickle: its text
            del err
        del fn, args, kwargs
        _flush()
        _send(w, out); del out


def _flush():
    for f in (sys.stdout, sys.stderr):
        try: f.flush()
        except Exception: pass


class _Pool:
    """The workers and their threads; it holds no reference to the executor, so a forgotten executor ends its workers when it is collected"""
    def __init__(self, count, initializer, initargs):
        self.todo, self.workers, self.threads, self.broken, self.lock = queue.SimpleQueue(), [], [], None, threading.Lock()
        _flush()   # a child would repeat the parent's buffered output
        gc.collect(); gc.freeze()   # the collector then leaves the inherited objects alone, and their pages stay shared
        try:
            for _ in range(count):
                cr, pw = os.pipe(); pr, cw = os.pipe()
                pid = os.fork()
                if pid == 0:
                    code = 1
                    try:
                        for fd in [pw, pr] + [x for _, a, b in self.workers for x in (a, b)]: os.close(fd)   # else a sibling never sees the end of its pipe
                        _worker(cr, cw, initializer, initargs); code = 0
                    except BrokenPipeError: pass   # the parent is gone
                    except BaseException: traceback.print_exc()
                    finally:
                        _flush(); os._exit(code)
                os.close(cr); os.close(cw)
                self.workers.append((pid, pw, pr))
        finally: gc.unfreeze()
        self.threads = [threading.Thread(target=self.feed, args=w, name=f'ForkPool-{w[0]}', daemon=True) for w in self.workers]
        for t in self.threads: t.start()

    def feed(self, pid, pw, pr):
        dead = False
        while (item := self.todo.get()) is not None:
            fut, call = item; del item
            if self.broken:
                if fut.set_running_or_notify_cancel(): fut.set_exception(BrokenProcessPool(self.broken))
                continue
            if not fut.set_running_or_notify_cancel(): continue
            try: data = pickle.dumps(call, pickle.HIGHEST_PROTOCOL)
            except BaseException as e: fut.set_exception(e); del fut, call; continue
            del call
            try: _send(pw, data); data = None; frame = _recv(pr)
            except OSError: frame = None
            if frame is None:
                dead = True
                _, status = os.waitpid(pid, 0)
                how = f'signal {os.WTERMSIG(status)}' if os.WIFSIGNALED(status) else f'exit code {os.waitstatus_to_exitcode(status)}'
                with self.lock: self.broken = self.broken or f'A worker of the pool ended abruptly ({how}) while it had work: the system may have ended it for memory'
                fut.set_exception(BrokenProcessPool(self.broken)); del fut
                continue
            try: ok, value = pickle.loads(frame)
            except BaseException as e: ok, value = False, e
            del frame
            if ok: fut.set_result(value)
            else: fut.set_exception(value)
            del fut, value
        os.close(pw); os.close(pr)   # the worker reads the end of its pipe and stops
        if not dead: os.waitpid(pid, 0)

    def finish(self):
        for _ in self.workers: self.todo.put(None)

    def cancel(self):   # the items nobody has started
        keep = 0
        while True:
            try: item = self.todo.get_nowait()
            except queue.Empty: break
            if item is None: keep += 1
            else: item[0].cancel(); item[0].set_running_or_notify_cancel()
        for _ in range(keep): self.todo.put(None)

    def kill(self, sig=signal.SIGTERM):
        for (pid, _, _), t in zip(self.workers, self.threads):
            if t.is_alive():
                try: os.kill(pid, sig)
                except ProcessLookupError: pass


_live = weakref.WeakSet()


def _python_exit():
    for ex in list(_live): ex.shutdown(wait=True)


threading._register_atexit(_python_exit)


def _process_chunk(fn, chunk): return [fn(*args) for args in chunk]


def _chain_from_iterable_of_lists(iterable):
    for element in iterable:
        element.reverse()
        while element: yield element.pop()


class ProcessPoolExecutor(_base.Executor):
    def __init__(self, max_workers=None, mp_context=None, initializer=None, initargs=(), *, max_tasks_per_child=None):
        n = os.process_cpu_count() or 1 if max_workers is None else max_workers
        if n <= 0: raise ValueError('max_workers must be greater than 0')
        if initializer is not None and not callable(initializer): raise TypeError('initializer must be a callable')
        bound = os.environ.get('TUPY_MAX_WORKERS', '')
        self._max_workers = min(n, int(bound)) if bound.isdigit() and int(bound) > 0 else n
        self._init, self._pool, self._closed, self._shutdown_lock = (initializer, initargs), None, False, threading.Lock()
        _live.add(self)

    def submit(self, fn, /, *args, **kwargs):
        with self._shutdown_lock:
            if self._pool and self._pool.broken: raise BrokenProcessPool(self._pool.broken)
            if self._closed: raise RuntimeError('cannot schedule new futures after shutdown')
            if self._pool is None:
                self._pool = _Pool(self._max_workers, *self._init)
                self._end = weakref.finalize(self, self._pool.finish); self._end.atexit = False
            f = _base.Future()
            self._pool.todo.put((f, (fn, args, kwargs)))
            return f
    submit.__doc__ = _base.Executor.submit.__doc__

    def map(self, fn, *iterables, timeout=None, chunksize=1, buffersize=None):
        if chunksize < 1: raise ValueError('chunksize must be >= 1.')
        return _chain_from_iterable_of_lists(super().map(partial(_process_chunk, fn), itertools.batched(zip(*iterables), chunksize), timeout=timeout, buffersize=buffersize))

    def shutdown(self, wait=True, *, cancel_futures=False):
        with self._shutdown_lock:
            first, self._closed, pool = not self._closed, True, self._pool
        if pool is None: return
        if cancel_futures: pool.cancel()
        if first: self._end()   # the finalizer runs once, here or when the executor is collected
        if wait:
            for t in pool.threads: t.join()
    shutdown.__doc__ = _base.Executor.shutdown.__doc__

    def terminate_workers(self):
        """End the workers at once (SIGTERM) and drop what has not started"""
        self._stop(signal.SIGTERM)

    def kill_workers(self):
        self._stop(signal.SIGKILL)

    def _stop(self, sig):
        if self._pool: self._pool.cancel(); self._pool.kill(sig)
        self.shutdown(wait=False, cancel_futures=True)
