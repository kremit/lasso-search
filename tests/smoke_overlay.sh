#!/bin/bash
# Drags a rectangle on each monitor with xdotool and checks the reported bbox.
set -u
cd "$(dirname "$0")/.."
status=0
count=$(xrandr --listmonitors | head -1 | awk '{print $2}')
for i in $(seq 0 $((count - 1))); do
	line=$(xrandr --listmonitors | sed -n "$((i + 2))p")
	ox=$(sed -E 's/.*\+([0-9]+)\+([0-9]+) .*/\1/' <<<"$line")
	oy=$(sed -E 's/.*\+([0-9]+)\+([0-9]+) .*/\2/' <<<"$line")
	out=$(mktemp)
	python3 -m lasso_search.overlay "$i" >"$out" &
	pid=$!
	sleep 1.2
	xdotool mousemove $((ox + 100)) $((oy + 120))
	xdotool keydown ctrl
	xdotool mousedown 1
	xdotool mousemove $((ox + 200)) $((oy + 170))
	sleep 0.1
	xdotool mousemove $((ox + 300)) $((oy + 220))
	sleep 0.1
	xdotool mouseup 1
	xdotool keyup ctrl
	wait "$pid"
	got=$(cat "$out")
	rm -f "$out"
	want="(100, 120, 300, 220)"
	if [[ $got == "$want" ]]; then echo "monitor $i ok: $got"; else echo "monitor $i FAILED: got $got, want $want"; status=1; fi
done
# Escape cancels
out=$(mktemp)
python3 -m lasso_search.overlay 0 >"$out" &
pid=$!
sleep 1.2
xdotool key Escape
wait "$pid"
got=$(cat "$out")
rm -f "$out"
if [[ $got == cancelled ]]; then echo "escape ok"; else echo "escape FAILED: got $got"; status=1; fi
exit $status
