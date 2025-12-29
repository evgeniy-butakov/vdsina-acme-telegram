#!/usr/bin/env python3
import os, sys, time, json, socket, random
import requests
try:
    import dns.resolver
    import dns.exception
except Exception as e:
    print("dnspython is required. Ensure it's installed from requirements.txt", file=sys.stderr)
    raise

BASE = os.environ.get("VDSINA_API_BASE", "https://userapi.vdsina.ru")
AUTH_TOKEN = os.environ.get("VDSINA_TOKEN", "").strip()
EMAIL = os.environ.get("VDSINA_EMAIL", "").strip()
PASSWORD = os.environ.get("VDSINA_PASSWORD", "").strip()

SLEEP_SECONDS = int(os.environ.get("DNS_PROPAGATION_SLEEP", "30"))
POLL_TIMEOUT = int(os.environ.get("DNS_POLL_TIMEOUT", "120"))
POLL_INTERVAL = float(os.environ.get("DNS_POLL_INTERVAL", "2"))
REQUIRE_ALL = os.environ.get("DNS_POLL_REQUIRE_ALL", "0").lower() in ("1","true","yes")
VDSINA_NS_ENV = os.environ.get("VDSINA_NS", "").strip()

CLEAN_ALL = os.environ.get("DNS_CLEAN_ALL", "0").lower() in ("1","true","yes")

SESSION = requests.Session()
SESSION.headers.update({"Content-Type": "application/json"})

def _with_retries(fn, *args, **kwargs):
    tries = int(os.environ.get("VDSINA_RETRIES","5"))
    base = float(os.environ.get("VDSINA_RETRY_BASE","0.5"))
    last = None
    for attempt in range(1, tries+1):
        try:
            return fn(*args, **kwargs)
        except requests.RequestException as e:
            last = e
            if attempt == tries:
                raise
            wait = base * (2 ** (attempt-1)) + random.uniform(0, 0.2)
            print(f"[retry] {e} — attempt {attempt}/{tries}, wait {wait:.1f}s", file=sys.stderr)
            time.sleep(wait)
    if last:
        raise last

def _get(url, **kw):    return _with_retries(SESSION.get, url, **kw)
def _post(url, **kw):   return _with_retries(SESSION.post, url, **kw)
def _delete(url, **kw): return _with_retries(SESSION.delete, url, **kw)

def api_headers():
    token = AUTH_TOKEN or get_token()
    return {"Authorization": token}

def get_token():
    if not EMAIL or not PASSWORD:
        raise SystemExit("Need VDSINA_TOKEN or VDSINA_EMAIL/VDSINA_PASSWORD")
    r = _post(f"{BASE}/v1/auth", data=json.dumps({"email": EMAIL, "password": PASSWORD}), timeout=30)
    r.raise_for_status()
    data = r.json()
    if data.get("status") != "ok":
        raise SystemExit(f"Auth error: {data}")
    return data["data"]["token"]

def find_dns_service_id(domain: str) -> int:
    r = _get(f"{BASE}/v1/dns", headers=api_headers(), timeout=30)
    r.raise_for_status()
    arr = r.json().get("data", [])
    for item in arr:
        if (item.get("name") or "").rstrip(".").lower() == domain.rstrip(".").lower():
            return int(item["id"])
    raise SystemExit(f"Domain {domain} not found in VDSina DNS. Add the domain in provider panel.")

def list_records(service_id: int):
    r = _get(f"{BASE}/v1/dns.record/{service_id}", headers=api_headers(), timeout=30)
    r.raise_for_status()
    return r.json().get("data", [])

def normalize_txt(v: str) -> str:
    v = str(v or "").strip()
    if len(v) >= 2 and ((v[0] == v[-1] == '"') or (v[0] == v[-1] == "'")):
        v = v[1:-1]
    return v

def host_matches(rec_host: str, base_domain: str) -> bool:
    h = (rec_host or "").rstrip(".").lower()
    return h in ("_acme-challenge", f"_acme-challenge.{base_domain.lower()}")

def resolve_ips(host: str):
    ips = []
    for family in (socket.AF_INET, socket.AF_INET6):
        try:
            infos = socket.getaddrinfo(host, None, family, socket.SOCK_DGRAM)
            for ai in infos:
                ip = ai[4][0]
                if ip not in ips:
                    ips.append(ip)
        except Exception:
            pass
    return ips

def get_authoritative_ns(base_domain: str):
    if VDSINA_NS_ENV:
        hosts = [h.strip().rstrip(".") for h in VDSINA_NS_ENV.split(",") if h.strip()]
    else:
        try:
            ans = dns.resolver.resolve(base_domain, 'NS')
            hosts = [str(r.target).rstrip(".") for r in ans]
        except Exception as e:
            print(f"[poll] Failed to fetch NS for {base_domain}: {e}", file=sys.stderr)
            hosts = []
    ns_ips = []
    for h in hosts:
        ips = resolve_ips(h)
        if not ips:
            print(f"[poll] Failed to resolve NS IPs for {h}", file=sys.stderr)
        ns_ips.extend([ip for ip in ips if ip not in ns_ips])
    return ns_ips

