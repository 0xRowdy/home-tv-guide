"""Build a small guide (XMLTV) for just the channels in the Home TV lineup.

Downloads the free guides listed in guide_sources.txt, keeps only the channels in
lineup_resolved.tsv and guide_extras.tsv, and writes site/epg.xml.gz. No credentials needed.
Two kinds of guide ids are made here rather than downloaded:
  "<id>+3h"            the same schedule 3 hours later (West-coast feeds)
  "<Name>.placeholder" hourly blocks titled with the channel name (channels with no schedule)
Also writes missing.txt: channels whose guide runs out within MIN_AHEAD (empty when all is well).

Usage: python3 build_epg.py [cache_dir]
"""
import datetime as dt
import gzip, os, re, sys
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape, quoteattr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guides  # noqa: E402

KEEP_PAST = dt.timedelta(hours=6)   # so "what just aired" still shows
MIN_AHEAD = dt.timedelta(hours=24)  # less guide than this counts as missing
# Adult Swim's feed is dark while Cartoon Network has the channel; the guide just
# stretches the last show over that gap, so relabel long gaps as off air.
OFF_AIR_GAPS = {"AdultSwim.com.Cartoon.Network.us2": dt.timedelta(hours=6)}
# Guide ids the TVs' playlists already use, whose source dropped the channel:
# fill them from another source so the TVs keep a guide without a new playlist.
# The original source still wins if the channel comes back there.
MOVED = {"plex.tv.LiveNOW.from.FOX.plex": "LiveNOW.from.FOX.roku"}   # PLEX1 dropped it Dec 2026

def load_lineup(paths=("lineup_resolved.tsv", "guide_extras.tsv")):
    wanted = {}
    lines = [l for p in paths if os.path.exists(p) for l in open(p, encoding="utf-8") if l.strip()]
    for line in lines:
        num, group, name, sid, epg, logo = line.rstrip("\n").split("\t")
        if epg:
            wanted.setdefault(epg, (name, logo))
    return wanted

def parse_time(s):
    return dt.datetime.strptime(s.strip(), "%Y%m%d%H%M%S %z")

def fmt(t):
    return t.strftime("%Y%m%d%H%M%S %z")

def placeholder(out, cid, name, start, end):
    """Hourly blocks named after the channel; returns when the last one ends."""
    t = start.replace(minute=0, second=0, microsecond=0)
    while t < end:
        out.write(f"<programme start={quoteattr(fmt(t))} stop={quoteattr(fmt(t + dt.timedelta(hours=1)))} "
                  f"channel={quoteattr(cid)}><title>{escape(name)}</title></programme>\n")
        t += dt.timedelta(hours=1)
    return t

def main(cache_dir="cache"):
    os.makedirs(cache_dir, exist_ok=True)
    os.makedirs("site", exist_ok=True)
    wanted = load_lineup()
    now = dt.datetime.now(dt.timezone.utc)
    cutoff = now - KEEP_PAST
    last_stop, programmes = {}, 0
    out = gzip.open("site/epg.xml.gz", "wt", encoding="utf-8")
    out.write('<?xml version="1.0" encoding="UTF-8"?>\n<tv generator-info-name="home-tv-epg">\n')
    for cid, (name, logo) in wanted.items():
        icon = f"<icon src={quoteattr(logo)}/>" if logo else ""
        out.write(f"<channel id={quoteattr(cid)}><display-name>{escape(name)}</display-name>{icon}</channel>\n")
    copies = {}   # source channel id -> [(our channel id, time shift)]
    for cid, (name, logo) in wanted.items():
        if cid.endswith(".placeholder"):
            last_stop[cid] = ("made here", placeholder(out, cid, name, cutoff, now + dt.timedelta(days=3)))
            continue
        m = re.fullmatch(r"(.+)\+(\d+)h", cid)
        base, shift = (m.group(1), dt.timedelta(hours=int(m.group(2)))) if m else (cid, dt.timedelta(0))
        copies.setdefault(base, []).append((cid, shift))
        if base in MOVED:
            copies.setdefault(MOVED[base], []).append((cid, shift))
    for tier, url, suffix in guides.load_sources():
        path = guides.download(url, cache_dir)
        for el in guides.elements(path, suffix):
            if el.tag != "programme" or el.get("channel") not in copies:
                continue
            base = el.get("channel")
            start, stop = parse_time(el.get("start")), parse_time(el.get("stop"))
            if base in OFF_AIR_GAPS and stop - start >= OFF_AIR_GAPS[base]:
                for child in list(el):
                    el.remove(child)
                ET.SubElement(el, "title").text = "Off air"
            for cid, shift in copies[base]:
                # a channel takes its programmes from the first source that has them
                if last_stop.get(cid, (url,))[0] != url or stop + shift <= cutoff:
                    continue
                el.set("start", fmt(start + shift)); el.set("stop", fmt(stop + shift)); el.set("channel", cid)
                last_stop[cid] = (url, max(stop + shift, last_stop.get(cid, (url, stop + shift))[1]))
                programmes += 1
                out.write(ET.tostring(el, encoding="unicode").strip() + "\n")
        os.remove(path)
    out.write("</tv>\n")
    out.close()

    short = sorted(cid for cid in wanted if cid not in last_stop or last_stop[cid][1] - now < MIN_AHEAD)
    with open("missing.txt", "w", encoding="utf-8") as f:
        for cid in short:
            ahead = f"{(last_stop[cid][1] - now).total_seconds() / 3600:.0f} h" if cid in last_stop else "none"
            f.write(f"{wanted[cid][0]}\t{cid}\tguide ahead: {ahead}\n")
    print(f"channels with guide: {len(wanted) - len(short)}/{len(wanted)}, programmes: {programmes}")
    if short:
        print("guide missing or under 24 h for:\n  " + open("missing.txt", encoding="utf-8").read().replace("\n", "\n  "))
    if len(last_stop) < 0.8 * len(wanted):
        sys.exit("guide coverage dropped below 80%, not publishing")

if __name__ == "__main__":
    main(*sys.argv[1:2])
