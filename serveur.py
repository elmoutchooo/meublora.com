#!/usr/bin/env python3
"""MEUBLORA - site vitrine, devis automatique, espace client 360° et administration.

Un seul fichier, aucune dependance : Python 3.9 ou plus recent suffit.

    python3 serveur.py                  demarre sur le port 8080
    python3 serveur.py --port 8000      autre port
    python3 serveur.py --demo           ajoute un projet client de demonstration (code MEUB-LORA-DEMO)

  /          site public (realisations, devis automatique)
  /espace    espace client : avancement du projet, visites 360°, documents, messages
  /admin     administration : devis recus, projets, journal, photos 360°, realisations, tarifs, equipe

Les donnees (base + photos) sont dans  donnees/  : c'est ce dossier qu'il faut sauvegarder.
"""
import os, re, sys, json, time, sqlite3, secrets, hashlib, hmac, shutil, argparse, threading
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from urllib.parse import urlparse, parse_qs

ICI = os.path.dirname(os.path.abspath(__file__))
WEB = os.path.join(ICI, "web")
DON = os.environ.get("MEUBLORA_DONNEES", os.path.join(ICI, "donnees"))
MEDIA = os.path.join(DON, "media")
PROXY = os.environ.get("MEUBLORA_PROXY", "") not in ("", "0")
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
MAX_JSON, MAX_IMAGE, MAX_PANO, MAX_PDF = 256 * 1024, 12 * 1024 * 1024, 30 * 1024 * 1024, 25 * 1024 * 1024
DUREE_ADMIN, DUREE_CLIENT = 12 * 3600, 30 * 24 * 3600
TYPES = {".html": "text/html; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
         ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".webp": "image/webp",
         ".svg": "image/svg+xml", ".pdf": "application/pdf", ".ico": "image/x-icon", ".json": "application/json"}
PHASES = ["Prise de mesures", "Conception 3D", "Validation du projet", "Fabrication en atelier", "Finitions", "Livraison & pose", "Réception"]
STATUTS_DEVIS = ["nouveau", "contacte", "rdv", "signe", "perdu"]

TARIFS_DEFAUT = {
    "devise": "DH", "tva": 20, "marge": 10, "pose_pct": 8, "acompte": 40,
    "gammes": [
        {"id": "essentiel", "nom": "Essentiel | Essential", "desc": "Panneaux mélaminés haute densité, chants ABS, quincaillerie à fermeture douce. | High-density melamine panels, ABS edging, soft-close hardware."},
        {"id": "signature", "nom": "Signature", "desc": "Laque mate ou placage bois, façades sur mesure, quincaillerie Blum. | Matte lacquer or wood veneer, custom fronts, Blum hardware."},
        {"id": "prestige", "nom": "Prestige", "desc": "Bois massif, laques profondes, pierre naturelle, détails sur mesure. | Solid wood, deep lacquers, natural stone, bespoke details."},
    ],
    "types": [
        {"id": "cuisine", "nom": "Cuisine sur mesure | Custom kitchen", "unite": "ml", "libelle": "Longueur de meubles | Cabinet length", "min": 2, "max": 14, "pas": 0.5, "defaut": 4,
         "prix": {"essentiel": 3800, "signature": 6500, "prestige": 10500}, "image": "/assets/photos/cuisine-ilot.jpg"},
        {"id": "dressing", "nom": "Dressing & placards | Wardrobes & closets", "unite": "ml", "libelle": "Longueur de façade | Front length", "min": 1, "max": 10, "pas": 0.5, "defaut": 2.5,
         "prix": {"essentiel": 2800, "signature": 4600, "prestige": 7800}, "image": "/assets/photos/rangement.jpg"},
        {"id": "salon", "nom": "Salon & meuble TV | Living room & TV unit", "unite": "ml", "libelle": "Longueur du mur aménagé | Length of the wall", "min": 1, "max": 8, "pas": 0.5, "defaut": 3,
         "prix": {"essentiel": 3200, "signature": 5400, "prestige": 8900}, "image": "/assets/photos/meuble-tv.jpg"},
        {"id": "chambre", "nom": "Chambre complète | Full bedroom", "unite": "chambre | bedroom", "libelle": "Nombre de chambres | Number of bedrooms", "min": 1, "max": 6, "pas": 1, "defaut": 1,
         "prix": {"essentiel": 19000, "signature": 34000, "prestige": 58000}, "image": "/assets/photos/chambre.jpg"},
        {"id": "sdb", "nom": "Meuble salle de bain | Bathroom vanity", "unite": "meuble | unit", "libelle": "Nombre de meubles vasque | Number of vanities", "min": 1, "max": 5, "pas": 1, "defaut": 1,
         "prix": {"essentiel": 5500, "signature": 9800, "prestige": 16500}, "image": "/assets/photos/salon-beige.jpg"},
        {"id": "bureau", "nom": "Bureau & espace pro | Office & workspace", "unite": "m²", "libelle": "Surface à aménager | Floor area", "min": 8, "max": 400, "pas": 1, "defaut": 25,
         "prix": {"essentiel": 1700, "signature": 2900, "prestige": 4600}, "image": "/assets/photos/salon-bois.jpg"},
        {"id": "complet", "nom": "Aménagement clé en main | Turnkey fit-out", "unite": "m²", "libelle": "Surface habitable | Living area", "min": 40, "max": 800, "pas": 5, "defaut": 110,
         "prix": {"essentiel": 2100, "signature": 3600, "prestige": 5800}, "image": "/assets/photos/salle-a-manger.jpg"},
    ],
    "options": [
        {"id": "led", "nom": "Éclairage LED intégré | Built-in LED lighting", "mode": "forfait", "prix": 1900, "pour": []},
        {"id": "sans_poignee", "nom": "Ouverture sans poignée (gorge ou push) | Handleless opening (groove or push)", "mode": "pct", "prix": 7, "pour": ["cuisine", "dressing", "salon", "chambre"]},
        {"id": "quartz", "nom": "Plan de travail en quartz | Quartz worktop", "mode": "unite", "prix": 2400, "pour": ["cuisine"]},
        {"id": "electro", "nom": "Pack électroménager encastrable | Built-in appliance pack", "mode": "forfait", "prix": 21000, "pour": ["cuisine"]},
        {"id": "verre", "nom": "Portes vitrées et cadres aluminium | Glass doors with aluminium frames", "mode": "unite", "prix": 1300, "pour": ["dressing", "salon"]},
        {"id": "deco", "nom": "Décoration & mobilier libre (canapé, tables, luminaires) | Decoration & loose furniture (sofa, tables, lighting)", "mode": "pct", "prix": 18, "pour": ["complet", "salon", "bureau"]},
        {"id": "express", "nom": "Délai express (priorité atelier) | Express lead time (workshop priority)", "mode": "pct", "prix": 12, "pour": []},
    ],
    "villes": [{"nom": "Casablanca", "frais": 0}, {"nom": "Rabat", "frais": 0}, {"nom": "Mohammedia", "frais": 0},
               {"nom": "Marrakech", "frais": 2500}, {"nom": "Tanger", "frais": 3000}, {"nom": "Agadir", "frais": 3500},
               {"nom": "Fès", "frais": 3000}, {"nom": "Autre ville | Other city", "frais": 4000}],
}
CONTACT_DEFAUT = {"telephone": "+212 6 00 00 00 00", "whatsapp": "212600000000", "email": "contact@meublora.ma",
                  "adresse": "Showroom & atelier — Casablanca", "horaires": "Lun – Sam · 9h – 19h", "instagram": "meublora",
                  "mentions": "ICE : — · RC : — · IF : — · RIB : —"}

