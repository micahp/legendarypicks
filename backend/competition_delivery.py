"""OTP delivery through operator-configured SMTP and Twilio SMS."""
import base64
import os
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def send(ident, code):
    kind, address = ident.split(":", 1)
    message = f"Your Legendary Picks sign-in code is {code}. It expires in 10 minutes."
    if kind == "email":
        host, sender = os.environ["LP_SMTP_HOST"], os.environ["LP_SMTP_FROM"]
        mail = EmailMessage()
        mail["From"], mail["To"], mail["Subject"] = sender, address, "Legendary Picks sign-in code"
        mail.set_content(message)
        with smtplib.SMTP(host, int(os.environ.get("LP_SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.starttls(context=ssl.create_default_context())
            if os.environ.get("LP_SMTP_USER"):
                smtp.login(os.environ["LP_SMTP_USER"], os.environ["LP_SMTP_PASSWORD"])
            smtp.send_message(mail)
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
