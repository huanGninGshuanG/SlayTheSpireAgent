"""Probe SlayTheSpireToolbox HTTP API to verify it's working.

Usage:
    python tests/toolbox_probe.py                          # default localhost
    python tests/toolbox_probe.py --host 172.19.176.1
"""

import argparse
import urllib.request
import json


def probe(host: str, port: int, path: str, label: str):
    url = f"http://{host}:{port}/{path}"
    try:
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = resp.read().decode()
            print(f"[OK] {label} -> {url}")
            try:
                parsed = json.loads(data)
                print(f"     {json.dumps(parsed, indent=2, ensure_ascii=False)[:500]}")
            except json.JSONDecodeError:
                print(f"     {data[:300]}")
    except Exception as e:
        print(f"[FAIL] {label} -> {url}: {e}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", type=int, default=6974)
    args = parser.parse_args()

    host = args.host
    port = args.port
    print(f"Probing SlayTheSpireToolbox at http://{host}:{port}\n")

    # Common Toolbox endpoints
    endpoints = [
        ("state", "Current game state (JSON)"),
        ("ready", "Server health check"),
        ("", "Root (health check)"),
        ("api/state", "API state"),
        ("status", "Status"),
    ]

    for path, label in endpoints:
        probe(host, port, path, label)

    print("\nDone. If all failed, make sure:")
    print("  1. SlayTheSpireToolbox is subscribed AND enabled in mod list")
    print("  2. You're in an active run (not main menu)")
    print("  3. Try a different port (some versions use 6974, others use 8080)")


if __name__ == "__main__":
    main()
