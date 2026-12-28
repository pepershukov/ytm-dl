from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, urlparse


@dataclass(frozen=True)
class Target:
    kind: Literal["track", "playlist"]
    target_id: str
    url: str
    output_dir: Path

    @property
    def text_path(self) -> Path:
        if self.kind == "track":
            return self.output_dir / f"{self.target_id}.txt"
        return self.output_dir / "songs.txt"

    @property
    def json_path(self) -> Path:
        if self.kind == "track":
            return self.output_dir / f"{self.target_id}.json"
        return self.output_dir / "songs.json"

    @property
    def temp_dir(self) -> Path:
        if self.kind == "track":
            return self.output_dir / ".temp" / self.target_id
        return self.output_dir / ".temp"


def parse_url(raw_url: str, output_root: Path) -> Target:
    """Parse a YouTube Music URL into a Target.

    Supports ?v= (single track) and ?list= (playlist/album).
    If both ?v= and ?list= are present, ?list= is stripped and ?v= wins.
    /browse/ URLs are rejected.
    """
    cleaned = raw_url.strip()
    parsed = urlparse(cleaned)

    if parsed.scheme not in {"http", "https"}:
        raise ValueError(f"URL must start with http:// or https://: {cleaned!r}")

    if parsed.path.startswith("/browse/"):
        raise ValueError(
            f"'/browse/' URLs are not supported; pass a '?list=' or '?v=' URL instead: {cleaned!r}"
        )

    params = parse_qs(parsed.query)
    video_ids = params.get("v")
    list_ids = params.get("list")

    if video_ids:
        video_id = video_ids[0].strip()
        if not video_id:
            raise ValueError(f"Empty video ID in URL: {cleaned!r}")
        return Target(
            kind="track",
            target_id=video_id,
            url=f"https://music.youtube.com/watch?v={video_id}",
            output_dir=output_root,
        )

    if list_ids:
        list_id = list_ids[0].strip()
        if not list_id:
            raise ValueError(f"Empty playlist/album ID in URL: {cleaned!r}")
        return Target(
            kind="playlist",
            target_id=list_id,
            url=f"https://music.youtube.com/playlist?list={list_id}",
            output_dir=output_root / list_id,
        )

    raise ValueError(f"URL must contain a '?v=' or '?list=' parameter: {cleaned!r}")