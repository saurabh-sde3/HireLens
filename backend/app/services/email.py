"""Outgoing email: printed to the log in development, Amazon SES in production."""
import logging

from app.config import get_settings

log = logging.getLogger("hirelens.email")


def send_email(to: str, subject: str, body: str) -> None:
    s = get_settings()
    if s.email_backend == "ses":
        import boto3

        boto3.client("ses", region_name=s.aws_region).send_email(
            Source=s.email_from,
            Destination={"ToAddresses": [to]},
            Message={"Subject": {"Data": subject}, "Body": {"Text": {"Data": body}}},
        )
    else:
        log.warning("EMAIL to=%s subject=%s\n%s", to, subject, body)
