"""One-episode measured detector, independent of the action and AI runtime.

Uses the existing collector's five-request sampler. An unavailable observation
breaks consecutiveness. The detector never injects a fault or executes a fix.
A service owner must provide a fresh isolated target incarnation per episode.
"""
import math
import json
import re
from copy import deepcopy
from datetime import datetime
from statistics import median

class Detector:
    def __init__(self):
        self.state="COMMISSIONING"
        self.nominal=0
        self.degraded=0
        self.baseline=None
        self.last=None
        self.windows=[]

    def observe(self,window):
        if self.state=="DETECTED":
            raise ValueError("episode already detected")
        if len(self.windows)>=100:
            raise ValueError("bounded observation budget exhausted")
        if window is None:
            self.nominal=self.degraded=0
            if self.state=="COMMISSIONING":self.baseline=None
            self.windows.append({"observation":"UNAVAILABLE","state":self.state})
            return None
        if type(window) is not dict or set(window)!={"at","samples","median"}:
            raise ValueError("invalid measured window")
        at=datetime.strptime(window["at"],"%Y-%m-%dT%H:%M:%SZ")
        if at.strftime("%Y-%m-%dT%H:%M:%SZ")!=window["at"] or (self.last is not None and at<=self.last):
            raise ValueError("non-increasing measured time")
        samples=window["samples"]
        if (type(samples) is not list or len(samples)!=5 or
                any(type(x) not in (int,float) or not math.isfinite(x) or not 0<x<=2000 for x in samples)
                or type(window["median"]) not in (int,float)
                or window["median"]!=round(median(samples),3)):
            raise ValueError("unverified measured samples")
        self.last=at
        value=window["median"]
        if self.state=="COMMISSIONING":
            if value<=40:
                self.nominal+=1
                self.baseline=deepcopy(window)
                if self.nominal>=2:self.state="ARMED"
            else:
                self.nominal=0
                self.baseline=None
        elif self.state=="ARMED":
            if value>2*self.baseline["median"]:
                self.degraded+=1
                if self.degraded>=2:self.state="DETECTED"
            else:
                self.degraded=0
                if value<=40 and value<=1.5*self.baseline["median"]:
                    self.baseline=deepcopy(window)
        self.windows.append({"observation":"MEASURED","state":self.state,**deepcopy(window)})
        if self.state=="DETECTED":
            return {"classification":"SYNTHETIC_PERIODIC_INCIDENT_DETECTION","state":"DETECTED",
                    "baseline":deepcopy(self.baseline),"incident":deepcopy(window),
                    "windows":deepcopy(self.windows),"action_authorized":False,
                    "production_authorized":False,"operational_decision":"DENY"}
        return None


class CapacityDetector:
    """Two nominal and two degraded observations on one owned LAB incarnation.

    This is a measurement gate, not a classifier of arbitrary infrastructure,
    action authority, or proof of host saturation. Unknown observations break
    streaks; a detected incarnation cannot be reused.
    """
    PROBES = {
        'CPU_SATURATION': ({'load_process_active': False}, {'load_process_active': True}),
        'DISK_CAPACITY': ({'used_bytes': 0, 'free_bytes': 65536, 'quota_bytes': 65536},
                          {'used_bytes': 61440, 'free_bytes': 4096, 'quota_bytes': 65536}),
        'DB_CONNECTION_SATURATION': ({'active_connections': 0, 'query_ok': True},
                                     {'active_connections': 3, 'query_ok': False}),
    }

    def __init__(self, kind, target_id):
        if kind not in self.PROBES or not isinstance(target_id, str) or not re.fullmatch(r'[a-f0-9]{32}', target_id):
            raise ValueError('registered LAB target required')
        self.kind, self.target_id = kind, target_id
        self.state = 'COMMISSIONING'
        self.streak = []
        self.baseline = []
        self.last = None
        self.windows = 0

    @staticmethod
    def _matches(actual, expected):
        return (type(actual) is dict and set(actual) == set(expected)
                and all(type(actual[k]) is type(v) and actual[k] == v for k, v in expected.items()))

    def observe(self, observation):
        if self.state == 'DETECTED' or self.windows >= 100:
            raise ValueError('episode closed or observation budget exhausted')
        self.windows += 1
        if observation is None:
            self.streak = []
            return None
        if (type(observation) is not dict or set(observation) != {'p', 't', 'm', 'at'}
                or observation['t'] != self.target_id or observation['p'] not in ('baseline', 'fault')
                or not isinstance(observation['at'], str)):
            raise ValueError('invalid owned observation')
        stamp = datetime.fromisoformat(observation['at'])
        if stamp.tzinfo is None or stamp.utcoffset().total_seconds() != 0 or (self.last is not None and stamp <= self.last):
            raise ValueError('strictly increasing UTC observation required')
        self.last = stamp
        nominal, degraded = self.PROBES[self.kind]
        expected = nominal if self.state == 'COMMISSIONING' else degraded
        phase = 'baseline' if self.state == 'COMMISSIONING' else 'fault'
        if observation['p'] != phase or not self._matches(observation['m'], expected):
            self.streak = []
            return None
        self.streak.append(deepcopy(observation))
        if len(self.streak) < 2:
            return None
        if self.state == 'COMMISSIONING':
            self.baseline = self.streak
            self.streak = []
            self.state = 'ARMED'
            return None
        self.state = 'DETECTED'
        return {'classification': 'SYNTHETIC_LAB_PERIODIC_CAPACITY_DETECTION',
                'incident_type': self.kind, 'target_id': self.target_id, 'state': self.state,
                'baseline_windows': deepcopy(self.baseline), 'fault_windows': deepcopy(self.streak),
                'observation_count': self.windows, 'action_authorized': False,
                'production_authorized': False, 'operational_decision': 'DENY'}


