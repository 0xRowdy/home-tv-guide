#!/bin/zsh
# Rebuild the Home TV playlist for each TV and copy it over.
#   ./update_tv.sh              all TVs in tvs/
#   ./update_tv.sh downstairs   just one
# Each TV has tvs/NAME.env (git-ignored) with its Smartiflix login and address:
#   XTREAM_SERVER=http://...  XTREAM_USER=...  XTREAM_PASS=...  TV=192.168.x.x:5555
# A TV can also have extra channels of its own in lineup.NAME.txt (same format, committed).
# Run after editing a lineup file, or if channels stop playing (Smartiflix renumbered them).
# The Mac must be on the same network as the TV, and USB debugging must stay on.
cd "${0:A:h}"
setopt pipefail
GUIDE=https://0xrowdy.github.io/home-tv-guide/epg.xml.gz
PRIMARY=upstairs   # its lineup is what the shared guide on GitHub is built from

names=("$@"); (( $#names )) || names=(tvs/*.env(:t:r))
failed=()
for name in $names; do
  env=tvs/$name.env
  [[ -f $env ]] || { echo "no $env"; failed+=$name; continue; }
  echo "== $name"
  python3 -I resolve.py $env out/$name.tsv | tail -2 || { failed+=$name; continue; }
  tsvs=(out/$name.tsv); rm -f out/$name.extra.tsv
  if [[ -f lineup.$name.txt ]]; then
    echo "   + extras from lineup.$name.txt:"
    python3 -I resolve.py $env out/$name.extra.tsv lineup.$name.txt | tail -2 || { failed+=$name; continue; }
    tsvs+=out/$name.extra.tsv
  fi
  python3 -I build_m3u.py $env out/$name.m3u $GUIDE $tsvs
  tv=$(grep '^TV=' $env | cut -d= -f2)
  if [[ $tv == *.local:* ]]; then   # mDNS name (survives IP changes); adb is flaky over IPv6, so use IPv4
    ip=$(python3 -I -c 'import socket, sys; print(socket.getaddrinfo(sys.argv[1], None, socket.AF_INET)[0][4][0])' ${tv%:*} 2>/dev/null) && tv=$ip:${tv##*:}
  fi
  adb connect $tv >/dev/null 2>&1
  if [[ $(adb -s $tv get-state 2>/dev/null) == device ]] && adb -s $tv push out/$name.m3u "/sdcard/Download/Home TV.m3u" >/dev/null; then
    echo "copied to $tv. TiviMate picks it up on next start (or Settings > Playlists > Home TV > Update playlist)."
    cat $tsvs > out/$name.ontv.tsv   # what this TV now has; its guide ids stay in the shared guide
  else
    echo "could not reach $tv (TV off, different network, or USB debugging off)"; failed+=$name
  fi
done

if [[ -f out/$PRIMARY.tsv ]] && ! cmp -s out/$PRIMARY.tsv lineup_resolved.tsv; then
  cp out/$PRIMARY.tsv lineup_resolved.tsv
fi
# The shared guide also covers every TV's extra channels, and the guide ids a TV
# still has from an older playlist (until that TV is updated). No logins in this file.
cat out/*.ontv.tsv(N) out/*.extra.tsv(N) /dev/null |
  awk -F'\t' 'NR == FNR { have[$5] = 1; next } $5 != "" && !have[$5]++' lineup_resolved.tsv - |
  sort -t$'\t' -k1,1n > guide_extras.tsv
git add -N guide_extras.tsv lineup.*.txt(N) 2>/dev/null
if ! git diff --quiet -- lineup.txt lineup_resolved.tsv guide_extras.tsv lineup.*.txt(N); then
  git add lineup.txt lineup_resolved.tsv guide_extras.tsv lineup.*.txt(N) && git commit -qm "Update lineup" && git push -q
  echo "Guide channel list updated on GitHub; the guide rebuilds in about a minute."
fi
(( $#failed )) && { echo "not updated: $failed"; exit 1; }
exit 0
