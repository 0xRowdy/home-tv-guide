# Home TV guide

A small TV guide (XMLTV) for a Denver-focused, cable-style channel lineup.

- `lineup.txt`: the channel lineup (number, group, name, source stream, guide hint). Every channel has a guide hint:
  words from the guide id, a call sign (`KUSA-DT`), `Food Network +3h` for a West feed, or `*` for a channel
  with no schedule anywhere (the guide shows hourly blocks named after the channel)
- `guide_sources.txt`: the free guides used, in priority order ([epgshare01](https://epgshare01.online) US files and Plex,
  then [i.mjh.nz](https://i.mjh.nz) Roku). A new source is only searched for channels the earlier ones lack
- `resolve.py`: matches the lineup to stream IDs and guide channel IDs and writes `lineup_resolved.tsv`
- `build_epg.py`: builds `epg.xml.gz` from those guides, keeping only lineup channels
- `build_m3u.py`: writes one TV's playlist from its git-ignored `tvs/NAME.env` login (never committed)
- `lineup.NAME.txt`: optional extra channels for one TV only (their guide entries go in `guide_extras.tsv`)
- `update_tv.sh [NAME...]`: for each TV in `tvs/`, re-matches the lineup, rebuilds its playlist, copies it to the TV, and pushes lineup changes.
  A TV that can't be reached keeps its old guide ids in the shared guide until it's updated
- `check_streams.py tvs/NAME.env out/NAME.tsv`: plays a few seconds of every channel and lists any that are missing, black, or silent

GitHub Actions rebuilds the guide twice a day and publishes it to
https://0xrowdy.github.io/home-tv-guide/epg.xml.gz. The run fails (and GitHub emails you) if any
channel's guide is missing or runs out within 24 hours; the guide is still published.
