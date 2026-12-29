"""multiprocessing.Pool and ThreadPool for Android, in place of the standard library's (the runtime of the on-device port only): the same calls over the forked workers of
concurrent/futures/process.py, since Android has no POSIX semaphores. maxtasksperchild has no effect. Results of imap / imap_unordered are dropped as they are handed over."""
import os, threading
from concurrent import futures as _cf
from functools import partial
from itertools import batched

__all__ = ['Pool', 'ThreadPool']


def _chunk(fn, star, part): return [fn(*x) if star else fn(x) for x in part]


class AsyncResult:
    def __init__(self, futs, finish, callback=None, error_callback=None):
        self._futs, self._finish = futs, finish
        if callback or error_callback:
            def tell():
                try: v = self.get()
                except Exception as e: (error_callback or (lambda _: None))(e)
                else: (callback or (lambda _: None))(v)
            threading.Thread(target=tell, daemon=True).start()
    def ready(self): return all(f.done() for f in self._futs)
    def successful(self):
        if not self.ready(): raise ValueError(f'{self!r} not ready')
        return all(f.exception() is None for f in self._futs)
    def wait(self, timeout=None): _cf.wait(self._futs, timeout)
    def get(self, timeout=None):
        if _cf.wait(self._futs, timeout).not_done:
            from multiprocessing import TimeoutError
            raise TimeoutError
        return self._finish([f.result() for f in self._futs])


class Pool:
    _executor = staticmethod(_cf.ProcessPoolExecutor)

    def __init__(self, processes=None, initializer=None, initargs=(), maxtasksperchild=None, context=None):
        self._processes = processes or os.process_cpu_count() or 1
        if self._processes < 1: raise ValueError('Number of processes must be at least 1')
        self._ex = self._executor(self._processes, initializer=initializer, initargs=initargs)

    def _many(self, fn, it, chunksize, star, callback=None, error_callback=None):
        it = list(it)
        if chunksize is None: chunksize = max(1, -(-len(it) // (self._processes * 4)))
        futs = [self._ex.submit(_chunk, fn, star, part) for part in batched(it, chunksize)]
        return AsyncResult(futs, lambda parts: [x for p in parts for x in p], callback, error_callback)

    def apply_async(self, func, args=(), kwds={}, callback=None, error_callback=None):
        return AsyncResult([self._ex.submit(partial(func, *args, **kwds))], lambda r: r[0], callback, error_callback)
    def map_async(self, func, iterable, chunksize=None, callback=None, error_callback=None): return self._many(func, iterable, chunksize, False, callback, error_callback)
    def starmap_async(self, func, iterable, chunksize=None, callback=None, error_callback=None): return self._many(func, iterable, chunksize, True, callback, error_callback)
    def apply(self, func, args=(), kwds={}): return self.apply_async(func, args, kwds).get()
    def map(self, func, iterable, chunksize=None): return self.map_async(func, iterable, chunksize).get()
    def starmap(self, func, iterable, chunksize=None): return self.starmap_async(func, iterable, chunksize).get()

    def imap(self, func, iterable, chunksize=1):
        futs = [self._ex.submit(_chunk, func, False, part) for part in batched(iterable, chunksize)]; futs.reverse()
        def results():
            while futs: yield from futs.pop().result()
        return results()

    def imap_unordered(self, func, iterable, chunksize=1):
        futs = [self._ex.submit(_chunk, func, False, part) for part in batched(iterable, chunksize)]
        def results():
            left = set(futs); futs.clear()
            while left:
                done, left = _cf.wait(left, return_when=_cf.FIRST_COMPLETED)
                while done: yield from done.pop().result()
        return results()

    def close(self): self._ex.shutdown(wait=False)
    def terminate(self):
        if hasattr(self._ex, 'terminate_workers'): self._ex.terminate_workers()
        else: self._ex.shutdown(wait=False, cancel_futures=True)
    def join(self): self._ex.shutdown(wait=True)
    def __enter__(self): return self
    def __exit__(self, *exc): self.terminate(); self.join()


class ThreadPool(Pool):
    _executor = staticmethod(_cf.ThreadPoolExecutor)
    def __init__(self, processes=None, initializer=None, initargs=()): super().__init__(processes, initializer, initargs)
