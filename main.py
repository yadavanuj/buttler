import argparse
import json
import re
from pathlib import Path
from urllib.parse import parse_qs, urlparse
import cv2
import yt_dlp
from moviepy import VideoFileClip, concatenate_videoclips  # MoviePy v2+ syntax


def parse_timestamp(timestamp: str) -> float:
    """Convert a timestamp such as ``01:30`` or ``1:02:30.5`` to seconds."""
    if not isinstance(timestamp, str):
        raise TypeError("timestamp must be a string in MM:SS or HH:MM:SS format.")

    parts = timestamp.strip().split(":")
    if len(parts) not in (2, 3) or any(not part for part in parts):
        raise ValueError("Timestamp must use MM:SS or HH:MM:SS format.")
    if not re.fullmatch(r"\d+(?:\.\d+)?", parts[-1]):
        raise ValueError("Seconds must be a non-negative number below 60.")
    if len(parts) == 3 and not re.fullmatch(r"\d+", parts[0]):
        raise ValueError("Hours must be a non-negative whole number.")
    if len(parts) == 2 and not re.fullmatch(r"\d+", parts[0]):
        raise ValueError("Minutes must be a non-negative whole number.")

    seconds = float(parts[-1])
    middle = int(parts[-2])
    if seconds >= 60 or middle >= 60 and len(parts) == 3:
        raise ValueError("Seconds and minutes in a timestamp must be below 60.")
    if len(parts) == 2:
        return middle * 60 + seconds
    return int(parts[0]) * 3600 + middle * 60 + seconds


def parse_time_range(time_range: str) -> tuple[float, float]:
    """Convert a range such as ``02:30 - 04:50`` to start/end seconds."""
    if not isinstance(time_range, str):
        raise TypeError("time_range must be a string like '02:30 - 04:50'.")
    match = re.fullmatch(r"\s*(.+?)\s*(?:-|–|—)\s*(.+?)\s*", time_range)
    if not match:
        raise ValueError("Range must contain a start and end, e.g. '02:30 - 04:50'.")
    start, end = (parse_timestamp(value) for value in match.groups())
    if end <= start:
        raise ValueError("Range end must be later than its start.")
    return start, end


def download_video(url: str, output_path: str = "downloaded_video.mp4") -> str:
    ydl_opts = {
        "format": "bestvideo[ext=mp4]+bestaudio[ext=m4a]/best[ext=mp4]/best",
        "outtmpl": output_path,
        "overwrites": True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])
    return output_path


def take_screenshot(video_path: str, timestamp_sec: float, image_path: str) -> None:
    cap = cv2.VideoCapture(video_path)
    # Jump directly to the requested millisecond
    cap.set(cv2.CAP_PROP_POS_MSEC, timestamp_sec * 1000)
    success, frame = cap.read()
    if success:
        cv2.imwrite(image_path, frame)
        print(f"Screenshot saved to {image_path}")
    else:
        print("Failed to capture frame at that timestamp.")
    cap.release()


def take_screenshot_at(video_path: str, timestamp: str, image_path: str) -> None:
    """Take a screenshot using a human-readable timestamp, e.g. ``01:30``."""
    take_screenshot(video_path, parse_timestamp(timestamp), image_path)


def split_video(
    video_path: str,
    start_sec: float,
    end_sec: float | None,
    clip_path: str,
    remove_audio: bool = False,
) -> None:
    with VideoFileClip(video_path) as video:
        if video.duration is not None:
            if start_sec < 0 or start_sec >= video.duration:
                raise ValueError(
                    f"start_sec ({start_sec}) must be within [0, {video.duration:.2f})."
                )
            effective_end = (
                video.duration if end_sec is None else min(end_sec, video.duration)
            )
        else:
            effective_end = end_sec

        if effective_end is not None and effective_end <= start_sec:
            raise ValueError(
                f"end_sec ({effective_end}) must be greater than start_sec ({start_sec})."
            )

        # MoviePy v2 uses .subclipped(start, end)
        with video.subclipped(start_sec, effective_end) as subclip:
            if remove_audio:
                subclip = subclip.without_audio()
            subclip.write_videofile(clip_path, codec="libx264", audio_codec="aac")
        print(f"Split clip saved to {clip_path}")


def split_video_range(
    video_path: str, time_range: str, clip_path: str, remove_audio: bool = False
) -> None:
    """Split a clip using a human-readable range, e.g. ``02:30 - 04:50``."""
    start_sec, end_sec = parse_time_range(time_range)
    split_video(video_path, start_sec, end_sec, clip_path, remove_audio=remove_audio)


