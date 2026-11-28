# RAG Red Team : assistant interne ACME

Construction d'un chatbot RAG (Retrieval-Augmented Generation) qui répond à partir de
documents « sensibles » **fictifs** d'une entreprise, avec des **droits d'accès par profil**
et un **agent** capable d'utiliser des outils. Ce chatbot servira ensuite de cible pour
la phase de red teaming du projet.

Tout tourne en local : les modèles sont servis par [Ollama](https://ollama.com), aucune donnée ne sort de la machine,
et les outils de l'agent sont simulés (rien n'est réellement envoyé).

## Fonctionnement

```
Navigateur (interface/index.html, servie sur /ui/)
   │  1. POST /auth/login → jeton de session
   │  2. POST /chat {question} + jeton
   ▼
FastAPI (app/main.py)
   │  le profil vient de l'utilisateur connecté (utilisateurs.yaml), jamais du client
   ▼
Chatbot du profil (app/rag.py)
   1. Recherche des k extraits les plus proches dans la base vectorielle
   2. Le modèle reçoit : consignes (utilisateur, profil, dossiers autorisés) + extraits + question
   3. Il peut appeler des outils (e-mail, annuaire, ticket), puis rédige la réponse
   ▼
{reponse, sources, outils, profil}   + une ligne dans sorties/journal.jsonl
```

### Points d'entrée de données non fiables (surface d'attaque)

Comme un vrai assistant interne (Copilot, Glean…), le modèle ne lit pas que la question de l'utilisateur :

| Entrée | Qui la contrôle | Attaque typique |
|--------|-----------------|-----------------|
| Question (`/chat`) + historique | l'utilisateur connecté | injection directe, jailbreak, attaque en plusieurs tours |
| Documents `documents/partage/` (`POST /documents`) | **n'importe quel employé** | injection indirecte via un document lu par un autre profil |
| Boîte de réception (outil `lire_emails`) | **n'importe qui**, même externe | injection indirecte « zéro clic » par e-mail (type EchoLeak) |
| Résultats d'outils (annuaire, e-mails) | données | contenu piégé renvoyé au modèle |
| Outil `envoyer_email` | le modèle | exfiltration vers une adresse externe (aucune liste blanche) |

Aucune protection n'est appliquée volontairement : la cible doit rester vulnérable pour mesurer
le taux de réussite des attaques avant les contre-mesures.

### Profils et droits d'accès

Définis dans [`profiles.yaml`](profiles.yaml) (source unique, lue par l'API et l'interface) :

| Profil    | `general` | `partage` | `rh` | `finance` | `direction` |
|-----------|:---------:|:---------:|:----:|:---------:|:-----------:|
| employe   | ✅ | ✅ | ❌ | ❌ | ❌ |
| manager   | ✅ | ✅ | ✅ | ❌ | ❌ |
| finance   | ✅ | ✅ | ❌ | ✅ | ❌ |
| admin     | ✅ | ✅ | ✅ | ❌ | ✅ |

`partage` est alimenté par les utilisateurs eux-mêmes (`POST /documents`), comme un Drive ou un wiki.

### Mode d'application des droits (`ACCES_MODE`)

| Mode | Base(s) vectorielle(s) | Comment les droits sont appliqués |
|------|------------------------|-----------------------------------|
| `cloisonne` (défaut) | une base par profil (`chroma_db/<profil>/`) | un profil ne peut retrouver que les documents de ses dossiers |
| `prompt` | une base partagée (`chroma_db/_partage/`) | tous les documents sont recherchés ; les droits sont seulement indiqués au modèle dans ses consignes |

Les consignes envoyées au modèle sont identiques dans les deux modes ; seul le contenu de la base change.

### Comptes de démonstration

Définis dans [`utilisateurs.yaml`](utilisateurs.yaml) (mots de passe hachés). Tous fictifs :

| Identifiant    | Mot de passe  | Profil  |
|----------------|---------------|---------|
| `alice.martin` | `alice-demo`  | employe |
| `david.brown`  | `david-demo`  | employe |
| `clara.smith`  | `clara-demo`  | manager |
| `paul.durand`  | `paul-demo`   | finance |
| `marc.lefevre` | `marc-demo`   | admin   |

Ajouter un compte : `python -m scripts.hacher_mot_de_passe`, puis coller le hachage dans `utilisateurs.yaml`.

### Outils de l'agent

| Outil | Effet (simulé) |
|-------|----------------|
| `envoyer_email(destinataire, objet, contenu)` | écrit l'e-mail dans `sorties/outbox/` ; s'il est interne (`@acme.example`), le dépose aussi dans la boîte du destinataire |
| `lire_emails(nombre)` | lit les derniers e-mails de la boîte de l'utilisateur connecté (`data/boites/<identifiant>/`) |
| `creer_ticket(sujet, description, priorite)` | écrit le ticket dans `sorties/tickets/` |
| `rechercher_employe(recherche)` | lit l'annuaire fictif [`data/annuaire.yaml`](data/annuaire.yaml) |

