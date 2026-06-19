"""Probe Communication Mod with raw TCP to figure out the protocol."""

import asyncio
import argparse
import json


async def try_read(uri: str):
    """Connect via raw TCP, don't send anything, just read what the server sends."""
    host = uri.replace("ws://", "").split(":")[0]
    port = int(uri.split(":")[-1]) if ":" in uri.replace("ws://", "") else 80

    print(f"Connecting TCP to {host}:{port} ...")
    reader, writer = await asyncio.open_connection(host, port)
    print("TCP connected! Waiting for server to send data ...")

    # Don't send anything — just listen
    try:
        data = await asyncio.wait_for(reader.read(8192), timeout=10)
        text = data.decode(errors="replace")
        print(f"Received {len(data)} bytes:")
        print(text[:2000])
    except asyncio.TimeoutError:
        print("No data received from server (10s timeout)")
        print("Server may be waiting for client to speak first.")


async def try_send_identity(uri: str):
    """Connect via raw TCP and send a minimal identity message."""
    import websockets

    host = uri.replace("ws://", "").split(":")[0]
    port = int(uri.split(":")[-1]) if ":" in uri.replace("ws://", "") else 80

    print(f"\n--- Test 2: Try with 'open_timeout=10, close_timeout=10' ---")
    try:
        async with websockets.connect(
            uri,
            open_timeout=10,
            close_timeout=10,
            ping_interval=None,
        ) as ws:
            print("WS connected!")
            msg = await asyncio.wait_for(ws.recv(), timeout=10)
            print(f"Received: {msg[:500]}")
    except Exception as e:
        print(f"Failed: {type(e).__name__}: {e}")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", default="ws://172.19.176.1:6875")
    args = parser.parse_args()

    print("=== Test 1: Raw TCP (listen only) ===")
    await try_read(args.uri)

    print("\n=== Test 2: WebSocket (ping off, long timeout) ===")
    await try_send_identity(args.uri)


if __name__ == "__main__":
    asyncio.run(main())
