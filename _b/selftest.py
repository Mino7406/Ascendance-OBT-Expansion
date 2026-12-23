#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Self test of the local server. The game is not needed, the server has to be running.

Checks the certificate chain with the generated CA, the right certificate for each domain, a msgpack POST that has to
return 200 with application/msgpack, and that the request was recorded in _b/capture.
"""
import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "tools"))

import argparse
import json
import os
import socket
import ssl
import sys

import msgpack

BASE = os.path.dirname(os.path.abspath(__file__))
CA = os.path.join(BASE, "certs", "ca", "rootCA.crt")
CAPTURE = os.path.join(BASE, "capture")

DOMAINS = [
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
]


def make_ctx():
    ctx = ssl.create_default_context(cafile=CA)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


def one_request(domain, host, port, path, payload):
    ctx = make_ctx()
    body = msgpack.packb(payload, use_bin_type=True)
    req = (
        "POST %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "Content-Type: application/msgpack\r\n"
        "Content-Length: %d\r\n"
        "Connection: close\r\n"
        "\r\n"
    ) % (path, domain, len(body))
    with socket.create_connection((host, port), timeout=8) as raw:
        with ctx.wrap_socket(raw, server_hostname=domain) as s:
            cert = s.getpeercert()
            cn = None
            for rdn in cert.get("subject", ()):
                for k, v in rdn:
                    if k == "commonName":
                        cn = v
            s.sendall(req.encode("latin1") + body)
            data = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
    head, _, resp_body = data.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n")[0].decode("latin1")
    headers = {}
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            k, v = line.split(b":", 1)
            headers[k.strip().decode("latin1").lower()] = v.strip().decode("latin1")
    return cert, cn, status_line, headers, resp_body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.2",
                    help="Server address")
    ap.add_argument("--port", type=int, default=443)
    args = ap.parse_args()

    if not os.path.exists(CA):
        print("Certificate file not found: %s\nRun menu [1] Install first" % CA)
        return 2

    print("=" * 74)
    print("Server self check  (%s:%d)" % (args.host, args.port))
    print("=" * 74)

    ok = True
    for d in DOMAINS:
        try:
            cert, cn, status, headers, body = one_request(
                d, args.host, args.port, "/__selftest__", {"probe": d, "n": 1}
            )
        except ssl.SSLCertVerificationError as e:
            print("  [FAIL] %-40s certificate check failed: %s" % (d, e))
            ok = False
            continue
        except Exception as e:
            print("  [FAIL] %-40s connection failed: %s" % (d, e))
            ok = False
            continue

        ctype = headers.get("content-type", "")
        good = cn == d and "200" in status and ctype == "application/msgpack"
        print("  [%s] %-40s CN=%-40s %s  %s  %dB" % (
            "OK" if good else "??", d, cn, status, ctype, len(body)))
        if not good:
            ok = False

    print()
    print("Capture folder:")
    if os.path.isdir(CAPTURE):
        total = 0
        for root, dirs, files in os.walk(CAPTURE):
            n = len([f for f in files if f.endswith(".meta.json") and not f.endswith(".resp.meta.json")])
            if n:
                print("  %-58s %d" % (root.replace(CAPTURE, "capture"), n))
                total += n
        print("  total %d" % total)
        if total == 0:
            print("  !! no capture file (check the server log)")
            ok = False
    else:
        print("  !! capture folder missing")
        ok = False

    print()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
