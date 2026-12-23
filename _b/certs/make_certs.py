#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Make the local certificate authority (CA) and one server certificate per Capcom domain.

Writes _b/certs/ca/rootCA.crt and rootCA.key, _b/certs/leaf/<domain>.crt and .key, and _b/certs/leaf/_summary.txt.
An existing CA is used again and only missing certificates are added; --force makes a new CA (it has to be installed again).
"""
import argparse
import datetime
import ipaddress
import os
import sys

sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))


try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
except ImportError:
    print("cryptography is missing. Extract the whole ZIP again")
    sys.exit(2)

BASE = os.path.dirname(os.path.abspath(__file__))       # _b/certs
CA_DIR = os.path.join(BASE, "ca")
LEAF_DIR = os.path.join(BASE, "leaf")
CA_CRT = os.path.join(CA_DIR, "rootCA.crt")
CA_KEY = os.path.join(CA_DIR, "rootCA.key")

CA_CN = "MHWilds Beta Offline Root CA"
CA_ORG = "MHWilds Offline Kit"
CA_DAYS = 3650
LEAF_DAYS = 825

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

LOCAL_NAMES = ["localhost", "127.0.0.1"]

DEFAULT_CERT = "_default"
DEFAULT_IP_NAMES = ["127.1.33.7", "127.0.0.1", "127.0.0.2", "127.0.0.3", "127.0.0.4"]


def _is_ip(s):
    return s.replace(".", "").isdigit()


def cert_specs():
    specs = []
    for d in DOMAINS:
        dns, ips = [d], []
        if d == DOMAINS[0]:
            for n in LOCAL_NAMES:
                if n == d:
                    continue
                (ips if _is_ip(n) else dns).append(n)
        specs.append((d, dns, ips))
    specs.append((DEFAULT_CERT, DOMAINS + ["localhost"], list(DEFAULT_IP_NAMES)))
    return specs


def cert_usable(crt, dns_names, ip_names, now):
    nb = getattr(crt, "not_valid_before_utc", None)
    na = getattr(crt, "not_valid_after_utc", None)
    if nb is None:
        nb = crt.not_valid_before.replace(tzinfo=datetime.timezone.utc)
    if na is None:
        na = crt.not_valid_after.replace(tzinfo=datetime.timezone.utc)
    if now < nb or now >= na:
        return False
    try:
        san = crt.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        have_dns = set(san.get_values_for_type(x509.DNSName))
        have_ips = set(str(i) for i in san.get_values_for_type(x509.IPAddress))
        return set(dns_names) <= have_dns and set(ip_names) <= have_ips
    except Exception:
        return False

def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def write_key(path, key):
    with open(path, "wb") as f:
        f.write(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))


def load_or_make_ca(force):
    if (not force) and os.path.exists(CA_CRT) and os.path.exists(CA_KEY):
        with open(CA_CRT, "rb") as f:
            crt = x509.load_pem_x509_certificate(f.read())
        with open(CA_KEY, "rb") as f:
            key = serialization.load_pem_private_key(f.read(), password=None)
        print("Using the existing root certificate: %s" % CA_CN)
        return crt, key

    print("Creating the root certificate ...")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, CA_CN),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, CA_ORG),
    ])
    now = utcnow()
    crt = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=CA_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False,
            ), critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    os.makedirs(CA_DIR, exist_ok=True)
    with open(CA_CRT, "wb") as f:
        f.write(crt.public_bytes(serialization.Encoding.PEM))
    write_key(CA_KEY, key)
    print("  -> %s" % CA_CRT)
    print("  -> %s" % CA_KEY)
    return crt, key


def make_leaf(common_name, dns_names, ip_names, ca_crt, ca_key):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = utcnow()
    sans = [x509.DNSName(n) for n in dns_names]
    sans += [x509.IPAddress(ipaddress.ip_address(n)) for n in ip_names]

    crt = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, common_name),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, CA_ORG),
        ]))
        .issuer_name(ca_crt.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=LEAF_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=True, data_encipherment=False,
                key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False,
            ), critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    return crt, key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true",
                    help="recreate the root certificate too (then register it again with [1])")
    args = ap.parse_args()

    os.makedirs(CA_DIR, exist_ok=True)
    os.makedirs(LEAF_DIR, exist_ok=True)

    ca_crt, ca_key = load_or_make_ca(args.force)

    print("Checking the server certificates ...")
    summary = []
    made = 0
    specs = cert_specs()
    now = utcnow()
    for d, dns_names, ip_names in specs:
        crt_path = os.path.join(LEAF_DIR, d + ".crt")
        key_path = os.path.join(LEAF_DIR, d + ".key")
        crt = None
        status = None
        if (not args.force) and os.path.exists(crt_path) and os.path.exists(key_path):
            try:
                with open(crt_path, "rb") as f:
                    crt = x509.load_pem_x509_certificate(f.read())
                if cert_usable(crt, dns_names, ip_names, now):
                    status = "kept"
            except Exception:
                crt = None
        if status is None:
            status = "recreated" if crt is not None or os.path.exists(crt_path) else "created"
            crt, key = make_leaf(d, dns_names, ip_names, ca_crt, ca_key)
            with open(crt_path, "wb") as f:
                f.write(crt.public_bytes(serialization.Encoding.PEM))
            write_key(key_path, key)
            made += 1
        fp = crt.fingerprint(hashes.SHA1()).hex().upper()
        summary.append("  %-62s %s  SHA1=%s  expires=%s"
                       % (d, status, fp,
                          crt.not_valid_after_utc.strftime("%Y-%m-%d")
                          if hasattr(crt, "not_valid_after_utc")
                          else crt.not_valid_after.strftime("%Y-%m-%d")))
        print("  [%s] %s" % (status, d))

    ca_fp = ca_crt.fingerprint(hashes.SHA1()).hex().upper()
    lines = [
        "Certificates of the offline kit - summary",
        "Created: %s" % utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "",
        "Root certificate: %s" % CA_CRT,
        "  Subject : %s" % ca_crt.subject.rfc4514_string(),
        "  SHA1    : %s" % ca_fp,
        "",
        "Server certificates (%d, newly made this time: %d):" % (len(specs), made),
    ] + summary
    with open(os.path.join(LEAF_DIR, "_summary.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print()
    print("Root certificate SHA1: %s" % ca_fp)
    print("Register it as trusted (menu [1] does this automatically):")
    print('  certutil -addstore -user Root "%s"' % CA_CRT)
    print("Summary: %s" % os.path.join(LEAF_DIR, "_summary.txt"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