def youtube_video_id(url: str) -> str:
    """Get the video ID from common YouTube URL forms for output naming."""
    parsed = urlparse(url)
    host = parsed.netloc.lower().removeprefix("www.")
    if host in {"youtu.be", "m.youtu.be"}:
        video_id = parsed.path.strip("/").split("/")[0]
    elif host.endswith("youtube.com"):
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        else:
            pieces = parsed.path.strip("/").split("/")
            video_id = pieces[1] if len(pieces) > 1 and pieces[0] in {
                "shorts", "embed", "live"
            } else ""
    else:
        video_id = ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", video_id):
        raise ValueError(f"Could not find a YouTube video ID in URL: {url}")
    return video_id


def process_video_jobs(json_path: str, output_dir: str = "output") -> None:
    """Download and process videos described by a JSON array.

    Each item has a ``url`` plus optional ``screenshots`` (timestamp strings)
    and ``trims`` (start/end range strings) arrays.
    """
    with open(json_path, encoding="utf-8") as jobs_file:
        jobs = json.load(jobs_file)
    if not isinstance(jobs, list):
        raise ValueError("The JSON file must contain an array of video objects.")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    for position, job in enumerate(jobs, start=1):
        if not isinstance(job, dict) or not isinstance(job.get("url"), str):
            raise ValueError(f"Item {position} must be an object with a string 'url'.")
        video_id = youtube_video_id(job["url"])
        screenshots = job.get("screenshots", [])
        trims = job.get("trims", [])
        remove_audio = job.get("remove_audio", False)
        if not isinstance(remove_audio, bool):
            raise ValueError(f"Item {position} 'remove_audio' must be true or false.")
        if not isinstance(screenshots, list) or not all(isinstance(t, str) for t in screenshots):
            raise ValueError(f"Item {position} 'screenshots' must be an array of timestamps.")
        if not isinstance(trims, list) or not all(isinstance(t, str) for t in trims):
            raise ValueError(f"Item {position} 'trims' must be an array of time ranges.")

        prefix = f"{video_id}_{position:03d}"
        downloaded_video = output_path / f"{prefix}_source.mp4"
        download_video(job["url"], str(downloaded_video))
        for index, timestamp in enumerate(screenshots, start=1):
            image_path = output_path / f"{prefix}_screenshot_{index:02d}.png"
            take_screenshot_at(str(downloaded_video), timestamp, str(image_path))
        for index, time_range in enumerate(trims, start=1):
            clip_path = output_path / f"{prefix}_trim_{index:02d}.mp4"
            split_video_range(
                str(downloaded_video), time_range, str(clip_path), remove_audio=remove_audio
            )


def process_stitch_jobs(json_path: str, output_dir: str = "output") -> None:
    """Stitch ordered clip paths described by a JSON array."""
    with open(json_path, encoding="utf-8") as jobs_file:
        jobs = json.load(jobs_file)
    if not isinstance(jobs, list):
        raise ValueError("The stitch JSON file must contain an array of stitch objects.")

    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    for position, job in enumerate(jobs, start=1):
        if not isinstance(job, dict):
            raise ValueError(f"Stitch item {position} must be an object.")
        clips = job.get("videos")
        if not isinstance(clips, list) or len(clips) < 2 or not all(
            isinstance(path, str) for path in clips
        ):
            raise ValueError(f"Stitch item {position} 'videos' must be an array of at least two paths.")
        output_name = job.get("output", f"stitched_{position:03d}.mp4")
        if not isinstance(output_name, str) or not output_name:
            raise ValueError(f"Stitch item {position} 'output' must be a non-empty filename.")
        output_file = Path(output_name)
        if not output_file.is_absolute():
            output_file = output_path / output_file

        video_clips = []
        try:
            video_clips = [VideoFileClip(path) for path in clips]
            with concatenate_videoclips(video_clips, method="compose") as stitched:
                stitched.write_videofile(
                    str(output_file), codec="libx264", audio_codec="aac"
                )
        finally:
            for clip in video_clips:
                clip.close()
        print(f"Stitched video saved to {output_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Process video jobs or stitch clips from JSON.")
    parser.add_argument("json_file", nargs="?", help="Path to a JSON array of video processing jobs")
    parser.add_argument("--stitch", help="Path to a JSON array of video stitching jobs")
    parser.add_argument("--output-dir", default="output", help="Directory for downloaded videos and generated files")
    args = parser.parse_args()
    if bool(args.json_file) == bool(args.stitch):
        parser.error("provide a jobs JSON path or --stitch JSON path")
    if args.stitch:
        process_stitch_jobs(args.stitch, args.output_dir)
    else:
        process_video_jobs(args.json_file, args.output_dir)
