"""Build-first, offline-only regression runner for ChatBridge.

Examples:
    python native/ChatBridgeReturn/run_tests.py
    python native/ChatBridgeReturn/run_tests.py --suite cache compose --no-build
    python native/ChatBridgeReturn/run_tests.py --report build/offline-report.json
"""
from pathlib import Path
from datetime import datetime, timezone
import argparse
import json
import math
import os
import shutil
import signal
import subprocess
import sys
import time
import uuid

import build_package

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SUITES = {
    'lua51': 'test_lua51_preflight.py',
    'runner': 'test_runner.py',
    'cache': 'test_cache.py',
    'diagnostics': 'test_diagnostics.py',
    'core': 'test_core.py',
    'draft': 'test_draft.py',
    'compose': 'test_compose.py',
    'display': 'test_display.py',
    'icons': 'test_item_icons.py',
    'feed': 'test_data_feed.py',
    'resize': 'test_resize.py',
    'provider': 'test_provider.py',
    'capture': 'test_capture.py',
    'reader': 'test_reader.py',
    'return': 'test_return.py',
    'package': 'test_package.py',
    'ui': 'test_ui.py',
}


def positive_seconds(value):
    try:
        seconds = float(value)
    except (ValueError, TypeError):
        raise argparse.ArgumentTypeError('timeout must be a positive finite number')
    if not math.isfinite(seconds) or seconds <= 0:
        raise argparse.ArgumentTypeError('timeout must be a positive finite number')
    return seconds


def select_suites(requested=None):
    if not requested:
        return list(SUITES)
    selected = []
    for name in requested:
        if name not in SUITES:
            raise ValueError('unknown suite: ' + name)
        if name not in selected:
            selected.append(name)
    return selected


def child_environment():
    environment = os.environ.copy()
    # Every fixture uses assertions. Never allow inherited optimization to
    # turn its invariants into no-ops, including runners launched by an IDE.
    environment.pop('PYTHONOPTIMIZE', None)
    environment['PYTHONUTF8'] = '1'
    environment['PYTHONIOENCODING'] = 'utf-8'
    return environment


def stop_process_tree(process):
    """Kill compiler/Lua grandchildren too, not just their Python wrapper."""
    if os.name == 'nt':
        try:
            subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                           capture_output=True, timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            pass
        if process.poll() is None:
            process.kill()
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def run_command(name, command, timeout, cwd):
    started = time.monotonic()
    result = {'name': name, 'status': 'failed', 'exit_code': None,
              'seconds': 0, 'stdout': '', 'stderr': ''}
    try:
        options = {'cwd': str(cwd), 'env': child_environment(),
                   'stdout': subprocess.PIPE, 'stderr': subprocess.PIPE,
                   'text': True, 'encoding': 'utf-8', 'errors': 'replace'}
        if os.name != 'nt':
            options['start_new_session'] = True
        process = subprocess.Popen(command, **options)
        try:
            result['stdout'], result['stderr'] = process.communicate(timeout=timeout)
            result['exit_code'] = process.returncode
            result['status'] = 'passed' if process.returncode == 0 else 'failed'
        except subprocess.TimeoutExpired:
            stop_process_tree(process)
            result['stdout'], result['stderr'] = process.communicate(timeout=10)
            result['exit_code'] = process.returncode
            result['status'] = 'timed_out'
            result['stderr'] += '\nExceeded timeout of %gs.\n' % timeout
    except (OSError, subprocess.TimeoutExpired) as error:
        result['stderr'] += type(error).__name__ + ': ' + str(error)
    result['seconds'] = round(time.monotonic() - started, 3)
    return result


