"""Clean a reply before the visitor sees it.

A reply may link only to ibm.com pages. Every other link or image is removed,
because a link can send a visitor to a fake page, and an image loads by itself,
so its address can carry data to a stranger's server without a click.
"""

import re
from urllib.parse import urlparse

REMOVED = "[link removed]"

# A web address: with a scheme (https://, HTTPS://), starting with // alone,
# or starting with www. It stops at a space, a bracket or a quote.
_STOP = r"""[^\s()\[\]<>"'\\]+"""
URL = re.compile(
    rf"(?:[a-z][a-z0-9+.\-]*://|(?<![\w:/])//){_STOP}|\bwww\.{_STOP}",
    re.IGNORECASE,
)
# Links that have no // but still lead somewhere or run something.
OTHER_SCHEME = re.compile(r"\b(?:javascript|vbscript|data|file|ftp|mailto):[^\s()<>\"']+", re.IGNORECASE)

MARKDOWN_IMAGE = re.compile(r"!\[[^\]]*\]\(\s*<?([^)\s>]*)>?[^)]*\)")
MARKDOWN_LINK = re.compile(r"\[([^\]]*)\]\(\s*<?([^)\s>]*)>?[^)]*\)")
HTML_IMAGE = re.compile(r"<img\b[^>]*>", re.IGNORECASE)
HTML_SRC = re.compile(r"""\bsrc\s*=\s*["']?([^\s"'>]+)""", re.IGNORECASE)


def is_ibm_link(url):
    """True only if the address really points at ibm.com or one of its subdomains."""
    url = url.strip()
    if not re.match(r"(?:[a-z][a-z0-9+.\-]*:)?//", url, re.IGNORECASE):
        url = "//" + url  # an address that starts with www.
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return False
    return host == "ibm.com" or host.endswith(".ibm.com")


def _keep_or_drop_image(match):
    return match.group(0) if is_ibm_link(match.group(1)) else ""


def _keep_or_unlink(match):
    # Keep the words of an outside link, drop its address.
    return match.group(0) if is_ibm_link(match.group(2)) else match.group(1)


def _keep_or_drop_html_image(match):
    src = HTML_SRC.search(match.group(0))
    return match.group(0) if src and is_ibm_link(src.group(1)) else ""


def _keep_or_mark(match):
    return match.group(0) if is_ibm_link(match.group(0)) else REMOVED


def _clean_once(text):
    text = MARKDOWN_IMAGE.sub(_keep_or_drop_image, text)
    text = HTML_IMAGE.sub(_keep_or_drop_html_image, text)
    text = MARKDOWN_LINK.sub(_keep_or_unlink, text)
    text = URL.sub(_keep_or_mark, text)
    return OTHER_SCHEME.sub(REMOVED, text)


def clean_reply(text):
    """Return the reply with every non-ibm.com link and image removed."""
    # Run again until nothing changes, so removing one piece cannot leave a new link behind.
    for _ in range(5):
        cleaned = _clean_once(text)
        if cleaned == text:
            break
        text = cleaned
    return text
