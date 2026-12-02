import re
from dataclasses import dataclass

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
PHONE_RE = re.compile(r"(?:\+?\d{1,3}[\s.-]?)?(?:\(?\d{2,4}\)?[\s.-]?)?\d{3,5}[\s.-]?\d{4,5}")
LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_-]+/?", re.IGNORECASE)
GITHUB_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_-]+/?", re.IGNORECASE)
URL_RE = re.compile(r"https?://[^\s<>\"')]+", re.IGNORECASE)
GOV_ID_RE = re.compile(r"\b(?:\d{3}-\d{2}-\d{4}|\d{4}\s\d{4}\s\d{4}|[A-Z]{5}\d{4}[A-Z])\b")
ADDRESS_LINE_RE = re.compile(
    r"(?im)^.*(?:street|st\.|avenue|ave\.|road|rd\.|apt\.?|flat\s+no|house\s+no|pin\s*code|zip\s*code).*$"
)
DOB_LINE_RE = re.compile(r"(?im)^.*\b(?:date of birth|dob|birth\s*date)\b.*$")


@dataclass
class LocalContactInfo:
    email: str | None
    phone: str | None
    linkedin_url: str | None
    github_url: str | None
    portfolio_url: str | None
    location: str | None


def extract_local_contact_info(text: str) -> LocalContactInfo:
    """Extract contact details locally so PII does not have to be sent to external AI."""
    email_match = EMAIL_RE.search(text or "")
    email = email_match.group(0) if email_match else None

    phone = None
    for m in PHONE_RE.finditer(text or ""):
        digits = re.sub(r"\D", "", m.group(0))
        if 10 <= len(digits) <= 13:
            phone = m.group(0).strip()
            break

    linkedin_match = LINKEDIN_RE.search(text or "")
    linkedin_url = linkedin_match.group(0).rstrip("/") if linkedin_match else None

    github_match = GITHUB_RE.search(text or "")
    github_url = github_match.group(0).rstrip("/") if github_match else None

    portfolio_url = None
    for m in URL_RE.finditer(text or ""):
        url = m.group(0).rstrip(".,;)")
        low = url.lower()
        if "linkedin.com" in low or "github.com" in low:
            continue
        portfolio_url = url
        break

    location = None
    loc_match = re.search(
        r"(?im)^(?:location|city|address)\s*[:\-]\s*([A-Za-z ,.-]{2,60})$", text or ""
    )
    if loc_match:
        location = loc_match.group(1).strip()
    else:
        city_match = re.search(
            r"\b([A-Z][a-zA-Z]+(?:\s[A-Z][a-zA-Z]+)?,\s*(?:India|USA|US|UK|Canada|CA|NY|TX|KA|MH|DL|Bengaluru|Bangalore|Mumbai|Delhi|Pune|Hyderabad|Chennai|San Francisco|New York|Austin|Seattle|London|Remote))\b",
            text or "",
        )
        if city_match:
            location = city_match.group(1).strip()

    return LocalContactInfo(
        email=email,
        phone=phone,
        linkedin_url=linkedin_url,
        github_url=github_url,
        portfolio_url=portfolio_url,
        location=location,
    )


def redact_pii_for_ai(text: str) -> str:
    """Remove personal identifiers (email, phone, street addresses, IDs, DOB) before external AI calls."""
    if not text:
        return ""
    redacted = EMAIL_RE.sub("[REDACTED_EMAIL]", text)
    # Only redact digit sequences >= 10 digits as phone numbers
    def _phone_sub(match: re.Match) -> str:
        digits = re.sub(r"\D", "", match.group(0))
        return "[REDACTED_PHONE]" if 10 <= len(digits) <= 13 else match.group(0)

    redacted = PHONE_RE.sub(_phone_sub, redacted)
    redacted = GOV_ID_RE.sub("[REDACTED_ID]", redacted)
    redacted = ADDRESS_LINE_RE.sub("[REDACTED_ADDRESS]", redacted)
    redacted = DOB_LINE_RE.sub("[REDACTED_DOB]", redacted)
    return redacted
