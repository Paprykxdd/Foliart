#!/usr/bin/env python3
"""Lokalny serwer Foliart: pliki statyczne + endpoint formularza kontaktowego."""

from __future__ import annotations

import json
import os
import re
import smtplib
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
COUNTER_FILE = DATA / "counter.json"
INQUIRIES_FILE = DATA / "inquiries.json"
LOCK = threading.Lock()

CONTACT_EMAIL = os.environ.get("CONTACT_FORM_EMAIL", "kontakt@foliart.pl")
SMTP_HOST = os.environ.get("SMTP_HOST", "")
SMTP_PORT = int(os.environ.get("SMTP_PORT", "587"))
SMTP_USER = os.environ.get("SMTP_USER", "")
SMTP_PASSWORD = os.environ.get("SMTP_PASSWORD", "")
SMTP_FROM = os.environ.get("SMTP_FROM", CONTACT_EMAIL)

PHONE_RE = re.compile(r"^[\d\s+\-]{9,20}$")
EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

CATEGORY_LABELS = {
    "meble": "Meble",
    "samochody": "Samochody",
    "szklenia": "Szklenia",
    "sciany": "Ściany",
    "komercyjny": "Projekt komercyjny",
}
CLIENT_LABELS = {
    "indywidualny": "Indywidualny",
    "firmowy": "Firmowy",
}


def next_ticket() -> str:
    year = datetime.now().year
    with LOCK:
        payload = {"year": year, "n": 0}
        if COUNTER_FILE.exists():
            try:
                payload = json.loads(COUNTER_FILE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                payload = {"year": year, "n": 0}
        if payload.get("year") != year:
            payload = {"year": year, "n": 0}
        payload["n"] = int(payload.get("n", 0)) + 1
        COUNTER_FILE.write_text(json.dumps(payload), encoding="utf-8")
        return f"{year}/{payload['n']:04d}"


def store_inquiry(record: dict) -> None:
    with LOCK:
        items = []
        if INQUIRIES_FILE.exists():
            try:
                items = json.loads(INQUIRIES_FILE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                items = []
        items.append(record)
        INQUIRIES_FILE.write_text(json.dumps(items, ensure_ascii=False, indent=2), encoding="utf-8")


def send_mail(ticket: str, data: dict) -> None:
    if not SMTP_HOST:
        return
    category = CATEGORY_LABELS.get(data["typ"], data["typ"])
    body = (
        f"Nr zgłoszenia: {ticket}\n"
        f"Data i godzina: {data['submitted_at']}\n"
        f"\n"
        f"TYP KLIENTA: {CLIENT_LABELS.get(data['typklienta'], data['typklienta'])}\n"
        f"RODZAJ ZLECENIA: {category}\n"
        f"ZAKRES PRAC: {data['zakres']}\n"
        f"\n"
        f"DANE KONTAKTOWE\n"
        f"Imię i nazwisko / firma: {data['name']}\n"
        f"Telefon: {data['phone']}\n"
        f"E-mail: {data['email']}\n"
        f"Miasto / adres realizacji: {data['city'] or '—'}\n"
        f"\n"
        f"WIADOMOŚĆ\n"
        f"{data['message'] or '—'}\n"
        f"\n"
        f"---\n"
        f"Zgłoszenie wysłane przez formularz na foliart.pl\n"
    )
    msg = EmailMessage()
    msg["Subject"] = f"[Foliart] Nowe zapytanie #{ticket} — {category}"
    msg["From"] = SMTP_FROM
    msg["To"] = CONTACT_EMAIL
    msg["Reply-To"] = data["email"]
    msg.set_content(body)
    with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
        smtp.starttls()
        if SMTP_USER:
            smtp.login(SMTP_USER, SMTP_PASSWORD)
        smtp.send_message(msg)


def validate(data: dict) -> str | None:
    if (data.get("extra_info") or "").strip():
        return "bot"
    try:
        ts = int(data.get("_ts") or 0)
        age_ms = datetime.now(timezone.utc).timestamp() * 1000 - ts
        if ts and (age_ms < 1000 or age_ms > 3600_000):
            return "bot"
    except (TypeError, ValueError):
        return "bot"

    name = (data.get("name") or "").strip()
    phone = (data.get("phone") or "").strip()
    email = (data.get("email") or "").strip()
    city = (data.get("city") or "").strip()
    message = (data.get("message") or "").strip()

    if not name or len(name) > 100:
        return "Podaj imię i nazwisko lub nazwę firmy."
    if not PHONE_RE.match(phone):
        return "Podaj poprawny numer telefonu (min. 9 cyfr)."
    if not EMAIL_RE.match(email) or len(email) > 150:
        return "Podaj poprawny adres e-mail."
    if len(city) > 100:
        return "Adres realizacji jest zbyt długi."
    if len(message) > 1000:
        return "Wiadomość jest zbyt długa."
    if not data.get("consent"):
        return "Zgoda na przetwarzanie danych jest wymagana, aby wysłać zapytanie."
    return None


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "geolocation=(), microphone=(), camera=()")
        super().end_headers()

    def do_POST(self):
        if urlparse(self.path).path.rstrip("/") != "/api/contact":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json(400, {"ok": False, "error": "Nieprawidłowe dane."})
            return

        error = validate(data)
        if error == "bot":
            self._json(200, {"ok": True, "ticket": "0000/0000"})
            return
        if error:
            self._json(400, {"ok": False, "error": error})
            return

        ticket = next_ticket()
        now = datetime.now().strftime("%d.%m.%Y, %H:%M")
        record = {
            "ticket": ticket,
            "submitted_at": now,
            "typklienta": (data.get("typklienta") or "").strip()[:40],
            "typ": (data.get("typ") or "").strip()[:40],
            "zakres": (data.get("zakres") or "").strip()[:120],
            "name": (data.get("name") or "").strip()[:100],
            "phone": (data.get("phone") or "").strip()[:20],
            "email": (data.get("email") or "").strip()[:150],
            "city": (data.get("city") or "").strip()[:100],
            "message": (data.get("message") or "").strip()[:1000],
        }
        store_inquiry(record)
        try:
            send_mail(ticket, record)
        except OSError as exc:
            self._json(500, {"ok": False, "error": "Nie udało się wysłać wiadomości."})
            print("mail error:", exc)
            return
        self._json(200, {"ok": True, "ticket": ticket})

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args) -> None:
        print("%s - %s" % (self.address_string(), fmt % args))


def main() -> None:
    port = int(os.environ.get("PORT", "8080"))
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Foliart → http://127.0.0.1:{port}/", flush=True)
    httpd.serve_forever()


if __name__ == "__main__":
    main()
