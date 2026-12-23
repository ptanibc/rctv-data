#!/usr/bin/env python3
"""hdstream-jio.json generate — HD-STREAM (10).apk ke tv_channels.json ka curated RC TV version.

Sirf *.jio.com stream URLs rakho (jiotvpllive/jiotvmblive/nw18live — tokenless, India me
chalte hain; baaki domains ke tokens Nov 2026 expire = dead, sandbox se 403 verify).
Expired cookies strip (RC TV khud +PlusTV live API/worker se fresh tokens leta hai),
drm.keyId/key ko top-level hoist (map()/buildLicense native), backup = alternate CDN URL.
Usage: python3 scripts/gen_hdstream.py /path/to/tv_channels.json
"""
import json
import os
import sys

JIO_HOSTS = ("jiotvpllive.cdn.jio.com", "jiotvmblive.cdn.jio.com", "nw18live.cdn.jio.com")

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "/tmp/hds/assets/tv_channels.json"
    ch = json.load(open(src, encoding="utf-8-sig"))["channels"]
    out, seen = [], {}
    for c in ch:
        url = str(c.get("streamUrl") or c.get("url") or "").strip()
        host = url.split("/")[2] if url.startswith("http") and len(url.split("/")) > 2 else ""
        if host not in JIO_HOSTS:
            continue
        name = str(c.get("name") or c.get("title") or "").strip()
        if not name:
            continue
        drm = c.get("drm") or {}
        kid, k = str(drm.get("keyId") or "").strip(), str(drm.get("key") or "").strip()
        entry = {
            "channel_id": str(c.get("id") or "").strip(),
            "channel_name": name,
            "url": url,
            "channel_logo": str(c.get("logo") or "").strip(),
            "category": str(c.get("category") or "").strip(),
            "keyId": kid,
            "key": k,
        }
        prev = seen.get(name.lower())
        if prev:
            # same channel doosre CDN pe — pehli entry ka backup bana do (name dedupe safe)
            if not prev.get("url_backup"):
                prev["url_backup"] = url
            continue
        seen[name.lower()] = entry
        out.append(entry)
    # mblive pehle sort (naya CDN, jtv39 author ne bina token ship kiya tha) — backup cross-set
    for e in out:
        b = e.get("url_backup")
        if b and "jiotvmblive" in e["url"] and "jiotvmblive" in b:
            pass
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dst = os.path.join(root, "hdstream-jio.json")
    json.dump(out, open(dst, "w"), ensure_ascii=False, separators=(",", ":"))
    keys = sum(1 for o in out if o["keyId"] and o["key"])
    hosts = {}
    for o in out:
        h = o["url"].split("/")[2]
        hosts[h] = hosts.get(h, 0) + 1
    print(f"hdstream-jio.json: {len(out)} ch ({keys} with clearkey) hosts={hosts} -> {dst}")

if __name__ == "__main__":
    main()
