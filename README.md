# Video helper

This script downloads YouTube videos, extracts screenshots, trims clips, and stitches clips together. Timestamps use `MM:SS` or `HH:MM:SS`; fractional seconds are supported, for example `00:15.5`.

## Install dependencies

Install Python dependencies in your environment:

```powershell
pip install opencv-python yt-dlp moviepy
```

MoviePy also needs FFmpeg available. If FFmpeg is not already available on your system, install it and make sure the `ffmpeg` executable is on `PATH`.

## Download, screenshot, and trim

Pass a JSON file containing an array of video objects:

```powershell
python main.py video_jobs.json
```

Or choose an output directory:

```powershell
python main.py video_jobs.json --output-dir output
```

Example (`video_jobs.example.json`):

```json
[
  {
    "url": "https://www.youtube.com/watch?v=VIDEO_ID",
    "screenshots": ["01:30", "2:15"],
    "trims": ["2:30 - 4:50", "00:10 - 00:25"],
    "remove_audio": true
  },
  {
    "url": "https://youtu.be/ANOTHER_VIDEO_ID",
    "screenshots": ["00:45"],
    "trims": []
  }
]
```

- `url` is required and should be a YouTube video URL.
- `screenshots` is an optional array of timestamps. Each produces a PNG image.
- `trims` is an optional array of `start - end` ranges. Each produces an MP4 clip.
- `remove_audio` is an optional boolean for all trims belonging to that video object. It defaults to `false`.

Output names start with the video's YouTube ID and its 1-based position in the JSON array. Screenshot and trim sequence numbers follow the prefix, for example `VIDEO_ID_001_screenshot_01.png` and `VIDEO_ID_001_trim_01.mp4`. The downloaded source is also saved with that prefix. Files are written under `output/` by default.

## Stitch clips

Pass a second JSON file with an array of stitch jobs:

```powershell
python main.py --stitch video_stitch_jobs.json
```

To choose where the stitched videos are written:

```powershell
python main.py --stitch video_stitch_jobs.json --output-dir output
```

Example (`video_stitch_jobs.example.json`):

```json
[
  {
    "videos": [
      "output/VIDEO_ID_001_trim_01.mp4",
      "output/ANOTHER_VIDEO_ID_002_trim_01.mp4"
    ],
    "output": "highlights.mp4"
  },
  {
    "videos": [
      "output/VIDEO_ID_001_trim_02.mp4",
      "output/VIDEO_ID_001_trim_03.mp4"
    ]
  }
]
```

Each `videos` array must contain at least two input file paths. Clips are stitched in array order. Input paths are resolved from the current working directory. `output` is optional; if omitted, the result is named `stitched_001.mp4`, `stitched_002.mp4`, and so on, in the output directory.

Stitching can take a while because MoviePy decodes and re-encodes the video and audio streams. The current `compose` mode also reconciles clips that have different sizes or frame rates, which requires frame processing. Longer clips and higher resolutions take more time. For clips with matching codecs, dimensions, frame rates, and audio settings, an FFmpeg concat operation that copies streams can be much faster; that fast path is not currently used by this script.
