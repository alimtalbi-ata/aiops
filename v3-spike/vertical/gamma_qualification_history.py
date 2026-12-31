"""Bounded local history of verified offline qualification reports (optional LAB only)."""
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat

LIMIT = 20
MAX_REPORT_BYTES = 2_000_000


class History:
    def __init__(self, path, protected_paths):
        self.root = Path(path)
        self.protected = tuple(Path(p).resolve() for p in protected_paths)
        self.file = self.root / "qualification.sqlite3"
        self.check_root()
        try:
            fd = os.open(self.file, os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            pass
        else:
            os.close(fd)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS qualification (job TEXT PRIMARY KEY, metadata TEXT NOT NULL, report TEXT NOT NULL, digest TEXT NOT NULL)")

    def check_root(self):
        if not self.root.is_absolute() or self.root.resolve(strict=True) != self.root:
            raise ValueError("absolute non-symlink history directory required")
        info = self.root.stat()
        if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o700
                or any(self.root == p or self.root.is_relative_to(p) or p.is_relative_to(self.root)
                       for p in self.protected)):
            raise ValueError("dedicated private history directory required")

    def connect(self):
        self.check_root()
        info = self.file.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
            raise ValueError("private history database required")
        return sqlite3.connect(self.file.as_uri() + "?mode=rw", uri=True, timeout=5)

    def save(self, metadata, report):
        payload = json.dumps(report, ensure_ascii=False, allow_nan=False)
        if len(payload.encode("utf-8")) > MAX_REPORT_BYTES:
            raise ValueError("report exceeds history limit")
        header = json.dumps(metadata, allow_nan=False)
        digest = self.digest(header, payload)
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO qualification(job, metadata, report, digest) VALUES (?, ?, ?, ?)",
                       (metadata["job"], header, payload, digest))
            db.execute("DELETE FROM qualification WHERE rowid NOT IN "
                       "(SELECT rowid FROM qualification ORDER BY rowid DESC LIMIT ?)", (LIMIT,))

    def list(self):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT job, metadata, report, digest FROM qualification ORDER BY rowid DESC LIMIT ?", (LIMIT,)).fetchall()
        # Verify the bound header before exposing it as a selectable report.
        for job, header, report, digest in rows:
            self.verify_storage(header, report, digest)
        return [self.decode_header(job, header) for job, header, _, _ in rows]

    @staticmethod
    def decode_header(job, raw):
        if len(raw.encode("utf-8")) > 4096:
            raise ValueError("oversized history header")
        metadata = json.loads(raw)
        if metadata["job"] != job:
            raise ValueError("history identity mismatch")
        return metadata

    @staticmethod
    def digest(header, report):
        return hashlib.sha256(header.encode("utf-8") + b"\0" + report.encode("utf-8")).hexdigest()

    @classmethod
    def verify_storage(cls, header, report, digest):
        if len(header.encode("utf-8")) > 4096 or len(report.encode("utf-8")) > MAX_REPORT_BYTES:
            raise ValueError("oversized history record")
        if digest != cls.digest(header, report):
            raise ValueError("history record digest mismatch")

    def read(self, job):
        with closing(self.connect()) as db:
            row = db.execute("SELECT metadata, report, digest FROM qualification WHERE job = ?", (job,)).fetchone()
        if row is None:
            return None
        header, report, digest = row
        self.verify_storage(header, report, digest)
        return dict(metadata=self.decode_header(job, header), report=json.loads(report))


