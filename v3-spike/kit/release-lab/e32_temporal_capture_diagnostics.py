"""Accept only fixed phase codes from the isolated Temporal browser process."""
_PHASES=frozenset(("BROWSER_IMPORT","BROWSER_INPUT","UI_WORKFLOW_READ","UI_HISTORY_READ",
                   "BROWSER_START","BROWSER_NAVIGATE","BROWSER_DOM","BROWSER_WORKFLOW_VISIBLE",
                   "BROWSER_COMPLETION_VISIBLE","BROWSER_HISTORY_VISIBLE","SCREENSHOT","BROWSER_REPLY"))
_PREFIX=b"E32_UI_PHASE="


def decode_phase(stderr):
    if type(stderr) is not bytes or len(stderr)>4096:
        return "PROCESS_FAILED"
    matches=[line[len(_PREFIX):] for line in stderr.splitlines() if line.startswith(_PREFIX)]
    if len(matches)==1:
        phase=matches[0].decode("ascii",errors="replace")
        if phase in _PHASES:
            return phase
    return "PROCESS_FAILED"


class CaptureFailure(RuntimeError):
    def __init__(self,phase):
        self.phase=phase if phase in _PHASES or phase in ("PROCESS_FAILED","PROCESS_TIMEOUT") else "PROCESS_FAILED"
        super().__init__(self.phase)