# ------------------------------------------------------------------ base
verrou = threading.RLock()
os.makedirs(MEDIA, exist_ok=True)
os.makedirs(os.path.join(MEDIA, "realisations"), exist_ok=True)
db = sqlite3.connect(os.path.join(DON, "meublora.db"), check_same_thread=False)
db.row_factory = sqlite3.Row
db.executescript("""
PRAGMA journal_mode=WAL; PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS admins  (id INTEGER PRIMARY KEY, nom TEXT UNIQUE NOT NULL, sel BLOB, hash BLOB, cree INTEGER);
CREATE TABLE IF NOT EXISTS sessions(jeton TEXT PRIMARY KEY, admin_id INTEGER REFERENCES admins(id) ON DELETE CASCADE, expire INTEGER);
CREATE TABLE IF NOT EXISTS reglages(cle TEXT PRIMARY KEY, valeur TEXT);
CREATE TABLE IF NOT EXISTS devis   (id INTEGER PRIMARY KEY, numero TEXT UNIQUE, nom TEXT, tel TEXT, email TEXT, ville TEXT, message TEXT,
                                    config TEXT, calcul TEXT, total REAL, statut TEXT DEFAULT 'nouveau', note TEXT DEFAULT '', projet_id INTEGER, cree INTEGER, maj INTEGER);
CREATE TABLE IF NOT EXISTS projets (id INTEGER PRIMARY KEY, nom TEXT NOT NULL, client TEXT DEFAULT '', tel TEXT DEFAULT '', ville TEXT DEFAULT '',
                                    code TEXT UNIQUE NOT NULL, dossier TEXT UNIQUE NOT NULL, phase INTEGER DEFAULT 0, avancement INTEGER DEFAULT 0,
                                    livraison TEXT DEFAULT '', montant REAL DEFAULT 0, paye REAL DEFAULT 0, mot TEXT DEFAULT '', couverture TEXT DEFAULT '',
                                    devis_id INTEGER, cree INTEGER, vu INTEGER);
CREATE TABLE IF NOT EXISTS acces   (jeton TEXT PRIMARY KEY, projet_id INTEGER REFERENCES projets(id) ON DELETE CASCADE, expire INTEGER);
CREATE TABLE IF NOT EXISTS journal (id INTEGER PRIMARY KEY, projet_id INTEGER REFERENCES projets(id) ON DELETE CASCADE, date TEXT, titre TEXT,
                                    texte TEXT DEFAULT '', phase INTEGER, photos TEXT DEFAULT '[]', cree INTEGER);
CREATE TABLE IF NOT EXISTS panoramas(id INTEGER PRIMARY KEY, projet_id INTEGER REFERENCES projets(id) ON DELETE CASCADE, titre TEXT, date TEXT,
                                    fichier TEXT, ordre INTEGER DEFAULT 0, cree INTEGER);
CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, projet_id INTEGER REFERENCES projets(id) ON DELETE CASCADE, titre TEXT, fichier TEXT, taille INTEGER, cree INTEGER);
CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY, projet_id INTEGER REFERENCES projets(id) ON DELETE CASCADE, auteur TEXT, texte TEXT, lu INTEGER DEFAULT 0, cree INTEGER);
CREATE TABLE IF NOT EXISTS realisations(id INTEGER PRIMARY KEY, titre TEXT, categorie TEXT, ville TEXT DEFAULT '', annee TEXT DEFAULT '',
                                    description TEXT DEFAULT '', image TEXT DEFAULT '', ordre INTEGER DEFAULT 0, publie INTEGER DEFAULT 1, cree INTEGER);
""")

for _t, _c, _d in [("devis", "source", "TEXT DEFAULT 'site'"), ("devis", "lang", "TEXT DEFAULT 'fr'")]:
    if _c not in [r["name"] for r in db.execute("PRAGMA table_info(%s)" % _t)]:        # mise a niveau d'une base existante
        db.execute("ALTER TABLE %s ADD COLUMN %s %s" % (_t, _c, _d)); db.commit()

def q(sql, *a):
    with verrou: return db.execute(sql, a).fetchall()
def q1(sql, *a):
    with verrou: return db.execute(sql, a).fetchone()
def ex(sql, *a):
    with verrou:
        c = db.execute(sql, a); db.commit(); return c.lastrowid

def reglage(cle, defaut):
    r = q1("SELECT valeur FROM reglages WHERE cle=?", cle)
    if not r: return json.loads(json.dumps(defaut))
    try: return json.loads(r["valeur"])
    except ValueError: return json.loads(json.dumps(defaut))
def poser_reglage(cle, valeur): ex("INSERT OR REPLACE INTO reglages VALUES(?,?)", cle, json.dumps(valeur, ensure_ascii=False))

def propre(code): return "".join(ch for ch in str(code).upper() if ch.isalnum())
def nouveau_code():
    while True:
        c = "".join(secrets.choice(ALPHABET) for _ in range(12))
        if not q1("SELECT 1 FROM projets WHERE code=?", c): return c
def joli(code): return "-".join(code[i:i + 4] for i in range(0, len(code), 4))
def hacher(mdp, sel): return hashlib.pbkdf2_hmac("sha256", mdp.encode(), sel, 300000, 32)
def creer_admin(nom, mdp):
    sel = secrets.token_bytes(16)
    return ex("INSERT INTO admins(nom,sel,hash,cree) VALUES(?,?,?,?)", nom, sel, hacher(mdp, sel), int(time.time()))

class Erreur(Exception):
    def __init__(self, code, msg): self.code, self.msg = code, msg

def texte(d, cle, maxi=200, requis=False, nom=None):
    v = str(d.get(cle) or "").strip()[:maxi]
    if requis and not v: raise Erreur(400, "Indiquez %s." % (nom or cle))
    return v
def nombre(v, defaut=0.0):
    try: return float(v)
    except (TypeError, ValueError): return defaut
def date_valide(s, vide=False):
    s = str(s or "").strip()
    if vide and not s: return ""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s): raise Erreur(400, "Date invalide (AAAA-MM-JJ).")
    return s

# ------------------------------------------------------------------ calcul du devis
def lg(texte, lang="fr"):
    """« Français | English » : renvoie la partie de la langue demandee (le francais si pas de traduction)."""
    parts = [x.strip() for x in str(texte or "").split(" | ")]
    return parts[1] if lang == "en" and len(parts) > 1 and parts[1] else parts[0]

def calculer(config, tarifs, admin=False):
    """config = {"pieces":[{"type":"cuisine","quantite":4,"gamme":"signature"}], "options":["led"], "ville":"Rabat", "lang":"fr"}
    en administration en plus : "libres":[{"libelle","quantite","unite","pu"}], "remise": %, "sans_pose": bool"""
    L = "en" if config.get("lang") == "en" else "fr"
    types = {t["id"]: t for t in tarifs["types"]}; gammes = {g["id"]: g for g in tarifs["gammes"]}
    opts = {o["id"]: o for o in tarifs["options"]}
    lignes, choisis, base = [], set(), 0.0
    for p in (config.get("pieces") or [])[:20]:
        t = types.get(str(p.get("type"))); g = gammes.get(str(p.get("gamme")))
        if not t or not g: continue
        qte = max(float(t["min"]) if not admin else 0.0, min(float(t["max"]) if not admin else 1e6, nombre(p.get("quantite"), t["defaut"])))
        if qte <= 0: continue
        pu = float(t["prix"].get(g["id"], 0)); m = round(qte * pu)
        lignes.append({"libelle": ("%s — %s range" if L == "en" else "%s — gamme %s") % (lg(t["nom"], L), lg(g["nom"], L)), "quantite": qte,
                       "unite": lg(t["unite"], L), "pu": pu, "montant": m, "type": t["id"]})
        choisis.add(t["id"]); base += m
    if admin:
        for x in (config.get("libres") or [])[:40]:
            lib = str(x.get("libelle") or "").strip()[:200]; qte = nombre(x.get("quantite"), 1); pu = nombre(x.get("pu"))
            if not lib or qte <= 0: continue
            m = round(qte * pu); base += m
            lignes.append({"libelle": lib, "quantite": qte, "unite": str(x.get("unite") or "u")[:20], "pu": pu, "montant": m, "type": "libre"})
    if not lignes: raise Erreur(400, "Choose at least one item." if L == "en" else "Choisissez au moins un espace à aménager.")
    for oid in (config.get("options") or [])[:20]:
        o = opts.get(str(oid))
        if not o or (o["pour"] and not choisis.intersection(o["pour"])): continue
        concernees = [l for l in lignes if l["type"] not in ("libre",) and (not o["pour"] or l["type"] in o["pour"])]
        if not concernees: continue
        if o["mode"] == "forfait": m, qte, u = float(o["prix"]), 1, "forfait" if L == "fr" else "flat"
        elif o["mode"] == "unite": qte = sum(l["quantite"] for l in concernees); m, u = qte * float(o["prix"]), concernees[0]["unite"]
        else: qte, u = float(o["prix"]), "%"; m = sum(l["montant"] for l in concernees) * float(o["prix"]) / 100
        m = round(m)
        lignes.append({"libelle": lg(o["nom"], L), "quantite": qte, "unite": u, "pu": float(o["prix"]), "montant": m, "type": "option"})
    ville = next((v for v in tarifs["villes"] if v["nom"] == config.get("ville") or lg(v["nom"]) == config.get("ville")), None)
    sous = sum(l["montant"] for l in lignes)
    if not (admin and config.get("sans_pose")):
        pose = round(sous * float(tarifs["pose_pct"]) / 100)
        lignes.append({"libelle": "Delivery, assembly and installation" if L == "en" else "Livraison, montage et pose", "quantite": 1,
                       "unite": "flat" if L == "en" else "forfait", "pu": pose, "montant": pose, "type": "pose"})
    if ville and ville["frais"]:
        lignes.append({"libelle": "%s — %s" % ("Travel" if L == "en" else "Déplacement", lg(ville["nom"], L)), "quantite": 1,
                       "unite": "flat" if L == "en" else "forfait", "pu": ville["frais"], "montant": ville["frais"], "type": "deplacement"})
    brut = sum(l["montant"] for l in lignes)
    remise_pct = max(0.0, min(50.0, nombre(config.get("remise")))) if admin else 0.0
    remise = round(brut * remise_pct / 100)
    ht = brut - remise; tva = round(ht * float(tarifs["tva"]) / 100); ttc = ht + tva
    marge = float(tarifs["marge"]) / 100
    return {"lignes": lignes, "brut": brut, "remise": remise, "remise_pct": remise_pct, "ht": ht, "tva": tva, "tva_pct": tarifs["tva"], "ttc": ttc,
            "min": round(ttc * (1 - marge), -2), "max": round(ttc * (1 + marge), -2), "acompte": round(ttc * float(tarifs["acompte"]) / 100),
            "acompte_pct": tarifs["acompte"], "devise": tarifs["devise"], "ville": lg(ville["nom"], L) if ville else "", "lang": L}

