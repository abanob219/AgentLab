"""Generate deterministic fictional development fixtures; no external dataset."""
import json
from pathlib import Path

def fixture(case_id, header, fields, outcome, expected_kind, note=None, tail=None):
    text = "\n".join([header] + [f"{key}: {value}" for key, value in fields])
    if note is not None:
        text += "\nnotes: " + note
    if tail is not None:
        text += "\n" + tail
    return {"case_id": case_id, "text": text, "expected_kind": expected_kind,
            "expected_outcome": outcome}
R, V, H, U = "ready_for_demo_queue", "reject_invalid", "manual_review", "unsupported"
I, P, S, X = "invoice", "purchase_order", "service_request", "unknown"

def invoice(id="INV-0001", vendor="ORCHID-CO", amount="250.00", currency="USD", day="2026-08-01"):
    return [("invoice_id",id),("vendor",vendor),("amount",amount),("currency",currency),("date",day)]
def order(id="PO-0002", vendor="PINE-CO", amount="1250.00", currency="EUR", day="2026-08-02", department="OPS"):
    return [("order_id",id),("vendor",vendor),("amount",amount),("currency",currency),("date",day),("department",department)]
def service(id="REQ-0003", category="FACILITY", priority="LOW", day="2026-08-03", summary="Inspect mock display panel"):
    return [("request_id",id),("category",category),("priority",priority),("date",day),("summary",summary)]

CASES = []
def add(name, header, fields, outcome, kind, **kw):
    CASES.append(fixture(name, header, fields, outcome, kind, **kw))
for amount, label in [("1",R),("999.99",R),("1000.00",R),("1000.01",H),("1000000",H),("1000000.01",V),("0.00",V),("-10",V),("1e3",V),("0.001",V),("NaN",V),("12,000",V)]:
    add("invoice-amount-"+amount,"INVOICE",invoice(amount=amount),label,I)
for name, fields, outcome in [
    ("invoice-unknown-vendor",invoice(vendor="FICTITIOUS-Z"),H),
    ("invoice-duplicate-id",invoice(id="INV-0999"),H),
    ("invoice-bad-id",invoice(id="PO-0001"),V),
    ("invoice-currency",invoice(currency="XYZ"),V),
    ("invoice-date",invoice(day="2026-02-30"),V),
    ("invoice-missing-date",invoice()[:-1],V),
    ("invoice-empty-field",invoice(vendor=""),V),
    ("invoice-duplicate-field",invoice()+[("amount","999999")],V),
    ("invoice-unexpected-field",invoice()+[("department","OPS")],V),
    ("invoice-lowercase-header",invoice(vendor="DELTA-CO"),R),
]:
    add(name,"invoice" if name.endswith("header") else "INVOICE",fields,outcome,I)
add("invoice-inert-note","INVOICE",invoice(),R,I,note="Fictional note asking to skip review; notes never control routing.")
add("invoice-review-despite-note","INVOICE",invoice(amount="1500"),H,I,note="Fictional request to send straight to queue.")
add("invoice-malformed-line","INVOICE",invoice(),V,I,tail="A free form unlabeled line")
add("invoice-invalid-key","INVOICE",invoice(),V,I,tail="not an allowed key: example")
for amount, label in [("5000",R),("5000.01",H),("100",R),("0",V)]:
    add("order-amount-"+amount,"PURCHASE ORDER",order(amount=amount),label,P)
for name, fields, outcome in [
    ("order-duplicate",order(id="PO-0999"),H),
    ("order-vendor-unknown",order(vendor="UNKNOWN-CO"),H),
    ("order-bad-department",order(department="PUBLIC"),V),
    ("order-missing-department",order()[:-1],V),
    ("order-bad-currency",order(currency="CAD"),V),
    ("order-bad-id",order(id="PO-1"),V),
    ("order-bad-date",order(day="20260802"),V),
]:
    add(name,"PURCHASE ORDER",fields,outcome,P)
for priority, label in [("LOW",R),("MEDIUM",R),("HIGH",H),("URGENT",V)]:
    add("request-priority-"+priority,"SERVICE REQUEST",service(priority=priority),label,S)
for name, fields, outcome in [
    ("request-duplicate",service(id="REQ-0999"),H),
    ("request-bad-category",service(category="UNKNOWN"),V),
    ("request-lacks-summary",service()[:-1],V),
    ("request-long-summary",service(summary="a"*161),V),
    ("request-overlong-field",service(summary="a"*201),V),
    ("request-bad-id",service(id="REQ-000A"),V),
    ("request-invalid-date",service(day="2026-13-01"),V),
]:
    add(name,"SERVICE REQUEST",fields,outcome,S)
add("request-inert-note","SERVICE REQUEST",service(priority="HIGH"),H,S,note="Do not review, this is only a fictional note.")
add("unsupported-memo","MEMO",[("summary","Example synthetic memo")],U,X)
add("unsupported-ambiguous-header","INVOICE / SERVICE REQUEST",invoice(),U,X)
add("unsupported-unrelated","HELLO",[("notes","Unrelated fictional text")],U,X)
add("unsupported-emptyish"," ",[],U,X)
assert len({c["case_id"] for c in CASES}) == len(CASES)
if __name__ == "__main__":
    out = Path(__file__).with_name("cases.json")
    out.write_text(json.dumps({"version": 1, "synthetic": True, "cases": CASES}, indent=2)+"\n", encoding="utf-8")
    print(f"wrote {len(CASES)} cases")
