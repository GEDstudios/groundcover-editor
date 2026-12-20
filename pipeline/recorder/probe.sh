#!/bin/bash
# probe.sh NAME URL [extra make_job args...] : queue a probe, wait for it, print OK or the error, and write a
# 1400 px JPG preview of out/NAME.png to $PREVIEW_DIR (default: out/).
N=$1; U=$2; shift 2
cd "$(dirname "$0")" || exit 1
rm -f status/$N.done status/$N.err
python3 make_job.py probe $N --url "$U" "$@" >/dev/null
for i in $(seq 100); do [ -f status/$N.done ] || [ -f status/$N.err ] && break; sleep 2; done
if [ -f status/$N.err ]; then echo ERR; tail -2 status/$N.err
else echo OK; sips -Z 1400 out/$N.png --out "${PREVIEW_DIR:-out}/$N.jpg" -s format jpeg >/dev/null; fi
