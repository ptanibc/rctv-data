#!/usr/bin/env python3
"""RC TV IPTV ke 4 sflex sources ka India-only PRE-FILTERED static m3u generator.

- jiotvplus (sflex ZioTvPlus.php): StreamFlex UA chahiye (generic UA ko google.com pe 302 karta
  hai — isi wajah se RC TV ka JioTv+ server toota hua tha). JioTV = Indian content; sirf
  foreign-name guard (exception: 'India News UP UK' = Uttar Pradesh/Uttarakhand, Indian hai).
- airtel (Artl-Digital): already India-only (163 ch, 9 Indian groups) — name-guard.
- vzy (SFlex-Vzy): 131 ch — name-guard (Sanskar UK/USA drop hote hain).
- starshare (SFlex-StarShare): 39 India-group allow-list + name-guard (v2.38 logic).

CI mode (--ci): file repo root me likhta hai; fetch fail ho to PURANA file rehta hai (stale
bachata hai), exit 0. Run inside rctv-data checkout.
"""
import os
import re
import subprocess
import sys
from collections import Counter

SOURCES = {
    "jiotvplus": "https://sflex.fun/Sflex-Jio/ZioTvPlus.php",
    "airtel": "https://sflex.fun/Artl-Digital/playlist.php",
    "vzy": "https://sflex.fun/SFlex-Vzy/playlist.php",
    "starshare": "https://sflex.fun/SFlex-StarShare/playlist.php",
}
UA_GENERIC = "Mozilla/5.0 (Linux; Android 9; Mi TV) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"
UA_STREAMFLEX = "Mozilla/5.0 (StreamFlex0719; U; Linux; C)"

STARSHARE_INDIA_GROUPS = {
    "ASSAMESE | TV", "BENGALI | MOVIES 24/7", "BENGALI | TV", "BIGG BOSS 24X7", "BHOJPURI | TV",
    "GUJARATI | TV", "HINDI | AMAZON MOVIES 24/7", "HINDI | MOVIES & ACTORS 24/7",
    "HINDI | MOVIES 24/7", "HINDI | NETFLIX MOVIES 24/7", "HINDI | SINGERS 24/7",
    "HINDI | WEB SERIES 24/7", "INDIA | ACTIVE", "INDIA | DOCUMENTARY", "INDIA | ENGLISH MOVIES",
    "INDIA | ENTERTAINMENT", "INDIA | HINDI MOVIES", "INDIA | KIDS", "INDIA | MUSIC",
    "INDIA | NEWS", "INDIA | SD", "KANNADA | MOVIES 24/7", "KANNADA | TV",
    "MALAYALAM | ENTERTAINMENT", "MALAYALAM | MOVIES", "MALAYALAM | NEWS", "MALAYALAM | SONGS",
    "MARATHI | TV", "ODIA | TV", "PUNJABI | MOVIES 24/7", "PUNJABI | SINGERS 24/7",
    "PUNJABI | TV", "SPORTS | INDIA", "TAMIL | ENTERTAINMENT", "TAMIL | MOVIES",
    "TAMIL | NEWS", "TAMIL | TV", "TELUGU | MOVIES 24/7", "TELUGU | TV",
}
# Naam me ye EXACT naam guard se bachao (India News UP/UK = UP + Uttarakhand)
NAME_EXCEPTIONS = {"India News UP UK"}

RG_GROUP = re.compile(r'group-title="([^"]*)"')
NAME_START_FOREIGN = re.compile(r"^(bd|pk|uk|us|usa|ca|canada|au|nz|pt|sg|np|lk|il|ir|iq)(?![a-z])", re.I)
NAME_CONTAIN_FOREIGN = re.compile(r"(?<![a-z])(usa|uk|canada|australia|new zealand)(?![a-z])", re.I)

OUTDIR = "/tmp/iptv-src"
if "--ci" in sys.argv:
    OUTDIR = os.path.dirname(os.path.abspath(__file__)) + "/.."


def fetch(url: str) -> str | None:
    """Generic UA pehle, fail/redirect ho to StreamFlex UA. 3-3 attempts."""
    for ua in (UA_GENERIC, UA_STREAMFLEX):
        for _ in range(3):
            path = "/tmp/_pl_fetch.tmp"
            r = subprocess.run(["curl", "-s", "--max-time", "120", "-A", ua, url, "-o", path])
            if r.returncode != 0 or not os.path.exists(path) or os.path.getsize(path) < 1000:
                continue
            head = open(path, encoding="utf-8", errors="replace").read(400).lower()
            if "#extm3u" not in head or "<html" in head or "google.com" in head:
                continue
            return open(path, encoding="utf-8", errors="replace").read()
    return None


def filter_playlist(text: str, starshare_group_filter: bool):
    """India-only filter: EXTINF+kept-headers+URL entries. Returns (out_text, stats)."""
    total = 0
    dropped_names = []
    out = ["#EXTM3U"]
    cur = None
    for ln in text.splitlines():
        t = ln.strip()
        if t.startswith("#EXTINF"):
            total += 1
            group = (RG_GROUP.search(t).group(1) if RG_GROUP.search(t) else "").strip()
            name = t.split(",")[-1].strip()
            foreign = (NAME_START_FOREIGN.match(name) or NAME_CONTAIN_FOREIGN.search(name)) and name not in NAME_EXCEPTIONS
            keep = (group in STARSHARE_INDIA_GROUPS) if starshare_group_filter else True
            if keep and not foreign:
                cur = [t]
            else:
                if foreign or (starshare_group_filter and group not in STARSHARE_INDIA_GROUPS):
                    dropped_names.append(name)
                cur = None
        elif t.startswith("#"):
            if cur is not None:
                cur.append(t)
        elif t:
            if cur is not None:
                out.extend(cur)
                out.append(t)
                cur = None
    return "\n".join(out) + "\n", total, dropped_names


def main():
    summary = []
    for name, url in SOURCES.items():
        text = fetch(url)
        if text is None:
            print(f"### {name}: FETCH FAIL — purana file rehta hai, skip")
            summary.append((name, None))
            continue
        out_path = f"{OUTDIR}/{name}-india.m3u"
        filtered, total, dropped = filter_playlist(text, starshare_group_filter=(name == "starshare"))
        tmp = out_path + ".tmp"
        open(tmp, "w", encoding="utf-8", newline="\n").write(filtered)
        os.replace(tmp, out_path)
        kept = filtered.count("#EXTINF")
        summary.append((name, kept))
        print(f"### {name}: source {total} ch -> kept {kept}, dropped {len(dropped)}, {os.path.getsize(out_path)}b -> {out_path}")
        # leakage audit: output me foreign naam 0 hone chahiye
        leak = [n for n in filtered.splitlines() if n.startswith("#EXTINF")
                and (NAME_START_FOREIGN.match(n.split(",")[-1].strip()) or NAME_CONTAIN_FOREIGN.search(n.split(",")[-1].strip()))
                and n.split(",")[-1].strip() not in NAME_EXCEPTIONS]
        if leak:
            print(f"    !! LEAKAGE ({len(leak)}): {leak[:5]}")
        else:
            print("    leakage: 0 ✓")
    if all(k is None for _, k in summary):
        print("SAB FETCH FAIL — kuch nahi likha (purane files safe)")
        sys.exit(1)


if __name__ == "__main__":
    main()
