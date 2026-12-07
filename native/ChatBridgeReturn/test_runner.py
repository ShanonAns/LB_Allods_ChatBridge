"""Isolated regression tests for the offline runner and content freshness gate."""
from pathlib import Path
from contextlib import redirect_stdout, redirect_stderr
import argparse
import io
import json
import os
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

import build_package
import run_tests


class FreshnessTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='cb-runner-freshness-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.source = self.root / 'public' / 'source.cs'
        self.source.parent.mkdir()
        self.source.write_bytes(b'PUBLIC SYNTHETIC SOURCE')
        self.outputs = [self.root / 'release.exe', self.root / 'test.exe', self.root / 'release.zip']
        for index, path in enumerate(self.outputs):
            path.write_bytes(('INERT ARTIFACT %d' % index).encode('ascii'))
        self.dependencies = [self.source]
        self.manifest = self.root / 'build-manifest.json'
        self.state = build_package.build_manifest_state(self.dependencies, self.outputs,
                                                        self.root, 'fixture')
        self.manifest.write_text(json.dumps(self.state), encoding='utf-8')

    def verify(self, dependencies=None):
        return build_package.verify_build_manifest(self.manifest,
                    self.dependencies if dependencies is None else dependencies,
                    self.outputs, self.root, 'fixture')

    def mutate_without_mtime(self, path):
        previous = path.stat()
        path.write_bytes(path.read_bytes() + b' CHANGED')
        os.utime(path, ns=(previous.st_atime_ns, previous.st_mtime_ns))

    def test_valid_manifest_has_only_relative_names_sizes_and_hashes(self):
        self.assertEqual(self.verify(), self.state)
        serialized = json.dumps(self.state)
        self.assertNotIn(str(self.root), serialized)
        self.assertNotIn('PUBLIC SYNTHETIC SOURCE', serialized)
        self.assertEqual(set(self.state), {'schema', 'version', 'inputs', 'outputs'})
        for name, fingerprint in self.state['inputs'].items():
            self.assertFalse(Path(name).is_absolute())
            self.assertEqual(set(fingerprint), {'bytes', 'sha256'})
            self.assertEqual(len(fingerprint['sha256']), 64)

    def test_same_mtime_source_change_is_stale(self):
        self.mutate_without_mtime(self.source)
        with self.assertRaisesRegex(RuntimeError, 'missing or stale'):
            self.verify()

    def test_each_same_mtime_artifact_change_is_stale(self):
        for path in self.outputs:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                self.mutate_without_mtime(path)
                with self.assertRaises(RuntimeError):
                    self.verify()
                path.write_bytes(original)

    def test_changed_mtime_identical_bytes_remain_fresh(self):
        previous = self.source.stat()
        os.utime(self.source, ns=(previous.st_atime_ns, previous.st_mtime_ns + 1000000000))
        self.assertEqual(self.verify(), self.state)

    def test_missing_manifest_and_missing_artifact_fail_closed(self):
        self.manifest.unlink()
        with self.assertRaises(RuntimeError):
            self.verify()
        self.manifest.write_text(json.dumps(self.state), encoding='utf-8')
        self.outputs[0].unlink()
        with self.assertRaises(RuntimeError):
            self.verify()

    def test_bad_json_schema_and_version_fail_closed(self):
        for value in ('not json', '{}', '[]', json.dumps(dict(self.state, schema=99)),
                      json.dumps(dict(self.state, version='different'))):
            with self.subTest(value=value):
                self.manifest.write_text(value, encoding='utf-8')
                with self.assertRaises(RuntimeError):
                    self.verify()

    def test_added_input_is_stale(self):
        added = self.root / 'new.cs'
        added.write_bytes(b'PUBLIC NEW DEPENDENCY')
        with self.assertRaises(RuntimeError):
            self.verify([self.source, added])

    def test_input_outside_root_is_rejected(self):
        with tempfile.TemporaryDirectory(prefix='cb-runner-outside-') as directory:
            outside = Path(directory) / 'outside.cs'
            outside.write_bytes(b'OUTSIDE FIXTURE')
            with self.assertRaises(RuntimeError):
                self.verify([outside])

    def test_mid_build_source_change_never_records_success(self):
        self.mutate_without_mtime(self.source)
        with mock.patch.object(build_package, 'build_manifest_state', return_value=
                               build_package.build_manifest_state(self.dependencies, self.outputs,
                                                                  self.root, 'fixture')):
            with mock.patch.object(build_package, 'atomic_write') as writer:
                with self.assertRaisesRegex(RuntimeError, 'changed during compilation'):
                    build_package.record_successful_build(self.state['inputs'])
                writer.assert_not_called()


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.outcomes = {}

    def execute(self, name, command, timeout, cwd):
        self.calls.append((name, command, timeout, cwd))
        status = self.outcomes.get(name, 'passed')
        return {'name': name, 'status': status, 'exit_code': 0 if status == 'passed' else 1,
                'seconds': 0.001, 'stdout': 'SYNTHETIC OUTPUT', 'stderr': ''}

    def pipeline(self, suites=None, **options):
        options.setdefault('verify', lambda: self.calls.append(('verify',)))
        return run_tests.run_pipeline(suites, execute=self.execute, **options)

    def test_default_has_all_explicit_suites(self):
        self.assertEqual(run_tests.select_suites(), list(run_tests.SUITES))
        self.assertEqual(len(run_tests.SUITES), 17)
        self.assertEqual(run_tests.SUITES['lua51'], 'test_lua51_preflight.py')
        self.assertEqual(run_tests.SUITES['core'], 'test_core.py')
        self.assertEqual(run_tests.SUITES['ui'], 'test_ui.py')
        self.assertEqual(run_tests.SUITES['diagnostics'], 'test_diagnostics.py')
        self.assertEqual(run_tests.SUITES['cache'], 'test_cache.py')
        self.assertEqual(run_tests.SUITES['icons'], 'test_item_icons.py')
        self.assertEqual(run_tests.SUITES['feed'], 'test_data_feed.py')
        self.assertEqual(run_tests.SUITES['provider'], 'test_provider.py')

    def test_selection_order_dedupe_and_unknown_rejection(self):
        self.assertEqual(run_tests.select_suites(['compose', 'draft', 'compose']), ['compose', 'draft'])
        with self.assertRaises(ValueError):
            run_tests.select_suites(['unknown'])

    def test_build_then_verify_then_selected_tests(self):
        report = self.pipeline(['compose', 'draft'], timeout=7, build_timeout=11)
        self.assertEqual([call[0] for call in self.calls], ['build', 'verify', 'compose', 'draft'])
        self.assertEqual(self.calls[0][2], 11)
        self.assertEqual(self.calls[2][2], 7)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report['completed_suites'], ['compose', 'draft'])

    def test_no_build_still_verifies_fingerprints(self):
        report = self.pipeline(['runner'], no_build=True)
        self.assertEqual([call[0] for call in self.calls], ['verify', 'runner'])
        self.assertEqual(report['status'], 'passed')

    def test_stale_no_build_never_runs_tests(self):
        def stale():
            raise RuntimeError('SYNTHETIC STALE BUILD')
        report = self.pipeline(['compose'], no_build=True, verify=stale)
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['not_run_suites'], ['compose'])
        self.assertEqual(self.calls, [])

    def test_build_failure_never_runs_verification_or_tests(self):
        self.outcomes['build'] = 'failed'
        report = self.pipeline(['draft'])
        self.assertEqual([call[0] for call in self.calls], ['build'])
        self.assertEqual(report['status'], 'failed')
        self.assertEqual(report['not_run_suites'], ['draft'])

    def test_test_failure_collects_remaining_results(self):
        self.outcomes['draft'] = 'failed'
        report = self.pipeline(['draft', 'compose'], no_build=True)
        self.assertEqual(report['completed_suites'], ['draft', 'compose'])
        self.assertEqual(report['status'], 'failed')

    def test_fail_fast_stops_on_failure_or_timeout(self):
        for status in ('failed', 'timed_out'):
            self.calls = []
            self.outcomes['draft'] = status
            report = self.pipeline(['draft', 'compose'], no_build=True, fail_fast=True)
            self.assertEqual(report['completed_suites'], ['draft'])
            self.assertEqual(report['not_run_suites'], ['compose'])
            self.assertEqual(report['status'], 'failed')

    def test_invalid_timeouts_are_rejected(self):
        for value in ('0', '-1', 'nan', 'inf', 'not-a-number'):
            with self.subTest(value=value):
                with self.assertRaises(argparse.ArgumentTypeError):
                    run_tests.positive_seconds(value)