def run_pipeline(suites=None, timeout=120, build_timeout=180, no_build=False,
                 fail_fast=False, execute=run_command,
                 verify=build_package.verify_build_manifest):
    if sys.flags.optimize:
        raise RuntimeError('Assertions are disabled; remove -O/PYTHONOPTIMIZE.')
    timeout, build_timeout = positive_seconds(timeout), positive_seconds(build_timeout)
    selected = select_suites(suites)
    started = time.monotonic()
    report = {'schema': 1, 'version': build_package.VERSION,
              'generated_at_utc': datetime.now(timezone.utc).isoformat(),
              'suites': selected, 'no_build': no_build, 'steps': []}
    steps = report['steps']
    if not no_build:
        steps.append(execute('build', [sys.executable, '-u', str(HERE / 'build_package.py')],
                             build_timeout, ROOT))
    if no_build or steps[-1]['status'] == 'passed':
        verification_started = time.monotonic()
        try:
            verify()
            steps.append({'name': 'freshness', 'status': 'passed', 'exit_code': 0,
                          'seconds': round(time.monotonic() - verification_started, 3),
                          'stdout': 'Verified public input and EXE/ZIP SHA256 fingerprints.\n',
                          'stderr': ''})
        except (RuntimeError, OSError, ValueError) as error:
            steps.append({'name': 'freshness', 'status': 'failed', 'exit_code': 1,
                          'seconds': round(time.monotonic() - verification_started, 3),
                          'stdout': '', 'stderr': str(error)})
        if steps[-1]['status'] == 'passed':
            for name in selected:
                steps.append(execute(name, [sys.executable, '-u', str(HERE / SUITES[name])],
                                     timeout, ROOT))
                if steps[-1]['status'] != 'passed' and fail_fast:
                    break
    report['status'] = 'passed' if all(step['status'] == 'passed' for step in steps) else 'failed'
    report['seconds'] = round(time.monotonic() - started, 3)
    report['completed_suites'] = [step['name'] for step in steps if step['name'] in selected]
    report['not_run_suites'] = [name for name in selected if name not in report['completed_suites']]
    return report


def write_report(path, report):
    path = Path(path).expanduser().resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        # Preserve the user's previous report before an atomic replacement.
        shutil.copy2(path, path.with_name(path.name + '.' + uuid.uuid4().hex + '.previous'))
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.new')
    try:
        temporary.write_text(json.dumps(report, ensure_ascii=True, indent=2) + '\n',
                             encoding='utf-8')
        temporary.replace(path)
    finally:
        if temporary.exists():
            temporary.unlink()
    return path


def main(argv=None):
    if sys.flags.optimize:
        print('ERROR: Assertions are disabled; remove -O/PYTHONOPTIMIZE.', file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--suite', nargs='+', choices=list(SUITES),
                        help='run only these named suites, in the specified order')
    parser.add_argument('--no-build', action='store_true',
                        help='reuse only artifacts matching a successful SHA256 build manifest')
    parser.add_argument('--timeout', type=positive_seconds, default=120,
                        help='timeout in seconds for each test (default: 120)')
    parser.add_argument('--build-timeout', type=positive_seconds, default=180,
                        help='timeout in seconds for the build (default: 180)')
    parser.add_argument('--fail-fast', action='store_true', help='stop on the first failed test')
    parser.add_argument('--report', type=Path, help='write a JSON result to this file')
    parser.add_argument('--list', action='store_true', help='list suites without building or running')
    options = parser.parse_args(argv)
    if options.list:
        for name, filename in SUITES.items():
            print(name + ': ' + filename)
        return 0
    report = run_pipeline(options.suite, options.timeout, options.build_timeout,
                          options.no_build, options.fail_fast)
    for step in report['steps']:
        print('\n=== %s: %s (%.3fs, exit=%s) ===' %
              (step['name'], step['status'], step['seconds'], step['exit_code']))
        if step['stdout']:
            print(step['stdout'].rstrip())
        if step['stderr']:
            print(step['stderr'].rstrip(), file=sys.stderr)
    if options.report:
        try:
            print('Report: ' + str(write_report(options.report, report)))
        except OSError as error:
            print('ERROR: Cannot write report: ' + str(error), file=sys.stderr)
            return 1
    print('\n%s: %d/%d suites completed in %.3fs. Offline fixtures do not prove live-game behavior.' %
          (report['status'].upper(), len(report['completed_suites']), len(report['suites']), report['seconds']))
    return 0 if report['status'] == 'passed' else 1


if __name__ == '__main__':
    sys.exit(main())
