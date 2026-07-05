import re

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class InvoiceRequest(BaseModel):
    text: str


class InvoiceResponse(BaseModel):
    vendor: str
    amount: float
    currency: str
    date: str


CURRENCY_SYMBOLS = {"$": "USD", "€": "EUR", "£": "GBP"}

VENDOR_SUFFIX_RE = re.compile(
    r"^.*?\b(?:Industries|Inc|LLC|Ltd|Corp|Corporation|Co|Company|Group|"
    r"GmbH|Pvt|Plc|Enterprises|Solutions|Technologies|Systems)\b\.?",
    re.IGNORECASE,
)


def extract_currency(text: str) -> str:
    m = re.search(r"\b(USD|EUR|GBP)\b", text, re.IGNORECASE)
    if m:
        return m.group(1).upper()
    for sym, code in CURRENCY_SYMBOLS.items():
        if sym in text:
            return code
    return ""


def extract_amount(text: str) -> float:
    # Prefer a number that sits next to a currency code or symbol.
    patterns = [
        r"(?:USD|EUR|GBP)\s*\$?\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
        r"[\$€£]\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
        r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*(?:USD|EUR|GBP)\b",
    ]
    for pat in patterns:
        m = re.search(pat, text, re.IGNORECASE)
        if m:
            return float(m.group(1).replace(",", ""))

    # Fall back to a number near words like "total"/"amount due".
    m = re.search(
        r"(?:total|amount\s+due|balance\s+due|due)\s*[:\-]?\s*[\$€£]?\s*"
        r"([0-9][0-9,]*(?:\.[0-9]{1,2})?)",
        text,
        re.IGNORECASE,
    )
    if m:
        return float(m.group(1).replace(",", ""))

    return 0.0


def extract_date(text: str) -> str:
    # ISO format, any year.
    m = re.search(r"\b\d{4}-\d{2}-\d{2}\b", text)
    if m:
        return m.group(0)

    # DD/MM/YYYY or MM/DD/YYYY -> normalize to YYYY-MM-DD (best effort).
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", text)
    if m:
        d1, d2, year = m.groups()
        return f"{year}-{int(d1):02d}-{int(d2):02d}"

    # "Month DD, YYYY"
    months = (
        "January|February|March|April|May|June|July|August|September|"
        "October|November|December"
    )
    m = re.search(rf"\b({months})\s+(\d{{1,2}}),?\s+(\d{{4}})\b", text, re.IGNORECASE)
    if m:
        month_name, day, year = m.groups()
        month_num = [
            "january", "february", "march", "april", "may", "june", "july",
            "august", "september", "october", "november", "december",
        ].index(month_name.lower()) + 1
        return f"{year}-{month_num:02d}-{int(day):02d}"

    return ""


def extract_vendor(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    for line in lines:
        m = VENDOR_SUFFIX_RE.search(line)
        if m:
            return m.group(0).strip()

    # Look for a line following a label like "Vendor:" or "From:".
    m = re.search(
        r"(?:vendor|seller|from|billed?\s+by|company)\s*[:\-]\s*(.+)",
        text,
        re.IGNORECASE,
    )
    if m:
        return m.group(1).strip().splitlines()[0].strip()

    return lines[0] if lines else ""


@app.post("/extract", response_model=InvoiceResponse)
def extract(req: InvoiceRequest):
    text = req.text or ""

    if not text.strip():
        return InvoiceResponse(vendor="", amount=0.0, currency="", date="")

    try:
        vendor = extract_vendor(text)
    except Exception:
        vendor = ""

    try:
        amount = extract_amount(text)
    except Exception:
        amount = 0.0

    try:
        currency = extract_currency(text)
    except Exception:
        currency = ""

    try:
        date = extract_date(text)
    except Exception:
        date = ""

    return InvoiceResponse(
        vendor=vendor,
        amount=amount,
        currency=currency,
        date=date,
    )
