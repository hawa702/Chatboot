# Chatbot – Plateforme de gestion des démarches administratives

Chatbot d’assistance (projet IA & IoT). Il répond **uniquement à partir d’une base de connaissances validée**
(`app/knowledge_base.json`), n’invente jamais frais, délais ou conditions, et propose un agent humain quand il ne sait pas.

**Démarches couvertes :** attestation de réussite, relevé de notes, inscription, inscription administrative,
bourse d’études, bourse sociale, aide sociale.

## 1. Installation et lancement

```bash
python -m venv venv && source venv/bin/activate      # Windows : venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

- Démo avec le widget : http://localhost:8000/demo
- Documentation interactive de l’API : http://localhost:8000/docs

## 2. Page de chat en plein écran (recommandé)

L'API sert une vraie page de chat : **`https://URL-DE-L-API/assistant`** (liste des démarches à gauche, conversation au centre,
bouton « Retour au site »). Le bouton « Aide » du site n'a qu'à pointer vers cette adresse.

**Cas le plus simple (Angular)** : le bouton existant devient un lien.
```html
<a href="https://URL-DE-L-API/assistant" target="_blank" rel="noopener">Aide UASZ</a>
```
**Variante : afficher la page dans le site** (le menu et l'en-tête du portail restent visibles) : composant Angular avec une iframe.
```ts
// assistant.component.ts
@Component({ selector: 'app-assistant', template: `<iframe [src]="url" title="Assistant" style="width:100%;height:calc(100vh - 64px);border:0"></iframe>` })
export class AssistantComponent {
  url = this.s.bypassSecurityTrustResourceUrl('https://URL-DE-L-API/assistant');
  constructor(private s: DomSanitizer) {}
}
```
puis une route `{ path: 'assistant', component: AssistantComponent }`. L'API n'interdit pas l'affichage en iframe.

**Variante : garder la bulle flottante qui ouvre la page** : ajouter `data-mode="page"` à la balise du widget (section suivante).

## 3. Widget flottant (petite fenêtre, optionnel)

Ajouter **une seule balise** avant `</body>` sur les pages voulues :

```html
<script src="https://URL-DE-L-API/static/chatbot-widget.js"
        data-api-url="https://URL-DE-L-API"
        data-titre="Assistant démarches"
        data-couleur="#1d4ed8"
        data-url-contact="https://URL-DU-SITE/contact"></script>
```

Tous les attributs `data-*` sont facultatifs. Avec `data-mode="page"`, un clic sur la bulle ouvre la page `/assistant`
(`data-cible="_blank"` pour un nouvel onglet) au lieu de la petite fenêtre. Le widget est isolé du CSS du site (Shadow DOM), fonctionne sur mobile
et en mode sombre. Quand le chatbot propose un agent, il émet l’événement `chatbot:transfert` :

```js
window.addEventListener("chatbot:transfert", (e) => {
  console.log("Transfert demandé", e.detail); // ex. créer un ticket côté plateforme
});
```

## 4. Contrat d’API (REST, JSON)

| Méthode | Route | Rôle |
|---|---|---|
| POST | `/chat` | Envoie une question, reçoit la réponse |
| GET | `/demarches` | Liste `[{id, nom}]` des démarches connues |
| GET | `/health` | Vérification de disponibilité |
| GET | `/assistant` | Page de chat en plein écran |

Requête `POST /chat` :
```json
{ "message": "Quelles pièces pour la bourse sociale ?", "contexte": {} }
```
Renvoyer dans `contexte` la valeur reçue à la réponse précédente : cela permet les questions de suivi (« et le service ? »).
L’API est sans état, rien n’est stocké côté serveur.

Réponse :
```json
{
  "reponse": "Pièces généralement à fournir pour « Bourse sociale » : ...",
  "statut": "ok",
  "demarche": "bourse_sociale",
  "confiance": 1.0,
  "suggestions": ["Quel service contacter ?", "Parler à un agent"],
  "transfert_humain": false,
  "avertissement": "Informations indicatives à valider ...",
  "contexte": { "derniere_demarche": "bourse_sociale" }
}
```
`statut` : `ok` · `clarification` (question ambiguë) · `hors_base` (pas d’info fiable → `transfert_humain: true`) ·
`contact_humain` · `salutation` · `info`.

## 5. Configuration (variables d’environnement)

| Variable | Défaut | Rôle |
|---|---|---|
| `ALLOWED_ORIGINS` | `*` | Sites autorisés à appeler l’API (CORS). **En production : l’URL exacte du site** |
| `RATE_LIMIT_PER_MIN` | `30` | Requêtes par minute et par IP |
| `LOG_UNANSWERED` | `0` | `1` = enregistre les questions sans réponse dans `questions_sans_reponse.jsonl` (texte seul, sans IP) |

Aucune clé secrète n’est nécessaire : le chatbot n’appelle aucun service externe. Si le groupe ajoute plus tard un modèle
de langage, la clé restera **uniquement côté serveur**, jamais dans le widget.

## 6. Compléter la base de connaissances

Éditer `app/knowledge_base.json`. Pour chaque démarche : `etapes`, `pieces`, `service`, `exemples` (phrases d’usagers)
et `mots_cles`. Les champs `delais`, `frais`, `conditions` sont à `null` volontairement : tant qu’ils ne sont pas
renseignés avec une information **validée**, le chatbot répond qu’il n’a pas d’information fiable.
À renseigner aussi : `meta.contact_humain` (coordonnées réelles).

> Les contenus actuels sont **génériques et illustratifs**. Ils doivent être validés (ou corrigés) par le groupe
> et par le service concerné, comme l’exige le cahier des charges (§4.4 et §9).

Pour ajouter une démarche : copier un bloc existant, changer `id`, `nom`, contenus et exemples. Aucun entraînement n’est requis.

## 7. Tests de pertinence

```bash
pip install pytest httpx
pytest -v
```
37 tests : reconnaissance des 7 démarches (avec fautes d’accents), questions ambiguës (« bourse »), questions hors sujet,
informations non documentées (jamais inventées), questions de suivi, transfert vers un agent, API (validation des entrées).
Ajouter des cas réels au fichier `tests/test_engine.py` à mesure que la base grandit.

## 8. Fonctionnement (pour le rapport)

1. Normalisation : minuscules, suppression des accents, ponctuation et mots vides.
2. Reconnaissance de la démarche : TF-IDF (n-grammes de caractères 3 à 5) + similarité cosinus avec les exemples de la base.
   Sous le seuil de confiance (0,30) → « pas d’information fiable » + transfert humain.
3. Reconnaissance du type de question (pièces, service, étapes, délais, frais, conditions) par motifs.
4. Réponse restituée mot pour mot depuis la base ; deux démarches à égalité → demande de précision.

## 9. Limites connues

- Moteur par recherche : il comprend les formulations proches des exemples, pas toute reformulation libre.
- Le seuil (0,30) et les exemples sont à ajuster avec de vraies questions d’étudiants.
- Limite de débit en mémoire : à remplacer (ex. proxy inverse) si plusieurs instances.
- Déploiement : servir l’API en **HTTPS** (proxy inverse nginx/Caddy ou hébergeur).

## Structure

```
app/main.py              API FastAPI
app/engine.py            Moteur (normalisation, TF-IDF, intentions)
app/knowledge_base.json  Base de connaissances
widget/chatbot-widget.js Widget flottant (ouvre la page ou une petite fenêtre)
web/assistant.html       Page de chat plein écran (servie sur /assistant)
demo/index.html          Page de démonstration
tests/test_engine.py     Tests de pertinence
```
