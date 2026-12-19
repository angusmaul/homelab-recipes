"""Push the window aircon automations (aircon.yaml) to Home Assistant, with a diff first.

    python aircon_deploy.py --set __AIRCON_CLIMATE__=climate.x --set __ROOM_TEMP__=sensor.y ...
    python aircon_deploy.py --set ... --apply

Needs HA_URL and HA_TOKEN (a long-lived access token) in the environment. The token is never printed.

Dry-run by default. Refuses if a __PLACEHOLDER__ is left, if any entity the rules name doesn't exist
in HA (create the helpers first), or if any rule sets a mode other than cool, fan_only or off.
"""
import argparse
import difflib
import json
import os
import pathlib
import re
import sys
import urllib.error
import urllib.request

import yaml

BASE = os.environ["HA_URL"].rstrip("/") + "/api"
HDR = {"Authorization": "Bearer " + os.environ["HA_TOKEN"], "Content-Type": "application/json"}
DOMAINS = ("climate", "number", "sensor", "binary_sensor", "input_boolean", "input_number", "input_select",
           "input_datetime")


def req(path, data=None, method="GET"):
    body = json.dumps(data).encode() if data is not None else None
    r = urllib.request.Request(BASE + path, data=body, headers=HDR, method=method)
    try:
        with urllib.request.urlopen(r, timeout=30) as resp:
            return resp.status, json.load(resp)
    except urllib.error.HTTPError as e:
        return e.code, None


def dump(obj):
    return yaml.safe_dump(obj, sort_keys=True, allow_unicode=True, width=100).splitlines(keepends=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", action="append", default=[], metavar="__NAME__=entity_id")
    ap.add_argument("--apply", action="store_true")
    a = ap.parse_args()

    src = pathlib.Path(__file__).with_name("aircon.yaml").read_text(encoding="utf-8")
    for pair in a.set:
        key, _, val = pair.partition("=")
        if not re.fullmatch(r"__[A-Z_]+__", key) or not re.fullmatch(r"(?:%s)\.[a-z0-9_]+" % "|".join(DOMAINS), val):
            sys.exit(f"refusing: --set wants __NAME__=entity_id with a domain in {DOMAINS}, got {pair!r}")
        src = src.replace(key, val)
    left = sorted(set(re.findall(r"__[A-Z_]+__", src)))
    if left:
        sys.exit(f"refusing: unsubstituted placeholders {left}")
    cfg = yaml.safe_load(src)
    body_text = src.split("\nautomations:", 1)[1]   # entities named by the rules, not the header
    body_text = "\n".join(l for l in body_text.splitlines() if "action:" not in l)   # not services
    named = set(re.findall(r"\b(?:%s)\.[a-z0-9_]+" % "|".join(DOMAINS), body_text))
    code, states = req("/states")
    if code != 200:
        sys.exit(f"refusing: HA returned {code} for /states; check HA_URL and HA_TOKEN")
    have = {s["entity_id"] for s in states}
    missing = sorted(named - have)
    if missing:
        sys.exit(f"refusing: not in HA: {missing}")
    print(f"ok  all {len(named)} entities exist")

    # Cooling only: no rule may ask for heat, heat_cool (auto) or dry. climate.turn_on is refused
    # too, because it resumes the unit's LAST mode, which could be heat.
    def walk(node):
        if isinstance(node, dict):
            yield node
            for v in node.values():
                yield from walk(v)
        elif isinstance(node, list):
            for v in node:
                yield from walk(v)
    bad = []
    for body in cfg["automations"]:
        for n in walk(body):
            act = n.get("action") or n.get("service")
            if act == "climate.turn_on":
                bad.append(f"{body['id']}: climate.turn_on")
            if act in ("climate.set_hvac_mode", "climate.set_temperature"):
                mode = (n.get("data") or {}).get("hvac_mode")
                if mode is not None and str(mode) not in ("cool", "fan_only", "off"):
                    bad.append(f"{body['id']}: {act} hvac_mode {mode!r}")
    if bad:
        sys.exit(f"refusing: cooling only, but a rule asks for another mode: {bad}")
    print("ok  every hvac_mode a rule sets is cool, fan_only or off")

    for body in cfg["automations"]:
        oid = body["id"]
        code, live = req(f"/config/automation/config/{oid}")
        live = live if code == 200 else {}
        diff = list(difflib.unified_diff(dump(live), dump(body), f"live/{oid}", f"repo/{oid}"))
        print(f"\n=== automation {oid}: {'NEW' if not live else ('changed' if diff else 'unchanged')}")
        if live:
            sys.stdout.writelines(diff)
        if a.apply and diff:
            code, resp = req(f"/config/automation/config/{oid}", body, "POST")
            print(f"--> POST {code} {resp}")
            if code != 200:
                sys.exit("write failed")
    if not a.apply:
        print("\n(dry run -- re-run with --apply to write)")


if __name__ == "__main__":
    main()
