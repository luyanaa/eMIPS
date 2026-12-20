#!/usr/bin/env python3
"""Host-side eMIPS bootloader UART loader for the Phase B ULX3S bitstream.

Sends the 4-byte big-endian word count and the test image over the FTDI
USB-UART using the bootloader protocol implemented in
tb/Software/BramLoader/bram2.s, verifies the byte echo, then prints the
program's UART TX output until TEST PASSED SUCCESSFULLY / TEST FAILED.

Default baud is 18600 for the 50 MHz USARTCLK Phase B bitstream (the
bootloader's CLKDIV_4 / baud=0x29 setting gives a 53,760 ns bit period).
Pass --baud 37200 if using a 100 MHz USARTCLK build.
"""
import argparse
import subprocess
import sys
import time
from pathlib import Path

import serial

ROOT = Path(__file__).resolve().parents[1]


def wait_byte(ser, expected, timeout_s, label):
    end = time.time() + timeout_s
    got = []
    while time.time() < end:
        b = ser.read(1)
        if b:
            got.append(b[0])
            if b[0] == expected:
                return got
    raise SystemExit(f"timeout waiting for {label} (expected 0x{expected:02x}, got {got[-16:]!r})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("port", help="serial device, e.g. /dev/ttyUSB0")
    ap.add_argument("test", help="test name to rebuild via mmchain if needed (e.g. tprintf, mmldiv64_test2) or path to .bin")
    ap.add_argument("--baud", type=int, default=18600)
    ap.add_argument("--timeout", type=float, default=30.0, help="program run timeout after load (s)")
    args = ap.parse_args()

    if args.test.endswith(".bin") or "/" in args.test:
        binpath = Path(args.test)
    else:
        binpath = Path(subprocess.check_output(
            [str(ROOT / "sim" / "ensure_test_bin.sh"), args.test],
            text=True).strip())
    data = open(binpath, "rb").read()
    if len(data) % 4:
        data += b"\x00" * (4 - len(data) % 4)
    nwords = len(data) // 4
    words = [data[i:i + 4] for i in range(0, len(data), 4)]

    ser = serial.Serial(args.port, baudrate=args.baud, bytesize=8, parity="N",
                        stopbits=1, timeout=0.1)
    try:
        print(f"opened {args.port} at {args.baud} baud; waiting for bootloader 'l'...", file=sys.stderr)
        wait_byte(ser, 0x6C, 15.0, "bootloader 'l'")
        print("bootloader ready; sending word count and image...", file=sys.stderr)

        # Word count big-endian; bootloader echoes the 4 bytes then sends 's'.
        cnt_b = nwords.to_bytes(4, "big")
        ser.write(cnt_b)
        echo = ser.read(4)
        if echo != cnt_b:
            raise SystemExit(f"word-count echo mismatch: sent {cnt_b.hex()} got {echo.hex()}")
        wait_byte(ser, 0x73, 5.0, "bootloader 's'")

        # Stream words big-endian in small chunks, matching the bootloader echo.
        sent = 0
        chunk_words = 16
        while sent < nwords:
            chunk = words[sent:sent + chunk_words]
            raw = b"".join(chunk)
            ser.write(raw)
            ser.flush()
            got = b""
            end = time.time() + 5.0
            while len(got) < len(raw) and time.time() < end:
                r = ser.read(len(raw) - len(got))
                if r:
                    got += r
            if got != raw:
                raise SystemExit(f"echo mismatch at word {sent}: sent {len(raw)} bytes, got {len(got)}")
            sent += len(chunk)
            print(f"\r  loaded {sent}/{nwords} words", end="", file=sys.stderr, flush=True)
        print("\n  image loaded and verified; running test...", file=sys.stderr)

        # Program now runs; print output until pass/fail or timeout.
        out = bytearray()
        end = time.time() + args.timeout
        while time.time() < end:
            r = ser.read(1)
            if r:
                out += r
                sys.stdout.buffer.write(r)
                sys.stdout.buffer.flush()
                txt = out.decode("latin1", errors="ignore")
                if "TEST PASSED SUCCESSFULLY" in txt:
                    print("\nPASS: TEST PASSED SUCCESSFULLY", file=sys.stderr)
                    return 0
                if "TEST FAILED" in txt:
                    print("\nFAIL: TEST FAILED", file=sys.stderr)
                    return 1
        print(f"\nTIMEOUT: no pass/fail marker after {args.timeout}s", file=sys.stderr)
        return 2
    finally:
        ser.close()


if __name__ == "__main__":
    sys.exit(main())
