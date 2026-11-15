"""Guide sources shared by resolve.py and build_epg.py (the list is guide_sources.txt)."""
import gzip, os, re, unicodedata, urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))

def load_sources(path=os.path.join(HERE, "guide_sources.txt")):
    """[(tier, url, suffix)] in file order."""
    out = []
    for line in open(path, encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")] + [""]
        out.append((int(parts[0]), parts[1], parts[2]))
    return out

def download(url, dest_dir):
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", url.split("://", 1)[1])
    path = os.path.join(dest_dir, name)
    req = urllib.request.Request(url, headers={"User-Agent": "home-tv-epg/1.0"})
    with urllib.request.urlopen(req, timeout=600) as r, open(path, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    return path

def readable_id(name, suffix):
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9+]+", ".", ascii_name).strip(".") + "." + suffix

def elements(path, suffix=""):
    """Yield the <channel> and <programme> elements of one guide file.

    With a suffix, channel ids become readable names (first channel with a given
    name wins; later same-name channels are skipped). Each element is cleared
    after the caller moves on, so call ET.tostring() before the next one."""
    opener = gzip.open if path.endswith(".gz") else open
    rename, seen = {}, set()
    for _, el in ET.iterparse(opener(path), events=("end",)):
        if el.tag == "channel":
            if suffix:
                new = readable_id(el.findtext("display-name") or el.get("id"), suffix)
                if new in seen:
                    el.clear(); continue
                seen.add(new); rename[el.get("id")] = new; el.set("id", new)
            yield el
            el.clear()
        elif el.tag == "programme":
            if suffix:
                new = rename.get(el.get("channel"))
                if not new:
                    el.clear(); continue
                el.set("channel", new)
            yield el
            el.clear()