def diagnostics(report):
    """Index deterministic ROOT diagnostics, independently of the idle AI trials."""
    if "rows" not in report and "format" not in report:
        return {}
    if report["format"] != "GAMMA-LAB-1" or not report["rows"]:
        raise ValueError("invalid diagnostic report")
    domains = report.get("scenario_domains")
    if "scenario_domains" in report and (
            not isinstance(domains, dict) or set(domains) != {r["scenario"] for r in report["rows"]}
            or not all(isinstance(d, str) and re.fullmatch("[a-z_]{1,48}", d) for d in domains.values())):
        raise ValueError("invalid scenario domains")
    has_sre = "sre_evidence" in report
    failures = report["sre_evidence"]["failed_inputs"] if has_sre else []
    scored = {r["input_sha256"] for r in report["rows"] if r["expected_checks"] is not None}
    if not isinstance(failures, list) or len(set(failures)) != len(failures) or not set(failures) <= scored:
        raise ValueError("unbound SRE failures")
    failures = set(failures)
    index = {}
    for row in report["rows"]:
        key = row["scenario"], row["variant"]
        if (key in index or not all(isinstance(s, str) and s for s in key)
                or row["root_cause"] != "UNKNOWN"
                or not all(re.fullmatch("[0-9a-f]{64}", row[k + "_sha256"])
                           for k in ("input", "topology", "projection"))):
            raise ValueError("invalid diagnostic identity")
        expected = row["expected_checks"]
        if expected is not None:
            # The snapshot uses tuples before JSON serialization.
            expected = [list(triple) for triple in expected]
        alerts = set(map(tuple, row["alerts"] + row["legacy_alerts"]))
        wanted = set(map(tuple, row["expected_alerts"]))
        checks = [[c["resource"], c["metric"], c["family"]] for c in row["checks"]]
        guidance = row["guidance_match"]
        if (row["detection_match"] is not (alerts == wanted)
                or row["check_match"] is not (None if expected is None else checks == expected)
                or (type(guidance) is not bool if expected else guidance is not None)
                or (guidance is True and checks != expected)):
            raise ValueError("inconsistent diagnostic scores")
        scores = {name: row[name + "_match"] for name in ("detection", "check", "guidance")}
        if has_sre and expected is not None:
            scores["sre"] = row["input_sha256"] not in failures
        index[key] = dict(
            domain=domains[key[0]] if domains else "unclassified", has_sre=has_sre,
            passed=None if expected is None else False not in scores.values(),
            context=(row["input_sha256"], row["topology_sha256"], wanted, expected),
            output=(row["projection_sha256"], alerts, row["checks"], row["citations"]),
            scores=scores)
    return index


def same_reference(before, after):
    return all(before[k] == after[k] for k in ("context", "domain", "has_sre"))


def family_history(runs):
    """Report each snapshot and changes on its intersection with the immediately older one."""
    families = {}
    priorities = {}
    for i, (_, index) in enumerate(runs):
        previous = runs[i + 1][1] if i + 1 < len(runs) else {}
        for (scenario, variant), row in index.items():
            domain = row["domain"]
            if domain not in families:
                families[domain] = [dict(total=0, evaluated=0, correct=0, comparable=0,
                                         previous_correct=0, current_correct=0, regressions=0, fixes=0)
                                    for _ in runs]
            point = families[domain][i]
            point["total"] += 1
            if row["passed"] is None:
                continue
            point["evaluated"] += 1
            point["correct"] += int(row["passed"])
            before = previous.get((scenario, variant))
            comparable = (before is not None and before["passed"] is not None
                          and same_reference(before, row))
            if comparable:
                point["comparable"] += 1
                point["previous_correct"] += int(before["passed"])
                point["current_correct"] += int(row["passed"])
                point["regressions"] += int(before["passed"] and not row["passed"])
                point["fixes"] += int(not before["passed"] and row["passed"])
            if i == 0 and not row["passed"]:
                item = priorities.setdefault(scenario, dict(scenario=scenario, domain=domain,
                                              regressions=[], persistent=[], unpaired=[]))
                reason = "unpaired" if not comparable else "regressions" if before["passed"] else "persistent"
                item[reason].append(variant)
    for series in families.values():
        for point in series:
            point["coverage"] = point["evaluated"] / point["total"] if point["total"] else None
            point["correctness"] = point["correct"] / point["evaluated"] if point["evaluated"] else None
            gain = point["current_correct"] - point["previous_correct"]
            point["delta_pp"] = 100 * gain / point["comparable"] if point["comparable"] else None
    for item in priorities.values():
        for key in ("regressions", "persistent", "unpaired"):
            item[key].sort()
    ordered = sorted(priorities.values(), key=lambda p: (
        -len(p["regressions"]), -len(p["persistent"]), -len(p["unpaired"]), p["scenario"]))
    return dict(schema="gamma.family-history.v1", channel="reference", families=families, priorities=ordered)


def compare_series(runs):
    """Newest first. Never bridge a missing case or a changed reference."""
    current = runs[0][1]
    previous = runs[1][1] if len(runs) > 1 else {}
    cases = []
    for key in sorted(set().union(*(index for _, index in runs))):
        before, after = previous.get(key), current.get(key)
        history = [index[key]["scores"] if key in index else None for _, index in runs]
        case = dict(scenario=key[0], variant=key[1], history=history, regressions=[], fixes=[])
        if not after:
            case["status"] = "removed" if before else "historical"
        elif not before:
            case["status"] = "added" if len(runs) > 1 else "initial"
        elif not same_reference(before, after):
            case["status"] = "incomparable"
        else:
            case["status"] = "changed" if before["output"] != after["output"] else "stable"
            for name, result in after["scores"].items():
                prior = before["scores"].get(name)
                if prior is True and result is False:
                    case["regressions"].append(name)
                if prior is False and result is True:
                    case["fixes"].append(name)
        cases.append(case)
    return dict(schema="gamma.diagnostics.v1", runs=[meta for meta, _ in runs], cases=cases,
                family_history=family_history(runs))
