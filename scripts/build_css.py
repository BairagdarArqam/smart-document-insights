"""Build app/static/app.css with the standalone Tailwind CLI (no Node needed).

Tailwind scans our HTML and JS for the class names we use and writes only the CSS for
those classes. The built file is committed, so the app, CI and Docker never need this
script: run it only after you change classes in app/static/.

    python scripts/build_css.py           # build once
    python scripts/build_css.py --watch   # rebuild on every save while you work

The first run downloads one pinned Tailwind binary into tools/ (ignored by git) and
checks its SHA-256 against the value below, so we always run the exact file we expect.
"""

import hashlib
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path

VERSION = "v4.3.5"
# From the release's sha256sums.txt on GitHub.
BINARIES = {
    ("Windows", "AMD64"): ("tailwindcss-windows-x64.exe",
                           "2803583268c53f4713e89943e211081fddb186c0a4a7d07b5c342c6ae853ec95"),
    ("Linux", "x86_64"): ("tailwindcss-linux-x64",
                          "e47695cee3f0d90623a91f3939b08bdee610eb5ad99340adff9d4145b284d6cc"),
    ("Darwin", "arm64"): ("tailwindcss-macos-arm64",
                          "f3f4f5d1727e2b693b8f1c9a1492b5dd87008c86ea286bee1589cb458e6235fc"),
    ("Darwin", "x86_64"): ("tailwindcss-macos-x64",
                           "a63702686a3ed048b3135d84a73be49ea9d47f880c9b20e54b3ef60934ad8cdf"),
}

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
INPUT = ROOT / "tailwind" / "input.css"
OUTPUT = ROOT / "app" / "static" / "app.css"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tailwind_binary() -> Path:
    """Return the Tailwind binary for this computer, downloading it the first time."""
    key = (platform.system(), platform.machine())
    if key not in BINARIES:
        sys.exit(f"No Tailwind binary listed for {key}. Add it to BINARIES.")
    name, expected = BINARIES[key]
    path = TOOLS / f"{VERSION}-{name}"
    if not path.exists():
        url = f"https://github.com/tailwindlabs/tailwindcss/releases/download/{VERSION}/{name}"
        print(f"Downloading {url}")
        TOOLS.mkdir(exist_ok=True)
        urllib.request.urlretrieve(url, path)
    if sha256(path) != expected:
        path.unlink()
        sys.exit("The downloaded Tailwind binary has the wrong checksum; deleted it. Try again.")
    path.chmod(0o755)
    return path


def main() -> None:
    command = [str(tailwind_binary()), "-i", str(INPUT), "-o", str(OUTPUT), "--minify"]
    if "--watch" in sys.argv:
        command.append("--watch")
    subprocess.run(command, cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
