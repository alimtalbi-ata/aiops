"""One-episode measured detector, independent of the action and AI runtime.

Uses the existing collector's five-request sampler. An unavailable observation
breaks consecutiveness. The detector never injects a fault or executes a fix.
A service owner must provide a fresh isolated target incarnation per episode.
"""
import math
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
