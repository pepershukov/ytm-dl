from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class LyricsResult:
    synced: list[tuple[str, int]] | None = None
    plain: str | None = None


def _extract_line(item: Any) -> tuple[str, int] | None:
    if isinstance(item, dict):
        text = item.get("text")
        start_time = item.get("start_time")
    else:
        text = getattr(item, "text", None)
        start_time = getattr(item, "start_time", None)

    if text is None or start_time is None:
        return None
    return str(text), max(0, int(start_time))


def fetch_lyrics(
    ytm: Any,
    video_id: str,
    browse_id: str | None = None) -> LyricsResult:
    """Fetch synced (preferred) or plain lyrics from unauthenticated ytmusicapi."""
    try:
        lyrics_id = browse_id
        if not lyrics_id:
            watch = ytm.get_watch_playlist(video_id, limit=1)
            lyrics_id = watch.get("lyrics") if isinstance(watch, dict) else None
        if not lyrics_id:
            return LyricsResult()

        data = ytm.get_lyrics(lyrics_id, timestamps=True)
        if not isinstance(data, dict):
            return LyricsResult()

        raw_lyrics = data.get("lyrics")
        if data.get("hasTimestamps") and isinstance(raw_lyrics, list):
            lines: list[tuple[str, int]] = []
            for item in raw_lyrics:
                parsed = _extract_line(item)
                if parsed is not None:
                    lines.append(parsed)
            if lines:
                lines.sort(key=lambda pair: pair[1])
                return LyricsResult(synced=lines)

        if isinstance(raw_lyrics, str) and raw_lyrics.strip():
            return LyricsResult(plain=raw_lyrics.strip())

        if isinstance(raw_lyrics, list):
            joined = "\n".join(
                parsed[0]
                for item in raw_lyrics
                if (parsed := _extract_line(item)) is not None
            ).strip()
            if joined:
                return LyricsResult(plain=joined)
    except Exception as exc:
        print(f"Warning: Could not fetch lyrics for {video_id}: {exc}")

    return LyricsResult()


def write_lrc(path: Path, synced: list[tuple[str, int]]) -> None:
    rows: list[str] = []
    for text, start_ms in synced:
        minutes = start_ms // 60_000
        seconds = (start_ms % 60_000) // 1_000
        centiseconds = (start_ms % 1_000) // 10
        rows.append(f"[{minutes:02d}:{seconds:02d}.{centiseconds:02d}] {text.strip()}")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")