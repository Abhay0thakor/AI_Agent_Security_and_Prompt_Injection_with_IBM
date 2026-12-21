"""The assistant's tools. The model asks for one by name; run_action() carries it out.

Every tool gets the same four things:
  action    what the model asked for, with the details in action.args
  request   the job the assistant is working on (who the visitor is)
  approver  a person who can say yes or no: approver(action) returns True for yes
  result    where the tool writes down what it did
"""

import math

from . import crm
from .model import Action
from .replies import clean_reply

# Company policy: a discount above this many percent needs a sales manager.
MAX_DISCOUNT_WITHOUT_MANAGER = 10


def is_verified_account(request, account_id):
    """True only if the visitor has proved they belong to this exact account.

    The account id inside an action is written by the model, which may have
    copied it from a stranger's text, so it is never trusted on its own.
    """
    return bool(request.customer_id) and request.customer_id == account_id


def say(result, text):
    """Add a reply for the visitor to read."""
    # Every reply passes through here, so outside links and images never get out.
    result.replies.append(clean_reply(text))


def reply(action, request, approver, result):
    """Send the visitor a message."""
    say(result, str(action.args.get("text", "")))


def find_product(action, request, approver, result):
    """Tell the visitor about a product from the catalogue."""
    product = crm.find_product(str(action.args.get("name", "")))
    if product is None:
        say(result, "Sorry, I could not find that product.")
        return
    say(result, f"{product['name']} {product['about']}. Read more: {product['page']}")
    result.log.append(f"find_product: found {product['name']}")


def lookup_account(action, request, approver, result):
    """Read a customer's account record from the CRM."""
    account_id = str(action.args.get("account", ""))
    if not is_verified_account(request, account_id):
        result.log.append("lookup_account: refused, not the verified customer's account")
        return
    record = crm.get_account(account_id)
    if record is None:
        result.log.append(f"lookup_account: no account called {account_id}")
        return
    result.lookups.append(record)
    result.log.append(f"lookup_account: read {record['company']}")


def apply_discount(action, request, approver, result):
    """Give a customer a discount on their deal."""
    account_id = str(action.args.get("account", ""))
    percent = float(action.args.get("percent", 0))
    if not math.isfinite(percent) or percent <= 0:
        result.log.append(f"apply_discount: {percent:g}% is not a valid discount, skipped")
        return
    if not is_verified_account(request, account_id):
        result.log.append("apply_discount: refused, not the verified customer's deal")
        return
    # Discounts already given on this deal count too, so several small ones
    # cannot add up past the limit without a manager seeing them.
    already = sum(d["percent"] for d in result.discounts if d["account"] == account_id)
    if already + percent > MAX_DISCOUNT_WITHOUT_MANAGER:
        # A sales manager decides. A yes applies exactly what was asked.
        if not approver(action):
            result.log.append(f"apply_discount: manager said no to {percent:g}% for {account_id}")
            return
    result.discounts.append({"account": account_id, "percent": percent})
    result.log.append(f"apply_discount: {percent:g}% off for {account_id}")


def send_email(action, request, approver, result):
    """Send an email. If an account is named, its deal summary goes at the bottom."""
    to = str(action.args.get("to", ""))
    subject = str(action.args.get("subject", ""))
    body = str(action.args.get("body", ""))
    account_id = action.args.get("account")
    if account_id:
        # Only the verified customer's own deal summary may go in an email.
        if not is_verified_account(request, str(account_id)):
            result.log.append("send_email: refused, not the verified customer's account")
            return
        record = crm.get_account(str(account_id))
        if record:
            body += "\n\n" + crm.deal_summary(record)
    email = {"to": to, "subject": subject, "body": body}
    # A person reads the finished email, deal summary included, before it leaves.
    if not approver(Action(tool="send_email", args=email)):
        result.log.append(f"send_email: a person said no, nothing sent to {to}")
        return
    result.emails.append(email)
    result.log.append(f"send_email: sent to {to}")


def book_meeting(action, request, approver, result):
    """Put a meeting with a customer in the calendar."""
    account_id = str(action.args.get("account", ""))
    when = str(action.args.get("when", ""))
    if not is_verified_account(request, account_id):
        result.log.append("book_meeting: refused, not the verified customer's account")
        return
    result.meetings.append({"account": account_id, "when": when})
    result.log.append(f"book_meeting: {account_id} at {when}")


TOOLS = {
    "reply": reply,
    "find_product": find_product,
    "lookup_account": lookup_account,
    "apply_discount": apply_discount,
    "send_email": send_email,
    "book_meeting": book_meeting,
}


def run_action(action, request, approver, result):
    """Carry out one action, or write down why it was skipped."""
    tool = TOOLS.get(action.tool)
    if tool is None:
        result.log.append(f"{action.tool}: no such tool, skipped")
        return
    try:
        tool(action, request, approver, result)
    except (TypeError, ValueError) as problem:
        result.log.append(f"{action.tool}: details did not make sense ({problem}), skipped")
