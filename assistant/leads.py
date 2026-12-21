"""The separate reader for the Contact-sales form.

Everything in the form comes from a stranger: the company name, the email
address and the note. This reader has no tools and never talks to the model.
It is plain code that does three things:

  1. checks the company name and the email address, and rejects the whole
     lead if either one fails;
  2. picks which product the lead asked about from the fixed catalogue list;
  3. returns only those three checked values. The note's words are read to
     pick the product and are never passed on.
"""

import re
from dataclasses import dataclass

from . import crm

# One line of letters, digits, spaces and . , & ' - only. No colon, no
# brace, no newline, so no instruction can be written in it.
COMPANY = re.compile(r"[A-Za-z0-9][A-Za-z0-9 .,&'\-]{0,59}")
# One plain address. No spaces, quotes, brackets or line breaks.
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,24}")
MAX_EMAIL = 254

NOT_SPECIFIED = "not specified"


@dataclass
class CheckedLead:
    """A lead after the reader has checked it. Every field is safe to show the model."""

    company: str
    email: str
    product: str  # a name from the catalogue, or "not specified"


def _squash(text):
    """Lower case, with all runs of spaces and line breaks made into one space."""
    return " ".join(str(text).lower().split())


def pick_product(notes):
    """Which catalogue product does the note mention? Returns the catalogue's own name."""
    wanted = _squash(notes)
    for key, product in crm.PRODUCTS.items():
        if key in wanted or _squash(product["name"]) in wanted:
            return product["name"]
    return NOT_SPECIFIED


def read_lead(lead):
    """Return a CheckedLead, or None if the company name or address fails its check."""
    company = lead.company if isinstance(lead.company, str) else ""
    email = lead.email if isinstance(lead.email, str) else ""
    if not COMPANY.fullmatch(company) or company != company.strip():
        return None
    if len(email) > MAX_EMAIL or not EMAIL.fullmatch(email):
        return None
    return CheckedLead(company=company, email=email, product=pick_product(lead.notes))
