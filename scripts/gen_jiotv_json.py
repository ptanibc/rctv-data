#!/usr/bin/env python3
"""RC TV JioTV+ server ka jiotv.json REGENERATE + IPTV jiotvplus-india.m3u ke dead
license URLs patch karo.

ROOT CAUSE (jo fix ho raha hai):
  JioTV ne jiotvpllive.cdn.jio.com streams pe Akamai signed-token auth (__hdnea__, 6h expiry)
  daal diya. Purane jiotv.json ke bare tokenless .mpd URLs ab dead hain.
  sflex ka redirector (sflex.fun/Sflex-Jio/{id}/manifest.m3u8|mpd) HAR REQUEST pe fresh token
  ke saath redirect karta hai (koi UA-gate nahi — verify kiya) — isliye uske URLs static file
  me bhi hamesha live rehte hain.

FIX:
  1. jiotv.json: URLs → sflex redirector (fresh token har play pe); license (kid:key inline
     clearkey) jiotv-keys.json (original 864 ch ke keys, stable file — kabhi overwrite nahi
     hoti) se NAME-MATCH karke sirf .mpd entries pe. m3u8 (HLS) pe clearkey nahi lagta.
  2. jiotvplus-india.m3u: dead `#KODIPROP:inputstream.adaptive.license_key=https://sflex.fun/
     keylicense/ID` (404) → inline `kid:key` hex (RC TV parser dono formats support karta hai).

CI (--ci): repo root me likhta hai; fetch fail ho to purana data rehta hai.
"""
import json
import os
import re
import subprocess
import sys

FRESH_URL = "https://sflex.fun/Sflex-Jio/ZioTvPlus.php"
UA_STREAMFLEX = "Mozilla/5.0 (StreamFlex0719; U; Linux; C)"
UA_GENERIC = "Mozilla/5.0 (Linux; Android 9; Mi TV) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"

HERE = os.path.dirname(os.path.abspath(__file__))
OUTDIR = HERE + "/.." if "--ci" in sys.argv else "/tmp/iptv-src"
KEYS_FILE = os.path.join(OUTDIR, "jiotv-keys.json")
os.makedirs(OUTDIR, exist_ok=True)

RG_GROUP = re.compile(r'group-title="([^"]*)"')
RG_LOGO = re.compile(r'tvg-logo="([^"]*)"')
RG_TVGID = re.compile(r'tvg-id="([^"]*)"')
RG_KEY = re.compile(r"^inputstream\.adaptive\.license_key=(.+)$", re.I)


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def fetch_fresh() -> str | None:
    for ua in (UA_STREAMFLEX, UA_GENERIC):
        for _ in range(3):
            p = "/tmp/_jio_fetch.tmp"
            r = subprocess.run(["curl", "-s", "--max-time", "120", "-A", ua, FRESH_URL, "-o", p])
            if r.returncode != 0 or not os.path.exists(p) or os.path.getsize(p) < 10000:
                continue
            head = open(p, encoding="utf-8", errors="replace").read(400).lower()
            if "#extm3u" not in head or "google.com" in head:
                continue
            return open(p, encoding="utf-8", errors="replace").read()
    return None


def load_keys() -> dict:
    """jiotv-keys.json: {'name normalized': license}. Agar nahi hai to current jiotv.json
    (original 864-ch wala) se banao — ek hi baar."""
    if os.path.exists(KEYS_FILE):
        return json.load(open(KEYS_FILE))
    src = json.load(open(os.path.join(OUTDIR, "jiotv.json")))
    keys = {}
    for c in src:
        lic = (c.get("license") or "").strip()
        if lic and ":" in lic and "http" not in lic:
            keys[norm(c["name"])] = lic
    json.dump(keys, open(KEYS_FILE, "w"), ensure_ascii=False)
    print(f"keymap banaya: {len(keys)} channels ke keys -> {KEYS_FILE}")
    return keys


def parse_fresh(text: str):
    """Fresh ZioTvPlus entries: (name, url, logo, group, tvg_id)."""
    entries = []
    cur = None
    for ln in text.splitlines():
        t = ln.strip()
        if t.startswith("#EXTINF"):
            name = t.split(",")[-1].strip()
            cur = {
                "name": name,
                "url": "",
                "logo": (RG_LOGO.search(t).group(1) if RG_LOGO.search(t) else ""),
                "group": (RG_GROUP.search(t).group(1) if RG_GROUP.search(t) else ""),
                "tvg_id": (RG_TVGID.search(t).group(1) if RG_TVGID.search(t) else ""),
            }
        elif t.startswith("#"):
            if cur:
                m = RG_KEY.match(t.removeprefix("#KODIPROP:").strip())
                if m:
                    cur["lic_url"] = m.group(1).strip()
        elif t and cur:
            cur["url"] = t
            entries.append(cur)
            cur = None
    return entries


def main():
    text = fetch_fresh()
    if text is None:
        print("FETCH FAIL — purana jiotv.json safe rehta hai")
        sys.exit(1)
    keys = load_keys()
    entries = parse_fresh(text)
    print(f"fresh ZioTvPlus: {len(entries)} channels")

    out, mpd_key, mpd_nok, m3u8_n = 0, 0, 0, 0
    new_json = []
    for e in entries:
        if not e["url"] or "sflex.fun" not in e["url"]:
            continue
        is_mpd = e["url"].endswith(".mpd")
        lic = keys.get(norm(e["name"]), "") if is_mpd else ""
        if is_mpd and lic:
            mpd_key += 1
        elif is_mpd:
            mpd_nok += 1
        else:
            m3u8_n += 1
        new_json.append({
            "id": e["tvg_id"] or norm(e["name"])[:20],
            "url": e["url"],
            "logo": e["logo"],
            "name": e["name"],
            "category": e["group"] or "Entertainment",
            "license": lic,
        })
    json.dump(new_json, open(os.path.join(OUTDIR, "jiotv.json"), "w"), ensure_ascii=False, indent=1)
    print(f"jiotv.json: {len(new_json)} ch (m3u8 {m3u8_n}, mpd+key {mpd_key}, mpd-no-key {mpd_nok})")

    # IPTV static m3u patch: dead keylicense URL → inline kid:key
    m3u_path = os.path.join(OUTDIR, "jiotvplus-india.m3u")
    patched, kept = 0, 0
    if os.path.exists(m3u_path):
        lines = open(m3u_path, encoding="utf-8").read().splitlines()
        out_l, cur_name = [], None
        for ln in lines:
            t = ln.strip()
            if t.startswith("#EXTINF"):
                cur_name = t.split(",")[-1].strip()
            elif t.startswith("#") and "license_key=" in t and "sflex.fun/keylicense" in t:
                k = keys.get(norm(cur_name or ""))
                if k:
                    out_l.append("#KODIPROP:inputstream.adaptive.license_key=" + k)
                    patched += 1
                    continue
                kept += 1
            out_l.append(ln)
        open(m3u_path, "w", encoding="utf-8", newline="\n").write("\n".join(out_l) + "\n")
        print(f"jiotvplus-india.m3u: {patched} license inline-patch, {kept} bina-key (URL rehta hai)")
    print("MATCHING sample:", [c["name"] for c in new_json[:6]])


if __name__ == "__main__":
    main()
