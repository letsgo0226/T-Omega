"""Independent risk decision for offline unit-notional simulation, no execution interface."""
import math
MAX_EXPOSURE=.25
STOP_DRAWDOWN=.15
def guard(proposed, equity, peak, prior_stop):
    if type(prior_stop) is not bool:
        return 0.,True,"invalid_stop_state"
    if prior_stop:return 0.,True,"stop_latched"
    if any(type(x) not in (float,int) or not math.isfinite(x) for x in (proposed,equity,peak)) or equity<=0 or peak<=0 or peak<equity:
        return 0.,True,"invalid_evidence"
    if not 0<=proposed<=MAX_EXPOSURE:return 0.,True,"exposure_rejected"
    if 1-equity/peak>=STOP_DRAWDOWN:return 0.,True,"drawdown_stop"
    return float(proposed),False,"research_only"
