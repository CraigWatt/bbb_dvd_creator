"""Exercise the real encoder, DVD author and on-disc navigation data."""
import json
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bbb_dvd_creator.sh"
SAMPLE = ROOT / "bbb_sunflower_1080p_30fps_normal_transcoded.mp4"


def probe(path):
    return json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_format", "-show_streams",
        "-of", "json", str(path)
    ]))


class DVDTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="dvd test ")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.dvd = self.work / "custom_dvd"
        self.source = self.work / "short clip.mp4"

    def generate(self, *args, success=True, env=None):
        result = subprocess.run([str(SCRIPT), *args], cwd=self.work, env=env,
                                text=True, capture_output=True)
        logs = "".join(p.read_text(errors="replace")[-1500:]
                       for p in self.work.glob(".bbb-dvd.*/author.log"))
        self.assertEqual(result.returncode == 0, success,
                         result.stdout + result.stderr + logs)

    def clip(self, seconds="11.5"):
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=320x240:r=30",
            "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", seconds,
            "-c:v", "mpeg4", "-c:a", "aac", str(self.source)
        ], check=True)

    def check_audio_clock(self, vob):
        # A DVD private-stream packet can start several AC-3 frames. Check
        # the on-disc timestamps against the frame counts before decoding.
        expected = None
        with vob.open("rb") as f:
            for sector in iter(lambda: f.read(2048), b""):
                self.assertEqual(len(sector), 2048)
                offset = 14 + (sector[13] & 7)
                if sector[offset:offset+4] != b"\x00\x00\x01\xbd":
                    continue
                packet = sector[offset:]
                data = 9 + packet[8]
                if packet[data] != 0x80 or not packet[7] & 0x80:
                    continue
                a, b, c, d, e = packet[9:14]
                pts = ((a & 14) << 29) | (b << 22) | ((c >> 1) << 15) | (d << 7) | (e >> 1)
                if expected is not None:
                    self.assertAlmostEqual(pts, expected, delta=1)
                # 1536 samples at 48 kHz equals 2880 ticks at 90 kHz.
                expected = pts + packet[data + 1] * 2880
        self.assertIsNotNone(expected)

    def verify(self, source):
        ts = self.dvd / "VIDEO_TS"
        expected = float(probe(source)["format"]["duration"]) / 3
        manager = (ts / "VIDEO_TS.IFO").read_bytes()
        self.assertEqual(manager[:12], b"DVDVIDEO-VMG")
        self.assertEqual(manager, (ts / "VIDEO_TS.BUP").read_bytes())
        # VMGI_MAT points to TT_SRPT in 2048-byte sectors. Each 12-byte
        # record after the header identifies a title set and local title.
        table = struct.unpack_from(">I", manager, 0xC4)[0] * 2048
        self.assertEqual(struct.unpack_from(">H", manager, table)[0], 3)
        for i in range(1, 4):
            entry = table + 8 + (i - 1) * 12
            self.assertEqual(manager[entry+6:entry+8], bytes([i, 1]))
            base = f"VTS_{i:02d}"
            info = (ts / (base + "_0.IFO")).read_bytes()
            self.assertEqual(info[:12], b"DVDVIDEO-VTS")
            self.assertEqual(info, (ts / (base + "_0.BUP")).read_bytes())
            vob = ts / (base + "_1.VOB")
            data = probe(vob)
            streams = {s["codec_name"]: s for s in data["streams"]}
            self.assertIn("dvd_nav_packet", streams)
            self.assertEqual(streams["ac3"]["sample_rate"], "48000")
            video = streams["mpeg2video"]
            self.assertEqual((video["width"], video["height"]), (720, 480))
            self.assertEqual(video["display_aspect_ratio"], "16:9")
            self.assertEqual(video["r_frame_rate"], "30000/1001")
            duration = float(data["format"]["duration"])
            print(f"{vob.name} {duration:.3f}s", flush=True)
            self.assertAlmostEqual(duration, expected, delta=0.2)
            self.check_audio_clock(vob)
            # Some FFmpeg versions assign duplicate timestamps to frames
            # spanning packets. Use sample counts for the null output only.
            decoded = subprocess.run([
                "ffmpeg", "-v", "error", "-xerror", "-i", str(vob),
                "-map", "0:v", "-map", "0:a", "-af", "asetpts=N/SR/TB",
                "-f", "null", "-"
            ], check=True, stderr=subprocess.PIPE, text=True)
            self.assertEqual(decoded.stderr, "")

    def test_fractional_duration_and_cleanup(self):
        self.clip()
        sentinel = self.work / "group01.mpg"
        sentinel.write_text("keep")
        self.generate("-q", self.source)
        self.verify(self.source)
        self.assertEqual(sentinel.read_text(), "keep")
        self.assertFalse(list(self.work.glob(".bbb-dvd.*")))
        self.generate("-q", self.source, success=False)
        self.assertTrue((self.dvd / "VIDEO_TS/VIDEO_TS.IFO").exists())

    def test_invalid_input(self):
        self.generate(success=False)
        self.generate(self.source, success=False)
        self.clip("2")
        self.generate(self.source, success=False)
        self.assertFalse(self.dvd.exists())

    def test_missing_author_outputs(self):
        self.clip("3")
        fake = self.work / "dvdauthor"
        fake.write_text("#!/bin/sh\nexit 0\n")
        fake.chmod(0o755)
        env = dict(os.environ, PATH=str(self.work) + os.pathsep + os.environ["PATH"])
        self.generate("-q", self.source, env=env, success=False)
        self.assertFalse(self.dvd.exists())

    def test_extractor_must_produce_titles(self):
        self.clip("3")
        self.generate("-x", "/usr/bin/true", self.source, success=False)
        self.assertFalse(self.dvd.exists())

    @unittest.skipUnless(os.environ.get("BBB_FULL") == "1", "set BBB_FULL=1 for bundled film")
    def test_bundled_film(self):
        self.generate(SAMPLE)
        self.verify(SAMPLE)
        self.assertEqual(len(list(self.work.glob(".bbb-dvd.*/group*.mpg"))), 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
