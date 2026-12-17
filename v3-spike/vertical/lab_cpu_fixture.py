"""Bounded local CPU exercise; no host saturation or execution authority."""
from lab_capacity_fixtures import component_campaign

def cpu_campaign(restore=True):
    return component_campaign("CPU_SATURATION",restore)
