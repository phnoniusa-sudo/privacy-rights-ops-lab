"""Vocabularies and lab policy tables.

Book-derived lists cite their section.  Verification levels and invalid
denial bases are this lab's illustrative policy, written from Ch. 35.5 and
35.8; they are not statements of any particular law.
"""

from __future__ import annotations

# 35.2 common request types
REQUEST_TYPES = ("access", "correct", "delete", "portability", "opt_out", "consent_withdrawal", "appeal")

# 35.2: recognize plain-language expressions of rights.  Checked in this order.
CLASSIFIER_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("appeal", ("appeal", "reconsider", "challenge your decision", "review your decision")),
    ("consent_withdrawal", ("withdraw my consent", "no longer consent", "revoke my consent", "withdraw consent")),
    ("opt_out", ("stop selling", "don't sell", "do not sell", "stop sharing", "opt out", "opt-out", "targeted ad")),
    ("delete", ("delete", "erase", "remove my", "forget me", "get rid of my")),
    ("correct", ("correct", "inaccurate", "is wrong", "fix my", "update my", "misspelled")),
    ("portability", ("transfer my", "export my", "portable", "machine-readable", "move my data")),
    ("access", ("what information", "what data", "copy of", "know what", "access", "what you have on me")),
]

# 35.3 channels; designated channels are the published request methods
CHANNELS = ("web_form", "account_setting", "email", "toll_free_phone", "postal_mail", "support_chat", "employee_email", "vendor_forward")

# 35.5 risk-based verification (lab policy).  Level a method can provide:
VERIFICATION_METHOD_LEVEL = {"none": 0, "email_link": 1, "account_login": 2, "knowledge_check": 2, "account_mfa": 3, "gov_id": 3}
LEVELS = {0: "none", 1: "low", 2: "standard", 3: "high"}
# Level each request type needs before disclosing or changing data (lab policy):
REQUIRED_LEVEL = {"opt_out": 0, "consent_withdrawal": 0, "appeal": 1, "access": 2, "portability": 2, "correct": 2, "delete": 2}
SENSITIVE_LEVEL = 3
ACCESS_CATEGORIES_LEVEL = 1  # categories only, no specific pieces

# 35.8: a request should not be denied merely because processing is
# inconvenient or a vendor stores the information.
INVALID_DENIAL_BASES = {"vendor_holds_data", "inconvenient", "technically_difficult", "wrong_channel"}

# 35.10 secure delivery
SECURE_DELIVERY = {"secure_portal", "verified_email_encrypted", "account_download", "postal_mail_verified_address"}

# 35.9 deletion distinguishes these kinds of stores
STORE_KINDS = ("primary", "derived", "cache", "index", "ai_prompt_log", "ai_output", "embedding", "analytics",
               "vendor", "backup", "archive", "suppression")
AI_KINDS = {"ai_prompt_log", "ai_output", "embedding", "index"}

# 35.12 evidence record
EVIDENCE_FIELDS = [
    ("Request ID and type", "id"), ("Date received and channel", "received"), ("Deadline calculation", "intake.deadline_recorded"),
    ("Identity or authority checks", "verification"), ("Systems and vendors searched", "search.systems_searched"),
    ("Clarification", "clarification"), ("Decision rationale and exceptions", "decision"),
    ("Actions: disclosed, corrected, deleted, withheld", "actions"), ("Vendor instructions and confirmations", "search.vendors_contacted"),
    ("Response date, method, content version", "delivery"), ("Appeal status and outcome", "appeal"),
    ("Unresolved limitations and corrective actions", "limitations"),
]
