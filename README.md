# BBB DVD Creator

Build a three-title NTSC DVD directory from a single video. The bundled *Big Buck Bunny* sample gives [dvdnavtex](https://github.com/CraigWatt/dvdnavtex) and other DVD readers a repeatable test case without requiring a disc drive.

The first title contains the beginning of the film, the second contains the middle, and the third runs to the end. This makes it easy to check whether a reader finds all three titles in order.

## Quick start

Install Bash, FFmpeg (including ffprobe) and dvdauthor. On macOS with Homebrew, run `brew install ffmpeg dvdauthor`. On Ubuntu or Debian, run `sudo apt-get install ffmpeg dvdauthor`.

From the repository root, run the following in a directory without an existing `custom_dvd`.

```bash
./bbb_dvd_creator.sh -q bbb_sunflower_1080p_30fps_normal_transcoded.mp4
```

Open `custom_dvd/` as a DVD in a player such as VLC. Use the title selector to switch between the three parts. The bundled sample produces about 380 MiB of DVD files locally. Allow at least 1 GiB of free space for the sample and temporary MPEGs.

## Usage

```text
./bbb_dvd_creator.sh [-q] [-x /path/to/dvdnavtex] input_video
```

- Use a seekable local video with a known duration of at least three seconds. Quote paths containing spaces.
- By default, the script keeps three intermediate MPEGs and an authoring log in a unique `.bbb-dvd.*` directory. The script prints its path.
- Use `-q` to remove those intermediates after success. Progress messages still appear.
- Use `-x` to run an extractor you trust against the DVD root. The script checks for three nonempty files named `title_01.vob` through `title_03.vob` in the work directory's `extracted/` folder. These survive `-q`.
- Use `-h` for help.

For example, to test an independently built copy of dvdnavtex from a fresh working directory, run the following from the repository root.

```bash
mkdir dvd-check && cd dvd-check
../bbb_dvd_creator.sh -q -x /path/to/dvdnavtex ../bbb_sunflower_1080p_30fps_normal_transcoded.mp4
```

The extractor is optional. Older versions of this script automatically executed a local file named `dvdnavtex`. Pass its path explicitly now.

## Expected output

```text
custom_dvd/VIDEO_TS/
├── VIDEO_TS.IFO     VIDEO_TS.BUP
├── VTS_01_0.IFO     VTS_01_0.BUP     VTS_01_1.VOB
├── VTS_02_0.IFO     VTS_02_0.BUP     VTS_02_1.VOB
└── VTS_03_0.IFO     VTS_03_0.BUP     VTS_03_1.VOB
```

FFmpeg encodes each third directly as 720×480 widescreen MPEG-2 at 30000/1001 fps. Padding preserves the input's display aspect ratio. The first audio stream, when present, becomes 48 kHz stereo AC-3. Subtitles and extra audio tracks are omitted.

Each part becomes a separate DVD title set. The IFO files describe playback and navigation, the BUP files back them up, and the VOB files hold the media. Longer titles can span additional VOB files. The script creates a directory for testing. It does not create menus, burn discs or enforce physical disc capacity.

## Troubleshooting

- **Existing output** — Move the old `custom_dvd` aside or use a fresh working directory. The script refuses to mix two runs.
- **Incomplete run** — Check the reported work directory and its `author.log` if authoring started. The script exits unsuccessfully and retains diagnostic files. Remove that work directory when you have finished investigating.
- **Missing dependency** — Check `command -v ffmpeg ffprobe dvdauthor` in the shell where you run the script.

## Tests

Install Python 3.9+ and ShellCheck alongside the runtime tools. No Python packages are required.

```bash
bash -n bbb_dvd_creator.sh
shellcheck bbb_dvd_creator.sh
python3 tests/test_dvd.py
BBB_FULL=1 python3 tests/test_dvd.py
```

The quick suite generates short clips in temporary directories. It exercises fractional durations, cleanup, invalid input, missing outputs and a failing extractor contract. The full suite also authors the bundled film. Tests read the DVD title table, compare IFO backups, check navigation packets and audio timing, and decode all three titles. The [GitHub Actions workflow](.github/workflows/test.yml) runs the full suite on Ubuntu and macOS.

## Sample credits and licensing

The bundled `bbb_sunflower_1080p_30fps_normal_transcoded.mp4` is a transcode of [Big Buck Bunny, Sunflower edition](https://bbb3d.renderfarming.net/download.html).

- [Big Buck Bunny](https://peach.blender.org/) © 2008 Blender Foundation.
- Sunflower edition changes © 2013 Janus B. Kristensen.
- Both are licensed under [Creative Commons Attribution 3.0 Unported](https://creativecommons.org/licenses/by/3.0/).

Despite the original resolution in the filename, this copy is 720×480 anamorphic H.264 at 30 fps with AAC audio. The generator splits and re-encodes it for DVD. Include the credits, licence link and a description of changes when sharing a DVD derived from this sample.

These media credits apply to the film. The [historical README](https://github.com/CraigWatt/bbb_dvd_creator/blob/bcaee68/README.md) described the script as MIT-licensed. This checkout has no separate software licence file.
