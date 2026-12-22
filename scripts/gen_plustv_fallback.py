#!/usr/bin/env python3
"""plustv-npoint.json generate — RC TV v2.43 ke +PlusTV live server ka static fallback.

Source: PlusTV npoint 9db02feba76eb297fc65 ka snapshot (942 ch, tokenless .mpd + clearkeys).
Role (app me fetchJioLive): Jio getMobileChannelList ki fresh API entries ke BACKUP URLs
+ npoint-only channels. Compact schema, sirf zaroori fields.
Usage: python3 scripts/gen_plustv_fallback.py /path/to/npoint-snapshot.json
"""
import json
import os
import sys

def main():
    src = sys.argv[1] if len(sys.argv) > 1 else "/tmp/npoint-plus.json"
    items = json.load(open(src))
    out = []
    for c in items:
        name = str(c.get("channel_name") or c.get("name") or "").strip()
        url = str(c.get("channel_url") or c.get("url") or "").strip()
        if not name or not url.startswith("http"):
            continue
        out.append({
            "channel_id": str(c.get("channel_id", "")).strip(),
            "channel_name": name,
            "channel_url": url,
            "channel_logo": str(c.get("channel_logo") or "").strip(),
            "channel_genre": str(c.get("channel_genre") or "").strip(),
            "language": str(c.get("language") or "").strip(),
            "keyId": str(c.get("keyId") or "").strip(),
            "key": str(c.get("key") or "").strip(),
        })
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dst = os.path.join(root, "plustv-npoint.json")
    json.dump(out, open(dst, "w"), ensure_ascii=False, separators=(",", ":"))
    with_key = sum(1 for o in out if o["keyId"] and o["key"])
    print(f"plustv-npoint.json: {len(out)} ch ({with_key} with clearkey) -> {dst}")

if __name__ == "__main__":
    main()
