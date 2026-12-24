"""Local-only status translation prototype. No endpoints, credentials, network, or payments."""
import re
def normalize_mock(payload,expected_id,expected_units):
    # Never treat an HTTP acknowledgement or batch status as item settlement.
    if type(payload)!=dict or type(expected_id)!=str or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",expected_id) or type(expected_units)!=int or expected_units<=0:
        return "ABSTAIN"
    if payload.get("mode")!="MOCK" or payload.get("id")!=expected_id or type(payload.get("units"))!=int or payload["units"]!=expected_units:
        return "ABSTAIN"
    s=payload.get("item_status")
    if s in ("PENDING","PROCESSING"):return "PENDING_NO_SETTLEMENT"
    if s in ("DENIED","CANCELED","FAILED"):return "FAILED_NO_SETTLEMENT"
    if s=="SUCCESS" and payload.get("independent_receipt") is True:return "VIRTUAL_SETTLEMENT_CANDIDATE"
    return "ABSTAIN"
