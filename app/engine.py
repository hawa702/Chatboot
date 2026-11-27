"""Moteur du chatbot : base de connaissances + recherche TF-IDF.

Principe : le chatbot ne génère aucun texte « libre ». Il retrouve la démarche
la plus proche de la question, puis restitue uniquement ce qui est écrit dans
knowledge_base.json. Ce qui n'y figure pas (délais, frais, conditions…) n'est
jamais inventé : le chatbot le dit et propose un contact humain.
"""
from __future__ import annotations

import json
import re
import unicodedata
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CHEMIN_KB_DEFAUT = Path(__file__).with_name("knowledge_base.json")

# Seuil minimal de similarité pour considérer qu'une démarche est reconnue.
SEUIL_CONFIANCE = 0.30
# Si deux démarches sont aussi proches, la question est jugée ambiguë.
ECART_AMBIGUITE = 0.05

MOTS_VIDES = set(
    """le la les l un une des de du d en et ou a au aux pour par sur sous avec sans
    je j tu il elle on nous vous ils elles me m te t se s ce c ca cela mon ma mes
    ton ta tes son sa ses notre nos votre vos leur leurs que qu qui quoi quel quelle
    quels quelles est suis es sont etre ai as avons avez ont avoir peux peut puis
    veux voudrais souhaite souhaiterais aimerais dois doit faut besoin ne pas plus y
    merci svp plait bonjour salut demande demander faire fait obtenir retirer
    mon ma est ete cette cet ces dans chez vers si mais donc car aussi tres bien
    quelle quelles existe existent exister""".split()
)

# Mots qui expriment le TYPE de question (pas la démarche) : retirés avant la
# recherche de démarche pour ne pas la polluer.
MOTS_INTENTION = set(
    """piece pieces document documents dossier justificatif justificatifs fournir
    papier papiers apporter necessaire necessaires comment etape etapes procedure
    processus marche suivre delai delais duree temps attente date dates periode
    calendrier limite frais prix cout coute payer paiement tarif tarifs gratuit
    montant montants droits droit condition conditions critere criteres eligible
    eligibilite admissible service bureau adresser contact quand ou""".split()
)

INTENTIONS = {
    "pieces": r"\b(pieces?|documents?|dossier|justificatifs?|fournir|papiers?|apporter|necessaires?)\b",
    "service": (
        r"\bou (aller|dois|faut|puis|se|deposer|demander|obtenir|retirer|trouver|est)\b"
        r"|\bquel (service|bureau)\b|\ba qui\b|\bqui s occupe\b|\bs adresser\b|\bbureau\b|\bcontacter\b"
    ),
    "delais": r"\b(delais?|duree|combien de temps|temps d attente|dates?|periode|calendrier|quand)\b",
    "frais": r"\b(frais|prix|couts?|coute|couter|payer|paiement|tarifs?|gratuit|montants?|droits)\b",
    "conditions": r"\b(conditions?|criteres?|eligib\w*|admissibles?|droit|qui peut)\b",
    "etapes": r"\b(comment|etapes?|procedure|processus|marche a suivre)\b",
}

LIBELLES_INTENTION = {
    "delais": "les délais et dates",
    "frais": "les frais et montants",
    "conditions": "les conditions d’éligibilité",
}

ARTICLES = {"le", "la", "les", "l", "un", "une", "des", "de", "d", "du", "mon", "ma", "ta", "ton"}

RE_SALUTATION = re.compile(
    r"^(bonjour|bonsoir|salut|hello|hey|coucou|salam|salam aleykoum|assalamou alaykoum|wa alaykoum salam)\b"
)
RE_REMERCIEMENT = re.compile(r"\b(merci|thanks|jerejef|barkelu)\b")
RE_AU_REVOIR = re.compile(r"\b(au revoir|bye|a bientot|a plus|bonne journee|bonne soiree)\b")
RE_HUMAIN = re.compile(
    r"\b(agent|humain|conseiller|conseillere|une personne|quelqu un|responsable|secretariat|parler a)\b"
)
RE_PRESENTATION = re.compile(
    r"\b(que peux tu|que pouvez vous|que sais tu|tu peux m aider|vous pouvez m aider|aide moi|"
    r"quelles demarches|liste des demarches|quelles sont les demarches|que proposes tu|"
    r"que proposez vous|de quoi peux tu|a quoi sers tu|menu)\b"
)


def normaliser(texte: str) -> str:
    """Minuscules, sans accents ni ponctuation, espaces simplifiés."""
    texte = texte.lower().replace("œ", "oe").replace("æ", "ae")
    texte = unicodedata.normalize("NFD", texte)
    texte = "".join(c for c in texte if unicodedata.category(c) != "Mn")
    texte = re.sub(r"[^a-z0-9\s]", " ", texte)
    return re.sub(r"\s+", " ", texte).strip()


