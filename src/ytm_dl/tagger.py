from __future__ import annotations

from pathlib import Path

from mutagen.id3 import (
    APIC,
    ID3,
    ID3NoHeaderError,
    SYLT,
    TALB,
    TCON,
    TDRC,
    TIT2,
    TPE1,
    TPE2,
    TPOS,
    TRCK,
    USLT,
    Encoding,
)

from .config import TrackOptions
from .lyrics import LyricsResult
from .metadata import Track


def write_tags(
    mp3_path: Path,
    track: Track,
    options: TrackOptions,
    *,
    cover_path: Path | None = None,
    lyrics: LyricsResult | None = None,
) -> None:
    """Write ID3v2.4 metadata frames in a single pass."""
    try:
        tags = ID3(mp3_path)
    except ID3NoHeaderError:
        tags = ID3()

    if not options.no_title and track.title:
        tags.delall("TIT2")
        tags.add(TIT2(encoding=Encoding.UTF8, text=[track.title]))

    if not options.no_artist:
        if track.artists:
            tags.delall("TPE1")
            tags.add(TPE1(encoding=Encoding.UTF8, text=track.artists))
        if track.album_artist:
            tags.delall("TPE2")
            tags.add(TPE2(encoding=Encoding.UTF8, text=[track.album_artist]))

    if not options.no_album:
        album = track.album or track.title
        if album:
            tags.delall("TALB")
            tags.add(TALB(encoding=Encoding.UTF8, text=[album]))

    if not options.no_track_num and track.track_number is not None:
        track_str = (
            f"{track.track_number}/{track.track_total}"
            if track.track_total is not None
            else str(track.track_number)
        )
        tags.delall("TRCK")
        tags.add(TRCK(encoding=Encoding.UTF8, text=[track_str]))

    if not options.no_disc_num and track.disc_number is not None:
        tags.delall("TPOS")
        tags.add(TPOS(encoding=Encoding.UTF8, text=[str(track.disc_number)]))

    if not options.no_year and track.year:
        tags.delall("TDRC")
        tags.add(TDRC(encoding=Encoding.UTF8, text=[str(track.year)]))

    if not options.no_genre and track.genres:
        tags.delall("TCON")
        tags.add(TCON(encoding=Encoding.UTF8, text=track.genres))

    if not options.no_cover and cover_path is not None and cover_path.is_file():
        tags.delall("APIC")
        tags.add(
            APIC(
                encoding=Encoding.UTF8,
                mime="image/jpeg",
                type=3,
                desc="Cover",
                data=cover_path.read_bytes(),
            )
        )

    if not options.no_lyrics and lyrics is not None:
        tags.delall("SYLT")
        tags.delall("USLT")
        if lyrics.synced:
            tags.add(
                SYLT(
                    encoding=Encoding.UTF8,
                    lang="und",
                    format=2,
                    type=1,
                    desc="",
                    text=lyrics.synced,
                )
            )
            plain_text = "\n".join(text.strip() for text, _ in lyrics.synced).strip()
            if plain_text:
                tags.add(
                    USLT(
                        encoding=Encoding.UTF8,
                        lang="und",
                        desc="",
                        text=plain_text,
                    )
                )
        elif lyrics.plain:
            tags.add(
                USLT(
                    encoding=Encoding.UTF8,
                    lang="und",
                    desc="",
                    text=lyrics.plain,
                )
            )

    tags.save(mp3_path, v2_version=4)