# ------------------------------------------------------------------ anti-abus
essais, verrou_essais = {}, threading.Lock()
def trop_d_essais(cle, ajouter=False, fenetre=600, maxi=8):
    now = time.time()
    with verrou_essais:
        l = [t for t in essais.get(cle, []) if now - t < fenetre]
        if ajouter: l.append(now)
        essais[cle] = l
        return len(l) >= maxi

# ------------------------------------------------------------------ serveur
class Requete(BaseHTTPRequestHandler):
    server_version = "Meublora"; sys_version = ""; protocol_version = "HTTP/1.1"

    def ip(self):
        if PROXY:
            f = self.headers.get("X-Forwarded-For", "")
            if f.strip(): return f.split(",")[-1].strip()
        return self.client_address[0]

    def log_message(self, fmt, *a):
        if "/media/" not in self.path and "/assets/" not in self.path:
            sys.stderr.write("%s  %s\n" % (time.strftime("%d/%m %H:%M:%S"), fmt % a))

    def temoin(self, nom):
        c = SimpleCookie(self.headers.get("Cookie", ""))
        return c[nom].value if nom in c else None

    def poser(self, nom, valeur, duree):
        sur = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        self.temoins.append(f"{nom}={valeur}; Path=/; HttpOnly; SameSite=Lax; Max-Age={duree}{sur}")

    def envoyer(self, code, corps=b"", type_="application/json", cache="no-store"):
        if isinstance(corps, (dict, list)): corps = json.dumps(corps, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", type_); self.send_header("Content-Length", str(len(corps)))
        self.send_header("Cache-Control", cache); self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin"); self.send_header("X-Frame-Options", "SAMEORIGIN")
        for t in self.temoins: self.send_header("Set-Cookie", t)
        self.end_headers()
        if self.command != "HEAD": self.wfile.write(corps)

    def fichier(self, chemin, cache):
        try:
            with open(chemin, "rb") as f: data = f.read()
        except OSError:
            raise Erreur(404, "Introuvable.")
        self.envoyer(200, data, TYPES.get(os.path.splitext(chemin)[1].lower(), "application/octet-stream"), cache)

    def corps(self, maxi):
        n = int(self.headers.get("Content-Length") or 0)
        if n > maxi: raise Erreur(413, "Fichier trop volumineux.")
        self.lu = True
        data, reste = b"", n
        while reste > 0:
            bloc = self.rfile.read(min(reste, 1 << 20))
            if not bloc: break
            data += bloc; reste -= len(bloc)
        return data

    def donnees(self):
        try: d = json.loads(self.corps(MAX_JSON) or b"{}")
        except ValueError: raise Erreur(400, "Requête illisible.")
        if not isinstance(d, dict): raise Erreur(400, "Requête illisible.")
        return d

    def params(self): return {k: v[0] for k, v in parse_qs(urlparse(self.path).query).items()}

    def admin(self):
        j = self.temoin("meublora_a")
        r = j and q1("SELECT a.id, a.nom FROM sessions s JOIN admins a ON a.id=s.admin_id WHERE s.jeton=? AND s.expire>?", j, int(time.time()))
        if not r: raise Erreur(401, "Session expirée. Reconnectez-vous.")
        return r

    def projet_client(self):
        j = self.temoin("meublora_c")
        return j and q1("SELECT p.* FROM acces a JOIN projets p ON p.id=a.projet_id WHERE a.jeton=? AND a.expire>?", j, int(time.time()))

    def traiter(self):
        self.temoins = []; self.lu = False
        chemin = urlparse(self.path).path
        if int(self.headers.get("Content-Length") or 0) > 0: self.close_connection = True
        try:
            if self.command not in ("GET", "HEAD") and self.headers.get("X-Meublora") != "1":
                raise Erreur(403, "Requête refusée.")
            for methode, motif, fn in ROUTES:
                if methode == self.command or (self.command == "HEAD" and methode == "GET"):
                    m = re.fullmatch(motif, chemin)
                    if m:
                        fn(self, *m.groups())
                        if self.lu: self.close_connection = False
                        return
            raise Erreur(404, "Introuvable.")
        except Erreur as e:
            self.close_connection = True
            self.envoyer(e.code, {"erreur": e.msg})
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as e:
            sys.stderr.write("ERREUR %s %s : %r\n" % (self.command, chemin, e))
            self.envoyer(500, {"erreur": "Erreur du serveur."})

    do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = traiter

# ------------------------------------------------------------------ pages et fichiers
def page(nom): return lambda r: r.fichier(os.path.join(WEB, nom), "no-cache")

def ressource(r, chemin):
    if ".." in chemin or not re.fullmatch(r"[\w./-]+", chemin): raise Erreur(404, "Introuvable.")
    r.fichier(os.path.join(WEB, "assets", chemin), "public, max-age=86400")

def media_public(r, nom):
    if not re.fullmatch(r"[\w.-]+", nom): raise Erreur(404, "Introuvable.")
    r.fichier(os.path.join(MEDIA, "realisations", nom), "public, max-age=31536000, immutable")

def peut_voir(r, projet):
    p = r.projet_client()
    if p and p["id"] == projet["id"]: return
    r.admin()

def media_projet(r, dossier, nom):
    if not re.fullmatch(r"[\w.-]+", nom): raise Erreur(404, "Introuvable.")
    p = q1("SELECT * FROM projets WHERE dossier=?", dossier)
    if not p: raise Erreur(404, "Introuvable.")
    try: peut_voir(r, p)
    except Erreur: raise Erreur(403, "Accès refusé.")
    r.fichier(os.path.join(MEDIA, dossier, nom), "private, max-age=31536000, immutable")

def ecrire_media(dossier, contenu, ext):
    if ext == ".jpg" and not contenu.startswith(b"\xff\xd8"): raise Erreur(400, "Image JPEG attendue.")
    if ext == ".pdf" and not contenu.startswith(b"%PDF"): raise Erreur(400, "Document PDF attendu.")
    d = os.path.join(MEDIA, dossier); os.makedirs(d, exist_ok=True)
    nom = secrets.token_hex(8) + ext
    with open(os.path.join(d, nom), "wb") as f: f.write(contenu)
    return nom

def retirer_media(dossier, nom):
    if nom and re.fullmatch(r"[\w.-]+", nom):
        try: os.remove(os.path.join(MEDIA, dossier, nom))
        except OSError: pass

# ------------------------------------------------------------------ public
def realisations_json(publiees=True):
    rows = q("SELECT * FROM realisations %s ORDER BY ordre, id DESC" % ("WHERE publie=1" if publiees else ""))
    return [dict(x, image=(x["image"] if x["image"].startswith("/") else "/media/realisations/" + x["image"]) if x["image"] else "") for x in rows]

def pub_site(r):
    r.envoyer(200, {"tarifs": reglage("tarifs", TARIFS_DEFAUT), "contact": reglage("contact", CONTACT_DEFAUT),
                    "realisations": realisations_json(), "phases": PHASES})

def pub_estimer(r):
    r.envoyer(200, calculer(r.donnees(), reglage("tarifs", TARIFS_DEFAUT)))

def pub_devis(r):
    ip = "d:" + r.ip()
    if trop_d_essais(ip, fenetre=3600, maxi=12): raise Erreur(429, "Trop de demandes. Réessayez plus tard ou appelez-nous.")
    d = r.donnees()
    nom = texte(d, "nom", 80, True, "votre nom"); tel = texte(d, "tel", 30, True, "votre téléphone")
    if len(re.sub(r"\D", "", tel)) < 8: raise Erreur(400, "Numéro de téléphone invalide.")
    config = d.get("config") if isinstance(d.get("config"), dict) else {}
    calc = calculer(config, reglage("tarifs", TARIFS_DEFAUT))
    trop_d_essais(ip, ajouter=True, fenetre=3600, maxi=12)
    numero = enregistrer_devis(nom, tel, texte(d, "email", 120), texte(d, "message", 2000), config, calc, "site", "nouveau")
    r.envoyer(200, dict(calc, numero=numero, date=time.strftime("%d/%m/%Y"), nom=nom, tel=tel))

def enregistrer_devis(nom, tel, email, message, config, calc, source, statut):
    with verrou:
        n = (q1("SELECT COUNT(*) n FROM devis")["n"] or 0) + 1
        numero = "MB-%s-%04d" % (time.strftime("%y%m"), n)
        while q1("SELECT 1 FROM devis WHERE numero=?", numero): n += 1; numero = "MB-%s-%04d" % (time.strftime("%y%m"), n)
        now = int(time.time())
        ex("INSERT INTO devis(numero,nom,tel,email,ville,message,config,calcul,total,statut,source,lang,cree,maj) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
           numero, nom, tel, email, calc["ville"], message, json.dumps(config, ensure_ascii=False),
           json.dumps(calc, ensure_ascii=False), calc["ttc"], statut, source, calc["lang"], now, now)
    return numero

# ------------------------------------------------------------------ espace client
def fiche_client(p, admin=False):
    dos = p["dossier"]; m = lambda f: "/media/%s/%s" % (dos, f)
    f = {"id": p["id"], "nom": p["nom"], "client": p["client"], "ville": p["ville"], "phase": p["phase"], "avancement": p["avancement"],
         "livraison": p["livraison"], "montant": p["montant"], "paye": p["paye"], "mot": p["mot"], "phases": PHASES,
         "couverture": m(p["couverture"]) if p["couverture"] else "",
         "journal": [dict(id=j["id"], date=j["date"], titre=j["titre"], texte=j["texte"], phase=j["phase"],
                          photos=[m(x) for x in json.loads(j["photos"] or "[]")]) for j in q("SELECT * FROM journal WHERE projet_id=? ORDER BY date DESC, id DESC", p["id"])],
         "panoramas": [dict(id=x["id"], titre=x["titre"], date=x["date"], url=m(x["fichier"])) for x in q("SELECT * FROM panoramas WHERE projet_id=? ORDER BY ordre, date, id", p["id"])],
         "documents": [dict(id=x["id"], titre=x["titre"], taille=x["taille"], cree=x["cree"], url=m(x["fichier"])) for x in q("SELECT * FROM documents WHERE projet_id=? ORDER BY cree DESC", p["id"])],
         "messages": [dict(x) for x in q("SELECT id, auteur, texte, cree, lu FROM messages WHERE projet_id=? ORDER BY cree", p["id"])],
         "contact": reglage("contact", CONTACT_DEFAUT), "devise": reglage("tarifs", TARIFS_DEFAUT)["devise"]}
    if admin:
        f.update(code=joli(p["code"]), tel=p["tel"], vu=p["vu"], devis_id=p["devis_id"], couverture_fichier=p["couverture"],
                 journal_brut={j["id"]: json.loads(j["photos"] or "[]") for j in q("SELECT id, photos FROM journal WHERE projet_id=?", p["id"])})
    return f

def c_entrer(r):
    ip = r.ip()
    if trop_d_essais(ip): raise Erreur(429, "Trop d’essais. Patientez dix minutes avant de réessayer.")
    code = propre(r.donnees().get("code", ""))
    p = q1("SELECT * FROM projets WHERE code=?", code) if len(code) >= 8 else None
    if not p:
        trop_d_essais(ip, ajouter=True)
        raise Erreur(404, "Ce code ne correspond à aucun projet. Vérifiez la saisie ou contactez votre conseiller Meublora.")
    j = secrets.token_urlsafe(32)
    ex("DELETE FROM acces WHERE expire<?", int(time.time()))
    ex("INSERT INTO acces VALUES(?,?,?)", j, p["id"], int(time.time()) + DUREE_CLIENT)
    r.poser("meublora_c", j, DUREE_CLIENT); ex("UPDATE projets SET vu=? WHERE id=?", int(time.time()), p["id"])
    r.envoyer(200, fiche_client(p))

def c_projet(r):
    p = r.projet_client()
    if not p: raise Erreur(401, "Code requis.")
    ex("UPDATE projets SET vu=? WHERE id=?", int(time.time()), p["id"])
    ex("UPDATE messages SET lu=1 WHERE projet_id=? AND auteur='equipe'", p["id"])
    r.envoyer(200, fiche_client(p))

def c_message(r):
    p = r.projet_client()
    if not p: raise Erreur(401, "Code requis.")
    if trop_d_essais("m:%d" % p["id"], ajouter=True, fenetre=3600, maxi=40): raise Erreur(429, "Trop de messages. Réessayez plus tard.")
    t = texte(r.donnees(), "texte", 2000, True, "votre message")
    ex("INSERT INTO messages(projet_id,auteur,texte,cree) VALUES(?,?,?,?)", p["id"], "client", t, int(time.time()))
    r.envoyer(200, fiche_client(p)["messages"])

def c_sortir(r):
    j = r.temoin("meublora_c")
    if j: ex("DELETE FROM acces WHERE jeton=?", j)
    r.poser("meublora_c", "", 0); r.envoyer(200, {})

# ------------------------------------------------------------------ administration : comptes
def verifier_identifiants(d):
    nom, mdp = str(d.get("nom", "")).strip(), str(d.get("mdp", ""))
    if not 2 <= len(nom) <= 60: raise Erreur(400, "Indiquez un nom (2 caractères au moins).")
    if len(mdp) < 8: raise Erreur(400, "Le mot de passe doit compter au moins 8 caractères.")
    return nom, mdp

def ouvrir_session(r, admin_id):
    j = secrets.token_urlsafe(32)
    ex("DELETE FROM sessions WHERE expire<?", int(time.time()))
    ex("INSERT INTO sessions VALUES(?,?,?)", j, admin_id, int(time.time()) + DUREE_ADMIN)
    r.poser("meublora_a", j, DUREE_ADMIN)

def a_etat(r):
    try: a = r.admin(); moi = {"id": a["id"], "nom": a["nom"]}
    except Erreur: moi = None
    r.envoyer(200, {"configure": bool(q1("SELECT 1 FROM admins")), "admin": moi})

def a_premier(r):
    with verrou:
        if q1("SELECT 1 FROM admins"): raise Erreur(403, "L’administration est déjà configurée.")
        nom, mdp = verifier_identifiants(r.donnees())
        ouvrir_session(r, creer_admin(nom, mdp))
    r.envoyer(200, {})

def a_connexion(r):
    ip = "a:" + r.ip()
    if trop_d_essais(ip): raise Erreur(429, "Trop d’essais. Patientez dix minutes avant de réessayer.")
    d = r.donnees()
    a = q1("SELECT * FROM admins WHERE nom=? COLLATE NOCASE", str(d.get("nom", "")).strip())
    if not a or not hmac.compare_digest(hacher(str(d.get("mdp", "")), a["sel"]), a["hash"]):
        trop_d_essais(ip, ajouter=True)
        raise Erreur(401, "Nom ou mot de passe incorrect.")
    ouvrir_session(r, a["id"]); r.envoyer(200, {})

def a_deconnexion(r):
    j = r.temoin("meublora_a")
    if j: ex("DELETE FROM sessions WHERE jeton=?", j)
    r.poser("meublora_a", "", 0); r.envoyer(200, {})

def a_equipe(r): r.admin(); r.envoyer(200, [dict(x) for x in q("SELECT id, nom, cree FROM admins ORDER BY nom")])
def a_equipe_ajouter(r):
    r.admin(); nom, mdp = verifier_identifiants(r.donnees())
    if q1("SELECT 1 FROM admins WHERE nom=? COLLATE NOCASE", nom): raise Erreur(400, "Ce nom existe déjà.")
    creer_admin(nom, mdp); a_equipe(r)
def a_equipe_retirer(r, i):
    a = r.admin()
    if int(i) == a["id"]: raise Erreur(400, "Vous ne pouvez pas retirer votre propre compte.")
    ex("DELETE FROM admins WHERE id=?", int(i)); a_equipe(r)

# ------------------------------------------------------------------ administration : tableau de bord
def a_tableau(r):
    r.admin(); now = int(time.time()); mois = now - 30 * 86400
    dv = q("SELECT statut, COUNT(*) n, COALESCE(SUM(total),0) t FROM devis GROUP BY statut")
    par = {x["statut"]: {"n": x["n"], "t": x["t"]} for x in dv}
    serie = []
    for k in range(11, -1, -1):
        debut = time.mktime(time.strptime(time.strftime("%Y-%m-01", time.localtime(now - k * 30.4 * 86400)), "%Y-%m-%d"))
        fin = time.mktime(time.strptime(time.strftime("%Y-%m-01", time.localtime(debut + 32 * 86400)), "%Y-%m-%d"))
        x = q1("SELECT COUNT(*) n, COALESCE(SUM(total),0) t FROM devis WHERE cree>=? AND cree<?", int(debut), int(fin))
        serie.append({"mois": time.strftime("%m/%y", time.localtime(debut)), "n": x["n"], "t": x["t"]})
    r.envoyer(200, {
        "devis_mois": q1("SELECT COUNT(*) n FROM devis WHERE cree>=?", mois)["n"],
        "devis_nouveaux": par.get("nouveau", {}).get("n", 0),
        "pipeline": sum(v["t"] for k, v in par.items() if k in ("nouveau", "contacte", "rdv")),
        "signe": par.get("signe", {}).get("t", 0), "signes": par.get("signe", {}).get("n", 0),
        "total_devis": sum(v["n"] for v in par.values()),
        "projets_actifs": q1("SELECT COUNT(*) n FROM projets WHERE phase < ?", len(PHASES) - 1)["n"],
        "projets": q1("SELECT COUNT(*) n FROM projets")["n"],
        "encaisse": q1("SELECT COALESCE(SUM(paye),0) t FROM projets")["t"],
        "reste": q1("SELECT COALESCE(SUM(montant-paye),0) t FROM projets")["t"],
        "messages_non_lus": q1("SELECT COUNT(*) n FROM messages WHERE auteur='client' AND lu=0")["n"],
        "par_statut": par, "serie": serie,
        "derniers_devis": [devis_json(x) for x in q("SELECT * FROM devis ORDER BY cree DESC LIMIT 6")],
        "chantiers": [dict(id=p["id"], nom=p["nom"], client=p["client"], phase=p["phase"], avancement=p["avancement"], livraison=p["livraison"])
                      for p in q("SELECT * FROM projets WHERE phase < ? ORDER BY livraison='' , livraison LIMIT 8", len(PHASES) - 1)],
        "phases": PHASES, "devise": reglage("tarifs", TARIFS_DEFAUT)["devise"]})

# ------------------------------------------------------------------ administration : devis
def devis_json(x):
    d = dict(x); d["config"] = json.loads(x["config"] or "{}"); d["calcul"] = json.loads(x["calcul"] or "{}"); return d
def devis_ou_404(i):
    x = q1("SELECT * FROM devis WHERE id=?", int(i))
    if not x: raise Erreur(404, "Devis introuvable.")
    return x
def a_devis(r): r.admin(); r.envoyer(200, [devis_json(x) for x in q("SELECT * FROM devis ORDER BY cree DESC")])
def a_devis_modifier(r, i):
    r.admin(); x = devis_ou_404(i); d = r.donnees()
    statut = d.get("statut", x["statut"])
    if statut not in STATUTS_DEVIS: raise Erreur(400, "Statut inconnu.")
    ex("UPDATE devis SET statut=?, note=?, maj=? WHERE id=?", statut, str(d.get("note", x["note"]))[:4000], int(time.time()), x["id"])
    r.envoyer(200, devis_json(devis_ou_404(i)))
def a_estimer(r): r.admin(); r.envoyer(200, calculer(r.donnees(), reglage("tarifs", TARIFS_DEFAUT), admin=True))
def champs_devis_admin(d):
    nom = texte(d, "nom", 80, True, "le nom du client")
    config = d.get("config") if isinstance(d.get("config"), dict) else {}
    config = dict(config, adresse=texte(config, "adresse", 200), validite=int(max(1, min(365, nombre(config.get("validite"), 30)))),
                  conditions=texte(config, "conditions", 3000), objet=texte(config, "objet", 200))
    return nom, texte(d, "tel", 30), texte(d, "email", 120), texte(d, "message", 2000), config
def a_devis_creer(r):
    r.admin(); nom, tel, email, msg, config = champs_devis_admin(r.donnees())
    calc = calculer(config, reglage("tarifs", TARIFS_DEFAUT), admin=True)
    numero = enregistrer_devis(nom, tel, email, msg, config, calc, "admin", "contacte")
    r.envoyer(200, devis_json(q1("SELECT * FROM devis WHERE numero=?", numero)))
def a_devis_refaire(r, i):
    r.admin(); x = devis_ou_404(i); nom, tel, email, msg, config = champs_devis_admin(r.donnees())
    calc = calculer(config, reglage("tarifs", TARIFS_DEFAUT), admin=True)
    ex("UPDATE devis SET nom=?, tel=?, email=?, message=?, config=?, calcul=?, total=?, ville=?, lang=?, source='admin', maj=? WHERE id=?", nom, tel, email, msg,
       json.dumps(config, ensure_ascii=False), json.dumps(calc, ensure_ascii=False), calc["ttc"], calc["ville"], calc["lang"], int(time.time()), x["id"])
    r.envoyer(200, devis_json(devis_ou_404(i)))
def a_devis_supprimer(r, i): r.admin(); ex("DELETE FROM devis WHERE id=?", int(i)); r.envoyer(200, {})
def a_devis_projet(r, i):
    r.admin(); x = devis_ou_404(i)
    if x["projet_id"] and q1("SELECT 1 FROM projets WHERE id=?", x["projet_id"]): raise Erreur(400, "Un projet existe déjà pour ce devis.")
    cfg = json.loads(x["config"] or "{}"); tarifs = reglage("tarifs", TARIFS_DEFAUT); types = {t["id"]: t["nom"] for t in tarifs["types"]}
    nom = " + ".join(lg(types.get(p.get("type"), "")) for p in cfg.get("pieces", []) if p.get("type") in types)[:80] or "Projet sur mesure"
    pid = creer_projet({"nom": nom, "client": x["nom"], "tel": x["tel"], "ville": x["ville"], "montant": x["total"]}, devis_id=x["id"])
    ex("UPDATE devis SET statut='signe', projet_id=?, maj=? WHERE id=?", pid, int(time.time()), x["id"])
    r.envoyer(200, {"projet_id": pid})

# ------------------------------------------------------------------ administration : projets
def projet_ou_404(i):
    p = q1("SELECT * FROM projets WHERE id=?", int(i))
    if not p: raise Erreur(404, "Projet introuvable.")
    return p
def creer_projet(d, devis_id=None):
    now = int(time.time())
    return ex("INSERT INTO projets(nom,client,tel,ville,code,dossier,montant,livraison,devis_id,cree) VALUES(?,?,?,?,?,?,?,?,?,?)",
              texte(d, "nom", 80, True, "le nom du projet"), texte(d, "client", 80), texte(d, "tel", 30), texte(d, "ville", 60),
              nouveau_code(), secrets.token_hex(12), nombre(d.get("montant")), date_valide(d.get("livraison"), vide=True), devis_id, now)
def a_projets(r):
    r.admin()
    r.envoyer(200, [dict(id=p["id"], nom=p["nom"], client=p["client"], ville=p["ville"], phase=p["phase"], avancement=p["avancement"],
                         livraison=p["livraison"], montant=p["montant"], paye=p["paye"], vu=p["vu"], code=joli(p["code"]),
                         couverture=("/media/%s/%s" % (p["dossier"], p["couverture"])) if p["couverture"] else "",
                         non_lus=q1("SELECT COUNT(*) n FROM messages WHERE projet_id=? AND auteur='client' AND lu=0", p["id"])["n"])
                    for p in q("SELECT * FROM projets ORDER BY cree DESC")])
def a_projet_creer(r): r.admin(); pid = creer_projet(r.donnees()); r.envoyer(200, fiche_client(projet_ou_404(pid), True))
def a_projet(r, i):
    r.admin(); p = projet_ou_404(i)
    ex("UPDATE messages SET lu=1 WHERE projet_id=? AND auteur='client'", p["id"])
    r.envoyer(200, fiche_client(p, True))
def a_projet_modifier(r, i):
    r.admin(); p = projet_ou_404(i); d = r.donnees(); v = dict(p)
    for k, n in (("nom", 80), ("client", 80), ("tel", 30), ("ville", 60), ("mot", 1500)):
        if k in d: v[k] = texte(d, k, n)
    if not v["nom"]: raise Erreur(400, "Indiquez le nom du projet.")
    if "phase" in d: v["phase"] = max(0, min(len(PHASES) - 1, int(nombre(d["phase"]))))
    if "avancement" in d: v["avancement"] = max(0, min(100, int(nombre(d["avancement"]))))
    for k in ("montant", "paye"):
        if k in d: v[k] = max(0.0, nombre(d[k]))
    if "livraison" in d: v["livraison"] = date_valide(d["livraison"], vide=True)
    ex("UPDATE projets SET nom=?,client=?,tel=?,ville=?,mot=?,phase=?,avancement=?,montant=?,paye=?,livraison=? WHERE id=?",
       v["nom"], v["client"], v["tel"], v["ville"], v["mot"], v["phase"], v["avancement"], v["montant"], v["paye"], v["livraison"], p["id"])
    r.envoyer(200, fiche_client(projet_ou_404(i), True))
def a_projet_supprimer(r, i):
    r.admin(); p = projet_ou_404(i); ex("DELETE FROM projets WHERE id=?", p["id"])
    shutil.rmtree(os.path.join(MEDIA, p["dossier"]), ignore_errors=True); r.envoyer(200, {})
def a_projet_code(r, i):
    r.admin(); p = projet_ou_404(i)
    ex("UPDATE projets SET code=? WHERE id=?", nouveau_code(), p["id"]); ex("DELETE FROM acces WHERE projet_id=?", p["id"])
    r.envoyer(200, fiche_client(projet_ou_404(i), True))
def a_projet_couverture(r, i):
    r.admin(); p = projet_ou_404(i); nom = ecrire_media(p["dossier"], r.corps(MAX_IMAGE), ".jpg")
    retirer_media(p["dossier"], p["couverture"]); ex("UPDATE projets SET couverture=? WHERE id=?", nom, p["id"])
    r.envoyer(200, fiche_client(projet_ou_404(i), True))

def a_journal_creer(r, i):
    r.admin(); p = projet_ou_404(i); d = r.donnees()
    ex("INSERT INTO journal(projet_id,date,titre,texte,phase,cree) VALUES(?,?,?,?,?,?)", p["id"], date_valide(d.get("date")),
       texte(d, "titre", 120, True, "un titre"), texte(d, "texte", 4000), int(nombre(d.get("phase"), p["phase"])), int(time.time()))
    r.envoyer(200, fiche_client(p, True))
def journal_ou_404(i):
    j = q1("SELECT j.*, p.dossier FROM journal j JOIN projets p ON p.id=j.projet_id WHERE j.id=?", int(i))
    if not j: raise Erreur(404, "Entrée introuvable.")
    return j
def a_journal_modifier(r, i):
    r.admin(); j = journal_ou_404(i); d = r.donnees()
    ex("UPDATE journal SET date=?, titre=?, texte=?, phase=? WHERE id=?", date_valide(d.get("date", j["date"])),
       texte(d, "titre", 120, True, "un titre") if "titre" in d else j["titre"], texte(d, "texte", 4000) if "texte" in d else j["texte"],
       int(nombre(d.get("phase"), j["phase"])), j["id"])
    r.envoyer(200, fiche_client(projet_ou_404(j["projet_id"]), True))
def a_journal_supprimer(r, i):
    r.admin(); j = journal_ou_404(i)
    for f in json.loads(j["photos"] or "[]"): retirer_media(j["dossier"], f)
    ex("DELETE FROM journal WHERE id=?", j["id"]); r.envoyer(200, fiche_client(projet_ou_404(j["projet_id"]), True))
def a_journal_photo(r, i):
    r.admin(); j = journal_ou_404(i); photos = json.loads(j["photos"] or "[]")
    if len(photos) >= 24: raise Erreur(400, "24 photos au maximum par entrée.")
    photos.append(ecrire_media(j["dossier"], r.corps(MAX_IMAGE), ".jpg"))
    ex("UPDATE journal SET photos=? WHERE id=?", json.dumps(photos), j["id"]); r.envoyer(200, fiche_client(projet_ou_404(j["projet_id"]), True))
def a_journal_photo_retirer(r, i, nom):
    r.admin(); j = journal_ou_404(i); photos = json.loads(j["photos"] or "[]")
    if nom in photos: photos.remove(nom); retirer_media(j["dossier"], nom)
    ex("UPDATE journal SET photos=? WHERE id=?", json.dumps(photos), j["id"]); r.envoyer(200, fiche_client(projet_ou_404(j["projet_id"]), True))

def a_pano_creer(r, i):
    r.admin(); p = projet_ou_404(i); pr = r.params()
    nom = ecrire_media(p["dossier"], r.corps(MAX_PANO), ".jpg")
    ordre = (q1("SELECT MAX(ordre) m FROM panoramas WHERE projet_id=?", p["id"])["m"] or 0) + 1
    ex("INSERT INTO panoramas(projet_id,titre,date,fichier,ordre,cree) VALUES(?,?,?,?,?,?)", p["id"], (pr.get("titre") or "Vue 360°")[:80],
       date_valide(pr.get("date") or time.strftime("%Y-%m-%d")), nom, ordre, int(time.time()))
    r.envoyer(200, fiche_client(p, True))
def pano_ou_404(i):
    x = q1("SELECT x.*, p.dossier FROM panoramas x JOIN projets p ON p.id=x.projet_id WHERE x.id=?", int(i))
    if not x: raise Erreur(404, "Vue introuvable.")
    return x
def a_pano_modifier(r, i):
    r.admin(); x = pano_ou_404(i); d = r.donnees()
    ex("UPDATE panoramas SET titre=?, date=? WHERE id=?", texte(d, "titre", 80) or x["titre"], date_valide(d.get("date", x["date"])), x["id"])
    r.envoyer(200, fiche_client(projet_ou_404(x["projet_id"]), True))
def a_pano_supprimer(r, i):
    r.admin(); x = pano_ou_404(i); retirer_media(x["dossier"], x["fichier"]); ex("DELETE FROM panoramas WHERE id=?", x["id"])
    r.envoyer(200, fiche_client(projet_ou_404(x["projet_id"]), True))

def a_doc_creer(r, i):
    r.admin(); p = projet_ou_404(i); pr = r.params(); data = r.corps(MAX_PDF)
    nom = ecrire_media(p["dossier"], data, ".pdf")
    ex("INSERT INTO documents(projet_id,titre,fichier,taille,cree) VALUES(?,?,?,?,?)", p["id"], (pr.get("titre") or "Document")[:120], nom, len(data), int(time.time()))
    r.envoyer(200, fiche_client(p, True))
def a_doc_supprimer(r, i):
    r.admin(); x = q1("SELECT d.*, p.dossier FROM documents d JOIN projets p ON p.id=d.projet_id WHERE d.id=?", int(i))
    if not x: raise Erreur(404, "Document introuvable.")
    retirer_media(x["dossier"], x["fichier"]); ex("DELETE FROM documents WHERE id=?", x["id"])
    r.envoyer(200, fiche_client(projet_ou_404(x["projet_id"]), True))

def a_message(r, i):
    r.admin(); p = projet_ou_404(i)
    ex("INSERT INTO messages(projet_id,auteur,texte,cree) VALUES(?,?,?,?)", p["id"], "equipe", texte(r.donnees(), "texte", 2000, True, "un message"), int(time.time()))
    r.envoyer(200, fiche_client(p, True))

# ------------------------------------------------------------------ administration : realisations, reglages
def a_realisations(r): r.admin(); r.envoyer(200, realisations_json(False))
def champs_real(d):
    return (texte(d, "titre", 120, True, "un titre"), texte(d, "categorie", 40) or "Cuisine", texte(d, "ville", 60), texte(d, "annee", 10),
            texte(d, "description", 1500), 1 if d.get("publie", True) else 0)
def a_real_creer(r):
    r.admin(); c = champs_real(r.donnees()); o = (q1("SELECT MAX(ordre) m FROM realisations")["m"] or 0) + 1
    ex("INSERT INTO realisations(titre,categorie,ville,annee,description,publie,ordre,cree) VALUES(?,?,?,?,?,?,?,?)", *c, o, int(time.time()))
    a_realisations(r)
def a_real_modifier(r, i):
    r.admin(); d = r.donnees()
    if "ordre" in d and len(d) == 1: ex("UPDATE realisations SET ordre=? WHERE id=?", int(nombre(d["ordre"])), int(i)); return a_realisations(r)
    ex("UPDATE realisations SET titre=?,categorie=?,ville=?,annee=?,description=?,publie=? WHERE id=?", *champs_real(d), int(i)); a_realisations(r)
def a_real_supprimer(r, i):
    r.admin(); x = q1("SELECT * FROM realisations WHERE id=?", int(i))
    if x and not x["image"].startswith("/"): retirer_media("realisations", x["image"])
    ex("DELETE FROM realisations WHERE id=?", int(i)); a_realisations(r)
def a_real_image(r, i):
    r.admin(); x = q1("SELECT * FROM realisations WHERE id=?", int(i))
    if not x: raise Erreur(404, "Réalisation introuvable.")
    nom = ecrire_media("realisations", r.corps(MAX_IMAGE), ".jpg")
    if x["image"] and not x["image"].startswith("/"): retirer_media("realisations", x["image"])
    ex("UPDATE realisations SET image=? WHERE id=?", nom, x["id"]); a_realisations(r)

def a_reglages(r):
    r.admin(); r.envoyer(200, {"tarifs": reglage("tarifs", TARIFS_DEFAUT), "contact": reglage("contact", CONTACT_DEFAUT), "defaut": TARIFS_DEFAUT})
def a_reglages_poser(r):
    r.admin(); d = r.donnees()
    if "contact" in d:
        c = d["contact"] if isinstance(d["contact"], dict) else {}
        poser_reglage("contact", {k: str(c.get(k, ""))[:200] for k in CONTACT_DEFAUT})
    if "tarifs" in d:
        t = d["tarifs"]
        try:
            assert isinstance(t, dict) and t["types"] and t["gammes"]
            for k in ("tva", "marge", "pose_pct", "acompte"): t[k] = float(t[k])
            for x in t["types"]:
                assert x["id"] and x["nom"]
                for k in ("min", "max", "pas", "defaut"): x[k] = float(x[k])
                x["prix"] = {g["id"]: float(x["prix"].get(g["id"], 0)) for g in t["gammes"]}
            for o in t["options"]:
                assert o["mode"] in ("forfait", "unite", "pct"); o["prix"] = float(o["prix"]); o["pour"] = list(o.get("pour") or [])
            for v in t["villes"]: v["frais"] = float(v["frais"])
            calculer({"pieces": [{"type": t["types"][0]["id"], "gamme": t["gammes"][0]["id"], "quantite": t["types"][0]["defaut"]}]}, t)
        except (AssertionError, KeyError, TypeError, ValueError, IndexError, Erreur):
            raise Erreur(400, "Grille de tarifs incomplète ou invalide.")
        poser_reglage("tarifs", t)
    a_reglages(r)

ROUTES = [
    ("GET", r"/", page("index.html")), ("GET", r"/espace/?", page("espace.html")), ("GET", r"/admin/?", page("admin.html")),
    ("GET", r"/assets/(.+)", ressource), ("GET", r"/media/realisations/([^/]+)", media_public),
    ("GET", r"/media/([0-9a-f]{24})/([^/]+)", media_projet),
    ("GET", r"/api/site", pub_site), ("POST", r"/api/estimer", pub_estimer), ("POST", r"/api/devis", pub_devis),
    ("POST", r"/api/espace/entrer", c_entrer), ("GET", r"/api/espace/projet", c_projet),
    ("POST", r"/api/espace/message", c_message), ("POST", r"/api/espace/sortir", c_sortir),
    ("GET", r"/api/admin/etat", a_etat), ("POST", r"/api/admin/premier", a_premier),
    ("POST", r"/api/admin/connexion", a_connexion), ("POST", r"/api/admin/deconnexion", a_deconnexion),
    ("GET", r"/api/admin/equipe", a_equipe), ("POST", r"/api/admin/equipe", a_equipe_ajouter), ("DELETE", r"/api/admin/equipe/(\d+)", a_equipe_retirer),
    ("GET", r"/api/admin/tableau", a_tableau),
    ("GET", r"/api/admin/devis", a_devis), ("PATCH", r"/api/admin/devis/(\d+)", a_devis_modifier),
    ("DELETE", r"/api/admin/devis/(\d+)", a_devis_supprimer),
    ("POST", r"/api/admin/estimer", a_estimer), ("POST", r"/api/admin/devis", a_devis_creer), ("PUT", r"/api/admin/devis/(\d+)", a_devis_refaire), ("POST", r"/api/admin/devis/(\d+)/projet", a_devis_projet),
    ("GET", r"/api/admin/projets", a_projets), ("POST", r"/api/admin/projets", a_projet_creer),
    ("GET", r"/api/admin/projets/(\d+)", a_projet), ("PATCH", r"/api/admin/projets/(\d+)", a_projet_modifier),
    ("DELETE", r"/api/admin/projets/(\d+)", a_projet_supprimer), ("POST", r"/api/admin/projets/(\d+)/code", a_projet_code),
    ("POST", r"/api/admin/projets/(\d+)/couverture", a_projet_couverture),
    ("POST", r"/api/admin/projets/(\d+)/journal", a_journal_creer), ("PATCH", r"/api/admin/journal/(\d+)", a_journal_modifier),
    ("DELETE", r"/api/admin/journal/(\d+)", a_journal_supprimer), ("POST", r"/api/admin/journal/(\d+)/photo", a_journal_photo),
    ("DELETE", r"/api/admin/journal/(\d+)/photo/([\w.-]+)", a_journal_photo_retirer),
    ("POST", r"/api/admin/projets/(\d+)/panoramas", a_pano_creer), ("PATCH", r"/api/admin/panoramas/(\d+)", a_pano_modifier),
    ("DELETE", r"/api/admin/panoramas/(\d+)", a_pano_supprimer),
    ("POST", r"/api/admin/projets/(\d+)/documents", a_doc_creer), ("DELETE", r"/api/admin/documents/(\d+)", a_doc_supprimer),
    ("POST", r"/api/admin/projets/(\d+)/messages", a_message),
    ("GET", r"/api/admin/realisations", a_realisations), ("POST", r"/api/admin/realisations", a_real_creer),
    ("PATCH", r"/api/admin/realisations/(\d+)", a_real_modifier), ("DELETE", r"/api/admin/realisations/(\d+)", a_real_supprimer),
    ("POST", r"/api/admin/realisations/(\d+)/image", a_real_image),
    ("GET", r"/api/admin/reglages", a_reglages), ("PUT", r"/api/admin/reglages", a_reglages_poser),
]

# ------------------------------------------------------------------ contenu de depart
TRAD_EXEMPLES = {"Cuisine îlot chêne & blanc": "Oak & white island kitchen", "Séjour lumineux": "Bright living room", "Suite parentale": "Master suite",
    "Salle à manger émeraude": "Emerald dining room", "Cuisine graphite": "Graphite kitchen", "Bibliothèque & rangements": "Bookcase & storage",
    "Living bois & béton": "Wood & concrete living room", "Meuble TV sur mesure": "Custom TV unit", "Cuisine verrière": "Kitchen with glass partition",
    "Salon miroirs": "Living room with mirrors", "Cuisine": "Kitchen", "Salon": "Living room", "Chambre": "Bedroom", "Dressing": "Wardrobe",
    "Aménagement": "Fit-out",
    "Îlot central, façades laquées mates, plan quartz.": "Central island, matte lacquered fronts, quartz worktop.",
    "Aménagement complet du séjour, meubles bas sur mesure.": "Full living room fit-out, custom low units.",
    "Tête de lit capitonnée, chevets suspendus, dressing intégré.": "Upholstered headboard, floating bedside tables, built-in wardrobe.",
    "Table en chêne massif et buffet laqué.": "Solid oak table and lacquered sideboard.",
    "Façades sans poignée, éclairage LED intégré.": "Handleless fronts, built-in LED lighting.",
    "Niches ouvertes et portes en placage noyer.": "Open niches and walnut veneer doors.",
    "Habillage mural bois, meuble TV suspendu.": "Wood wall cladding, floating TV unit.",
    "Meuble TV et bibliothèque d'un seul tenant.": "TV unit and bookcase in one piece.",
    "Crédence en zellige, robinetterie laiton.": "Zellige splashback, brass taps.",
    "Ambiance douce, miroirs en rotin, mobilier courbe.": "Soft mood, rattan mirrors, curved furniture."}

def amorcer():
    """Realisations d'exemple (photos a remplacer par les votres dans l'administration)."""
    for x in q("SELECT id, titre, categorie, description FROM realisations"):      # exemples deja en base : ajouter l'anglais
        v = [x[k] + " | " + TRAD_EXEMPLES[x[k]] if x[k] in TRAD_EXEMPLES else x[k] for k in ("titre", "categorie", "description")]
        if v != [x["titre"], x["categorie"], x["description"]]: ex("UPDATE realisations SET titre=?, categorie=?, description=? WHERE id=?", *v, x["id"])
    if q1("SELECT 1 FROM realisations"): return
    ex_ = [("Cuisine îlot chêne & blanc", "Cuisine", "Casablanca", "cuisine-ilot.jpg", "Îlot central, façades laquées mates, plan quartz."),
           ("Séjour lumineux", "Salon", "Rabat", "salon-lumineux.jpg", "Aménagement complet du séjour, meubles bas sur mesure."),
           ("Suite parentale", "Chambre", "Marrakech", "chambre.jpg", "Tête de lit capitonnée, chevets suspendus, dressing intégré."),
           ("Salle à manger émeraude", "Salon", "Casablanca", "salle-a-manger.jpg", "Table en chêne massif et buffet laqué."),
           ("Cuisine graphite", "Cuisine", "Tanger", "cuisine-sombre.jpg", "Façades sans poignée, éclairage LED intégré."),
           ("Bibliothèque & rangements", "Dressing", "Rabat", "rangement.jpg", "Niches ouvertes et portes en placage noyer."),
           ("Living bois & béton", "Aménagement", "Casablanca", "salon-bois.jpg", "Habillage mural bois, meuble TV suspendu."),
           ("Meuble TV sur mesure", "Salon", "Mohammedia", "meuble-tv.jpg", "Meuble TV et bibliothèque d'un seul tenant."),
           ("Cuisine verrière", "Cuisine", "Agadir", "cuisine-detail.jpg", "Crédence en zellige, robinetterie laiton."),
           ("Salon miroirs", "Aménagement", "Marrakech", "salon-miroirs.jpg", "Ambiance douce, miroirs en rotin, mobilier courbe.")]
    for k, (t, c, v, img, desc) in enumerate(ex_):
        ex("INSERT INTO realisations(titre,categorie,ville,annee,description,image,ordre,publie,cree) VALUES(?,?,?,?,?,?,?,1,?)",
           t + " | " + TRAD_EXEMPLES.get(t, t), c + " | " + TRAD_EXEMPLES.get(c, c), v, "2026", desc + " | " + TRAD_EXEMPLES.get(desc, desc), "/assets/photos/" + img, k, int(time.time()))

def demo():
    """Projet de demonstration : code MEUB-LORA-DEMO."""
    if q1("SELECT 1 FROM projets WHERE code='MEUBLORADEMO'"): print("Le projet de démonstration existe déjà (code MEUB-LORA-DEMO)."); return
    now = int(time.time()); dos = secrets.token_hex(12); os.makedirs(os.path.join(MEDIA, dos), exist_ok=True)
    pid = ex("INSERT INTO projets(nom,client,tel,ville,code,dossier,phase,avancement,livraison,montant,paye,mot,cree) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
             "Appartement Anfa — cuisine & dressing", "Client démo", "", "Casablanca", "MEUBLORADEMO", dos, 4, 72,
             time.strftime("%Y-%m-%d", time.localtime(now + 18 * 86400)), 186000, 111600,
             "Bonjour, les façades de la cuisine sortent de l'atelier cette semaine. La pose est prévue dans la foulée — nous vous confirmons le créneau par téléphone.", now)
    src = os.path.join(ICI, "outils", "demo")
    for k, (fic, titre, jours) in enumerate([("360-chantier.jpg", "Séjour — avant travaux", 40), ("360-pose.jpg", "Chambre — après pose", 2)]):
        if os.path.exists(os.path.join(src, fic)):
            nom = secrets.token_hex(8) + ".jpg"; shutil.copyfile(os.path.join(src, fic), os.path.join(MEDIA, dos, nom))
            ex("INSERT INTO panoramas(projet_id,titre,date,fichier,ordre,cree) VALUES(?,?,?,?,?,?)", pid, titre,
               time.strftime("%Y-%m-%d", time.localtime(now - jours * 86400)), nom, k, now)
    photos = os.path.join(WEB, "assets", "photos")
    for jours, titre, txt, ph, imgs in [
        (44, "Prise de mesures", "Relevé complet de la cuisine et de la chambre parentale, contraintes électriques et plomberie notées.", 0, []),
        (36, "Plans 3D envoyés", "Deux variantes de cuisine (îlot / péninsule) et le dressing en façades noyer.", 1, ["cuisine-ilot.jpg"]),
        (30, "Projet validé", "Variante îlot retenue, façades vert sauge, plan quartz blanc. Acompte reçu.", 2, []),
        (21, "Lancement en atelier", "Découpe numérique des caissons et placage des façades.", 3, ["rangement.jpg"]),
        (6, "Laquage des façades", "Trois couches de laque mate, ponçage entre chaque passe.", 4, ["cuisine-detail.jpg", "cuisine-sombre.jpg"])]:
        cop = []
        for img in imgs:
            if os.path.exists(os.path.join(photos, img)):
                n = secrets.token_hex(8) + ".jpg"; shutil.copyfile(os.path.join(photos, img), os.path.join(MEDIA, dos, n)); cop.append(n)
        ex("INSERT INTO journal(projet_id,date,titre,texte,phase,photos,cree) VALUES(?,?,?,?,?,?,?)", pid,
           time.strftime("%Y-%m-%d", time.localtime(now - jours * 86400)), titre, txt, ph, json.dumps(cop), now)
    ex("INSERT INTO messages(projet_id,auteur,texte,cree,lu) VALUES(?,?,?,?,1)", pid, "equipe", "Bienvenue dans votre espace Meublora ! Vous suivez ici chaque étape de votre projet.", now - 40 * 86400)
    print("Projet de démonstration créé. Code client : MEUB-LORA-DEMO")

if __name__ == "__main__":
    p = argparse.ArgumentParser(description="MEUBLORA - site, devis, espace client 360°")
    p.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8080)))
    p.add_argument("--hote", default="0.0.0.0")
    p.add_argument("--demo", action="store_true", help="ajoute le projet de démonstration")
    a = p.parse_args()
    amorcer()
    if a.demo: demo()
    s = ThreadingHTTPServer((a.hote, a.port), Requete); s.daemon_threads = True
    print("MEUBLORA en service :  http://localhost:%d   (espace client : /espace   administration : /admin)" % a.port)
    if not q1("SELECT 1 FROM admins"): print("Première mise en route : ouvrez /admin pour créer le premier compte.")
    try: s.serve_forever()
    except KeyboardInterrupt: print("\nArrêt.")
