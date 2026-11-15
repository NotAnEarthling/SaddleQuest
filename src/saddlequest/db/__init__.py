"""Persistenz-Schicht: SQLAlchemy-Modelle + Engine/Session-Fabrik.

SQLite überall — Dev, Tests und Produktion (docker-compose.dev.yml,
https://saddlequest.de). Postgres wurde am 11.11.2026 bewusst entfernt: Für
die Nutzerzahlen auf einem 1-GB-Pi genügt SQLite, eine Datei ist trivial zu
sichern, und ein zweiter Datenbank-Server kostete nur RAM. Die URL bleibt
per SADDLEQUEST_DATABASE_URL konfigurierbar (SQLAlchemy), aber nur SQLite
wird getestet und betrieben. Der Geo-Join Track↔OSM ist in core/surfaces.py
in reinem Python gelöst (kein PostGIS nötig).
"""
