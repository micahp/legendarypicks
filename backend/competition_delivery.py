"""OTP delivery through operator-configured SMTP and Twilio SMS."""
import base64
import os
import smtplib
import ssl
import time
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen


# Two tries must finish inside the app's 12 s request timeout (apiClient.cjs). Brevo answers in under 1 s.
SMTP_TIMEOUT = 5
SMTP_ATTEMPTS = 2


def available(kind):
    """True when the operator configured a sender for this sign-in method."""
    if kind == "email":
        return bool(os.environ.get("LP_SMTP_HOST") and os.environ.get("LP_SMTP_FROM"))
    return all(os.environ.get(k) for k in ("LP_TWILIO_SID", "LP_TWILIO_TOKEN", "LP_TWILIO_FROM"))


def _smtp_send(mail):
    with smtplib.SMTP(os.environ["LP_SMTP_HOST"], int(os.environ.get("LP_SMTP_PORT", "587")),
                      timeout=SMTP_TIMEOUT) as smtp:
        smtp.starttls(context=ssl.create_default_context())
        if os.environ.get("LP_SMTP_USER"):
            smtp.login(os.environ["LP_SMTP_USER"], os.environ["LP_SMTP_PASSWORD"])
        smtp.send_message(mail)


def send(ident, code):
    kind, address = ident.split(":", 1)
    message = f"Your Legendary Picks sign-in code is {code}. It expires in 10 minutes."
    if kind == "email":
        sender = os.environ["LP_SMTP_FROM"]
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = sender, address, "Legendary Picks sign-in code"
        mail.set_content(message)
        # One retry on a dropped or stalled connection. A refusal (bad login, rejected
        # sender or recipient) is not retried: sending again cannot change the answer.
        for attempt in range(SMTP_ATTEMPTS):
            try:
                _smtp_send(mail)
                return
            except smtplib.SMTPResponseException:
                raise  # the server answered with a refusal; SMTP errors are also OSError
            except OSError:  # timeout, dropped connection, network error
                if attempt + 1 == SMTP_ATTEMPTS:
                    raise
                time.sleep(0.5)
    else:
        sid, key, sender = (os.environ[k] for k in ("LP_TWILIO_SID", "LP_TWILIO_TOKEN", "LP_TWILIO_FROM"))
        if not sid.isalnum():
            raise ValueError("Invalid SMS configuration")
        auth = base64.b64encode(f"{sid}:{key}".encode()).decode()
        req = Request(f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json",
                      data=urlencode({"To": address, "From": sender, "Body": message}).encode(),
                      headers={"Authorization": "Basic " + auth})
        with urlopen(req, timeout=10) as response:
            if response.status != 201:
                raise RuntimeError("SMS delivery failed")
