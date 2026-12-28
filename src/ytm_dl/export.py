from __future__ import annotations

import json

import tabulate

from .config import Config
from .metadata import PlaylistMetadata, Track
from .urls import Target


def generate_table(tracks: list[Track], config: Config) -> list[list[object]]:
    rows: list[list[object]] = []
    for index, track in enumerate(tracks, start=1):
        opts = config.track_options(track.video_id)
        title = "" if opts.no_title else track.title
        artist = "" if opts.no_artist else ", ".join(track.artists)
        album = "" if opts.no_album else (track.album or track.title)
        rows.append([index, track.video_id, title, artist, album])
    return rows


def format_table(rows: list[list[object]]) -> str:
    return tabulate.tabulate(
        rows,
        headers=["", "YouTube ID", "Title", "Artist", "Album"],
        tablefmt="presto",
    )


def write_text(target: Target, tracks: list[Track], config: Config) -> None:
    target.output_dir.mkdir(parents=True, exist_ok=True)
    table = format_table(generate_table(tracks, config))
    target.text_path.write_text(table + "\n", encoding="utf-8")
    print(f"Wrote track list to {target.text_path}")


def write_json(target: Target, metadata: PlaylistMetadata) -> None:
    target.output_dir.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(metadata.to_dict(), ensure_ascii=False, indent=2)
    target.json_path.write_text(payload + "\n", encoding="utf-8")
    print(f"Wrote metadata JSON to {target.json_path}")


def choose_tracks(tracks: list[Track], config: Config) -> list[str]:
    print(f"\n{format_table(generate_table(tracks, config))}\n")
    max_index = len(tracks)
    while True:
        raw = input(
            f"Enter track numbers to download (1-{max_index}, e.g. 1-5,8,10): "
        )
        try:
            if not raw.strip():
                raise ValueError("Enter at least one track number or range.")

            indices: list[int] = []
            for part in raw.split(","):
                token = part.strip()
                if not token:
                    raise ValueError(f"Empty item in selection: {raw!r}")

                if "-" in token:
                    bounds = token.split("-")
                    if len(bounds) != 2 or not all(b.strip().isdigit() for b in bounds):
                        raise ValueError(f"Invalid range: {token!r}")
                    start, end = int(bounds[0].strip()), int(bounds[1].strip())
                    if start < 1 or end > max_index or start > end:
                        raise ValueError(
                            f"Range {start}-{end} is out of bounds (valid: 1-{max_index})."
                        )
                    indices.extend(range(start - 1, end))
                else:
                    if not token.isdigit():
                        raise ValueError(f"Invalid track number: {token!r}")
                    num = int(token)
                    if num < 1 or num > max_index:
                        raise ValueError(
                            f"Track number {num} is out of bounds (valid: 1-{max_index})."
                        )
                    indices.append(num - 1)

            selected_indices = list(dict.fromkeys(indices))
        except ValueError as exc:
            print(f"Invalid selection: {exc}")
            continue
        return [tracks[i].video_id for i in selected_indices]