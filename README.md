# Foliart — strona firmowa

Witryna Foliart sp. z o.o. (oklejanie folią mebli, pojazdów, szkła i powierzchni komercyjnych) na podstawie makiet HTML i briefu technicznego.

## Strony

| URL | Zawartość |
| --- | --- |
| `/` | Strona główna: hero z wideo, statystyki, kategorie, zaufanie, formularz |
| `/oklejanie-mebli/` | Galeria mebli z filtrami |
| `/oklejanie-pojazdow/` | Galeria pojazdów z filtrami |
| `/oklejanie-szkla/` | Galeria szkła z filtrami |
| `/oklejanie-komercyjne/` | Galeria projektów komercyjnych |
| `/polityka-prywatnosci/` | Polityka prywatności (treść prawna do uzupełnienia) |
| `/404.html` | Strona błędu |

## Uruchomienie lokalne

```bash
python3 server.py
```

Otwórz [http://127.0.0.1:8080/](http://127.0.0.1:8080/).

Formularz zapisuje zgłoszenia w `data/inquiries.json` z numeracją `ROK/NUMER` (np. `2026/0001`). Wysyłka e-mail działa po ustawieniu SMTP:

```bash
export SMTP_HOST=smtp.example.com
export SMTP_USER=...
export SMTP_PASSWORD=...
export CONTACT_FORM_EMAIL=kontakt@foliart.pl
python3 server.py
```

Na hostingu Apache/PHP użyj `api/contact.php` (rewrite w `.htaccess` mapuje `/api/contact`).

## Przed publikacją

- Podstaw prawdziwą domenę w `sitemap.xml` i `robots.txt`, jeśli inna niż `https://foliart.pl`
- Uzupełnij linki Instagram/Facebook (oznaczone `data-placeholder`)
- Wpisz klucz Google Places i Place ID w widgetach recenzji na podstronach portfolio
- Wgraj rzeczywiste zdjęcia realizacji — karty w galeriach są przykładowe
- Uzupełnij treść polityki prywatności z prawnikiem
- Włącz HTTPS i (opcjonalnie) HSTS u hostera
