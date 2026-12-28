from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .config import Config
from .urls import Target


class MetadataError(Exception):
    """Raised when playlist or track metadata cannot be retrieved."""


@dataclass
class Track:
    video_id: str
    title: str
    artists: list[str] = field(default_factory=list)
    album: str | None = None
    album_artist: str | None = None
    track_number: int | None = None
    track_total: int | None = None
    disc_number: int | None = None
    year: str | None = None
    genres: list[str] = field(default_factory=list)
    source: str = "yt-dlp"
    lyrics_browse_id: str | None = field(default=None, repr=False)

    def to_dict(self) -> dict[str, Any]:
        return {
            "video_id": self.video_id,
            "title": self.title,
            "artists": self.artists,
            "album": self.album,
            "album_artist": self.album_artist,
            "track_number": self.track_number,
            "track_total": self.track_total,
            "disc_number": self.disc_number,
            "year": self.year,
            "genres": self.genres,
            "source": self.source,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        video_id = data.get("video_id") or data.get("videoId") or data.get("id")
        if not video_id:
            raise MetadataError(f"Track entry missing video ID: {data!r}")

        raw_artists = data.get("artists")
        if isinstance(raw_artists, list):
            artists = [
                a["name"] if isinstance(a, dict) and a.get("name") else str(a)
                for a in raw_artists
                if a
            ]
        else:
            artists = []

        raw_album = data.get("album")
        album = raw_album.get("name") if isinstance(raw_album, dict) else raw_album

        raw_genres = data.get("genres")
        genres = [str(g) for g in raw_genres if g] if isinstance(raw_genres, list) else []

        return cls(
            video_id=str(video_id),
            title=str(data.get("title") or video_id),
            artists=artists,
            album=str(album) if album else None,
            album_artist=str(data["album_artist"]) if data.get("album_artist") else None,
            track_number=_to_int(data.get("track_number")),
            track_total=_to_int(data.get("track_total")),
            disc_number=_to_int(data.get("disc_number")),
            year=str(data["year"]) if data.get("year") else None,
            genres=genres,
            source=str(data.get("source") or "yt-dlp"),
        )


@dataclass
class PlaylistMetadata:
    target_id: str
    kind: str
    title: str | None
    tracks: list[Track]

    def to_dict(self) -> dict[str, Any]:
        return {
            "target_id": self.target_id,
            "kind": self.kind,
            "title": self.title,
            "tracks": [track.to_dict() for track in self.tracks],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any], target: Target) -> PlaylistMetadata:
        raw_tracks = data.get("tracks")
        if raw_tracks is None:
            raw_tracks = data.get("entries") or []
        tracks = [Track.from_dict(item) for item in raw_tracks if item]
        return cls(
            target_id=str(data.get("target_id") or target.target_id),
            kind=str(data.get("kind") or target.kind),
            title=str(data["title"]) if data.get("title") else None,
            tracks=tracks,
        )


def _to_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _split_names(value: Any) -> list[str]:
    if not value:
        return []
    if isinstance(value, list):
        return [
            item["name"].strip() if isinstance(item, dict) and item.get("name") else str(item).strip()
            for item in value
            if item
        ]
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return []


def track_from_ytdlp_info(info: dict[str, Any]) -> Track:
    video_id = str(info.get("id") or info.get("videoId") or "")
    artists = _split_names(
        info.get("artists")
        or info.get("artist")
        or info.get("creator")
        or info.get("uploader")
        or info.get("channel")
    )
    genres = _split_names(info.get("genres") or info.get("genre"))
    album_artist = info.get("album_artist")
    if isinstance(album_artist, list):
        album_artist = ", ".join(str(x) for x in album_artist if x)

    if info.get("release_year"):
        year: str | None = str(info["release_year"])
    else:
        raw_date = info.get("release_date") or info.get("upload_date")
        if isinstance(raw_date, str) and len(raw_date) == 8 and raw_date.isdigit():
            year = f"{raw_date[:4]}-{raw_date[4:6]}-{raw_date[6:8]}"
        else:
            year = str(raw_date) if raw_date else None

    return Track(
        video_id=video_id,
        title=str(info.get("track") or info.get("title") or video_id),
        artists=artists,
        album=str(info["album"]) if info.get("album") else None,
        album_artist=str(album_artist) if album_artist else None,
        track_number=_to_int(info.get("track_number")),
        track_total=_to_int(info.get("track_total")),
        disc_number=_to_int(info.get("disc_number")),
        year=year,
        genres=genres,
        source="yt-dlp",
    )


