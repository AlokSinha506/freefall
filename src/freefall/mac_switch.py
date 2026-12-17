"""Resolve explicit Mac app switches to installed application bundles only."""

import plistlib
import re
from pathlib import Path

from .instant import Intent

_ROOTS = (
    Path("/Applications"), Path("/Applications/Utilities"),
    Path("/System/Applications"), Path("/System/Applications/Utilities"),
    Path.home() / "Applications",
)
_ALIASES = {
    "codex": "com.openai.codex", "codec": "com.openai.codex", "code x": "com.openai.codex",
    "codecs": "com.openai.codex", "chrome": "com.google.chrome", "vs code": "com.microsoft.vscode",
    "safari": "com.apple.safari", "text edit": "com.apple.textedit",
}


def switch(text: str, roots=None) -> Intent | None:
    if len(text) > 150 or not text.isprintable():
        return None
    phrase = " ".join(text.casefold().split()).rstrip(" .!?")
    match = re.fullmatch(
        r"(?:please )?(?:switch (?:from [\w -]+? )?(?:back )?to|take me (?:back )?to|"
        r"go (?:back )?to|back to|bring up|open|launch|activate) (?:the )?(.+?)(?:,? please)?", phrase
    )
    if not match:
        return None
    name = re.sub(r" (?:app|application|screen|window)$", "", match[1])
    if not re.fullmatch(r"[\w +'-]+", name):
        return None
    alias = _ALIASES.get(name)
    seen = set()
    for root in _ROOTS if roots is None else roots:
        for path in root.glob("*.app"):
            stem = path.stem.casefold()
            if stem in seen:
                continue
            seen.add(stem)
            if not alias and stem.replace(" ", "") != name.replace(" ", ""):
                continue
            if not re.fullmatch(r"[\w +'-]+", stem):
                continue
            try:
                with (path / "Contents/Info.plist").open("rb") as stream:
                    info = plistlib.load(stream)
                bundle = info.get("CFBundleIdentifier")
            except (OSError, ValueError, plistlib.InvalidFileException, AttributeError):
                continue
            if not isinstance(bundle, str) or not bundle or (alias and bundle.casefold() != alias):
                continue
            return Intent("open", text=path.stem, expected_bundle=bundle)
    return None
