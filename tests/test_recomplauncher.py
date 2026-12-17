"""Check the launcher contract with synthetic input and an unpacked AppImage fixture."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]

# Same interface as scripts/install.py, but no downloaded tools, GUI, game files or real keys.
FAKE_INSTALLER = '''
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / 'local/state'
STEPS = [(name, None, None) for name in (
    'check', 'choose', 'fetch', 'patches', 'backend', 'dump', 'export', 'slim',
    'package', 'install', 'nxrt', 'shortcut'
)]


def stage_paths(i, key):
    marker = STATE / f'{i:02d}-{key}'
    return marker.with_suffix('.ok'), marker.with_suffix('.sha256')


def atomic_write_text(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(value)
    tmp.replace(path)


if __name__ == '__main__':
    print('fake installer: ' + os.environ['TOMODACHI_NSP'])
    print('fake key: ' + os.environ['TOMODACHI_PROD_KEYS'])
    print('fake title: ' + os.environ['TOMODACHI_TITLE_KEYS'])
    if os.environ.get('FAIL_INSTALL'):
        sys.exit(17)
    if stage_paths(2, 'choose')[0].exists():
        print('resumed current choice')
    stage_paths(2, 'choose')[0].touch()
    runtime = ROOT / 'local/nxrt/bin/nxrt'
    runtime.parent.mkdir(parents=True, exist_ok=True)
    runtime.touch(mode=0o755)
    romfs = ROOT / 'local/install/tomodachi/exefs/romfs.bin'
    romfs.parent.mkdir(parents=True, exist_ok=True)
    romfs.touch()
'''


class RecompLauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.app = self.root / 'unpacked AppImage'
        share = self.app / 'usr/share/tomodachi-ltd-recomp'
        project = share / 'project'
        (project / 'scripts').mkdir(parents=True)
        (share / 'APPIMAGE_VERSION').write_text('test-v1')
        shutil.copy2(ROOT / 'packaging/appimage/AppRun', self.app / 'AppRun')
        shutil.copy2(ROOT / 'scripts/recomplauncher-setup.py', project / 'scripts')
        (project / 'scripts/install.py').write_text(FAKE_INSTALLER)
        play = project / 'play.sh'
        play.write_text('#!/bin/sh\nprintf "%s\\n" "$PWD" "$@"\n')
        play.chmod(0o755)
        self.data = self.root / 'Recomp Library' / 'recompdata'
        self.standalone = self.root / 'Standalone Data'
        self.dump = self.root / 'Own Copy.nsp'
        self.dump.write_bytes(b'PFS0 synthetic test, not game data')
        self.keys = self.root / 'prod fixture.keys'
        self.keys.write_text('synthetic test, not a console key')
        self.launcher = json.loads((ROOT / 'recomplauncher.json').read_text())
        self.env = {
            **os.environ, 'HOME': str(self.root), 'RECOMPLAUNCHER': '1',
            'RECOMPLAUNCHER_DATA': str(self.data), 'TOMODACHI_LTD_HOME': str(self.standalone),
        }
        self.env.pop('APPIMAGE', None)

    def run_app(self, *args, env=None):
        return subprocess.run([self.app / 'AppRun', *args], cwd=self.root, env=env or self.env,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=15)

    def prepare(self, title=None, env=None):
        values = {'game': str(self.dump), 'prod': str(self.keys)}
        if title:
            values['title'] = str(title)
        args = []
        for arg in self.launcher['prepare']['args']:
            if '{input:' not in arg:
                args.append(arg)
                continue
            field = arg.split('{input:', 1)[1].rstrip('}')
            if field in values:
                args.append(arg.replace('{input:' + field + '}', values[field]))
        return self.run_app(*args, env=env)

    def test_setup_play_and_update_keep_a_disposable_save(self):
        result = self.prepare()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.dump), result.stdout)
        self.assertFalse(self.standalone.exists())
        for item in self.launcher['prepare']['done']:
            self.assertTrue(Path(item.replace('{data}', str(self.data))).is_file(), item)
        save = Path(self.launcher['saves'][0].replace('{data}', str(self.data))) / 'test.sav'
        save.parent.mkdir(parents=True)
        save.write_bytes(b'disposable synthetic save')
        # A new release copies refreshed project files into managed storage, not saves.
        share = self.app / 'usr/share/tomodachi-ltd-recomp'
        (share / 'APPIMAGE_VERSION').write_text('test-v2')
        result = self.prepare()
        self.assertIn('resumed current choice', result.stdout)
        self.assertEqual(save.read_bytes(), b'disposable synthetic save')
        result = self.run_app(*self.launcher['start']['args'], '--safe')
        self.assertEqual(result.stdout.splitlines(), [str(self.data / 'project'), '--nogui', '--safe'])

    def test_changed_inputs_restart_game_stages_and_optional_title_passes(self):
        self.assertEqual(self.prepare().returncode, 0)
        title = self.root / 'different folder / title.keys'
        title.parent.mkdir()
        title.write_text('synthetic title fixture')
        self.dump.write_bytes(b'PFS0 replacement test fixture')
        result = self.prepare(title)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('resumed current choice', result.stdout)
        self.assertIn(str(title), result.stdout)

    def test_failed_setup_does_not_leave_ready_marker(self):
        self.assertEqual(self.prepare().returncode, 0)
        result = self.prepare(env={**self.env, 'FAIL_INSTALL': '1'})
        self.assertEqual(result.returncode, 17)
        ready = Path(self.launcher['prepare']['done'][0].replace('{data}', str(self.data)))
        self.assertFalse(ready.exists())

    def test_wrong_input_and_missing_managed_path_fail_before_setup(self):
        self.dump.write_bytes(b'not an NSP')
        result = self.prepare()
        self.assertEqual(result.returncode, 2)
        self.assertIn('wrong-input game ', result.stdout)
        result = self.prepare(env={**self.env, 'RECOMPLAUNCHER_DATA': 'relative'})
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('absolute data directory', result.stderr)
        self.assertFalse(self.standalone.exists())

    def test_standalone_keeps_its_existing_data_path(self):
        result = self.run_app('--appimage-help', env={**self.env, 'RECOMPLAUNCHER': '0'})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(str(self.standalone), result.stdout)
        self.assertFalse(self.data.exists())


if __name__ == '__main__':
    unittest.main()
