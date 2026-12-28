from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from .config import Config
from .deps import Dependencies
from .lyrics import LyricsResult, fetch_lyrics, write_lrc
from .metadata import MetadataResolver, Track, merge_tracks, track_from_ytdlp_info
from .tagger import write_tags
from .urls import Target

_SQUARE_CROP_PPA = (
    'ThumbnailsConvertor+ffmpeg_o:-c:v mjpeg '
    '-vf "crop=\'if(gt(ih,iw),iw,ih)\':\'if(gt(iw,ih),ih,iw)\'"'
)


def _remove_if_exists(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        pass


def _cleanup_track_temp(temp_dir: Path, video_id: str) -> None:
    for item in temp_dir.glob(f"{video_id}.*"):
        _remove_if_exists(item)


def _cleanup_empty_temp(temp_dir: Path, output_root: Path) -> None:
    try:
        if temp_dir.is_dir() and not any(temp_dir.iterdir()):
            temp_dir.rmdir()
    except OSError:
        pass

    parent_temp = output_root / ".temp"
    try:
        if parent_temp.is_dir() and not any(parent_temp.iterdir()):
            parent_temp.rmdir()
    except OSError:
        pass


def download_tracks(
    *,
    target: Target,
    tracks_by_id: dict[str, Track],
    track_ids: list[str] | None,
    config: Config,
    deps: Dependencies,
    resolver: MetadataResolver,
) -> list[str]:
    """Download, tag, and move tracks one by one.

    If track_ids is None (download mode), only missing tracks are fetched.
    If track_ids is provided (manual mode), those exact IDs are downloaded.
    Returns a list of failed video IDs.
    """
    target.output_dir.mkdir(parents=True, exist_ok=True)
    temp_dir = target.temp_dir

    if track_ids is None:
        existing_ids = {p.stem for p in target.output_dir.glob("*.mp3")}
        selected_ids = [vid for vid in tracks_by_id if vid not in existing_ids]
        if not selected_ids:
            print("All tracks are already downloaded.")
            return []
    else:
        selected_ids = [vid for vid in track_ids if vid in tracks_by_id]
        if not selected_ids:
            print("No matching tracks selected for download.")
            return []

    if not config.continue_download and temp_dir.exists():
        shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(parents=True, exist_ok=True)

    failed_ids: list[str] = []
    total = len(selected_ids)
    print(f"Downloading {total} track(s) into {target.output_dir}...")

    try:
        for index, video_id in enumerate(selected_ids, start=1):
            track = tracks_by_id[video_id]
            options = config.track_options(video_id)
            print(f"[{index}/{total}] {video_id} - {track.title}")

            assert deps.yt_dlp_path is not None
            cmd = [
                str(deps.yt_dlp_path),
                "--no-playlist",
                "--write-info-json",
                "-x",
                "--audio-format",
                "mp3",
                "--audio-quality",
                "0",
                "-t",
                "sleep",
                "-f",
                "bestaudio/best",
                "--continue" if config.continue_download else "--no-continue",
                "-o",
                "%(id)s.%(ext)s",
                *config.cookie_args(),
            ]
            if deps.ffmpeg_dir is not None:
                cmd.extend(["--ffmpeg-location", str(deps.ffmpeg_dir)])
            if not options.no_cover:
                cmd.extend(
                    [
                        "--write-thumbnail",
                        "--convert-thumbnails",
                        "jpg",
                        "--ppa",
                        _SQUARE_CROP_PPA,
                    ]
                )
            cmd.extend(["--", f"https://music.youtube.com/watch?v={video_id}"])

            result = subprocess.run(cmd, cwd=temp_dir, check=False)

            mp3_temp = temp_dir / f"{video_id}.mp3"
            if result.returncode != 0 or not mp3_temp.is_file():
                print(
                    f"Error: Failed to download {video_id} "
                    f"(yt-dlp exit code {result.returncode})."
                )
                failed_ids.append(video_id)
                if not config.continue_download:
                    _cleanup_track_temp(temp_dir, video_id)
                continue

            if track.source != "ytmusicapi":
                track = resolver.enrich_track(track)

            info_temp = temp_dir / f"{video_id}.info.json"
            if info_temp.is_file():
                try:
                    info = json.loads(info_temp.read_text(encoding="utf-8"))
                    fallback = track_from_ytdlp_info(info)
                    track = (
                        merge_tracks(track, fallback)
                        if track.source == "ytmusicapi"
                        else fallback
                    )
                except (OSError, json.JSONDecodeError):
                    pass

            cover_temp = temp_dir / f"{video_id}.jpg"
            cover_path = cover_temp if cover_temp.is_file() else None

            lyrics = LyricsResult()
            if not options.no_lyrics:
                lyrics = fetch_lyrics(
                    resolver.ytm, video_id, browse_id=track.lyrics_browse_id
                )

            try:
                write_tags(
                    mp3_temp,
                    track,
                    options,
                    cover_path=cover_path,
                    lyrics=lyrics,
                )

                dest_mp3 = target.output_dir / f"{video_id}.mp3"
                dest_lrc = target.output_dir / f"{video_id}.lrc"
                shutil.move(str(mp3_temp), str(dest_mp3))

                if not options.no_lyrics and lyrics.synced:
                    write_lrc(dest_lrc, lyrics.synced)
                else:
                    _remove_if_exists(dest_lrc)
            except Exception as exc:
                print(f"Error: Failed to tag/save {video_id}: {exc}")
                failed_ids.append(video_id)
            finally:
                _cleanup_track_temp(temp_dir, video_id)
    except KeyboardInterrupt:
        if not config.continue_download:
            shutil.rmtree(temp_dir, ignore_errors=True)
            _cleanup_empty_temp(temp_dir, config.output_dir)
        raise

    if not config.continue_download or not failed_ids:
        shutil.rmtree(temp_dir, ignore_errors=True)
        _cleanup_empty_temp(temp_dir, config.output_dir)

    return failed_ids