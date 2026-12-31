"""Copy the searched pages into the web page's files, with a list of their titles."""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "data"))

from load import searched  # noqa: E402

PUBLIC = ROOT / "web/public"


def main():
    shutil.rmtree(PUBLIC / "pages", ignore_errors=True)
    agencies = {}
    for path in searched():
        agency = path.parent.name
        target = PUBLIC / "pages" / agency / path.name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, target)
        title = path.read_text().split("\n")[0].split(" | ")[0].strip()
        agencies.setdefault(agency, []).append({"page": path.stem, "title": title})
    (PUBLIC / "pages.json").write_text(json.dumps(agencies))


if __name__ == "__main__":
    main()
