"""Regression checks for the audio mixer shared by both formats."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np

import craft


class AssembleTest(unittest.TestCase):
    def test_quiet_source_audio_is_not_tiled_under_the_edit(self):
        sr = craft.SR
        t = np.arange(6 * sr) / sr
        source = 0.01 * np.sin(2 * np.pi * 311 * t)
        source[sr:2 * sr] += 0.3 * np.sin(2 * np.pi * 503 * t[sr:2 * sr])
        source[round(1.75 * sr):round(2.25 * sr)] = 0
        stereo = np.repeat(source[:, None], 2, axis=1)

        with TemporaryDirectory() as tmp:
            src = Path(tmp) / "source.wav"
            out = Path(tmp) / "sound.wav"
            with wave.open(str(src), "wb") as wav:
                wav.setparams((2, 2, sr, 0, "NONE", "not compressed"))
                wav.writeframes((stereo * 32767).astype("<i2").tobytes())

            craft.assemble(src, [{"start": 1.0, "end": 3.0}], [2.0], [0.0], 4.0, out)
            with wave.open(str(out), "rb") as wav:
                self.assertEqual(wav.getnframes(), 4 * sr)
                mix = np.frombuffer(wav.readframes(4 * sr), dtype="<i2").reshape(-1, 2)

        self.assertGreater(np.max(np.abs(mix[sr // 4:sr // 2])), 9000)
        self.assertFalse(np.any(mix[sr:round(1.1 * sr)]))
        handle_end = round((2 + craft.XF) * sr)
        self.assertTrue(np.any(mix[2 * sr:handle_end]))
        self.assertFalse(np.any(mix[handle_end:]))
