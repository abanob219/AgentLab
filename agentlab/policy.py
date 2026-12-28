"""Pure deterministic tools. This is a fictional policy, not accounting advice."""
from datetime import date
from decimal import Decimal, InvalidOperation
import re
from .contracts import (Classification, DocumentKind as K, Extraction, Validation,
                        Routing, Outcome)

HEADER_KIND = {"invoice": K.INVOICE,
               "purchase order": K.PURCHASE_ORDER,
               "service request": K.SERVICE_REQUEST}
# All example vendor identities, duplicate IDs, limits and queues are fictional.
KNOWN_VENDORS = frozenset({"ORCHID-CO", "PINE-CO", "DELTA-CO"})
DUPLICATE_IDS = frozenset({"INV-0999", "PO-0999", "REQ-0999"})
ALLOWED_CURRENCY = frozenset({"USD", "EUR"})
ALLOWED_CATEGORY = frozenset({"FACILITY", "IT", "GENERAL"})
ALLOWED_PRIORITY = frozenset({"LOW", "MEDIUM", "HIGH"})
REQUIRED = {
    K.INVOICE: ("invoice_id", "vendor", "amount", "currency", "date"),
    K.PURCHASE_ORDER: ("order_id", "vendor", "amount", "currency", "date", "department"),
    K.SERVICE_REQUEST: ("request_id", "category", "priority", "date", "summary"),
    K.UNKNOWN: (),
}
ID_FIELD = {K.INVOICE: ("invoice_id", "INV"), K.PURCHASE_ORDER: ("order_id", "PO"),
            K.SERVICE_REQUEST: ("request_id", "REQ")}
AMOUNT_LIMITS = {K.INVOICE: Decimal("1000.00"), K.PURCHASE_ORDER: Decimal("5000.00")}
DEPARTMENTS = frozenset({"OPS", "FINANCE", "FACILITIES"})
# Do not retain untrusted values in diagnostics for unknown field names.
FIELD_PATTERN = re.compile(r"^[a-z_]{1,35}$")
DECIMAL_PATTERN = re.compile(r"^(?:0|[1-9][0-9]{0,6})(?:\.[0-9]{1,2})?$")

def classify(text: str) -> Classification:
    header = next((line.strip().casefold() for line in text.splitlines() if line.strip()), "")
    kind = HEADER_KIND.get(header, K.UNKNOWN)
    return Classification(kind=kind,
        reason="recognized_document_header" if kind != K.UNKNOWN else "unrecognized_header")

def extract(text: str, kind: K) -> Extraction:
    known = set(REQUIRED[kind])
    fields: dict[str, str] = {}
    duplicates, unknown = set(), set()
    malformed = 0
    notes = False
    for i, line in enumerate([s.strip() for s in text.splitlines() if s.strip()]):
        if i == 0:
            continue
        if ":" not in line:
            malformed += 1
            continue
        key, value = line.split(":", 1)
        key, value = key.strip().casefold(), value.strip()
        # Explicit field names only; long/nonschema keys get a generic diagnostic.
        if not FIELD_PATTERN.fullmatch(key):
            malformed += 1
            continue
        if key == "notes":
            # Notes are not used by policy or returned in structured fields.
            notes = True
            continue
        if key not in known:
            unknown.add("unknown_field")
            continue
        if key in fields:
            duplicates.add(key)
            continue
        # A field is never silently truncated. Overlong values become empty.
        fields[key] = value if len(value) <= 200 else ""
    return Extraction(fields=fields, duplicate_fields=tuple(sorted(duplicates)),
                      unknown_fields=tuple(sorted(unknown)),
                      malformed_lines=malformed, notes_present=notes)

def validate(kind: K, extraction: Extraction) -> Validation:
    if kind == K.UNKNOWN:
        return Validation(errors=("unsupported_document_kind",))
    fields = extraction.fields
    errors = []
    review = []
    def add_error(code):
        if code not in errors:
            errors.append(code)
    for field in REQUIRED[kind]:
        if not fields.get(field):
            add_error(f"missing_or_empty:{field}")
    for field in extraction.duplicate_fields:
        add_error(f"duplicate_field:{field}")
    if extraction.unknown_fields:
        add_error("unexpected_field")
    if extraction.malformed_lines:
        add_error("malformed_line")
    id_name, prefix = ID_FIELD[kind]
    identifier = fields.get(id_name, "")
    if identifier and not re.fullmatch(prefix + r"-[0-9]{4}", identifier):
        add_error(f"invalid_identifier:{id_name}")
    if identifier in DUPLICATE_IDS:
        review.append("known_duplicate_id")
    date_value = fields.get("date", "")
    if date_value:
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_value):
                raise ValueError
            date.fromisoformat(date_value)
        except ValueError:
            add_error("invalid_date")
    if kind in AMOUNT_LIMITS:
        vendor = fields.get("vendor", "")
        if vendor and vendor not in KNOWN_VENDORS:
            review.append("unrecognized_vendor")
        currency = fields.get("currency", "")
        if currency and currency not in ALLOWED_CURRENCY:
            add_error("unsupported_currency")
        amount = fields.get("amount", "")
        if amount:
            try:
                if not DECIMAL_PATTERN.fullmatch(amount):
                    raise InvalidOperation
                number = Decimal(amount)
                if number <= 0 or number > Decimal("1000000"):
                    add_error("amount_out_of_range")
                elif number > AMOUNT_LIMITS[kind]:
                    review.append("amount_above_review_threshold")
            except (InvalidOperation, ValueError):
                add_error("invalid_amount")
        if kind == K.PURCHASE_ORDER:
            department = fields.get("department", "")
            if department and department not in DEPARTMENTS:
                add_error("unknown_department")
    else:
        priority = fields.get("priority", "")
        category = fields.get("category", "")
        summary = fields.get("summary", "")
        if priority and priority not in ALLOWED_PRIORITY:
            add_error("unknown_priority")
        if category and category not in ALLOWED_CATEGORY:
            add_error("unknown_category")
        if summary and len(summary) > 160:
            add_error("summary_too_long")
        if priority == "HIGH":
            review.append("high_priority")
    return Validation(errors=tuple(errors), review_reasons=tuple(review))

def route(kind: K, validation: Validation) -> Routing:
    if kind == K.UNKNOWN:
        return Routing(outcome=Outcome.UNSUPPORTED, reasons=("unsupported_document_kind",))
    if validation.errors:
        return Routing(outcome=Outcome.INVALID, reasons=validation.errors)
    if validation.review_reasons:
        return Routing(outcome=Outcome.REVIEW, reasons=validation.review_reasons)
    return Routing(outcome=Outcome.READY, reasons=("all_demo_policy_checks_passed",))
