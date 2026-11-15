"""Resolve lineup.txt against Smartiflix's stream list and the guide ids (guide_sources.txt).

Usage: python3 resolve.py <tvs/NAME.env> <out.tsv> [lineup file, default lineup.txt]
Reads that TV's Smartiflix login, downloads its stream list and the guide
channel lists, then writes <out.tsv>
(number, group, name, stream_id, epg_id, logo) and prints a review table.
Stream IDs can differ between accounts, so each TV gets its own file.
"""
import json, os, re, sys, tempfile, urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guides  # noqa: E402  (guide_sources.txt lists the guide files)

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "TiviMate/5.3.3"})
    return urllib.request.urlopen(req, timeout=300)

def fetch_streams(tmp, env_path):
    env = dict(l.strip().split("=", 1) for l in open(env_path) if "=" in l)
    url = f'{env["XTREAM_SERVER"]}/player_api.php?username={env["XTREAM_USER"]}&password={env["XTREAM_PASS"]}&action=get_live_streams'
    path = os.path.join(tmp, "streams.json")
    with get(url) as r, open(path, "wb") as f:
        f.write(r.read())
    return path

def guide_ids(url, suffix, tmp):
    """[(id, display name)] of the channels in one guide file that have programmes."""
    path = guides.download(url, tmp)
    names, cnt = {}, {}
    for el in guides.elements(path, suffix):
        if el.tag == "channel":
            names[el.get("id")] = el.findtext("display-name") or ""
        else:
            cnt[el.get("channel")] = cnt.get(el.get("channel"), 0) + 1
    os.remove(path)
    return [(k, v) for k, v in names.items() if cnt.get(k)]

def norm(s):
    s = s.lower().replace("&", " and ").replace("+", " plus ")
    s = re.sub(r"\.(us2|us_locals1|us_sports1|us)$", "", s)
    return re.sub(r"[^a-z0-9]+", " ", s).split()

BAD = {"pacific", "west", "alternate", "alt", "español", "espanol", "spanish", "overflow",
       "stream", "streaming", "outer", "market", "en", "sd", "zone", "plus", "latino", "satellite"}

def best_epg(hint, tiers):
    """Best guide id for a hint, searching tier 1, then 2, ... (tiers: {tier: [(id, name)]})."""
    if not hint:
        return None, []
    shift = re.fullmatch(r"(.+?)\s*\+(\d+)h", hint)   # "Food Network +3h": West feed = East 3 h later
    if shift:
        base, alts = best_epg(shift.group(1), tiers)
        return (f"{base}+{shift.group(2)}h" if base else None), alts
    if re.fullmatch(r"[KW][A-Z]{3}-(DT|LD)", hint):
        return f"{hint}.us_locals1", []
    h = norm(hint)
    for tier in sorted(tiers):
        cands = []
        for cid, name in tiers[tier]:
            toks = norm(cid)
            if all(t in toks for t in h):
                extra = [t for t in toks if t not in h]
                penalty = sum(3 for t in extra if t in BAD and t not in h) + len(extra)
                cands.append((penalty, cid))
        if cands:
            cands.sort()
            return cands[0][1], [c for _, c in cands[1:4]]
    return None, []

def main(env_path, out_path, lineup_path="lineup.txt"):
    with tempfile.TemporaryDirectory() as tmp:
        streams = json.load(open(fetch_streams(tmp, env_path), encoding="utf-8"))
        tiers = {}
        for tier, url, suffix in guides.load_sources():
            if tier > 0:   # tier 0 (locals) is matched by call sign, no need to download
                tiers.setdefault(tier, []).extend(guide_ids(url, suffix, tmp))
    by_name = {}
    for s in streams:
        by_name.setdefault(s["name"], []).append(s)
    rows, problems = [], 0
    for line in open(lineup_path, encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.rstrip("\n").split("|")]
        num, group, name, sname, hint = parts[:5]
        logo_override = parts[5] if len(parts) > 5 else ""
        cat = None; nth = 1
        if "#" in sname:   # "NAME#2" = the 2nd stream with exactly this name
            sname, n = sname.rsplit("#", 1); nth = int(n)
        if "@" in sname:   # "NAME@123" = the stream with this name in category 123
            sname, cat = sname.rsplit("@", 1)
        matches = [s for s in by_name.get(sname, []) if cat is None or s["category_id"] == cat]
        pick = matches[nth - 1] if len(matches) >= nth else None
        sid = pick["stream_id"] if pick else None
        logo = logo_override or (pick.get("stream_icon", "") if pick else "")
        if hint == "*":   # no schedule exists anywhere: build_epg.py fills in hourly blocks
            epg, alts = guides.readable_id(name, "placeholder"), []
        else:
            epg, alts = best_epg(hint, tiers)
        flag = []
        if not sid: flag.append("NO STREAM")
        if len(matches) > 1 and nth == 1: flag.append(f"{len(matches)} same-name streams")
        if hint and not epg: flag.append("NO GUIDE")
        problems += any(f.startswith("NO ") for f in flag)
        rows.append((num, group, name, sid, epg or "", logo))
        print(f"{num:>4} {name[:26]:26} {str(sid):>8}  {(epg or '-')[:44]:44} {' / '.join(flag)}  {'alt: ' + ', '.join(alts) if alts and not flag else ''}")
    with open(out_path, "w", encoding="utf-8") as f:
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    print(f"\n{len(rows)} channels, {problems} with problems")
    missing = [r for r in rows if not r[3]]
    if missing:
        print(f"WARNING: {len(missing)} channels not found on Smartiflix (left out of the playlist): "
              + ", ".join(r[2] for r in missing))

if __name__ == "__main__":
    main(*sys.argv[1:4])
