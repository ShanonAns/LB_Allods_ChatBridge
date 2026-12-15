"""Regression checks for the actual game Lua 5.1 build gate; no EXE is built."""
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
import subprocess
import tempfile
import unittest
from unittest import mock

import build_package
import lua51_preflight


class Lua51PreflightTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='cb-lua51-preflight-')
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)

    def source(self, name, text):
        path = self.root / name
        path.write_text(text, encoding='ascii')
        return path

    def locals_source(self, count):
        return 'local ' + ','.join('value' + str(index) for index in range(count)) + '\n'

    def addon(self, directory, broken=None):
        directory.mkdir(parents=True)
        for name in ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua', 'FeedInitial.lua', 'Feed.lua'):
            # A successful preflight must compile this without executing it.
            text = self.locals_source(201) if name == broken else 'error("COMPILE_ONLY_DO_NOT_EXECUTE")\n'
            (directory / name).write_text(text, encoding='ascii')
        return directory

    def test_real_reference_51_accepts_200_active_locals(self):
        path = self.source('Boundary200.lua', self.locals_source(200))
        self.assertEqual(lua51_preflight.compile_lua51([path]), ('Boundary200.lua',))

    def test_real_reference_51_rejects_201_active_locals(self):
        path = self.source('Boundary201.lua', self.locals_source(201))
        with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError,
                                    r'Boundary201\.lua:\d+: main function has more than 200 local variables'):
            lua51_preflight.compile_lua51([path])

    def test_compile_only_never_executes_the_addon(self):
        addon = self.addon(self.root / 'compile-only')
        self.assertEqual(build_package.preflight_addon_lua(addon),
                         ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua'))

    def test_later_lua_syntax_is_not_accepted(self):
        path = self.source('LaterLua.lua', 'goto done\n::done::\n')
        with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError, 'LaterLua.lua'):
            lua51_preflight.compile_lua51([path])

    def test_each_generated_script_is_checked(self):
        for name in ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua', 'FeedInitial.lua', 'Feed.lua'):
            with self.subTest(script=name):
                addon = self.addon(self.root / name, broken=name)
                with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError,
                                            name.replace('.', r'\.') + r':\d+: main function has more than 200 local variables'):
                    build_package.preflight_addon_lua(addon)

    def test_missing_dependency_fails_closed_with_reproducible_install(self):
        with mock.patch.object(lua51_preflight.importlib, 'import_module',
                               side_effect=ModuleNotFoundError('fixture missing dependency')):
            with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError, 'pip install lupa==2.8'):
                lua51_preflight.new_runtime()

    def test_luajit_is_rejected_even_if_it_claims_lua_51(self):
        runtime = SimpleNamespace(lua_version=(5, 1),
                                  eval=lambda name: b'Lua 5.1' if name == b'_VERSION' else object())
        module = SimpleNamespace(LuaRuntime=lambda **kwargs: runtime)
        with mock.patch.object(lua51_preflight.importlib, 'import_module', return_value=module):
            with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError, 'without LuaJIT'):
                lua51_preflight.new_runtime()

    def test_compiler_with_relaxed_local_limit_is_rejected(self):
        runtime = SimpleNamespace(lua_version=(5, 1),
                                  eval=lambda name: b'Lua 5.1' if name == b'_VERSION' else None,
                                  compile=lambda *args, **kwargs: object())
        module = SimpleNamespace(LuaRuntime=lambda **kwargs: runtime, LuaSyntaxError=SyntaxError)
        with mock.patch.object(lua51_preflight.importlib, 'import_module', return_value=module):
            with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError, 'accepts 201 active locals'):
                lua51_preflight.new_runtime()

    def test_201_local_regression_blocks_packaging_before_any_csharp_compile(self):
        package = self.root / 'release'
        package.mkdir()
        output = package / build_package.EXE_NAME
        output.write_bytes(b'PREVIOUS EXE MUST SURVIVE')
        share = self.root / 'release.zip'
        share.write_bytes(b'PREVIOUS ZIP MUST SURVIVE')
        with mock.patch.multiple(build_package, PACKAGE=package, SHARE=share,
                                 ADDON=self.root / 'installed-output'), \
             mock.patch.object(build_package, 'build_dependencies', return_value=[]), \
             mock.patch.object(build_package, 'compiler', return_value=Path('never-compiled.exe')), \
             mock.patch.object(build_package, 'generate_addon',
                               side_effect=lambda directory: self.addon(directory, broken='Bridge.lua')), \
             mock.patch.object(build_package, 'make_icon') as artwork, \
             mock.patch.object(build_package.subprocess, 'run') as compile_process, \
             mock.patch.object(build_package, 'record_successful_build') as manifest:
            with self.assertRaisesRegex(lua51_preflight.Lua51PreflightError, 'more than 200 local variables'):
                build_package.main()
        artwork.assert_not_called()
        compile_process.assert_not_called()
        manifest.assert_not_called()
        self.assertEqual(output.read_bytes(), b'PREVIOUS EXE MUST SURVIVE')
        self.assertEqual(share.read_bytes(), b'PREVIOUS ZIP MUST SURVIVE')
        self.assertFalse((self.root / 'installed-output').exists())

    def assert_staging_failure_preserves_release(self, failure):
        package = self.root / 'release'
        here = self.root / 'source'
        addon = self.root / 'installed-output'
        package.mkdir(); here.mkdir(); addon.mkdir()
        share = self.root / 'release.zip'
        manifest_path = package / 'build-manifest.json'
        originals = {
            package / build_package.EXE_NAME: b'PREVIOUS EXE MUST SURVIVE',
            here / 'ChatBridgeReturn.TestHost.exe': b'PREVIOUS TEST HOST MUST SURVIVE',
            addon / 'Bridge.lua': b'PREVIOUS ADDON MUST SURVIVE',
            share: b'PREVIOUS ZIP MUST SURVIVE',
            manifest_path: b'PREVIOUS SUCCESS MANIFEST MUST SURVIVE',
        }
        for path, content in originals.items():
            path.write_bytes(content)
        compilations = []
        def compile_fixture(command, **options):
            # Run main's real response-file, staging and publishing paths. Only
            # substitute the external CSC with inert bytes and an injected exit.
            response = Path(command[1][1:])
            arguments = [line.strip('"') for line in response.read_text(encoding='utf-8-sig').splitlines()]
            target = next(arg.split(':', 1)[1] for arg in arguments if arg.startswith('/target:'))
            destination = Path(next(arg[5:] for arg in arguments if arg.startswith('/out:')))
            compilations.append(target)
            if failure == 'compiler' and len(compilations) == 2:
                raise subprocess.CalledProcessError(1, command, stderr='INJECTED SECOND CSC FAILURE')
            destination.write_bytes(('INERT STAGED ' + target).encode('ascii'))
            return subprocess.CompletedProcess(command, 0)
        def artwork_fixture(icon):
            icon.write_bytes(b'INERT ICON')
            artwork = icon.with_name('Brand.png')
            artwork.write_bytes(b'INERT ARTWORK')
            return artwork
        with ExitStack() as stack:
            stack.enter_context(mock.patch.multiple(build_package, PACKAGE=package, SHARE=share,
                ADDON=addon, HERE=here, BUILD_MANIFEST=manifest_path, BACKUP=self.root / 'backups'))
            stack.enter_context(mock.patch.object(build_package, 'build_dependencies', return_value=[]))
            stack.enter_context(mock.patch.object(build_package, 'compiler', return_value=Path('fixture-csc.exe')))
            stack.enter_context(mock.patch.object(build_package, 'generate_addon', side_effect=self.addon))
            stack.enter_context(mock.patch.object(build_package, 'make_icon', side_effect=artwork_fixture))
            stack.enter_context(mock.patch.object(build_package.subprocess, 'run', side_effect=compile_fixture))
            manifest = stack.enter_context(mock.patch.object(build_package, 'record_successful_build'))
            if failure == 'archive':
                archive_write = stack.enter_context(mock.patch.object(build_package.zipfile.ZipFile, 'write',
                    side_effect=OSError('INJECTED ZIP WRITE FAILURE')))
                with self.assertRaisesRegex(OSError, 'INJECTED ZIP WRITE FAILURE'):
                    build_package.main()
                archive_write.assert_called_once()
            else:
                with self.assertRaisesRegex(subprocess.CalledProcessError, 'returned non-zero exit status 1'):
                    build_package.main()
        self.assertEqual(compilations, ['winexe', 'exe'])
        manifest.assert_not_called()
        for path, content in originals.items():
            with self.subTest(artifact=path.name):
                self.assertEqual(path.read_bytes(), content)
        self.assertEqual({path.name for path in addon.iterdir()}, {'Bridge.lua'})

    def test_second_csharp_compile_failure_preserves_previous_release(self):
        self.assert_staging_failure_preserves_release('compiler')

    def test_zip_write_failure_preserves_previous_release(self):
        self.assert_staging_failure_preserves_release('archive')

    def test_current_generated_addon_passes_reference_lua_51(self):
        addon = build_package.generate_addon(self.root / 'generated')
        self.assertEqual(build_package.preflight_addon_lua(addon),
                         ('Initial.lua', 'ChatConversations.lua', 'ChatCapture.lua', 'Bridge.lua'))


if __name__ == '__main__':
    unittest.main(verbosity=2)
