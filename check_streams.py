"""Check that each lineup channel's stream actually plays (not missing, black, or silent).

Usage: python3 check_streams.py <tvs/NAME.env> <resolved.tsv>... [--only 503,511]
Samples a few seconds of each stream with ffmpeg and reports channels that are
dead: no video, no audio track, or pure black with no sound (how Smartiflix shows a dead feed).
The account allows one stream at a time, so this waits while someone is watching
on that login, and checks one channel at a time (about 10 s each).
"""
import json, re, subprocess, sys, time, urllib.request

UA = "TiviMate/5.3.3"
SAMPLE_SECONDS = 8

def load_env(path):
    return dict(l.strip().split("=", 1) for l in open(path, encoding="utf-8") if "=" in l and not l.startswith("#"))

def someone_watching(env):
    url = f'{env["XTREAM_SERVER"]}/player_api.php?username={env["XTREAM_USER"]}&password={env["XTREAM_PASS"]}'
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    info = json.load(urllib.request.urlopen(req, timeout=30))["user_info"]
    return int(info.get("active_cons") or 0) > 0

def classify(text):
    """OK, BLACK+SILENT, or NO VIDEO, plus a short detail."""
    ymax = [int(v) for v in re.findall(r"YMAX=(\d+)", text)]
    vol = re.search(r"max_volume: (-?[\d.]+) dB", text)
    size = re.search(r"Stream #0:\d+.*Video: .*?, (\d{3,4}x\d{3,4})", text)
    if not ymax:
        return "NO VIDEO", (text.strip().splitlines() or ["no output"])[-1][:80]
    loud = float(vol.group(1)) if vol else -91.0
    if max(ymax) <= 20 and loud < -80:
        return "BLACK+SILENT", f"{len(ymax)} frames"
    if not re.search(r"Stream #0:\d+.*: Audio:", text):
        return "NO AUDIO", f"{size.group(1) if size else '?'} video only"
    return "OK", f"{size.group(1) if size else '?'} audio {loud:.0f} dB"

def run(url):
    cmd = ["ffmpeg", "-hide_banner", "-v", "info", "-rw_timeout", "10000000", "-user_agent", UA,
           "-i", url, "-t", str(SAMPLE_SECONDS),
           "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YMAX:file=-",
           "-af", "volumedetect", "-f", "null", "-"]
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=SAMPLE_SECONDS + 40)
        return classify(p.stdout + p.stderr)
    except subprocess.TimeoutExpired:
        return "ERROR", "timed out"

def main(argv):
    only = None
    if "--only" in argv:
        i = argv.index("--only"); only = set(argv[i + 1].split(",")); argv = argv[:i] + argv[i + 2:]
    env = load_env(argv[0])
    base = f'{env["XTREAM_SERVER"]}/live/{env["XTREAM_USER"]}/{env["XTREAM_PASS"]}'
    rows = [r.rstrip("\n").split("\t") for p in argv[1:] for r in open(p, encoding="utf-8") if r.strip()]
    bad = []
    for num, group, name, sid, *_ in rows:
        if only and num not in only:
            continue
        if sid == "None":
            print(f"{num:>6} {name[:28]:28} MISSING  (not on this account)"); bad.append(name); continue
        while someone_watching(env):
            print("   (someone is watching on this login; waiting 60 s)", flush=True); time.sleep(60)
        status, detail = run(f"{base}/{sid}.ts")
        if status != "OK":   # one retry: feeds sometimes take a moment to start
            time.sleep(3); status, detail = run(f"{base}/{sid}.ts")
        print(f"{num:>6} {name[:28]:28} {status:12} {detail}", flush=True)
        if status != "OK":
            bad.append(name)
        time.sleep(1)
    print(f"\n{len(bad)} channel(s) not playing" + (": " + ", ".join(bad) if bad else ""))
    return 1 if bad else 0

if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