def merge_tracks(primary: Track, fallback: Track) -> Track:
    """Keep primary (ytmusicapi) core tags authoritative; fill blanks from fallback."""
    return Track(
        video_id=primary.video_id or fallback.video_id,
        title=primary.title or fallback.title,
        artists=primary.artists or fallback.artists,
        album=primary.album or fallback.album,
        album_artist=primary.album_artist or fallback.album_artist,
        track_number=primary.track_number or fallback.track_number,
        track_total=primary.track_total or fallback.track_total,
        disc_number=primary.disc_number or fallback.disc_number,
        year=primary.year or fallback.year,
        genres=primary.genres or fallback.genres,
        source=primary.source,
        lyrics_browse_id=primary.lyrics_browse_id or fallback.lyrics_browse_id,
    )


def _run_ytdlp_json(
    yt_dlp_path: Path, url: str, config: Config, *, flat_playlist: bool
) -> dict[str, Any]:
    cmd = [
        str(yt_dlp_path),
        "--no-warnings",
        "-J",
        "--ignore-errors",
        *config.cookie_args(),
    ]
    if flat_playlist:
        cmd.append("--flat-playlist")
    else:
        cmd.append("--no-playlist")
    cmd.append(url)

    result = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    if result.returncode != 0 or not result.stdout.strip():
        stderr_msg = result.stderr.strip() or f"exit code {result.returncode}"
        raise MetadataError(f"yt-dlp failed for {url}: {stderr_msg}")

    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise MetadataError(f"Failed to parse yt-dlp JSON for {url}: {exc}") from exc


