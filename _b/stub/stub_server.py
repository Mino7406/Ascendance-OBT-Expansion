#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Local HTTPS server that answers the game in place of the beta servers.

- picks the certificate by the requested domain (SNI); speaks HTTP/1.1, HTTP/2 and WebSocket
- answers come from routes.json; {"__raw_hex": "..."} in a body stands for the recorded bytes
- the consent answers (countries, documents, texts) carry the language and country the game asked for, see _consent_route
- a request without an answer gets 200 with an empty msgpack map and is marked UNMATCHED in the log
- requests go to _b/capture, the log to _b/logs/stub_<date>.log

Options: --host, --port (hosts can only redirect names, so the game always uses port 443), --no-tls (for tests).
The game has to trust _b/certs/ca/rootCA.crt, otherwise the log shows a TLS alert.
"""
import argparse
import asyncio
import datetime
import json
import os
import re
import ssl
import sys
import time
import traceback

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))


try:
    import msgpack
except ImportError:
    print("msgpack is missing. Extract the whole ZIP again")
    sys.exit(2)

_SELF_DIR = os.path.dirname(os.path.abspath(__file__))
if _SELF_DIR not in sys.path:
    sys.path.insert(0, _SELF_DIR)

from ws_frame import WSParser, describe

BASE = os.path.dirname(os.path.abspath(__file__))          # _b/stub
B_DIR = os.path.dirname(BASE)                               # _b
CERTS = os.path.join(B_DIR, "certs")
CAPTURE = os.path.join(B_DIR, "capture")
LOGS = os.path.join(B_DIR, "logs")
ROUTES = os.path.join(BASE, "routes.json")

DOMAINS = [
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "mtms.rebe.capcom.com",
    "mmr.rebe.capcom.com",
    "nkm.rebe.capcom.com",
    "wlt.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
    "api.obt.wilds.monsterhunter.com",
    "notify.obt.wilds.monsterhunter.com",
    "cdn.obt.wilds.monsterhunter.com",
    "selector.gs.capcom.com",
    "obt-ascendance-hunter-profile.s3.ap-northeast-1.amazonaws.com",
]

DEFAULT_BODY = msgpack.packb({}, use_bin_type=True)


STATS = {"req": 0, "hit": 0, "unmatched": 0, "h2": 0, "err": 0}
SEQ = 0
LOG_FH = None
ROUTES_CACHE = {"mtime": 0, "data": {}}
LAST_SNI = {"name": None}


def now_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]


def log(msg):
    global LOG_FH
    line = "[%s] %s" % (now_str(), msg)
    print(line, flush=True)
    try:
        if LOG_FH is not None:
            LOG_FH.write(line + "\n")
            LOG_FH.flush()
    except Exception:
        pass


def load_routes():
    try:
        m = os.path.getmtime(ROUTES)
    except OSError:
        return ROUTES_CACHE["data"]
    if m != ROUTES_CACHE["mtime"]:
        try:
            with open(ROUTES, "r", encoding="utf-8") as f:
                ROUTES_CACHE["data"] = json.load(f)
            ROUTES_CACHE["mtime"] = m
            log("routes.json loaded (%d hosts)" % len(ROUTES_CACHE["data"]))
        except Exception as e:
            log("routes.json could not be parsed: %s" % e)
    return ROUTES_CACHE["data"]


def build_body(spec, ctype="application/msgpack"):
    if isinstance(spec, dict) and "__raw_hex" in spec:
        return bytes.fromhex(spec["__raw_hex"])
    if isinstance(spec, dict) and "__raw_text" in spec:
        return str(spec["__raw_text"]).encode("utf-8")
    if ctype.startswith("application/json") or ctype.startswith("text/"):
        return json.dumps(spec, ensure_ascii=False).encode("utf-8")
    return msgpack.packb(spec, use_bin_type=True)


def _match_in_host(h, method, path, exact_only=False):
    if not isinstance(h, dict):
        return None
    keys = (path, path.split("?")[0]) if exact_only else (path, path.split("?")[0], "*")
    for key in keys:
        node = h.get(key)
        if isinstance(node, dict):
            if isinstance(node.get(method), dict):
                return node[method]
            if isinstance(node.get("*"), dict):
                return node["*"]
            if "body" in node or "status" in node:
                return node
    return None


# The consent screens (language, country, terms) come before the login. Their paths hold the language and country the game
# chose, and the answers name them again: a client that gets another language back can report a connection error or start
# the opening over. routes.json keeps one set of answers, in English for en/US. For any other code (en/GB, de/DE, ...) the same
# answer goes out with the codes the game asked for, so every game language gets past these screens, with English texts.
_CONSENT_LANG, _CONSENT_LAND = "en", "US"
_CONSENT = [re.compile(x) for x in (
    r"(/v1/consent/countries/)(?P<lang>[^/]+)",
    r"(/v1/consent/documents/[^/]+/)(?P<land>[A-Za-z]{2})/(?P<lang>[^/]+)(/over)",
    r"(/v1/consent/documents/[^/]+/)(?P<lang>[^/]+)(/over)",
    r"(/v1/consent/restrictions/)(?P<land>[A-Za-z]{2})",
    r"(/consents/[^/]+/[^/]+/\d+/)(?P<lang>[^/]+)(\.json)",
)]


def _consent_route(host, method, path):
    """The stored en/US consent answer with the language and country of this path, or None for any other path."""
    path = path.split("?")[0]
    for pattern in _CONSENT:
        m = pattern.fullmatch(path)
        if m:
            break
    else:
        return None
    asked = m.groupdict()
    stored = path
    for key in sorted(asked, key=m.start, reverse=True):
        stored = stored[:m.start(key)] + (_CONSENT_LANG if key == "lang" else _CONSENT_LAND) + stored[m.end(key):]
    hit, _ = _find_route(host, method, stored)
    if hit is None:
        return None
    body = dict(hit["body"])
    if "lang" in asked:
        body["language"] = asked["lang"]
        if "documents" in body:             # the address of the text the game asks for next
            body["documents"] = [dict(x, content_url=x["content_url"].rsplit("/", 1)[0] + "/%s.json" % asked["lang"])
                                 for x in body["documents"]]
    if "land" in asked and "country" in body:
        body["country"] = asked["land"]
    if stored != path:
        log("CONSENT  %s answered with the texts of %s" % (path, stored))
    return dict(hit, body=body)


def find_route(host, method, path):
    consent = _consent_route(host, method, path)
    if consent is not None:
        return consent
    hit, wildcard = _find_route(host, method, path)
    return hit if hit is not None else wildcard


def _find_route(host, method, path):
    routes = load_routes()
    h = routes.get(host)

    if isinstance(h, dict):
        hit = _match_in_host(h, method, path, exact_only=True)
        if hit is not None:
            return hit, None

    cands = []
    for other, sub in routes.items():
        if other == host:
            continue
        r = _match_in_host(sub, method, path, exact_only=True)
        if r is not None:
            cands.append((other, r))

    if len(cands) == 1:
        other, r = cands[0]
        log("ROUTE-FALLBACK  host=%s has no match, using the same path of %s" % (host, other))
        return r, None

    if len(cands) > 1:
        log("ROUTE-AMBIGUOUS host=%s path=%s matches %d hosts exactly, not guessing: %s"
            % (host, path, len(cands), ", ".join(c[0] for c in cands)))
        return None, None

    if isinstance(h, dict):
        star = _match_in_host(h, method, path, exact_only=False)
        if star is not None:
            return None, star
    return None, None


def safe_name(s, limit=110):
    s = re.sub(r"[^A-Za-z0-9._-]+", "_", s)
    return s[:limit] or "_"


def record_request(host, method, path, headers, body, extra):
    global SEQ
    SEQ += 1
    d = os.path.join(CAPTURE, safe_name(host, 80))
    os.makedirs(d, exist_ok=True)
    stem = "%04d_%s_%s" % (SEQ, method, safe_name(path))
    base = os.path.join(d, stem)
    try:
        with open(base + ".req.bin", "wb") as f:
            f.write(body)
        meta = {
            "time": now_str(),
            "host": host,
            "method": method,
            "path": path,
            "headers": headers,
            "req_len": len(body),
            "req_msgpack": peek_msgpack(body),
        }
        meta.update(extra or {})
        with open(base + ".meta.json", "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log("Could not record the request: %s" % e)
    return base


def record_response(base, status, headers, body, matched):
    try:
        with open(base + ".resp.bin", "wb") as f:
            f.write(body)
        with open(base + ".resp.meta.json", "w", encoding="utf-8") as f:
            json.dump({
                "status": status,
                "headers": headers,
                "matched": matched,
                "resp_len": len(body),
                "resp_msgpack": peek_msgpack(body),
            }, f, ensure_ascii=False, indent=2)
    except Exception as e:
        log("Could not record the response: %s" % e)


def peek_msgpack(b, limit=3000):
    if not b:
        return None
    try:
        obj = msgpack.unpackb(b, raw=False, strict_map_key=False)
        s = json.dumps(obj, ensure_ascii=False, default=str)
        return s[:limit]
    except Exception:
        return {"__hex_prefix": b[:64].hex()}


# ---------------------------------------------------------------------------
# HTTP/1.1
# ---------------------------------------------------------------------------
async def read_http1(reader):
    line = await reader.readuntil(b"\r\n")
    request_line = line.decode("latin1").strip()
    if not request_line:
        return None
    parts = request_line.split(" ")
    if len(parts) < 3:
        return None
    method, path, version = parts[0], parts[1], parts[2]

    headers = {}
    while True:
        h = await reader.readuntil(b"\r\n")
        if h in (b"\r\n", b"\n"):
            break
        text = h.decode("latin1").rstrip("\r\n")
        if ":" in text:
            k, v = text.split(":", 1)
            headers[k.strip().lower()] = v.strip()

    body = b""
    cl = headers.get("content-length")
    te = (headers.get("transfer-encoding") or "").lower()
    if te == "chunked":
        chunks = []
        while True:
            size_line = await reader.readuntil(b"\r\n")
            size = int(size_line.strip().split(b";")[0] or b"0", 16)
            if size == 0:
                await reader.readuntil(b"\r\n")
                break
            chunks.append(await reader.readexactly(size))
            await reader.readexactly(2)
        body = b"".join(chunks)
    elif cl:
        try:
            n = int(cl)
        except ValueError:
            n = 0
        if n > 0:
            body = await reader.readexactly(n)
    return method, path, version, headers, body


def http_date():
    import email.utils
    return email.utils.formatdate(usegmt=True)


def build_http1(status, body, ctype="application/msgpack", close=False):
    reason = {
        200: "OK", 204: "No Content", 400: "Bad Request",
        404: "Not Found", 500: "Internal Server Error", 505: "HTTP Version Not Supported",
    }.get(status, "OK")
    head = (
        "HTTP/1.1 %d %s\r\n"
        "Content-Type: %s\r\n"
        "Content-Length: %d\r\n"
        "Date: %s\r\n"
        "Connection: %s\r\n"
        "Server: MHWilds-Offline-Stub\r\n"
        "\r\n"
    ) % (status, reason, ctype, len(body), http_date(), "close" if close else "keep-alive")
    return head.encode("latin1") + body


def ws_build_frame(opcode, payload=b"", fin=True):
    b0 = (0x80 if fin else 0) | (opcode & 0x0F)
    n = len(payload)
    if n < 126:
        hdr = bytes([b0, n])
    elif n < 65536:
        hdr = bytes([b0, 126]) + n.to_bytes(2, "big")
    else:
        hdr = bytes([b0, 127]) + n.to_bytes(8, "big")
    return hdr + payload


def ws_accept_key(key):
    import base64 as _b64
    import hashlib as _hl
    magic = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    return _b64.b64encode(_hl.sha1((key + magic).encode()).digest()).decode()


async def local_websocket(reader, writer, host, head, rest, headers):
    key = headers.get("sec-websocket-key", "")
    if not key:
        log("WSLOCAL %-34s no Sec-WebSocket-Key, refused" % host)
        writer.write(build_http1(400, b"bad ws handshake", "text/plain", close=True))
        await writer.drain()
        return

    hs = ["--- client handshake headers ---"]
    for k, v in headers.items():
        hs.append("    %s: %s" % (k, v))
    log("WSLOCAL %-34s handshake request:\n%s" % (host, "\n".join(hs)))

    ext = headers.get("sec-websocket-extensions", "")
    proto = headers.get("sec-websocket-protocol", "")

    lines = [
        "HTTP/1.1 101 Switching Protocols",
        "Upgrade: websocket",
        "Connection: Upgrade",
        "Sec-WebSocket-Accept: %s" % ws_accept_key(key),
    ]
    if ext:
        first_ext = ext.split(",")[0].strip()
        lines.append("Sec-WebSocket-Extensions: %s" % first_ext)
        log("WSLOCAL %-34s extension echoed: %s" % (host, first_ext))
    if proto:
        first_proto = proto.split(",")[0].strip()
        lines.append("Sec-WebSocket-Protocol: %s" % first_proto)
        log("WSLOCAL %-34s subprotocol echoed: %s" % (host, first_proto))

    use_deflate = bool(ext) and ("deflate" in ext.lower())
    writer.write(("\r\n".join(lines) + "\r\n\r\n").encode("latin1"))
    await writer.drain()
    log("WSLOCAL %-34s local handshake done (offline server, deflate=%s)" % (host, use_deflate))

    parser = WSParser()
    wslog_path = os.path.join(LOGS, "ws_%s.log" % time.strftime("%Y%m%d"))
    try:
        wslog = open(wslog_path, "a", encoding="utf-8")
    except Exception:
        wslog = None

    counts = {"in": 0, "out": 0}

    def note(direction, msg):
        counts[direction] += 1
        text = describe(msg)
        if wslog is not None:
            try:
                wslog.write("[%s] %s LOCAL %s  %s\n" % (now_str(), host, direction, text))
                wslog.flush()
            except Exception:
                pass
        if msg["opcode"] in (1, 2):
            log("WSLOCAL %-34s %-3s %s" % (host, direction, describe(msg, 400)))

    async def consume(chunk):
        for m in parser.feed(chunk):
            note("in", m)
            op = m["opcode"]
            if op == 9:                       # ping -> pong
                writer.write(ws_build_frame(10, m["data"]))
                await writer.drain()
                note("out", {"opcode": 10, "data": m["data"], "rsv1": 0})
            elif op == 8:
                writer.write(ws_build_frame(8, m["data"][:2]))
                await writer.drain()
                return False
            else:
                pass
        return True

    try:
        if rest:
            if not await consume(rest):
                return
        while True:
            d = await reader.read(65536)
            if not d:
                break
            if not await consume(d):
                break
    except Exception:
        pass
    finally:
        if wslog is not None:
            try:
                wslog.close()
            except Exception:
                pass
        try:
            writer.close()
        except Exception:
            pass
        log("WSLOCAL %-34s closed (received %d frames / sent %d frames)"
            % (host, counts["in"], counts["out"]))


async def _h2_respond(conn, writer, peer, stream_id, st):
    host = (st["host"] or "").split(":")[0].strip()
    method, path = st["method"], st["path"]

    STATS["req"] += 1
    base = record_request(host, method, path, {}, st["body"],
                          {"peer": str(peer), "alpn": "h2"})

    route = find_route(host, method, path)
    if route is not None:
        status = int(route.get("status", 200))
        ctype = route.get("content_type", "application/msgpack")
        resp = build_body(route.get("body", {}), ctype)
        STATS["hit"] += 1
        matched = "routes"
        log("HIT        %-38s %-6s %s -> %d B" % (host, method, path, len(resp)))
    else:
        status = 200
        ctype = "application/msgpack"
        resp = DEFAULT_BODY
        matched = "default"
        STATS["unmatched"] += 1
        log("UNMATCHED  %-38s %-6s %s  (%d B)"
            % (host, method, path, len(st["body"])))

    record_response(base, status, {"content_type": ctype}, resp, matched)

    headers = [
        (":status", str(status)),
        ("content-type", ctype),
        ("content-length", str(len(resp))),
        ("server", "MHWilds-Offline-Stub"),
    ]
    try:
        conn.send_headers(stream_id, headers, end_stream=(len(resp) == 0))
        if resp:
            conn.send_data(stream_id, resp, end_stream=True)
        writer.write(conn.data_to_send())
        await writer.drain()
    except Exception as e:
        log("HTTP/2  could not send the response (stream %d): %s" % (stream_id, e))


async def handle_h2(reader, writer, peer, sni, first):
    try:
        import h2.config
        import h2.connection
        import h2.events
    except ImportError:
        log("HTTP/2  the h2 package is missing, h2 connections cannot be served. Extract the whole ZIP again")
        return

    cfg = h2.config.H2Configuration(client_side=False, header_encoding="utf-8")
    conn = h2.connection.H2Connection(config=cfg)
    conn.initiate_connection()
    writer.write(conn.data_to_send())
    await writer.drain()
    log("HTTP/2  %-40s established (SNI=%s)" % (str(peer), sni or "-"))

    streams = {}
    try:
        buf = first
        while True:
            if buf:
                try:
                    events = conn.receive_data(buf)
                except Exception as e:
                    log("HTTP/2  %-40s could not parse a frame: %s" % (str(peer), e))
                    break
                buf = b""
                for ev in events:
                    if isinstance(ev, h2.events.RequestReceived):
                        hdrs = dict(ev.headers)
                        streams[ev.stream_id] = {
                            "method": hdrs.get(":method", "GET"),
                            "path": hdrs.get(":path", "/"),
                            "host": hdrs.get(":authority", sni or ""),
                            "body": b"",
                        }
                        log("HTTP/2  %-40s #%d %s %s"
                            % (str(peer), ev.stream_id,
                               hdrs.get(":method", "GET"), hdrs.get(":path", "/")))
                    elif isinstance(ev, h2.events.DataReceived):
                        st = streams.get(ev.stream_id)
                        if st is not None:
                            st["body"] += ev.data
                        try:
                            conn.acknowledge_received_data(ev.flow_controlled_length, ev.stream_id)
                        except Exception:
                            pass
                    elif isinstance(ev, h2.events.StreamEnded):
                        st = streams.pop(ev.stream_id, None)
                        if st is not None:
                            await _h2_respond(conn, writer, peer, ev.stream_id, st)
                    elif isinstance(ev, h2.events.ConnectionTerminated):
                        return
                out = conn.data_to_send()
                if out:
                    writer.write(out)
                    await writer.drain()

            data = await reader.read(65536)
            if not data:
                break
            buf = data
    except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
        pass
    except Exception:
        STATS["err"] += 1
        log("HTTP/2  %-40s error:\n%s" % (str(peer), traceback.format_exc()))
    finally:
        log("HTTP/2  %-40s connection closed" % str(peer))
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


async def handle(reader, writer):
    peer = writer.get_extra_info("peername")
    sslobj = writer.get_extra_info("ssl_object")
    sni = None
    alpn = None
    tls_ver = None
    if sslobj is not None:
        try:
            sni = LAST_SNI.get("name") or sslobj.server_hostname
            alpn = sslobj.selected_alpn_protocol()
            tls_ver = sslobj.version()
        except Exception:
            pass

    local = None
    try:
        local = writer.get_extra_info("sockname")
    except Exception:
        pass
    log("CONN  peer=%-24s local=%-22s SNI=%-38s ALPN=%-8s TLS=%s"
        % (str(peer), str(local), sni or "-", alpn or "-", tls_ver or "-"))

    extra = {"peer": str(peer), "sni": sni, "alpn": alpn, "tls": tls_ver}

    try:
        while True:
            try:
                first = await asyncio.wait_for(reader.read(64), timeout=60)
            except asyncio.TimeoutError:
                log("CONN  %-40s no data for 60 seconds, closing" % str(peer))
                break
            if not first:
                log("CONN  %-40s closed by the client (no data sent)" % str(peer))
                break

            try:
                log("RAW   peer=%s SNI=%s first%d=%r"
                    % (str(peer), sni or "-", len(first), first[:64]))
            except Exception:
                pass
            # ------------------------------------------------

            if first.startswith(b"PRI * HTTP/2.0"):
                STATS["h2"] += 1
                log("HTTP/2 preface (SNI=%s) -> handled as h2" % (sni or "-"))
                await handle_h2(reader, writer, peer, sni, first)
                return

            prefix = first
            while b"\r\n\r\n" not in prefix:
                try:
                    more = await asyncio.wait_for(reader.read(4096), timeout=10)
                except asyncio.TimeoutError:
                    log("RAW   %-40s incomplete header, timed out after 10 seconds. Received %d bytes: %r"
                        % (str(peer), len(prefix), prefix[:96]))
                    break
                if not more:
                    log("RAW   %-40s incomplete header, client disconnected. Received %d bytes: %r"
                        % (str(peer), len(prefix), prefix[:96]))
                    break
                prefix += more
            if b"\r\n\r\n" not in prefix:
                break

            head, _, rest = prefix.partition(b"\r\n\r\n")
            request_line = head.split(b"\r\n", 1)[0].decode("latin1").strip()
            parts = request_line.split(" ")
            if len(parts) < 3:
                break
            method, path, version = parts[0], parts[1], parts[2]

            headers = {}
            for line in head.split(b"\r\n")[1:]:
                text = line.decode("latin1")
                if ":" in text:
                    k, v = text.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            body = b""
            cl = int(headers.get("content-length", "0") or 0)
            if cl > 0:
                chunks = [rest] if rest else []
                got = len(rest)
                while got < cl:
                    try:
                        more = await asyncio.wait_for(reader.read(min(cl - got, 262144)), timeout=30)
                    except asyncio.TimeoutError:
                        log("BODY  %-40s read timed out (received %d / %d bytes)" % (str(peer), got, cl))
                        break
                    if not more:
                        break
                    chunks.append(more)
                    got += len(more)
                body = b"".join(chunks)[:cl]
                if got >= cl:
                    log("BODY  %-40s %s %s  received %d bytes" % (str(peer), method, path[:40], len(body)))
            elif rest:
                body = rest

            host = headers.get("host", sni or (DOMAINS[0] if DOMAINS else "unknown"))
            host = host.split(":")[0].strip()

            if (headers.get("upgrade") or "").lower() == "websocket":
                await local_websocket(reader, writer, host, head + b"\r\n\r\n", rest, headers)
                return

            STATS["req"] += 1
            base = record_request(host, method, path, headers, body, extra)

            route = find_route(host, method, path)
            if route is not None:
                status = int(route.get("status", 200))
                ctype = route.get("content_type", "application/msgpack")
                resp = build_body(route.get("body", {}), ctype)
                STATS["hit"] += 1
                matched = "routes"
            else:
                status = 200
                ctype = "application/msgpack"
                resp = DEFAULT_BODY
                STATS["unmatched"] += 1
                matched = "default"
                log("UNMATCHED  %-38s %-6s %s  (%d B)" % (host, method, path, len(body)))

            record_response(base, status, {"content_type": ctype}, resp, matched)

            if matched == "routes":
                log("HIT        %-38s %-6s %s -> %d B" % (host, method, path, len(resp)))
            writer.write(build_http1(status, resp, ctype))
            await writer.drain()

            if (headers.get("connection") or "").lower() == "close":
                break

    except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
        pass
    except Exception:
        STATS["err"] += 1
        log("Error while handling a connection:\n" + traceback.format_exc())
    finally:
        try:
            writer.close()
            await writer.wait_closed()
        except Exception:
            pass


def make_context(outdir):
    ctxs = {}
    for d in DOMAINS:
        crt = os.path.join(CERTS, "leaf", d + ".crt")
        key = os.path.join(CERTS, "leaf", d + ".key")
        if not (os.path.exists(crt) and os.path.exists(key)):
            log("Certificate missing: %s" % crt)
            continue
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain(crt, key)
        c.set_alpn_protocols(["h2", "http/1.1"])
        c.minimum_version = ssl.TLSVersion.TLSv1_2
        ctxs[d] = c

    if ctxs:
        first = ctxs[DOMAINS[0]]
        ctxs["127.0.0.1"] = first
        ctxs["localhost"] = first

    fallback = ctxs.get(DOMAINS[0])
    dcrt = os.path.join(CERTS, "leaf", "_default.crt")
    dkey = os.path.join(CERTS, "leaf", "_default.key")
    if os.path.exists(dcrt) and os.path.exists(dkey):
        c = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        c.load_cert_chain(dcrt, dkey)
        c.set_alpn_protocols(["h2", "http/1.1"])
        c.minimum_version = ssl.TLSVersion.TLSv1_2
        fallback = c
        log("Certificate for connections without SNI: _default (with loopback IP SANs)")
    else:
        log("_default certificate not found, connections without SNI use %s (the client may refuse it)" % DOMAINS[0])

    default = fallback
    if default is None:
        return None, None

    def sni_cb(sslsock, server_name, ctx):
        LAST_SNI["name"] = server_name
        if server_name and server_name in ctxs:
            sslsock.context = ctxs[server_name]
        return None

    default.sni_callback = sni_cb
    return default, ctxs


async def stats_loop():
    while True:
        await asyncio.sleep(30)
        log("STATS  requests %d | matched %d | unmatched %d | h2 %d | errors %d"
            % (STATS["req"], STATS["hit"], STATS["unmatched"], STATS["h2"], STATS["err"]))


async def amain(args):
    global LOG_FH
    os.makedirs(CAPTURE, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    LOG_FH = open(os.path.join(LOGS, "stub_%s.log" % time.strftime("%Y%m%d")), "a", encoding="utf-8")

    log("=" * 70)
    log("MHWilds Beta offline server starting")
    log("  bind      : %s:%d" % (args.host, args.port))
    log("  capture   : %s" % CAPTURE)
    log("  routes    : %s" % ROUTES)
    log("  tls       : %s" % ("off" if args.no_tls else "on (ALPN=h2,http/1.1)"))
    log("=" * 70)

    ctx = None
    if not args.no_tls:
        ctx, ctxs = make_context(CAPTURE)
        if ctx is None:
            log("No usable certificate, exiting. Run python _b/certs/make_certs.py first")
            return 2
        log("%d certificates loaded: %s" % (len(ctxs), ", ".join(sorted(ctxs.keys()))))

    server = await asyncio.start_server(handle, args.host, args.port, ssl=ctx)
    asyncio.create_task(stats_loop())

    addrs = ", ".join(str(s.getsockname()) for s in server.sockets)
    log("listening on %s" % addrs)

    async with server:
        await server.serve_forever()
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=443)
    ap.add_argument("--no-tls", action="store_true")
    args = ap.parse_args()
    try:
        return asyncio.run(amain(args))
    except KeyboardInterrupt:
        log("Ctrl-C received, exiting")
        return 0


if __name__ == "__main__":
    sys.exit(main())
