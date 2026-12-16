# MEUBLORA — un seul fichier Python, aucune dépendance.
FROM python:3.12-slim
WORKDIR /app
COPY serveur.py ./
COPY web ./web
COPY outils/demo ./outils/demo
ENV MEUBLORA_DONNEES=/data PORT=8080 MEUBLORA_PROXY=1 PYTHONUNBUFFERED=1
EXPOSE 8080
CMD ["sh", "-c", "mkdir -p /data && exec python3 serveur.py"]