class MetadataResolver:
    """Combines yt-dlp listing with cached unauthenticated ytmusicapi lookups."""

    def __init__(self, ytm: Any) -> None:
        self.ytm = ytm
        self._album_cache: dict[str, dict[str, Any] | None] = {}

    def _get_album(self, album_id: str) -> dict[str, Any] | None:
        if album_id not in self._album_cache:
            try:
                data = self.ytm.get_album(album_id)
                self._album_cache[album_id] = data if isinstance(data, dict) else None
            except Exception:
                self._album_cache[album_id] = None
        return self._album_cache[album_id]

    def _track_from_album_entry(
        self, entry: dict[str, Any], album_data: dict[str, Any]
    ) -> Track | None:
        video_id = entry.get("videoId")
        if not video_id:
            return None
        album_artists = _split_names(album_data.get("artists"))
        total = _to_int(album_data.get("trackCount")) or len(album_data.get("tracks") or [])
        return Track(
            video_id=str(video_id),
            title=str(entry.get("title") or video_id),
            artists=_split_names(entry.get("artists")),
            album=str(album_data["title"]) if album_data.get("title") else None,
            album_artist=", ".join(album_artists) if album_artists else None,
            track_number=_to_int(entry.get("trackNumber")),
            track_total=total or None,
            year=str(album_data["year"]) if album_data.get("year") else None,
            source="ytmusicapi",
        )

    def _track_from_ytm_item(self, item: dict[str, Any]) -> Track | None:
        video_id = item.get("videoId")
        if not video_id:
            return None

        album_info = item.get("album")
        album_name = album_info.get("name") if isinstance(album_info, dict) else None
        album_id = album_info.get("id") if isinstance(album_info, dict) else None

        track = Track(
            video_id=str(video_id),
            title=str(item.get("title") or video_id),
            artists=_split_names(item.get("artists")),
            album=str(album_name) if album_name else None,
            year=str(item["year"]) if item.get("year") else None,
            source="ytmusicapi",
        )

        if album_id:
            album_data = self._get_album(str(album_id))
            if album_data:
                for entry in album_data.get("tracks") or []:
                    if entry.get("videoId") == video_id:
                        album_track = self._track_from_album_entry(entry, album_data)
                        if album_track:
                            track = merge_tracks(track, album_track)
                        break

        return track

    def enrich_track(self, fallback: Track) -> Track:
        """Look up a single videoId in unauthenticated ytmusicapi, keeping fallback."""
        try:
            watch = self.ytm.get_watch_playlist(fallback.video_id, limit=1)
        except Exception:
            return fallback

        tracks = watch.get("tracks") if isinstance(watch, dict) else None
        lyrics_id = watch.get("lyrics") if isinstance(watch, dict) else None

        if not tracks or not isinstance(tracks, list):
            fallback.lyrics_browse_id = lyrics_id
            return fallback

        first = tracks[0]
        if not isinstance(first, dict) or first.get("videoId") != fallback.video_id:
            fallback.lyrics_browse_id = lyrics_id
            return fallback

        ytm_track = self._track_from_ytm_item(first)
        if ytm_track is None:
            fallback.lyrics_browse_id = lyrics_id
            return fallback

        if not ytm_track.year:
            try:
                song_data = self.ytm.get_song(fallback.video_id)
                publish_date = (
                    song_data.get("microformat", {})
                    .get("microformatDataRenderer", {})
                    .get("publishDate")
                )
                if publish_date:
                    ytm_track.year = str(publish_date)
            except Exception:
                pass

        ytm_track.lyrics_browse_id = lyrics_id
        return merge_tracks(ytm_track, fallback)

    def load_target(
        self,
        target: Target,
        yt_dlp_path: Path,
        config: Config,
        *,
        enrich_all: bool,
    ) -> PlaylistMetadata:
        if config.json_path is not None:
            raw = json.loads(config.json_path.read_text(encoding="utf-8"))
            return PlaylistMetadata.from_dict(raw, target)

        if target.kind == "track":
            info = _run_ytdlp_json(
                yt_dlp_path, target.url, config, flat_playlist=False
            )
            fallback = track_from_ytdlp_info(info)
            enriched = self.enrich_track(fallback)
            return PlaylistMetadata(
                target_id=target.target_id,
                kind="track",
                title=enriched.title,
                tracks=[enriched],
            )

        info = _run_ytdlp_json(yt_dlp_path, target.url, config, flat_playlist=True)
        entries = info.get("entries") or []
        ytdlp_tracks: list[Track] = []
        skipped = 0

        for entry in entries:
            if not isinstance(entry, dict) or not entry.get("id"):
                skipped += 1
                continue
            title = entry.get("title") or ""
            if title in {"[Deleted video]", "[Private video]"}:
                skipped += 1
                continue
            ytdlp_tracks.append(track_from_ytdlp_info(entry))

        if skipped:
            print(f"Warning: Skipped {skipped} unavailable/deleted playlist item(s).")

        ytm_title: str | None = None
        batch_map: dict[str, Track] = {}
        loaded_batch = False
        if target.target_id == "LM":
            ytm_title = "Liked Music"
            loaded_batch = True
        elif target.target_id.startswith("OLAK5uy_"):
            try:
                browse_id = self.ytm.get_album_browse_id(target.target_id)
                if browse_id:
                    album_data = self._get_album(str(browse_id))
                    if album_data:
                        for entry in album_data.get("tracks") or []:
                            t = self._track_from_album_entry(entry, album_data)
                            if t:
                                batch_map[t.video_id] = t
                        ytm_title = album_data.get("title")
                        loaded_batch = True
            except Exception:
                pass

        if not loaded_batch:
            try:
                pl_data = self.ytm.get_playlist(target.target_id, limit=None)
                if isinstance(pl_data, dict):
                    for item in pl_data.get("tracks") or []:
                        if not isinstance(item, dict):
                            continue
                        t = self._track_from_ytm_item(item)
                        if t:
                            batch_map[t.video_id] = t
                    ytm_title = pl_data.get("title")
            except Exception:
                pass

        if batch_map:
            print(f"Loaded YouTube Music metadata for {len(batch_map)} track(s) in batch.")

        tracks: list[Track] = []
        missing_count = 0
        for fallback in ytdlp_tracks:
            batched = batch_map.get(fallback.video_id)
            if batched is not None:
                tracks.append(merge_tracks(batched, fallback))
            elif enrich_all:
                missing_count += 1
                tracks.append(self.enrich_track(fallback))
            else:
                tracks.append(fallback)

        if missing_count:
            print(f"Fetched YouTube Music metadata for {missing_count} additional track(s).")

        return PlaylistMetadata(
            target_id=target.target_id,
            kind="playlist",
            title=ytm_title or info.get("title"),
            tracks=tracks,
        )