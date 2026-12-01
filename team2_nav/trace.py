"""Sprint 0 working agreement, written as code.

Every navigation function declares the function block it implements (F1 to F6),
the requirement IDs it satisfies, the interface it touches, and the sprint that
added or changed it. Tests and the simulation read this record, so traceability
is carried by the code itself instead of a separate spreadsheet.
"""
import functools
import sys

BLOCKS = {}       # qualified function name -> traceability record
_running = []     # blocks executing right now, innermost last
_listener = None  # where events go (the simulation recorder, or nothing)


def block(function, *, reqs="", part="", iface="", added, improved=None):
    """Tag a function with its place in the architecture and its sprint history."""
    def decorate(fn):
        name = fn.__qualname__
        BLOCKS[name] = {
            "function": function, "reqs": reqs.split(), "part": part,
            "iface": iface.split(), "added": added, "improved": improved or {},
            "fn": fn,
        }

        @functools.wraps(fn)
        def run(*args, **kwargs):
            _running.append(name)
            try:
                return fn(*args, **kwargs)
            finally:
                _running.pop()
        return run
    return decorate


def emit(kind, text, **data):
    """Report that something worth showing happened, and on which line of which block."""
    if not _listener:
        return
    name = _running[-1] if _running else None
    line = None
    if name:
        code = BLOCKS[name]["fn"].__code__
        frame = sys._getframe(1)
        while frame and frame.f_code is not code:   # helpers report their caller's line
            frame = frame.f_back
        line = frame.f_lineno if frame else None
    _listener(kind=kind, text=text, data=data, block=name, line=line)


def listen(listener):
    global _listener
    _listener = listener
