"""Deterministic incoming-translation cache tests; no network or player files."""
from pathlib import Path
import subprocess


def main():
    host = Path(__file__).resolve().parent / "ChatBridgeReturn.TestHost.exe"
    subprocess.run([str(host), "--cache-tests"], check=True, timeout=30)


if __name__ == "__main__":
    main()
