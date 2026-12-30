"""Select the native frame matcher or the OpenCV comparison path."""

from functools import lru_cache
import os


TEMPLATE_MATCHER_ENV = "ROK_TEMPLATE_MATCHER"


def native_frame_matcher():
    return _frame_matcher(os.environ.get(TEMPLATE_MATCHER_ENV, "auto"))


@lru_cache(maxsize=3)
def _frame_matcher(backend):
    if backend == "opencv":
        return None
    if backend not in {"rust", "auto"}:
        raise ValueError(f"Invalid {TEMPLATE_MATCHER_ENV} {backend!r}. Use rust, opencv, or auto.")
    try:
        from _rok_vision._rok_vision import FrameMatcher
    except ImportError as exc:
        if backend == "rust":
            raise RuntimeError("The Rust template matcher requires the current native vision wheel") from exc
        return None
    return FrameMatcher
