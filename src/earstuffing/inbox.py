"""What changed since the user last reviewed: new discussion replies and new episodes,
plus voice notes that still have no reply.

discussion.md files are append-only in normal use, so "seen" is stored as the byte
length of each file at the last review, plus a hash of those bytes. A file whose seen
prefix no longer matches (it shrank, or text was inserted or changed above the end)
was edited, and is shown in full.
"""

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from earstuffing import library

STATE = "inbox.json"
NOTE_HEADING = re.compile(r"^## Note (\S+)", re.MULTILINE)
REPLY_HEADING = re.compile(r"^## Re: note (\S+)", re.MULTILINE)


def _state_path(data_dir: Path) -> Path:
    return data_dir / STATE


def load_state(data_dir: Path) -> dict:
    path = _state_path(data_dir)
    if not path.exists():
        return {"reviewed_at": None, "seen_bytes": {}, "seen_sha256": {}}
    return json.loads(path.read_text())


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def unanswered_notes(episode: Path) -> list[str]:
    """Ids of notes in notes.md with no `## Re: note <id>` reply in discussion.md."""
    notes = episode / library.NOTES
    if not notes.exists():
        return []
    discussion = episode / library.DISCUSSION
    replied = set(REPLY_HEADING.findall(discussion.read_text())) if discussion.exists() else set()
    return [i for i in NOTE_HEADING.findall(notes.read_text()) if i not in replied]


def collect(data_dir: Path) -> list[dict]:
    """Papers with discussion added or an episode published since the last review, or with
    notes still awaiting a reply (shown until answered, whatever the review state)."""
    state = load_state(data_dir)
    reviewed_at, seen = state["reviewed_at"], state["seen_bytes"]
    # State written before hashes were recorded has no seen_sha256; trust the offsets then.
    hashes = state.get("seen_sha256", {})
    items = []
    for meta in sorted(library.all_metas(data_dir), key=lambda m: m["number"]):
        slug = meta["slug"]
        episode = library.episode_dir(data_dir, slug)
        discussion = episode / library.DISCUSSION
        new_text, edited = "", False
        if discussion.exists():
            data = discussion.read_bytes()
            offset = seen.get(slug, 0)
            if len(data) < offset or (slug in hashes and _sha256(data[:offset]) != hashes[slug]):
                offset, edited = 0, True
            new_text = data[offset:].decode("utf-8").strip()
        rendered = meta.get("rendered_at")
        new_episode = bool(rendered) and (reviewed_at is None or rendered > reviewed_at)
        unanswered = unanswered_notes(episode)
        if new_text or new_episode or unanswered:
            items.append({
                "number": meta["number"],
                "slug": slug,
                "title": meta["title"],
                "new_episode": new_episode,
                "discussion_edited": edited,
                "new_discussion": new_text,
                "unanswered_notes": unanswered,
                "discussion_file": str(discussion) if discussion.exists() else None,
            })
    return items


def mark_reviewed(data_dir: Path) -> dict:
    """Record everything as seen now."""
    seen, hashes = {}, {}
    for meta in library.all_metas(data_dir):
        discussion = library.episode_dir(data_dir, meta["slug"]) / library.DISCUSSION
        if discussion.exists():
            data = discussion.read_bytes()
            seen[meta["slug"]], hashes[meta["slug"]] = len(data), _sha256(data)
    state = {"reviewed_at": datetime.now(timezone.utc).isoformat(), "seen_bytes": seen,
             "seen_sha256": hashes}
    _state_path(data_dir).write_text(json.dumps(state, indent=2) + "\n")
    return state
