"""
Builds channel-cp28.m3u from the iptv-org playlist.

It downloads iptv-org's full channel list, keeps only the channels named
in CHANNELS below, and saves them in that order. A GitHub Action runs this
once a day, so when iptv-org fixes or replaces a link, your list gets it too.
"""

import re
import urllib.request

SOURCE_URL = "https://iptv-org.github.io/iptv/index.m3u"
OUTPUT_FILE = "channel-cp28.m3u"

# ---- Your channels ---------------------------------------------------------
# Each line: ("Name for you", [what to match]).
# Matches use iptv-org's channel IDs, which are exact and don't change when
# a stream is renamed:
#   "CNNInternational.us"         -> every feed of that channel
#   "BBCNews.uk@NorthAmerica"     -> only that one regional feed
#   "name:CBS News"               -> a stream with no ID whose name is exactly this
# Channel IDs can be looked up at https://iptv-org.github.io (search a channel).

CHANNELS = [
    ("CNN International",       ["CNNInternational.us@Europe", "name:CNN International"]),
    ("BBC News North America",  ["BBCNews.uk@NorthAmerica", "name:BBC News North America"]),
    ("Sky News",                ["SkyNews.ie", "SkyNews.uk", "name:Sky News"]),
    ("Al Jazeera English",      ["AlJazeera.qa@English", "AlJazeera.qa@EnglishHD", "name:Al Jazeera English"]),
    ("ABC News Live",           ["ABCNewsLive.us", "name:ABC News Live"]),
    ("BBC One",                 ["BBCOne.uk@London"]),
    ("BBC Two",                 ["BBCTwo.uk"]),
    ("BBC Travel",              ["BBCTravel.us", "name:BBC Travel"]),
    ("CNA International",       ["CNAInternational.sg", "name:CNA International"]),
    ("CBN News",                ["CBNNews.us"]),
    ("CBS News",                ["CBSNews247.us", "name:CBS News"]),
    ("Fox News",                ["FoxNewsChannel.us", "FoxNewsInternational.us"]),
    ("Fox Sports",              ["FoxSports1.us", "FoxSports2.us", "name:Fox Sports"]),
]

# Remove streams iptv-org tags "[Geo-blocked]" (regional/UK-only versions).
# Set to False to keep them as extra backup links.
SKIP_GEO_BLOCKED = True

# Remove streams marked "[Not 24/7]" (sometimes off-air).
SKIP_NOT_24_7 = False

# iptv-org often has several links for the same channel. Keep at most this many
# per channel (extra links are handy backups if one stops working).
MAX_LINKS_PER_CHANNEL = 3

# ----------------------------------------------------------------------------


def download(url):
    req = urllib.request.Request(url, headers={"User-Agent": "playlist-updater"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read().decode("utf-8", errors="replace")


def parse(text):
    """Return (header line, list of streams). Each stream is a dict with
    'lines' (#EXTINF plus any option lines), 'url', 'name' and 'id'."""
    header = "#EXTM3U"
    streams = []
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#EXTM3U"):
            header = line
        elif line.startswith("#EXTINF"):
            m = re.search(r'tvg-id="([^"]*)"', line)
            current = {
                "lines": [line],
                "name": line.rsplit(",", 1)[-1].strip() if "," in line else "",
                "id": m.group(1).strip() if m else "",
            }
        elif line.startswith("#"):
            if current is not None:
                current["lines"].append(line)  # e.g. #EXTVLCOPT referrer lines
        elif current is not None:
            current["url"] = line
            streams.append(current)
            current = None
    return header, streams


def base_name(name):
    """'CBS News (720p) [Not 24/7]' -> 'cbs news'"""
    name = re.sub(r"\[[^\]]*\]|\([^)]*\)", "", name)
    return " ".join(name.split()).lower()


def matches(stream, patterns):
    sid = stream["id"].lower()
    for p in patterns:
        if p.startswith("name:"):
            if not sid and base_name(stream["name"]) == p[5:].strip().lower():
                return True
        elif "@" in p:
            if sid == p.lower():
                return True
        elif sid.split("@")[0] == p.lower():
            return True
    return False


def main():
    header, streams = parse(download(SOURCE_URL))

    usable = []
    for s in streams:
        if SKIP_GEO_BLOCKED and "[Geo-blocked]" in s["name"]:
            continue
        if SKIP_NOT_24_7 and "[Not 24/7]" in s["name"]:
            continue
        usable.append(s)

    out = [header]
    seen_urls = set()
    total = 0
    for label, patterns in CHANNELS:
        found = [s for s in usable if matches(s, patterns) and s["url"] not in seen_urls]
        found.sort(key=lambda s: "[Geo-blocked]" in s["name"])  # untagged first
        found = found[:MAX_LINKS_PER_CHANNEL]
        print(f"{label}: {len(found)} link(s)")
        for s in found:
            seen_urls.add(s["url"])
            out.extend(s["lines"])
            out.append(s["url"])
        total += len(found)

    if total == 0:
        # Don't overwrite a working playlist with an empty one.
        raise SystemExit("No channels found - playlist left unchanged.")

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    print(f"Saved {total} links to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
