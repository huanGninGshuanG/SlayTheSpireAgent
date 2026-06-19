#!/usr/bin/env python3
"""Communication Mod bridge server.

Launched by Communication Mod via stdin/stdout JSON protocol.
Bridges game state to TCP clients (our agent).

Uses a background thread for stdin reading, main thread for TCP server.
"""

import argparse
import os
import socket
import sys
import threading
from datetime import datetime

LOG_FILE = os.path.expanduser("~/spire_bridge.log")


def log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    line = f"[{ts}] {msg}\n"
    try:
        with open(LOG_FILE, "a") as f:
            f.write(line)
    except Exception:
        pass


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=6875)
    parser.add_argument("--host", default="0.0.0.0")
    args = parser.parse_args()

    log(f"=== Bridge starting (port={args.port}) ===")

    # Shared state
    clients_lock = threading.Lock()
    clients: list[socket.socket] = []
    running = True

    # ---- TCP server (main thread) ----
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, True)
    server.bind((args.host, args.port))
    server.listen(5)
    server.settimeout(1.0)
    log(f"TCP server listening on {args.host}:{args.port}")

    # Signal Communication Mod
    sys.stdout.write("ready\n")
    sys.stdout.flush()
    log("Sent 'ready' to CommunicationMod")

    # Accumulate partial reads from stdin
    stdin_buf = ""

    # ---- Stdin reader (background thread) ----
    def read_stdin():
        nonlocal stdin_buf
        log("stdin reader thread started")
        try:
            while running:
                try:
                    raw = sys.stdin.buffer.readline()
                    if not raw:
                        log("stdin EOF")
                        break

                    # Try to detect encoding: CommunicationMod may use system encoding
                    line = None
                    for enc in ("utf-8", "gbk", "gb2312", "gb18030", "latin-1"):
                        try:
                            line = raw.decode(enc).strip()
                            log(f"stdin: decoded as {enc}, {len(line)} chars")
                            break
                        except (UnicodeDecodeError, LookupError):
                            continue
                    if line is None:
                        line = raw.decode("utf-8", errors="replace").strip()
                        log(f"stdin: fallback decode, {len(line)} chars")

                    if not line:
                        continue

                    # Broadcast to all clients (re-encode as UTF-8 for our agent)
                    payload = (line + "\n").encode("utf-8")
                    with clients_lock:
                        dead = []
                        for c in clients:
                            try:
                                c.send(payload)
                            except Exception:
                                dead.append(c)
                        for c in dead:
                            try:
                                c.close()
                            except Exception:
                                pass
                            clients.remove(c)
                except Exception as e:
                    log(f"stdin reader error: {e}")
                    break
        except Exception as e:
            log(f"stdin reader fatal: {e}")
        log("stdin reader thread exiting")

    reader_thread = threading.Thread(target=read_stdin, daemon=True)
    reader_thread.start()

    # ---- Main loop: accept TCP clients ----
    try:
        while running:
            try:
                conn, addr = server.accept()
                conn.settimeout(None)
                log(f"TCP client connected: {addr}")
                with clients_lock:
                    clients.append(conn)
            except socket.timeout:
                pass
            except Exception as e:
                log(f"TCP accept error: {e}")
                break

            # Check if reader thread died
            if not reader_thread.is_alive():
                log("stdin reader thread died, stopping")
                running = False
    except KeyboardInterrupt:
        pass
    finally:
        running = False
        server.close()
        with clients_lock:
            for c in clients:
                try:
                    c.close()
                except Exception:
                    pass
            clients.clear()
        reader_thread.join(timeout=2)
        log("=== Bridge stopped ===")


if __name__ == "__main__":
    main()
