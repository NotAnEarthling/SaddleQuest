# Gemeinsame Einstellungen für jeden Weg zum Backend (nginx.conf: /api/ auf der
# Website UND der Alias-Host api.saddlequest.de) — eine Stelle statt zwei Kopien.
proxy_set_header Host $host;
proxy_set_header X-Real-IP $remote_addr;
proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
proxy_set_header X-Forwarded-Proto $scheme;

# Fahrten-Uploads (FIT/GPX/TCX) können ein paar MB haben; der
# OSM-Abgleich beim Upload darf zudem etwas dauern.
#
# 16m muss zu MAX_UPLOAD_BYTES in api/routes.py passen (dort steht die
# Herleitung). Kurz: Beim Parsen wird aus einer GPX rund das 20-fache an
# Arbeitsspeicher — gemessen an einer echten 724-KB-Datei. Die früheren
# 32m wären ~630 MB Spitze gewesen und hätten den 1-GB-Pi mitsamt
# Postgres und nginx gerissen; 16m sind ~320 MB und decken zugleich rund
# 32 Stunden 1-Hz-Aufzeichnung ab, also jede reale Einzelfahrt.
# Hier abzulehnen ist billiger als im Backend: Der Körper kommt gar
# nicht erst bis Python.
client_max_body_size 16m;
proxy_read_timeout 120s;