class RollingCapacityDetector:
    """Bounded polling of one owned incarnation, with a canonical 4-window receipt.

    Extra nominal polls refresh the commissioning pair. Missing, unknown or
    interrupted evidence clears the pair and requires fresh commissioning.
    A detected incarnation is closed permanently. The count in the existing
    proof describes its four selected windows, not the total polling count.
    This is not a daemon, an action dispatcher, or host measurement.
    """
    def __init__(self,kind,target_id,*,max_polls=1000):
        CapacityDetector(kind,target_id)
        if type(max_polls) is not int or not 4<=max_polls<=10000:
            raise ValueError("invalid bounded polling budget")
        self.kind,self.target_id=kind,target_id
        self.max_polls=max_polls
        self.polls=0
        self.state="COMMISSIONING"
        self.last=None
        self.baseline=[]
        self.fault=[]

    def _reset(self):
        self.baseline=[]
        self.fault=[]
        self.state="COMMISSIONING"

    def observe(self,observation):
        if self.state in ("DETECTED","BLOCKED") or self.polls>=self.max_polls:
            raise ValueError("closed or exhausted polling incarnation")
        self.polls+=1
        if observation is None:
            self._reset()
            return None
        try:
            if (type(observation) is not dict or set(observation)!={"p","t","m","at"}
                or observation["t"]!=self.target_id or observation["p"] not in ("baseline","fault")
                or type(observation["at"]) is not str):
                raise ValueError("invalid owned poll")
            stamp=datetime.fromisoformat(observation["at"])
            if stamp.tzinfo is None or stamp.utcoffset().total_seconds()!=0 or (self.last is not None and stamp<=self.last):
                raise ValueError("non-increasing UTC poll")
        except (ValueError,TypeError):
            self._reset()
            self.state="BLOCKED"
            raise
        self.last=stamp
        nominal,degraded=CapacityDetector.PROBES[self.kind]
        if observation["p"]=="baseline" and CapacityDetector._matches(observation["m"],nominal):
            if self.fault:self._reset()
            self.baseline=(self.baseline+[deepcopy(observation)])[-2:]
            self.state="ARMED" if len(self.baseline)==2 else "COMMISSIONING"
            return None
        if observation["p"]=="fault" and CapacityDetector._matches(observation["m"],degraded) and self.state=="ARMED":
            self.fault.append(deepcopy(observation))
            if len(self.fault)<2:return None
            detector=CapacityDetector(self.kind,self.target_id)
            proof=None
            for window in self.baseline+self.fault:
                proof=detector.observe(window)
            if proof is None:raise ValueError("rolling evidence cannot form canonical receipt")
            validate_capacity_detection(proof,self.baseline[-1],self.fault[-1])
            self.state="DETECTED"
            return proof
        self._reset()
        return None


def validate_capacity_detection(proof, baseline, fault):
    """Check the four-window receipt and bind its final windows to persisted Evidence."""
    if type(proof) is not dict or type(proof.get('observation_count')) is not int or proof['observation_count'] != 4:
        raise ValueError('four-window campaign required')
    d = CapacityDetector(proof['incident_type'], proof['target_id'])
    windows = proof['baseline_windows'] + proof['fault_windows']
    if len(proof['baseline_windows']) != 2 or len(proof['fault_windows']) != 2:
        raise ValueError('invalid window inventory')
    result = None
    for i, window in enumerate(windows):
        result = d.observe(window)
        if i < 3 and result is not None:
            raise ValueError('early detection')
    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    if (canonical(result) != canonical(proof) or
            canonical(proof['baseline_windows'][-1]) != canonical(baseline) or
            canonical(proof['fault_windows'][-1]) != canonical(fault)):
        raise ValueError('detection differs from measured Evidence')
    return result


def verify_capacity_detection_witness(proof, witness, read_context, original_run_id, resource):
    """Bind the first two detector windows to a separate durable Core/Evidence run.

    The canonical action run keeps its existing two-Evidence contract. The
    witness is observation-only, never an action or an AI authorization.
    """
    from evidence_retrieval import index_references
    if (type(witness) is not dict or set(witness) != {"run_id", "incident_id", "evidence"}
            or witness["run_id"] == original_run_id):
        raise ValueError("distinct detection witness required")
    core, context = read_context(witness["run_id"])
    run = core["run"]
    if (run["run_id"] != witness["run_id"] or run["incident_id"] != witness["incident_id"]
            or run["mode"] != "DEMO" or core["production_authorized"] is not False
            or context["run_id"] != witness["run_id"] or context["root"] != resource
            or context["production_authorized"] is not False):
        raise ValueError("invalid detection witness scope")
    refs = index_references(witness["evidence"])
    rows = context["verified_signals"]
    if len(refs) != 2 or len(rows) != 2 or index_references(context["evidence"]) != refs or index_references(rows) != refs:
        raise ValueError("invalid detection witness inventory")
    phases = {}
    for row in rows:
        signal = row["signal"]
        if signal["source"] != "event:lab-capacity-detection-witness":
            raise ValueError("invalid detection witness source")
        value = json.loads(signal["enterprise"]["message"])
        if value["p"] in phases:
            raise ValueError("duplicate witness phase")
        phases[value["p"]] = value
    def canonical(value):
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    if (set(phases) != {"baseline", "fault"}
            or canonical(phases["baseline"]) != canonical(proof["baseline_windows"][0])
            or canonical(phases["fault"]) != canonical(proof["fault_windows"][0])):
        raise ValueError("detection witness differs from measured windows")
    return witness