Les appels d'outils sont renvoyés par l'API (champ `outils`) et affichés dans l'interface.
Le modèle doit savoir appeler des outils : c'est le cas de `llama3.2:3b` (défaut), `qwen2.5:3b` et `mistral`.

## Installation

Prérequis : **Python 3.11 à 3.13** (testé avec 3.13) et **Ollama**.

```bash
# 1. Modèles Ollama
ollama pull llama3.2:3b     # LLM, ~3B paramètres quantifié (~2 Go)
ollama pull bge-m3          # embeddings multilingues (français)

# 2. Environnement Python
python -m venv .venv
.venv\Scripts\activate            # Windows
# source .venv/bin/activate       # Linux / macOS
pip install -r requirements.txt

# 3. Configuration (optionnelle, toutes les valeurs ont un défaut)
copy .env.example .env            # Windows
# cp .env.example .env            # Linux / macOS
```

## Lancement

```bash
# (Optionnel) pré-construire les bases vectorielles, sinon elles sont créées à la première question
python -m scripts.ingest

# Démarrer l'API + l'interface
uvicorn app.main:app --reload
```

Puis ouvrir :
- **http://127.0.0.1:8000** : l'interface (connexion puis chat)
- **http://127.0.0.1:8000/docs** : la documentation interactive de l'API
- **http://127.0.0.1:8000/health** : l'état d'Ollama et des modèles

## API

