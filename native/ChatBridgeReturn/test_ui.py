"""Actual WinForms integration fixture; no service, game or clipboard use.

Keep screenshots in a unique ignored build directory for visual review.
"""
from pathlib import Path
import subprocess
import uuid

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    directory = ROOT / 'build' / ('offline-ui-' + uuid.uuid4().hex)
    directory.mkdir(parents=True)
    host = HERE / 'ChatBridgeReturn.TestHost.exe'
    subprocess.run([str(host), '--ui-fixture', str(directory / 'companion.png')],
                   check=True, timeout=90)
    screenshots = list(directory.glob('*.png'))
    assert screenshots, 'UI fixture produced no screenshots'
    print('UI screenshots: ' + str(directory))
    print('PASS: actual App integration, screenshots and synthetic diagnostics; live-game behavior remains unverified')


if __name__ == '__main__':
    main()