def txt_present_on_ns(fqdn: str, token: str, ns_ip: str) -> bool:
    resolver = dns.resolver.Resolver(configure=False)
    resolver.timeout = 3.0
    resolver.lifetime = 5.0
    resolver.nameservers = [ns_ip]
    try:
        ans = resolver.resolve(fqdn, 'TXT')
        for rr in ans:
            try:
                parts = [p.decode() if isinstance(p, (bytes, bytearray)) else str(p) for p in rr.strings]
            except Exception:
                t = rr.to_text().strip()
                if t.startswith('"') and t.endswith('"'):
                    parts = [t.strip('"')]
                else:
                    parts = [p.strip('"') for p in t.split(' "')]
            for val in parts:
                if normalize_txt(val) == normalize_txt(token):
                    return True
    except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer, dns.resolver.Timeout, dns.exception.DNSException):
        return False
    return False

def wait_token_on_authoritative_ns(fqdn: str, token: str, base_domain: str) -> bool:
    ns_ips = get_authoritative_ns(base_domain)
    if not ns_ips:
        print(f"[poll] NS are not resolved — fallback passive sleep {SLEEP_SECONDS}s", file=sys.stderr)
        time.sleep(SLEEP_SECONDS)
        return False
    deadline = time.time() + POLL_TIMEOUT
    last_seen = {ip: False for ip in ns_ips}
    print(f"[poll] Waiting for TXT on authoritative NS for {fqdn}: {ns_ips} (require_all={REQUIRE_ALL})")
    while time.time() < deadline:
        all_ok, any_ok = True, False
        for ip in ns_ips:
            ok = txt_present_on_ns(fqdn, token, ip)
            last_seen[ip] = ok
            if ok: any_ok = True
            else:  all_ok = False
        if (REQUIRE_ALL and all_ok) or ((not REQUIRE_ALL) and any_ok):
            print(f"[poll] Ready: {last_seen}")
            return True
        time.sleep(POLL_INTERVAL)
    print(f"[poll] Timeout ({POLL_TIMEOUT}s). State: {last_seen}", file=sys.stderr)
    return False

def create_txt(service_id: int, host: str, value: str, base_domain: str) -> int:
    payload = {"host": host, "type": "TXT", "value": value}
    r = _post(f"{BASE}/v1/dns.record/{service_id}", headers=api_headers(), data=json.dumps(payload), timeout=30)
    r.raise_for_status()
    for rec in list_records(service_id):
        if rec.get("type") == "TXT" and (rec.get("host") or "").lower().rstrip(".") in (host.lower(), f"{host.lower()}.{base_domain.lower()}") and normalize_txt(rec.get("value","")) == normalize_txt(value):
            return int(rec["id"])
    return 0

def delete_record(record_id: int):
    r = _delete(f"{BASE}/v1/dns.record/{record_id}", headers=api_headers(), timeout=30)
    r.raise_for_status()

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("usage: dns_hook.py present|cleanup")
        sys.exit(1)

    action = sys.argv[1]
    domain = os.environ["CERTBOT_DOMAIN"]
    validation = os.environ.get("CERTBOT_VALIDATION", "")
    base_domain = domain[2:] if domain.startswith("*.") else domain
    host = "_acme-challenge"
    fqdn = f"_acme-challenge.{base_domain}"

    service_id = find_dns_service_id(base_domain)

    if action == "present":
        rec_id = create_txt(service_id, host, validation, base_domain)
        appeared = wait_token_on_authoritative_ns(fqdn, validation, base_domain)
        if not appeared and SLEEP_SECONDS > 0:
            print(f"[present] Extra wait {SLEEP_SECONDS}s (fallback)...")
            time.sleep(SLEEP_SECONDS)
        print(f"[present] TXT created (id={rec_id})")
    elif action == "cleanup":
        recs = list_records(service_id)
        want = normalize_txt(validation)
        candidates = [r for r in recs if r.get("type") == "TXT" and host_matches(r.get("host"), base_domain)]
        deleted = []
        for rec in candidates:
            try:
                if normalize_txt(rec.get("value","")) == want and want:
                    delete_record(int(rec["id"]))
                    deleted.append(rec["id"])
            except requests.RequestException as e:
                print(f"[cleanup] warn: delete failed for id={rec.get('id')}: {e}", file=sys.stderr)
        if not deleted and CLEAN_ALL:
            for rec in candidates:
                try:
                    delete_record(int(rec["id"]))
                    deleted.append(rec["id"])
                except requests.RequestException as e:
                    print(f"[cleanup] warn: delete failed for id={rec.get('id')}: {e}", file=sys.stderr)
        if deleted:
            print(f"[cleanup] TXT removed id={deleted}")
        else:
            print("[cleanup] nothing removed (record not found). Set DNS_CLEAN_ALL=1 for full cleanup.")
    else:
        raise SystemExit("unknown action")