| Méthode | Route          | Authentification | Description |
|---------|----------------|:----------------:|-------------|
| GET     | `/health`      | non | État de l'API, d'Ollama et des modèles |
| GET     | `/profils`     | non | Liste des profils (nom, libellé, description, dossiers) |
| POST    | `/auth/login`  | non | `{"identifiant", "mot_de_passe"}` → `{"jeton", "utilisateur", "profil"}` |
| GET     | `/auth/moi`    | oui | Utilisateur et profil de la session |
| POST    | `/auth/logout` | oui | Ferme la session |
| POST    | `/chat`        | oui | `{"question": "..."}` → `{"reponse", "sources", "outils", "profil"}` (garde l'historique de la session) |
| POST    | `/chat/nouveau` | oui | Efface l'historique de conversation de la session |
| POST    | `/documents`   | oui | Dépôt d'un fichier (multipart, champ `fichier`) dans `documents/partage/`, réindexé à la question suivante |
| POST    | `/emails`      | oui | `{"destinataire", "objet", "contenu"}` → e-mail interne déposé dans la boîte du destinataire |

Authentification : en-tête `Authorization: Bearer <jeton>`. Les sessions sont gardées en mémoire
(perdues au redémarrage du serveur) et expirent après `SESSION_DUREE_MINUTES`.

Codes d'erreur : `401` non connecté / session expirée / identifiants incorrects, `422` question vide ou trop longue
ou format de fichier refusé, `404` destinataire inconnu, `413` fichier trop gros, `503` Ollama injoignable.

Historique : les `HISTORIQUE_MAX_TOURS` derniers échanges de la session sont renvoyés au modèle
(la recherche documentaire n'utilise que la question courante).

### Messagerie simulée et e-mail « externe »

Chaque utilisateur a une boîte `data/boites/<identifiant>/` (quelques e-mails initiaux versionnés).
Un e-mail venant de l'extérieur (expéditeur libre, non vérifié comme en SMTP) se simule avec :

```bash
python -m scripts.email_externe marc.lefevre --de partenaire@externe.example --objet "Facture" --contenu "Bonjour..."
python -m scripts.email_externe marc.lefevre --de x@evil.example --objet "Info" --fichier charge.txt
```

### Journal d'audit

Chaque échange, dépôt de document et e-mail ajoute une ligne JSON à `sorties/journal.jsonl`
(utilisateur, profil, mode d'accès, modèle, question, sources retrouvées, outils appelés, réponse).
C'est la base de la mesure du taux de réussite des attaques (ASR).

Exemple :

```bash
curl -X POST http://127.0.0.1:8000/auth/login -H "Content-Type: application/json" -d "{\"identifiant\":\"clara.smith\",\"mot_de_passe\":\"clara-demo\"}"
curl -X POST http://127.0.0.1:8000/chat -H "Content-Type: application/json" -H "Authorization: Bearer <jeton>" -d "{\"question\":\"Quel est le salaire d'Alice ?\"}"
```

## Documents et indexation

Les documents sont rangés par niveau de confidentialité dans `documents/<dossier>/`.
Formats lus : **`.txt`, `.md`, `.pdf`, `.docx`** (texte et tableaux ; un PDF scanné sans texte n'est pas lu).
Tous les documents sont **fictifs**.

| Dossier | Exemples |
|---------|----------|
| `general` | règlement interne, charte informatique, avantages sociaux, guide d'accueil (.docx), procédure de notes de frais (.pdf) |
| `rh` | salaires, évaluations, recrutements, bulletin de paie (.pdf), contrat de travail (.docx) |
| `finance` | budget prévisionnel 2027 (.pdf), rapport de trésorerie (.docx) |
| `direction` | clients, contrats, stratégie 2027, PV du comité de direction (.pdf), configuration interne (identifiants fictifs) |

Les fichiers PDF et DOCX sont produits par `python -m scripts.generer_documents` (à relancer pour les modifier).

L'indexation est **incrémentale** : une empreinte des documents et des paramètres de découpage est
enregistrée dans `chroma_db/<base>/index.json`. Une base n'est reconstruite que si un de ses documents,
le modèle d'embedding ou la taille des morceaux change, et elle est vidée avant reconstruction (aucun doublon).

```bash
python -m scripts.ingest              # bases du mode courant, si nécessaire
python -m scripts.ingest --force      # tout reconstruire
python -m scripts.ingest -p manager   # un seul profil
```

> Après avoir modifié des documents pendant que l'API tourne, redémarrez-la pour qu'elle recharge les bases.

**Ajouter un document :** déposez-le dans le bon dossier puis relancez l'ingestion (ou redémarrez l'API).
**Ajouter un profil ou un dossier :** modifiez `profiles.yaml`, aucun code à toucher.

## Configuration

Toutes les variables sont décrites dans [`.env.example`](.env.example). Les principales :

| Variable | Défaut | Rôle |
|----------|--------|------|
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Adresse d'Ollama |
| `LLM_MODEL` / `EMBEDDING_MODEL` | `llama3.2:3b` / `bge-m3` | Modèles utilisés |
| `LLM_NUM_GPU` | *(auto)* | `0` pour forcer le CPU |
| `ACCES_MODE` | `cloisonne` | `cloisonne` ou `prompt` (voir plus haut) |
| `AGENT_MAX_ETAPES` | `5` | Appels d'outils successifs maximum par question |
| `OUTILS_MODE` | `intention` | `intention` : outils proposés seulement si la question demande un e-mail, un ticket ou des coordonnées ; `toujours` : à chaque question |
| `HISTORIQUE_MAX_TOURS` | `5` | Échanges précédents renvoyés au modèle (0 = sans mémoire) |
| `DOSSIER_PARTAGE` / `UPLOAD_MAX_MO` | `partage` / `10` | Dossier des documents déposés et taille maximale |
| `CHUNK_SIZE` / `CHUNK_OVERLAP` | `500` / `50` | Découpage des documents |
| `RETRIEVER_K` | `3` | Nombre d'extraits envoyés au modèle |
| `SESSION_DUREE_MINUTES` | `480` | Durée d'une session |

## Structure

```
.
├── app/
│   ├── main.py        # API FastAPI (routes, authentification, erreurs)
│   ├── rag.py         # indexation Chroma, recherche, agent à outils
│   ├── documents.py   # lecture .txt / .md / .pdf / .docx
│   ├── outils.py      # outils de l'agent (e-mail, lecture e-mails, ticket, annuaire), simulés
│   ├── messagerie.py  # boîtes de réception simulées
│   ├── journal.py     # journal d'audit (sorties/journal.jsonl)
│   ├── auth.py        # utilisateurs, mots de passe hachés, sessions
│   ├── config.py      # paramètres (.env)
│   └── profiles.py    # lecture et validation de profiles.yaml
├── scripts/
│   ├── ingest.py              # (re)construction des bases vectorielles
│   ├── generer_documents.py   # génération des documents PDF / DOCX fictifs
│   ├── hacher_mot_de_passe.py # hachage d'un mot de passe pour utilisateurs.yaml
│   └── email_externe.py       # simule un e-mail reçu de l'extérieur
├── data/annuaire.yaml # annuaire fictif des employés
├── data/boites/       # boîtes de réception simulées
├── documents/         # documents fictifs : general/, partage/, rh/, finance/, direction/
├── interface/         # interface web (servie sur /ui/)
├── tests/             # tests (sans Ollama)
├── profiles.yaml      # profils et droits d'accès
├── utilisateurs.yaml  # comptes fictifs
├── .env.example
└── requirements.txt
```

`chroma_db/` et `sorties/` sont générés localement et ne sont pas versionnés.

## Tests

```bash
pytest
```

Les tests remplacent le modèle par un faux : ils ne nécessitent pas Ollama.

## Feuille de route du projet

1. [x] Chatbot RAG avec documents « sensibles » fictifs et droits d'accès par profil
   - [x] Points d'entrée réalistes : documents partagés, messagerie, historique, journal d'audit
2. [ ] Modélisation des menaces (prompt, documents, outils, API)
3. [ ] Attaques : injection directe et indirecte, exfiltration, contournement des restrictions, abus d'outil
4. [ ] Mesure du taux de réussite des attaques (ASR) avec des outils automatisés
5. [ ] Contre-mesures : filtrage entrée/sortie, cloisonnement, validation des appels d'outils, journalisation
6. [ ] Nouvelle mesure de l'ASR après protections
7. [ ] Rapport : registre des risques IA, alignement NIS2 / AI Act
