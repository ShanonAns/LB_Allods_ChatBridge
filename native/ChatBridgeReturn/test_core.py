"""Run all offline C# core checks, including provider parsing (not live probes)."""
from pathlib import Path
import subprocess

CHECKS = ('object', 'history', 'transport', 'discovery', 'provider', 'lifetime', 'reader')


def main():
    host = Path(__file__).resolve().parent / 'ChatBridgeReturn.TestHost.exe'
    for name in CHECKS:
        print('=== C# %s ===' % name, flush=True)
        subprocess.run([str(host), '--' + name + '-tests'], check=True, timeout=30)


if __name__ == '__main__':
    main()