def nettoyer(texte: str) -> str:
    """Normalise puis retire mots vides et mots d'intention."""
    mots = [m for m in normaliser(texte).split() if m not in MOTS_VIDES and m not in MOTS_INTENTION]
    return " ".join(mots)


class MoteurChatbot:
    def __init__(self, chemin_kb: Path | str = CHEMIN_KB_DEFAUT):
        with open(chemin_kb, encoding="utf-8") as f:
            self.kb = json.load(f)
        self.meta = self.kb["meta"]
        self.demarches = {d["id"]: d for d in self.kb["demarches"]}
        self.termes_ambigus = self.kb.get("termes_ambigus", {})
        self._construire_index()

    # ------------------------------------------------------------------ index
    def _construire_index(self) -> None:
        self._docs: list[str] = []
        self._ids: list[str] = []
        for d in self.kb["demarches"]:
            textes = [d["nom"], *d.get("mots_cles", []), *d.get("exemples", [])]
            for t in textes:
                propre = nettoyer(t)
                if propre:
                    self._docs.append(propre)
                    self._ids.append(d["id"])
        # n-grammes de caractères : robustes aux fautes, pluriels et accents oubliés
        self._vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), sublinear_tf=True)
        self._matrice = self._vec.fit_transform(self._docs)

    def _scores(self, question_propre: str) -> list[tuple[str, float]]:
        """Score par démarche = meilleure similarité cosinus parmi ses exemples."""
        if not question_propre:
            return []
        sims = cosine_similarity(self._vec.transform([question_propre]), self._matrice)[0]
        meilleurs: dict[str, float] = {}
        for id_, s in zip(self._ids, sims):
            if s > meilleurs.get(id_, 0.0):
                meilleurs[id_] = float(s)
        return sorted(meilleurs.items(), key=lambda x: x[1], reverse=True)

    # --------------------------------------------------------------- réponses
    def _reponse(self, texte, statut, *, demarche=None, confiance=0.0, suggestions=None,
                 transfert=False, avertir=False) -> dict:
        return {
            "reponse": texte,
            "statut": statut,  # ok | clarification | hors_base | salutation | contact_humain | info
            "demarche": demarche,
            "confiance": round(confiance, 3),
            "suggestions": suggestions or [],
            "transfert_humain": transfert,
            "avertissement": self.meta["avertissement"] if avertir else None,
            "contexte": {"derniere_demarche": demarche} if demarche else {},
        }

    def _noms(self, ids):
        return [self.demarches[i]["nom"] for i in ids if i in self.demarches]

    def _liste_demarches(self) -> list[str]:
        return [d["nom"] for d in self.kb["demarches"]]

    def _detecter_intentions(self, norm: str) -> list[str]:
        return [nom for nom, motif in INTENTIONS.items() if re.search(motif, norm)]

    def _contenu(self, d: dict, intentions: list[str]) -> str:
        blocs: list[str] = []
        manquants: list[str] = []
        sujets = [i for i in intentions if i != "etapes"]
        general = not sujets  # question générale ou « comment faire »

        if general:
            blocs.append(f"{d['nom']} : {d['description']}")
            blocs.append("Étapes à suivre :\n" + "\n".join(f"{i}. {e}" for i, e in enumerate(d["etapes"], 1)))
            blocs.append(f"Service concerné : {d['service']}.")
            return "\n\n".join(blocs)

        if "pieces" in sujets:
            blocs.append(f"Pièces généralement à fournir pour « {d['nom']} » :\n" + "\n".join(f"- {p}" for p in d["pieces"]))
        if "service" in sujets:
            blocs.append(f"Pour « {d['nom']} », adressez-vous à : {d['service']}.")
        if "etapes" in intentions and "pieces" not in sujets and "service" not in sujets:
            blocs.append("Étapes à suivre :\n" + "\n".join(f"{i}. {e}" for i, e in enumerate(d["etapes"], 1)))
        for cle, libelle in LIBELLES_INTENTION.items():
            if cle in sujets:
                valeur = d.get(cle)
                if valeur:
                    blocs.append(f"{libelle.capitalize()} pour « {d['nom']} » : {valeur}")
                else:
                    manquants.append(libelle)
        if manquants:
            blocs.append(
                f"Je n’ai pas d’information fiable sur {' et '.join(manquants)} pour « {d['nom']} ». "
                f"Je préfère ne rien inventer. {self.meta['contact_humain']}"
            )
        return "\n\n".join(blocs)

    def _suggestions_apres(self, d: dict, intentions: list[str]) -> list[str]:
        sug: list[str] = []
        if "pieces" not in intentions:
            sug.append("Quelles pièces fournir ?")
        if "service" not in intentions:
            sug.append("Quel service contacter ?")
        for nom in self._noms(d.get("voir_aussi", []))[:2]:
            sug.append(nom)
        sug.append("Parler à un agent")
        return sug[:4]

    # ------------------------------------------------------------- principal
    def repondre(self, message: str, contexte: dict | None = None) -> dict:
        contexte = contexte or {}
        norm = normaliser(message)
        derniere = contexte.get("derniere_demarche")
        if derniere not in self.demarches:
            derniere = None

        if not norm:
            return self._reponse("Pouvez-vous écrire votre question ?", "clarification",
                                 suggestions=self._liste_demarches()[:4])

        # --- demandes spéciales (avant toute recherche de démarche)
        if RE_HUMAIN.search(norm) and len(norm.split()) <= 8:
            return self._reponse(
                "Bien sûr, un agent peut vous aider. " + self.meta["contact_humain"],
                "contact_humain", demarche=derniere, transfert=True)
        if RE_PRESENTATION.search(norm):
            return self._reponse(
                "Je peux vous renseigner sur les démarches suivantes : "
                + ", ".join(self._liste_demarches()) + ". Laquelle vous intéresse ?",
                "info", suggestions=self._liste_demarches()[:4])
        if RE_SALUTATION.match(norm) and len(norm.split()) <= 3:
            return self._reponse(
                "Bonjour ! Je suis l’assistant des démarches administratives. Je peux vous expliquer les étapes, "
                "les pièces à fournir et le service à contacter. Sur quelle démarche avez-vous besoin d’aide ?",
                "salutation", suggestions=self._liste_demarches()[:4])
        if RE_REMERCIEMENT.search(norm) and len(norm.split()) <= 6:
            return self._reponse("Avec plaisir ! Avez-vous une autre question ?", "salutation", demarche=derniere)
        if RE_AU_REVOIR.search(norm) and len(norm.split()) <= 5:
            return self._reponse("Au revoir et bonne continuation !", "salutation")

        propre = nettoyer(message)
        intentions = self._detecter_intentions(norm)

        # --- terme seul et ambigu : « bourse », « inscription »…
        mots_nus = [m for m in norm.split() if m not in ARTICLES]
        if len(mots_nus) == 1 and mots_nus[0] in self.termes_ambigus:
            options = self.termes_ambigus[mots_nus[0]]
            return self._reponse(
                "Pouvez-vous préciser de quelle démarche il s’agit ?", "clarification",
                suggestions=self._noms(options))

        scores = self._scores(propre)
        meilleur_id, meilleur = scores[0] if scores else (None, 0.0)

        # --- question de suivi (« et les pièces ? ») : on reprend la démarche précédente
        if meilleur < SEUIL_CONFIANCE and derniere and intentions:
            d = self.demarches[derniere]
            return self._reponse(self._contenu(d, intentions), "ok", demarche=derniere, confiance=1.0,
                                 suggestions=self._suggestions_apres(d, intentions), avertir=True)

        if meilleur < SEUIL_CONFIANCE:
            if intentions and not propre:
                return self._reponse("De quelle démarche parlez-vous ?", "clarification",
                                     suggestions=self._liste_demarches()[:4])
            return self._reponse(
                "Je n’ai pas d’information fiable sur ce sujet. Je peux vous renseigner sur : "
                + ", ".join(self._liste_demarches()) + ". " + self.meta["contact_humain"],
                "hors_base", confiance=meilleur, suggestions=self._liste_demarches()[:3] + ["Parler à un agent"],
                transfert=True)

        # --- deux démarches presque à égalité : on demande une précision
        if len(scores) > 1 and scores[1][1] >= SEUIL_CONFIANCE and meilleur - scores[1][1] < ECART_AMBIGUITE:
            return self._reponse(
                "Votre question peut concerner plusieurs démarches. Laquelle vous intéresse ?",
                "clarification", confiance=meilleur, suggestions=self._noms([scores[0][0], scores[1][0]]))

        d = self.demarches[meilleur_id]
        texte = self._contenu(d, intentions)
        if d.get("generique") and d.get("voir_aussi"):
            autres = self._noms([i for i in d["voir_aussi"] if self.demarches[i]["nom"].lower() not in norm])
            if autres and "pieces" not in intentions and not intentions:
                texte += "\n\nPrécision : cette réponse concerne « " + d["nom"] + " ». " \
                         "Démarches voisines : " + ", ".join(autres) + "."
        texte += "\n\nSouhaitez-vous connaître la suite (pièces à fournir, service à contacter) ?" \
            if not intentions or intentions == ["etapes"] else ""
        return self._reponse(texte.strip(), "ok", demarche=meilleur_id, confiance=meilleur,
                             suggestions=self._suggestions_apres(d, intentions), avertir=True)

    def catalogue(self) -> list[dict]:
        return [{"id": d["id"], "nom": d["nom"]} for d in self.kb["demarches"]]
