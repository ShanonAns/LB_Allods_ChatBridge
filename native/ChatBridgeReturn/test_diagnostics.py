"""Typed, allowlisted diagnostics and atomic export tests; synthetic data only."""
from pathlib import Path
import subprocess


def main():
    host = Path(__file__).resolve().parent / 'ChatBridgeReturn.TestHost.exe'
    subprocess.run([str(host), '--diagnostics-tests'], check=True, timeout=30)


if __name__ == '__main__':
    main()
