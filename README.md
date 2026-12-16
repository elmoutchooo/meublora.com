# MEUBLORA — site, devis automatique, espace client 360°, administration

Un seul serveur Python, **sans dépendance** (Python 3.9+), même principe que la plateforme ALTARYS 360.

```
serveur.py        le serveur (API + pages)
web/index.html    site public : intro animée du logo, savoir-faire, « du plan à la pose » (motion au défilement),
                  réalisations, devis automatique, espace client, contact
web/espace.html   espace client : code d'accès, avancement, étapes, visites 360°, journal photo, documents, paiements, messages
web/admin.html    administration : tableau de bord, devis reçus, projets clients, réalisations, tarifs du devis, coordonnées, équipe
web/assets/       logos (extraits du logo officiel), photos, styles communs
outils/           logos.py (régénère les logos depuis logo-source.png), demo/ (photos 360° de démonstration)
donnees/          base meublora.db + photos/documents — À SAUVEGARDER (créé au premier lancement)
```

## Lancer

```sh
python3 serveur.py                 # http://localhost:8080
python3 serveur.py --demo          # + projet de démonstration, code client MEUB-LORA-DEMO
```

- Site : `/` · Espace client : `/espace` · Administration : `/admin` (le premier passage crée le compte principal)

## Parcours

1. Un visiteur remplit le **devis automatique** (espaces, dimensions, gamme, options, ville) : le prix se calcule en direct,
   il reçoit un devis PDF imprimable (numéro MB-AAMM-0001) et la demande arrive dans **Admin › Devis reçus**.
2. Dans le devis : statut (Nouveau → Contacté → RDV → Signé / Perdu), note interne, appel / WhatsApp, export CSV.
3. « Créer le projet client » : le projet est créé avec un **code d'accès** (« Copier le message » ou WhatsApp pour l'envoyer).
4. Dans le projet : étape du chantier (7 étapes), avancement, date de livraison, montants, mot du chef de projet,
   journal avec photos, **photos 360°** (équirectangulaires 2:1, optimisées dans le navigateur), PDF, messagerie.
5. Le client ouvre `/espace` avec son code et suit tout en direct.

## Tarifs

Tout le calcul du devis vient de **Admin › Tarifs du devis** : gammes, espaces (unité, bornes, prix par gamme, photo),
options (forfait, par unité ou en %), villes et frais de déplacement, TVA, pose, acompte, fourchette affichée.
Les prix livrés sont des **valeurs de départ à ajuster**.

## Photos

Les réalisations et photos du site sont des **photos d'exemple** (Unsplash) : remplacez-les par vos projets dans
Admin › Réalisations (survoler une image › « Changer la photo »). Les vues 360° de démonstration viennent de Poly Haven (CC0).
Les coordonnées (téléphone, WhatsApp, e-mail, adresse) se règlent dans Admin › Coordonnées.

## Mise en ligne

Même procédure que la plateforme 360 : un **disque permanent** est nécessaire (dossier `donnees/`).

```sh
docker build -t meublora .
docker run -d -p 8080:8080 -v meublora-data:/data meublora
```

| Variable | Rôle |
|---|---|
| `PORT` | port d'écoute (8080) |
| `MEUBLORA_DONNEES` | dossier des données (`./donnees`, `/data` dans Docker) |
| `MEUBLORA_PROXY=1` | uniquement derrière un proxy HTTPS (Caddy, Render, Fly…) : lit l'adresse du visiteur dans `X-Forwarded-For` |

HTTPS obligatoire en ligne. Sécurité : un code n'ouvre qu'un projet, les photos d'un projet ne sont servies qu'à son client
ou à l'équipe, 8 codes faux en 10 minutes bloquent l'adresse, « Nouveau code » coupe l'ancien immédiatement.
