"""Validate every inline Workbench program and its separate Learn JSON snapshot."""
from html.parser import HTMLParser
import json
from pathlib import Path
import subprocess
import sys


class Scripts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.active = None
        self.programs = []
        self.data = []

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return
        if self.active is not None or len(dict(attrs)) != len(attrs):
            raise ValueError("ambiguous script")
        if not attrs:
            self.active = self.programs
        elif dict(attrs) == {"type": "application/json", "id": "learn-data"}:
            self.active = self.data
        else:
            raise ValueError("unexpected script attributes")
        self.active.append("")

    def handle_data(self, data):
        if self.active is not None:
            self.active[-1] += data

    def handle_endtag(self, tag):
        if tag == "script":
            if self.active is None or not self.active[-1].strip():
                raise ValueError("missing script body")
            self.active = None


def validate(html):
    parser = Scripts()
    parser.feed(html)
    parser.close()
    if parser.active is not None or len(parser.programs) != 3 or len(parser.data) != 1:
        raise ValueError("expected three inline programs and one Learn snapshot")
    records = json.loads(parser.data[0])
    if not isinstance(records, list) or len(records) != 2 or {
        r["incident_type"] for r in records
    } != {"NOVASHOP_S3_DOWN", "NOVASHOP_REDIS_DOWN"}:
        raise ValueError("unexpected Learn families")
    for program in parser.programs:
        subprocess.run(["node", "--check"], input=program, text=True, check=True)
    # Classic scripts share globals. Also reject conflicting declarations.
    subprocess.run(["node", "--check"], input="\n;\n".join(parser.programs),
                   text=True, check=True)


if __name__ == "__main__":
    validate(Path(sys.argv[1]).read_text(encoding="utf-8"))
    print("GAMMA validated three JavaScript programs and two Learn cases")
