"""Diagnose WebSocket connection to Communication Mod.

Tests different connection approaches to figure out why the handshake fails.

Usage:
    python tests/ws_diagnose.py                  # localhost
    python tests/ws_diagnose.py --uri ws://172.19.176.1:6875
"""

import asyncio
import argparse
import json
import logging

logging.basicConfig(level=logging.DEBUG, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("ws_diagnose")


async def try_connect(uri: str, **kwargs):
    """Try connecting and report what happens."""
    import websockets
    label = ", ".join(f"{k}={v}" for k, v in kwargs.items()) or "default"
    logger.info(f"[TEST] Connecting to {uri} ({label}) ...")
    try:
        async with websockets.connect(uri, **kwargs) as ws:
            logger.info(f"[OK] Connected! ({label})")
            # Try to receive one message
            try:
                msg = await asyncio.wait_for(ws.recv(), timeout=5)
                logger.info(f"[RECV] First message ({label}): {msg[:300]}")
            except asyncio.TimeoutError:
                logger.warning(f"[WARN] No message received within 5s ({label})")
        logger.info(f"[CLOSED] Connection closed normally ({label})")
    except Exception as e:
        logger.error(f"[FAIL] {type(e).__name__}: {e} ({label})")


async def try_raw_http(uri: str):
    """Bare HTTP GET + Upgrade request to see server response."""
    import socket
    host = uri.replace("ws://", "").split(":")[0]
    port = int(uri.split(":")[-1]) if ":" in uri.replace("ws://", "") else 80

    logger.info(f"[RAW] Opening TCP socket to {host}:{port} ...")
    reader, writer = await asyncio.open_connection(host, port)
    logger.info(f"[RAW] TCP connected!")

    # Send a minimal WebSocket upgrade request
    request = (
        "GET / HTTP/1.1\r\n"
        f"Host: {host}:{port}\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "\r\n"
    )
    writer.write(request.encode())
    await writer.drain()

    # Read response
    try:
        response = await asyncio.wait_for(reader.read(4096), timeout=5)
        logger.info(f"[RAW RESPONSE] ({len(response)} bytes):")
        logger.info(response.decode(errors="replace")[:1000])
    except asyncio.TimeoutError:
        logger.warning("[RAW] No HTTP response (timeout)")

    writer.close()
    await writer.wait_closed()


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--uri", default="ws://localhost:6875")
    args = parser.parse_args()

    uri = args.uri
    logger.info("=" * 60)
    logger.info(f"WebSocket Diagnose Tool — Target: {uri}")
    logger.info("=" * 60)

    # Step 1: Raw TCP/HTTP test
    logger.info("\n--- Step 1: Raw HTTP upgrade request ---")
    try:
        await try_raw_http(uri)
    except Exception as e:
        logger.error(f"Raw HTTP failed: {type(e).__name__}: {e}")

    # Step 2: Try WebSocket with different options
    logger.info("\n--- Step 2: WebSocket with different options ---")
    await try_connect(uri)
    await try_connect(uri, ping_interval=None)
    await try_connect(uri, extra_headers={"User-Agent": "SlayTheSpireAgent/1.0"})
    await try_connect(uri, subprotocols=["communication_mod"])
    await try_connect(uri, ping_interval=None, ping_timeout=None)
    await try_connect(uri, open_timeout=10)

    logger.info("\n" + "=" * 60)
    logger.info("Diagnosis complete. Check above for which approach worked.")
    logger.info("If all failed, the mod may require specific subprotocols or auth.")
    logger.info("=" * 60)


if __name__ == "__main__":
    asyncio.run(main())
