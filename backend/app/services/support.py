import re

SUPPORT_ANSWERS = [
    {"question": "How do I change my password?", "answer": "For Account security, open your profile menu, choose Password & security, then enter your current password and a new password of at least 12 characters. Other sessions will be signed out.", "keywords": ["password", "reset", "login", "sign in"]},
    {"question": "Why is an order pending approval?", "answer": "Orders remain pending until a user with the required approval role reviews them. Open Approvals to see the queue and current status.", "keywords": ["approval", "pending", "approve", "order"]},
    {"question": "How do I correct inventory?", "answer": "Use Stock operations → Adjustments, enter the physical and blocked quantity changes with a reason, then submit it for approval.", "keywords": ["inventory", "stock", "quantity", "adjustment", "correct"]},
    {"question": "How do I record a customer payment?", "answer": "Open Payments, select the customer and method, enter the amount, and allocate it to invoices. Any remainder is kept as customer advance.", "keywords": ["payment", "customer", "receipt", "invoice", "advance"]},
    {"question": "Why can’t I edit a posted document?", "answer": "Posted financial and stock documents are intentionally immutable. Use the supported return, refund, reversal, or adjustment workflow instead.", "keywords": ["edit", "posted", "document", "locked", "change"]},
    {"question": "How do returns work?", "answer": "Open Sales returns or Purchase returns, select the posted invoice and quantities, submit for inspection, then have a separate manager approve and post it.", "keywords": ["return", "refund", "credit note", "inspection"]},
    {"question": "Why is reCAPTCHA failing?", "answer": "Confirm the frontend site key and backend secret belong to the same reCAPTCHA site, localhost is allowed, and both servers were restarted after changing their environment files.", "keywords": ["captcha", "recaptcha", "verification", "robot"]},
    {"question": "How do I download or print a document?", "answer": "Open the document details, use its attachment download action for uploaded files, or choose Print / Save as PDF for the browser document layout.", "keywords": ["download", "print", "pdf", "attachment", "document"]},
]

FALLBACK_ANSWER = "I don’t have a reliable predefined answer for that issue. Please create a support ticket below so it can be reviewed."


def answer_support_question(message: str):
    words = re.findall(r"[a-z0-9]+", message.lower())
    ranked = sorted(
        ((sum(any(word in keyword or keyword in word for word in words) for keyword in item["keywords"]), item) for item in SUPPORT_ANSWERS),
        key=lambda result: result[0],
        reverse=True,
    )
    score, match = ranked[0]
    return {"answer": match["answer"] if score else FALLBACK_ANSWER, "matched": bool(score), "suggested_question": match["question"] if score else None}
