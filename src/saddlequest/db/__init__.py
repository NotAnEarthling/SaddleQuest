"""Persistenz-Schicht: SQLAlchemy-Modelle + Engine/Session-Fabrik.

DB-agnostisch über SADDLEQUEST_DATABASE_URL: SQLite für Dev/Tests (null Setup),
PostgreSQL fürs Deployment (docker-compose.yml, PROJECT.md §17). PostGIS ist
bewusst vertagt: sein V1-Zweck — der Geo-Join Track↔OSM — ist in
core/surfaces.py bereits in reinem Python gelöst.
"""
