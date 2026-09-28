# User-supplied sound effects source

Downloaded on 2026-09-12 for Nathan's authorized local Boyd Clips edit.

## Source

- URL: https://www.youtube.com/watch?v=2P6QerHOCGE
- YouTube ID: `2P6QerHOCGE`
- Title: `Top 100 Sound Effects For Editing (2026)`
- Channel/uploader: `MrShark`
- Upload date reported by YouTube metadata: 2026-06-07
- Duration reported by YouTube metadata: 252 seconds
- Full downloaded source: `source.mkv`
- Original downloaded audio stream: `source_audio.webm`
- Metadata snapshot: `source.info.json`
- Uploader description: `source.description`
- Auto-captions: `source.en.srt` and `source.en-orig.srt`
- Downloaded streams: YouTube format 299 (H.264, 1920x1080, 60 fps) and format 251 (Opus, stereo, 48 kHz), merged without re-encoding.
- Download command: `yt-dlp --js-runtimes node --remote-components ejs:github --no-playlist -f "299+251" --merge-output-format mkv --windows-filenames -o "source.%(ext)s" "https://www.youtube.com/watch?v=2P6QerHOCGE"`

## Rights information found

The uploader description says `Free to use` and links a Google Drive SFX pack. The YouTube metadata has no license value. No separate license text or proof of ownership for the individual effects was present in the captured metadata. This record preserves the uploader's claim; it does not add or infer rights.

## Verified labels and cuts

Times below are source-media times. The chapter/description timestamp identifies the listed effect. The contact sheets confirm the on-screen label. The WAV boundaries use measured audio onset/tail with short quiet handles.

| Output | Listed timestamp | On-screen label window | WAV source range | Duration | Purpose |
| --- | ---: | ---: | ---: | ---: | --- |
| `riser.wav` | 00:43 | about 00:43.5-00:46.0 | 00:44.100-00:45.890 | 1.790 s | Selected build-up cue |
| `ding.wav` | 00:56 | about 00:56.5-00:57.5 | 00:56.575-00:57.770 | 1.195 s | Selected bell/ding cue; first effect explicitly labeled `DING` |
| `ding_alt_52.wav` | 01:53 | about 01:53.5-01:54.5 | 01:53.845-01:54.800 | 0.955 s | Alternate effect also labeled `DING` |
| `bell_55_reference.wav` | 01:57 | about 01:57.0-01:58.5 | 01:57.435-01:58.850 | 1.415 s | Reference effect labeled `BELL`; retained because Nathan asked to use `DING` for the bell cue |
| `whoosh.wav` | 00:32 | about 00:32.75-00:33.75 | 00:33.020-00:33.390 | 0.370 s | Selected fast return-to-court cue; on-screen label `WHOOSH 2` |

Label evidence:

- `labels_riser.jpg`: source window 00:42.0-00:48.0, sampled every 0.5 second.
- `labels_ding_056.jpg`: source window 00:54.5-00:58.5, sampled every 0.5 second.
- `labels_ding_bell.jpg`: source window 01:51.5-02:00.5, sampled every 0.5 second.
- `labels_whoosh_2.jpg`: source window 00:30.5-00:34.0, sampled every 0.25 second. It confirms `SOUND 13 / WHOOSH 2` around the selected audio.

## Technical verification

All WAV files are stereo 48 kHz, 24-bit PCM (`pcm_s24le`), decoded from the source Opus track. No normalization was applied.

The raw format-251 file and merged MKV both report one Opus packet-header warning during full-file decode near material outside these cuts. Every extracted WAV decodes with no FFmpeg error. The selected ranges were decoded independently and are not affected by that warning.

| Output | Peak | Leading quiet | Trailing quiet / tail check |
| --- | ---: | ---: | ---: |
| `riser.wav` | -2.8 dBFS | 31.7 ms below -60 dB | 27.5 ms below -60 dB; final 20 ms peak -63.6 dBFS |
| `ding.wav` | -5.6 dBFS | 22.3 ms below -60 dB | 27.7 ms below -60 dB; final 20 ms peak -86.4 dBFS |
| `ding_alt_52.wav` | -12.9 dBFS | 25.9 ms below -60 dB | final 20 ms peak -53.9 dBFS; natural low-level tail, no full-scale clip |
| `bell_55_reference.wav` | -8.6 dBFS | 28.7 ms below -60 dB | 181.7 ms below -50 dB; final 20 ms peak -69.8 dBFS |
| `whoosh.wav` | -3.1 dBFS | 24.8 ms below -55 dB | 26.5 ms below -55 dB; final 20 ms peak -58.1 dBFS |

For the return to live courtroom audio, use a restrained starting gain of -24 dB and place the 0.370-second cue in the transition gap so its tail ends before Judge Boyd's first word. Final mix approval still depends on listening to the rendered transition.

## SHA-256

```text
b0069f625ef0f71d5a69483848cfd1814e38b8c841da016cc4bcf800dbb5e9d1  source.mkv
3bda8ffd8c77ee46c7284a003ae91ef5db1a39a05d9581be2a01af970032898b  source_audio.webm
537c7d8937ccd828e0e04c666272669341fba804a9dd512f49f0098952734777  source.info.json
898b9844abdfc41ad4aad3c9a7fea6250ff1a4214ca90aa9a3edf2aa9751b0b3  source.description
d21c5d1526f4fbaa2795cbc276f88186785a70bfff1f06734b5d66191bc6c9a3  source.en.srt
d21c5d1526f4fbaa2795cbc276f88186785a70bfff1f06734b5d66191bc6c9a3  source.en-orig.srt
84e45025ce0eb5e78738cafc7d9ecaccc2a86b7e125aec630723ae8f694c0bcf  riser.wav
192a10e9fb2daa5a62c8afeac4ca201f59b99e10e0882042788b85f97766ce84  ding.wav
a5e8a602b3c2657e1d01282487af060db154a25337f94e31c5e174973b7cf97a  ding_alt_52.wav
bac2be4c8b699384a10f018266ed37d66d105d138efc38b7b30616e69ed313fa  bell_55_reference.wav
f0a9a43eb1300232152cfa6e3ccac85b2b27b1710283bcf3254ea9c88a045344  whoosh.wav
0b4b106a2ab806d2f4c9903af862fd424d0f901ca99076371feab351677a9a00  labels_riser.jpg
67e00c98e249bc1f746417e922627f98f43d0f69685bc5f9cf203e04f4d4386b  labels_ding_056.jpg
60218459d2fb6431bc7f5e430ece1dcb5886ab139685bf018fdf27fc31efa3c8  labels_ding_bell.jpg
e976b265a4908826d4af8e328b6da82f23cee251e8e21c1964431324f0cf7f41  labels_whoosh_2.jpg
```
