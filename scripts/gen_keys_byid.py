#!/usr/bin/env python3
"""jiotv-keys-byid.json generate — RC TV ke naye +PlusTV Live server (JioTV live API) ke
clearkey lookups ke liye. Keys = channel_id + normalized-naam dono formats me.

Sources (STATIC clearkeys — rotate nahi hote, isliye file one-time):
  - jiotv-keys.json (839 naam-keyed, purane jiotv.json + PlusTV npoint ka union)
  - rctv-data/jiotv.json (id + license)
  - PlusTV npoint 9db02f (channel_id + keyId/key)
Usage: python3 scripts/gen_keys_byid.py [--ci]  (repo root me likhta hai)
"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE + "/.." if "--ci" in sys.argv else os.getcwd()


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", str(s).lower())


def main():
    keys = json.load(open(os.path.join(ROOT, "jiotv-keys.json")))  # norm-naam -> license
    byid = {}

    def put(key: str, lic: str, name: str):
        key = key.strip()
        if not key or not lic or ":" not in lic or "http" in lic:
            return
        o = byid.setdefault(key, {"license": lic, "name": name})
        if not o.get("license"):
            o["license"] = lic
        if name:
            o["name"] = name

    # purane jiotv.json: id + license
    src = os.path.join(ROOT, "jiotv.json")
    if os.path.exists(src):
        for c in json.load(open(src)):
            lic = (c.get("license") or "").strip()
            cid = str(c.get("id") or "").strip()
            if cid and lic:
                put(cid, lic, c.get("name", ""))
                put(norm(c.get("name", "")), lic, c.get("name", ""))

    # PlusTV npoint (agar cached copy available): channel_id + keyId/key
    for p in ("/tmp/npoint-plus.json", os.path.join(ROOT, "plustv-npoint-cache.json")):
        if os.path.exists(p):
            try:
                for c in json.load(open(p)):
                    kid, k = str(c.get("keyId", "")).strip(), str(c.get("key", "")).strip()
                    lic = f"{kid}:{k}" if kid and k and ":" not in kid else ""
                    if lic:
                        put(str(c.get("channel_id", "")).strip(), lic, str(c.get("channel_name") or c.get("name") or ""))
                        put(norm(c.get("channel_name") or c.get("name") or ""), lic, str(c.get("channel_name") or ""))
            except Exception as e:
                print(f"warn: {p}: {e}")

    # naam-keyed (jiotv-keys.json) entries bhi daalo — app name-fallback isi file se karega
    name_src = json.load(open(os.path.join(ROOT, "jiotv-keys.json")))
    for n, lic in name_src.items():
        if n:
            put(n, lic, n)

    out = os.path.join(ROOT, "jiotv-keys-byid.json")
    json.dump(byid, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
    ids = sum(1 for k in byid if k.isdigit())
    print(f"jiotv-keys-byid.json: {len(byid)} keys ({ids} channel_id, {len(byid)-ids} naam) -> {out}")


if __name__ == "__main__":
    main()
