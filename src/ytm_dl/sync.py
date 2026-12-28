from __future__ import annotations

from pathlib import Path


def sync_folder(output_dir: Path, valid_ids: set[str]) -> int:
    """Remove local .mp3 and .lrc files whose video IDs are no longer in the playlist."""
    removed = 0

    for mp3_path in sorted(output_dir.glob("*.mp3")):
        if mp3_path.stem not in valid_ids:
            print(f"Removing {mp3_path.name} (no longer in playlist).")
            mp3_path.unlink(missing_ok=True)
            removed += 1
            lrc_path = mp3_path.with_suffix(".lrc")
            if lrc_path.is_file():
                lrc_path.unlink(missing_ok=True)

    for lrc_path in sorted(output_dir.glob("*.lrc")):
        if lrc_path.stem not in valid_ids:
            print(f"Removing orphaned {lrc_path.name}.")
            lrc_path.unlink(missing_ok=True)

    if removed == 0:
        print("Sync complete: nothing to remove.")
    else:
        print(f"Sync complete: removed {removed} track(s).")
    return removed