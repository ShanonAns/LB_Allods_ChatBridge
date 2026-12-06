"""Compile addon sources with reference Lua 5.1; never execute addon code.

Build dependency (also available as Windows wheels):
    python -m pip install lupa==2.8

Use the explicit lupa.lua51 extension. Lupa's default runtime and the historical
LuaJIT fixture runner do not enforce the game's 200-active-local limit. A real
200/201-local compilation probe verifies this contract on every preflight.
"""
from pathlib import Path
import argparse
import importlib
import sys

LUPA_REQUIREMENT = 'lupa==2.8'


class Lua51PreflightError(RuntimeError):
    """The game-compatible compiler is unavailable or a script cannot compile."""


def _error_text(error):
    value = error.args[0] if error.args else str(error)
    return value.decode('utf-8', errors='replace') if isinstance(value, bytes) else str(value)


def _local_probe(count):
    return ('local ' + ','.join('probe' + str(index) for index in range(count))).encode('ascii')


def new_runtime():
    """Require PUC Lua 5.1 plus the game's actual compiler-local boundary."""
    try:
        module = importlib.import_module('lupa.lua51')
        runtime = module.LuaRuntime(encoding=None)
    except (ImportError, OSError) as error:
        raise Lua51PreflightError(
            'Reference Lua 5.1 compiler unavailable. Install the build dependency with: '
            + '"' + sys.executable + '" -m pip install ' + LUPA_REQUIREMENT
            + '. LuaJIT cannot replace this preflight.') from error
    if runtime.lua_version != (5, 1) or runtime.eval(b'_VERSION') != b'Lua 5.1' or runtime.eval(b'jit') is not None:
        raise Lua51PreflightError('Preflight requires reference Lua 5.1, without LuaJIT or later Lua versions.')
    try:
        runtime.compile(_local_probe(200), name=b'@Lua51Boundary200.lua')
    except module.LuaSyntaxError as error:
        raise Lua51PreflightError('Lua 5.1 compiler rejected the 200-local boundary: ' + _error_text(error)) from error
    try:
        runtime.compile(_local_probe(201), name=b'@Lua51Boundary201.lua')
    except module.LuaSyntaxError as error:
        if 'more than 200 local variables' not in _error_text(error):
            raise Lua51PreflightError('Lua 5.1 compiler failed its 201-local boundary probe: ' + _error_text(error)) from error
    else:
        raise Lua51PreflightError('Compiler accepts 201 active locals; it cannot validate the game Lua 5.1 limit.')
    return runtime, module.LuaSyntaxError


def compile_lua51(paths):
    """Compile all supplied files in memory; no resulting Lua function is called."""
    runtime, syntax_error = new_runtime()
    compiled = []
    for path in paths:
        path = Path(path)
        try:
            source = path.read_bytes()
        except OSError as error:
            raise Lua51PreflightError('Cannot read generated Lua source: ' + str(path)) from error
        try:
            runtime.compile(source, name=('@' + path.name).encode('utf-8'))
        except syntax_error as error:
            raise Lua51PreflightError('Lua 5.1 preflight failed: ' + _error_text(error)) from error
        compiled.append(path.name)
    return tuple(compiled)


def main(arguments=None):
    parser = argparse.ArgumentParser(description='Compile-only reference Lua 5.1 validation.')
    parser.add_argument('sources', nargs='+', type=Path)
    args = parser.parse_args(arguments)
    try:
        compiled = compile_lua51(args.sources)
    except Lua51PreflightError as error:
        print(str(error), file=sys.stderr)
        return 1
    print('PASS: reference Lua 5.1 compiled ' + ', '.join(compiled) + '; addon sources were not executed.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
