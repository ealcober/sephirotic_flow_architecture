"""Fuera de POSIX se saltan los tests que construyen el sandbox o usan `resource` (plan 01, P27)."""
from __future__ import annotations

import inspect
import os
from collections.abc import Callable

import pytest

_POSIX_ONLY = ("SubprocessPythonSandbox(", "import resource")


def needs_posix(source: str) -> bool:
    """Verdadera si el fuente construye el sandbox o importa `resource`: solo funcionan en POSIX."""
    return any(marker in source for marker in _POSIX_ONLY)


def function_needs_posix(function: Callable[..., object]) -> bool:
    """`needs_posix` sobre el fuente del test y el de las funciones de su modulo que llama."""
    source = inspect.getsource(function)
    module = inspect.getmodule(function)
    helpers = [
        obj
        for name, obj in vars(module).items()
        if inspect.isfunction(obj) and obj is not function and obj.__module__ == module.__name__ and f"{name}(" in source
    ] if module is not None else []
    return needs_posix(source + "".join(inspect.getsource(helper) for helper in helpers))


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    if os.name == "posix":
        return
    skip = pytest.mark.skip(reason="requiere POSIX: el sandbox acota con RLIMIT (modulo resource)")
    for item in items:
        function = getattr(item, "function", None)
        if function is not None and function_needs_posix(function):
            item.add_marker(skip)
