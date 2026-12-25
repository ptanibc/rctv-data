#!/usr/bin/env python3
"""RC TV — combined single M3U: RC TV v2.48 ke saare M3U IPTV sources ko merge karke
EK file banata hai (3rd party players ke liye). Har channel ke group-title me SOURCE
tag aage lagta hai (jaise "01-HDSTREAM-allino2 | Sports") — taaki user player me
group-filter se test kar sake kaunsa source chalta hai.

Rules:
- Sirf M3U-format sources (JioTV live API JSON entries tokened per-session hote hain —
  static file me bekaar, isliye include nahi).
- Per-source dedupe by naam (first wins); CROSS-source dupes JAAN-BOOJH ke rakhe —
  user ko source-wise compare test karna hai.
- #EXTVLCOPT/#KODIPROP/#EXTHTTP header lines entry ke saath preserve.
- Fail-safe: koi source fetch fail ho to skip; <3 sahi hue to exit 1 (purani file safe).
"""
import ssl
import sys
import gzip
import io
import re
import urllib.request
from datetime import datetime, timezone

UA = "Mozilla/5.0 (Linux; Android 9; Mi TV) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
CTX = ssl.create_default_context()
CTX.check_hostname = False
CTX.verify_mode = ssl.CERT_NONE

SOURCES = [
    ("01-HDSTREAM-allino2", "https://allinonereborn2.online/jiotv-m3u/jtv3889.m3u8"),
    ("02-HDSTREAM-eliteyash", "https://eliteyashm3u.mehengipadegi.workers.dev/"),
    ("03-HDSTREAM-ppx-jiotv", "https://premiumplugx.live/jiotv/playlist.php"),
    ("04-HDSTREAM-sony1", "https://raw.githubusercontent.com/sportlive18/Sonyliv-Playlist-Autoupdate/main/sony.m3u"),
    ("05-HDSTREAM-sony2", "https://premiumplugx.com/sony2/playlist.php?m3u"),
    ("06-SFLEX-jiotvplus", "https://raw.githubusercontent.com/ptanibc/rctv-data/main/jiotvplus-india.m3u"),
    ("07-SFLEX-airtel", "https://raw.githubusercontent.com/ptanibc/rctv-data/main/airtel-india.m3u"),
    ("08-IPTVORG-india", "https://raw.githubusercontent.com/ptanibc/rctv-data/main/iptvorg-india.m3u"),
    ("09-PPX-jiotv-proxy", "https://premiumplugx.net"),
    ("10-PPX-stb-live", "https://premiumplugx.live/stb/playlist.php"),
    ("11-PPX-stb-proxy", "https://stb.premiumplugx.net/"),
]

HDR_LINES = ("#EXTVLCOPT", "#KODIPROP", "#EXTHTTP", "#EXTGRP")
EXTINF_RE = re.compile(r'^#EXTINF[:-]?(\d*)\s*(.*),(.*)$')


def fetch(url):
    import time
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url)
            req.add_header("User-Agent", UA)
            with urllib.request.urlopen(req, timeout=30, context=CTX) as r:
                b = r.read(3000000)
                if r.headers.get("Content-Encoding") == "gzip":
                    b = gzip.GzipFile(fileobj=io.BytesIO(b)).read()
                return b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            last = e
            if e.code in (503, 429):
                print(f"  [retry {attempt+1}] {url.split('/')[2]}: HTTP {e.code} — 20s wait", flush=True)
                time.sleep(20)
                continue
            raise
    raise last


def parse(text, tag):
    """[(extinf_line, [hdr lines], url), ...] + per-source dedupe by naam."""
    out, seen, name, attrs, hdrs = [], set(), None, "", []
    for ln in text.splitlines():
        t = ln.strip()
        if t.startswith("#EXTINF"):
            m = EXTINF_RE.match(t)
            if m:
                attrs, name = m.group(2).strip(), m.group(3).strip()
                hdrs = []
            continue
        if name is None:
            continue
        if t.startswith(HDR_LINES):
            hdrs.append(t)
            continue
        if t and not t.startswith("#"):
            key = name.lower()
            if key not in seen and t.startswith(("http://", "https://", "rtmp://")):
                seen.add(key)
                # group-title: source tag | original group
                gm = re.search(r'group-title="([^"]*)"', attrs)
                orig = gm.group(1).strip() if gm else ""
                label = f"{tag} | {orig}" if orig and orig != "Undefined" else tag
                # source ke standalone "-1" tokens hatao (allino2 "#EXTINF:-1 -1 ..." style)
                attrs = " ".join(tok for tok in attrs.split() if tok != "-1").strip()
                new_attrs = re.sub(r'group-title="[^"]*"\s*', "", attrs).strip()
                new_extinf = f'#EXTINF:-1 {new_attrs} group-title="{label}",{name}'.replace("  ", " ").strip()
                out.append((new_extinf, hdrs, t))
            name, hdrs = None, []
    return out


def main(out_path):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    all_entries, report = [], []
    for tag, url in SOURCES:
        try:
            text = fetch(url)
            if "#EXTINF" not in text[:4000]:
                raise ValueError("not an m3u playlist")
            entries = parse(text, tag)
            if not entries:
                raise ValueError("0 channels parsed")
            all_entries.extend(entries)
            report.append(f"#   {tag}: {len(entries)} ch  OK")
            print(f"[{tag}] {len(entries)} ch OK")
        except Exception as e:
            report.append(f"#   {tag}: SKIP ({type(e).__name__}: {str(e)[:60]})")
            print(f"[{tag}] SKIP {type(e).__name__}: {str(e)[:60]}")
    if len([r for r in report if "OK" in r]) < 3:
        print("FAIL: <3 sources fetched — file nahi likhi (purani safe)")
        sys.exit(1)

    lines = [
        "#EXTM3U",
        "# RC TV — COMBINED IPTV (v2.48 sources) — ek hi file, saare sources",
        f"# Generated: {now}",
        "# Test tip: player me GROUP se filter karo — har group = ek source link.",
        "# WARNING: 02-eliteyash / 04-sony1 / 05-sony2 ke URLs me 3-6h wale tokens hote hain;",
        "#          agar ye groups dead dikhe to token expiry hai — hosted link (auto-refresh 6h) use karo:",
        "#          https://raw.githubusercontent.com/ptanibc/rctv-data/main/iptv-combined.m3u",
    ]
    lines += report
    for extinf, hdrs, url in all_entries:
        lines.append(extinf)
        lines.extend(hdrs)
        lines.append(url)
    content = "\n".join(lines) + "\n"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(content)
    print(f"WROTE {out_path}: {len(all_entries)} channels, {len(content)} bytes")
    print("\n".join(report))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "iptv-combined.m3u")