class ExecutionTests(unittest.TestCase):
    def test_exit_failure_and_unicode_output(self):
        with tempfile.TemporaryDirectory(prefix='cb-runner-child-') as cwd:
            result = run_tests.run_command('synthetic', [sys.executable, '-c',
                         "import sys; print('离线测试'); sys.exit(7)"], 10, cwd)
        self.assertEqual(result['exit_code'], 7)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('离线测试', result['stdout'])

    def test_timeout_is_failure_and_preserves_partial_output(self):
        with tempfile.TemporaryDirectory(prefix='cb-runner-timeout-') as cwd:
            result = run_tests.run_command('synthetic', [sys.executable, '-c',
                         "import time; print('STARTED', flush=True); time.sleep(30)"], 0.2, cwd)
        self.assertEqual(result['status'], 'timed_out')
        self.assertIn('STARTED', result['stdout'])
        self.assertIn('Exceeded timeout', result['stderr'])
        self.assertLess(result['seconds'], 15)

    def test_missing_executable_is_failure(self):
        with tempfile.TemporaryDirectory(prefix='cb-runner-missing-') as cwd:
            result = run_tests.run_command('synthetic', [str(Path(cwd) / 'missing.exe')], 1, cwd)
        self.assertEqual(result['status'], 'failed')
        self.assertIsNone(result['exit_code'])

    def test_child_assertions_survive_inherited_optimizer(self):
        with mock.patch.dict(os.environ, {'PYTHONOPTIMIZE': '2'}):
            with tempfile.TemporaryDirectory(prefix='cb-runner-assert-') as cwd:
                result = run_tests.run_command('synthetic', [sys.executable, '-c',
                                             "assert False, 'ASSERTIONS_ACTIVE'"], 10, cwd)
        self.assertEqual(result['status'], 'failed')
        self.assertIn('ASSERTIONS_ACTIVE', result['stderr'])

    def test_report_is_json_atomic_and_previous_report_is_preserved(self):
        with tempfile.TemporaryDirectory(prefix='cb-runner-report-') as directory:
            path = Path(directory) / 'nested' / 'report.json'
            report = {'schema': 1, 'status': 'failed', 'steps': []}
            run_tests.write_report(path, report)
            self.assertEqual(json.loads(path.read_text('utf-8')), report)
            previous = path.read_bytes()
            run_tests.write_report(path, dict(report, status='passed'))
            backups = list(path.parent.glob('report.json.*.previous'))
            self.assertEqual(len(backups), 1)
            self.assertEqual(backups[0].read_bytes(), previous)
            self.assertEqual(list(path.parent.glob('*.new')), [])

    def test_cli_failure_returns_nonzero_and_writes_report(self):
        report = {'schema': 1, 'status': 'failed', 'suites': ['draft'],
                  'completed_suites': [], 'steps': [], 'seconds': 0.01}
        with tempfile.TemporaryDirectory(prefix='cb-runner-cli-') as directory:
            path = Path(directory) / 'report.json'
            with mock.patch.object(run_tests, 'run_pipeline', return_value=report) as pipeline:
                with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    code = run_tests.main(['--suite', 'draft', '--no-build', '--report', str(path)])
                self.assertEqual(code, 1)
                self.assertEqual(json.loads(path.read_text('utf-8'))['status'], 'failed')
                self.assertEqual(pipeline.call_args.args[0], ['draft'])

    def test_optimized_runner_rejects_all_work(self):
        with mock.patch.object(run_tests.sys, 'flags', SimpleNamespace(optimize=1)):
            with redirect_stderr(io.StringIO()):
                self.assertEqual(run_tests.main([]), 2)
            with self.assertRaisesRegex(RuntimeError, 'Assertions are disabled'):
                run_tests.run_pipeline(['runner'], execute=lambda *args: self.fail('executed'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
