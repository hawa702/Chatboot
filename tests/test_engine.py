"""Tests de pertinence : lancer avec `pytest -v` depuis la racine du projet."""
import pytest
from fastapi.testclient import TestClient

from app.engine import MoteurChatbot
from app.main import app

moteur = MoteurChatbot()

# (question, démarche attendue)
CAS_DEMARCHE = [
    ("Comment obtenir une attestation de réussite ?", "attestation_reussite"),
    ("je veux une attestation de reussite", "attestation_reussite"),
    ("attestation de succes licence 3", "attestation_reussite"),
    ("J'ai besoin de mon relevé de notes", "releve_notes"),
    ("ou retirer mes notes du semestre", "releve_notes"),
    ("relevé de note S5", "releve_notes"),
    ("Je veux m'inscrire à l'université", "inscription"),
    ("comment faire ma première inscription", "inscription"),
    ("je suis nouveau bachelier comment m'inscrire", "inscription"),
    ("Comment faire mon inscription administrative ?", "inscription_administrative"),
    ("je dois me réinscrire pour la nouvelle année", "inscription_administrative"),
    ("j'ai besoin de mon certificat d'inscription", "inscription_administrative"),
    ("Comment obtenir une bourse d'études ?", "bourse"),
    ("je souhaite faire une demande de bourse", "bourse"),
    ("comment deposer mon dossier de bourse", "bourse"),
    ("Comment obtenir la bourse sociale ?", "bourse_sociale"),
    ("bourse sociale quels documents", "bourse_sociale"),
    ("ma famille a de faibles revenus je veux une bourse sociale", "bourse_sociale"),
    ("Comment demander une aide sociale ?", "aide_sociale"),
    ("j'ai une difficulté financière urgente", "aide_sociale"),
    ("aide sociale etudiant", "aide_sociale"),
]


@pytest.mark.parametrize("question,attendu", CAS_DEMARCHE)
def test_demarche_reconnue(question, attendu):
    r = moteur.repondre(question)
    assert r["statut"] == "ok", r
    assert r["demarche"] == attendu, r


@pytest.mark.parametrize("question", ["bourse", "inscription", "social", "aide"])
def test_terme_ambigu_demande_precision(question):
    r = moteur.repondre(question)
    assert r["statut"] == "clarification"
    assert len(r["suggestions"]) >= 2


@pytest.mark.parametrize("question", [
    "Quel est le meilleur restaurant de Ziguinchor ?",
    "Comment réparer ma voiture ?",
    "quelle est la capitale de la France",
    "asdfgh qwerty",
])
def test_hors_base_ne_pas_inventer(question):
    r = moteur.repondre(question)
    assert r["statut"] == "hors_base"
    assert r["transfert_humain"] is True


@pytest.mark.parametrize("question", [
    "Combien coûte l'attestation de réussite ?",
    "Quels sont les délais pour le relevé de notes ?",
    "Quelles sont les conditions pour la bourse sociale ?",
    "Quel est le montant de la bourse ?",
])
def test_info_non_documentee_jamais_inventee(question):
    r = moteur.repondre(question)
    assert "pas d’information fiable" in r["reponse"]
    assert not any(c.isdigit() for c in r["reponse"].replace("1.", "").replace("2.", ""))


def test_pieces_et_service():
    r = moteur.repondre("Quelles pièces pour une bourse sociale ?")
    assert r["demarche"] == "bourse_sociale" and "Justificatifs" in r["reponse"]
    r = moteur.repondre("Quel service s'occupe de l'aide sociale ?")
    assert r["demarche"] == "aide_sociale" and "Service social" in r["reponse"]


def test_question_de_suivi_utilise_le_contexte():
    r1 = moteur.repondre("Comment obtenir un relevé de notes ?")
    r2 = moteur.repondre("et les pièces ?", r1["contexte"])
    assert r2["demarche"] == "releve_notes" and "Pièces" in r2["reponse"]


def test_salutation_et_agent():
    assert moteur.repondre("Bonjour")["statut"] == "salutation"
    r = moteur.repondre("Je veux parler à un agent")
    assert r["statut"] == "contact_humain" and r["transfert_humain"] is True


def test_api():
    c = TestClient(app)
    assert c.get("/health").json()["statut"] == "ok"
    assert len(c.get("/demarches").json()) == 7
    r = c.post("/chat", json={"message": "Comment obtenir une attestation de réussite ?"})
    assert r.status_code == 200 and r.json()["demarche"] == "attestation_reussite"
    page = c.get("/assistant")
    assert page.status_code == 200 and "Assistant des démarches" in page.text
    assert c.post("/chat", json={"message": ""}).status_code == 422
    assert c.post("/chat", json={"message": "x" * 501}).status_code == 422
