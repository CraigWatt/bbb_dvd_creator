#!/usr/bin/env bash
# Build a three-title NTSC test DVD. Compatible with macOS Bash 3.2.
set -euo pipefail

usage() {
  cat <<'HELP'
Usage: bbb_dvd_creator.sh [-q] [-x /path/to/dvdnavtex] input_video
  -q  Remove intermediate MPEGs after a successful run.
  -x  Run the specified extractor on the authored DVD and check its outputs.
  -h  Show this help.
Run in a directory without an existing custom_dvd folder.
HELP
}

die() { echo "Error: $*" >&2; exit 1; }
quiet=false
extractor=
while getopts ':qhx:' opt; do
  case "$opt" in
    q) quiet=true ;;
    x) extractor=$OPTARG; [[ -n $extractor ]] || die "Missing extractor path" ;;
    h) usage; exit 0 ;;
    *) usage >&2; exit 2 ;;
  esac
done
shift $((OPTIND - 1))
[[ $# == 1 ]] || { usage >&2; exit 2; }
input=$1
[[ $input == /* ]] || input=$PWD/$input
[[ -f $input && -r $input ]] || die "Cannot read $input"
[[ ! -e custom_dvd && ! -L custom_dvd ]] || die "custom_dvd already exists. Use a fresh directory."
if [[ -n $extractor ]]; then
  [[ $extractor == /* ]] || extractor=$PWD/$extractor
  [[ -f $extractor && -x $extractor ]] || die "Cannot execute $extractor"
fi
for tool in ffmpeg ffprobe dvdauthor; do
  command -v "$tool" >/dev/null || die "Missing dependency: $tool"
done

# Seek to fractional boundaries. Let the final title run to EOF.
duration=$(ffprobe -v error -show_entries format=duration -of csv=p=0 "$input")
export LC_ALL=C
third=$(awk -v d="$duration" 'BEGIN {
  if (d !~ /^[0-9]+([.][0-9]+)?$/ || d < 3) exit 1
  printf "%.6f", d / 3
}') || die "Expected a video with a known duration of at least three seconds"

work=$(mktemp -d "$PWD/.bbb-dvd.XXXXXXXX")
trap 'echo "Incomplete run. Inspect $work" >&2' EXIT
dvd=$work/custom_dvd
export VIDEO_FORMAT=NTSC
# Fit the source display aspect inside a widescreen NTSC frame, including
# anamorphic inputs such as the bundled 720x480 sample.
filter="scale=w='min(720,trunc(405*dar/2)*2)':h='min(480,trunc(480*16/9/dar/2)*2)',pad=720:480:(ow-iw)/2:(oh-ih)/2,setsar=32/27"
for i in 1 2 3; do
  start=$(awk -v t="$third" -v i="$i" 'BEGIN { printf "%.6f", (i-1)*t }')
  mpg=$work/group0$i.mpg
  echo "Encoding title $i of 3 (start $start s)"
  # Positional arguments keep the optional duration compatible with Bash 3.
  set -- -ss "$start" -i "$input"
  if [[ $i != 3 ]]; then set -- "$@" -t "$third"; fi
  ffmpeg -nostdin -v error -xerror "$@" -map 0:v:0 -map '0:a:0?' \
    -target ntsc-dvd -vf "$filter" -aspect 16:9 -ac 2 "$mpg"
  dvdauthor -o "$dvd" -t "$mpg" >>"$work/author.log" 2>&1 || die "Authoring title $i failed"
done
dvdauthor -o "$dvd" -T >>"$work/author.log" 2>&1 || die "DVD table of contents failed"

ts=$dvd/VIDEO_TS
for base in VIDEO_TS VTS_01_0 VTS_02_0 VTS_03_0; do
  [[ -s $ts/$base.IFO ]] || die "Missing $base IFO"
  cmp -s "$ts/$base.IFO" "$ts/$base.BUP" || die "Invalid $base IFO or backup"
done
for i in 1 2 3; do
  vob=$ts/VTS_0${i}_1.VOB
  [[ -s $vob ]] || die "Missing or empty $vob"
  codec=$(ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 "$vob")
  [[ $codec == mpeg2video* ]] || die "Expected MPEG-2 video in $vob"
done

if [[ -n $extractor ]]; then
  mkdir "$work/extracted"
  (cd "$work/extracted" && "$extractor" "$dvd/")
  for i in 1 2 3; do
    [[ -s $work/extracted/title_0$i.vob ]] || die "Missing extracted title $i"
  done
fi
[[ ! -e custom_dvd && ! -L custom_dvd ]] || die "Destination changed during authoring"
mv "$dvd" custom_dvd
trap - EXIT
if $quiet; then
  rm -f "$work"/group0{1,2,3}.mpg "$work/author.log"
fi
if [[ $quiet == true && -z $extractor ]]; then
  rmdir "$work"
else
  echo "Additional files: $work"
fi
echo "Verified three titles in custom_dvd/VIDEO_TS"
