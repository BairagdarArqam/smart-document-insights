"""Open every India Code link in sections/legal/reference.py and print what it shows.

Usage:  python eval/check_links.py

For each Act it prints the HTTP status, the title the live page sends, and the title
recorded when the link was checked (from a web search restricted to indiacode.nic.in).
India Code is a JavaScript site: a script only receives the generic title "India Code",
so the live title can't prove the match on its own. The recorded title can, and any
link whose status isn't 200 is listed at the end. Open a link in a browser to compare.
Not part of pytest: tests never use the network.
"""

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx  # noqa: E402

from app.sections.legal.reference import ACTS  # noqa: E402

TITLE = re.compile(r"<title>\s*(.*?)\s*</title>", re.IGNORECASE | re.DOTALL)


def live_title(response: httpx.Response) -> str:
    match = TITLE.search(response.text)
    return " ".join(match.group(1).split()) if match else "(no title)"


def main() -> None:
    broken = []
    with httpx.Client(follow_redirects=True, timeout=30,
                      headers={"User-Agent": "Mozilla/5.0 (link check)"}) as client:
        for act in ACTS:
            try:
                response = client.get(act.url)
                status, title = response.status_code, live_title(response)
            except httpx.HTTPError as error:
                status, title = "error", type(error).__name__
            if status != 200:
                broken.append(act)
            print(f"{act.name}\n  {act.url}\n  status {status} | live page title: {title}\n"
                  f"  recorded title:  {act.checked_title}\n")
    print(f"{len(ACTS) - len(broken)}/{len(ACTS)} links answered 200.")
    for act in broken:
        print(f"  NOT OK: {act.name} {act.url}")


if __name__ == "__main__":
    main()
