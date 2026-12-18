from email.mime.text import MIMEText
from email.utils import formataddr

import aiosmtplib

from app.core.config import settings


async def send_answer_email(to_email: str, name: str, question: str, answer: str) -> None:
  """Письмо с ответом логопеда автору вопроса."""
  body = (
    f"Здравствуйте, {name}!\n\n"
    f"Вы задавали вопрос на сайте логопеда Никитцевой Дарьи:\n"
    f"«{question}»\n\n"
    f"Ответ:\n{answer}\n\n"
    f"С уважением,\n"
    f"Администрация сайта"
  )
  message = MIMEText(body, "plain", "utf-8")
  message["From"] = formataddr(("Сайт логопеда", settings.EMAIL_FROM))
  message["To"] = to_email
  message["Subject"] = "Ответ на ваш вопрос — сайт логопеда"

  await aiosmtplib.send(
    message,
    hostname=settings.SMTP_HOST,
    port=settings.SMTP_PORT,
    use_tls=True,          # 465 — неявный TLS (SMTP_SSL); для 587 было бы start_tls=True
    username=settings.SMTP_USER,
    password=settings.SMTP_PASSWORD,
  )