# P0.21 — Évaluation hors ligne des avis RAG E25

Le job dgx-contract charge séparément la campagne #1194 et les fonctions wire_projection et validate_wire de #1196 à la révision 2ffdf919e60fb19ff157670b43f2cb5c30782abf. Utiliser uniquement une copie de confiance de cette révision. Depuis v3-spike/vertical :

```bash
candidate="$CANDIDATE_ROOT/v3-spike/vertical"
python -I gamma_rag_bridge.py "$candidate" --export > e25-contexts.json
python -I gamma_rag_bridge.py "$candidate" --answers replies.json > e25-scores.json
python -I check_gamma_rag_bridge.py "$candidate" -v
```

Le fichier d’export contient 24 contextes synthétiques indexés par empreinte. Chaque candidat représente une hypothèse à examiner. E001 et E002 désignent les deux empreintes triées du symptôme et du signal. Le guide de la ressource et un guide étranger ajouté pour ce test sont présentés sous alias R001 et R002. Les observations au même instant ne démontrent aucune antériorité. Le rattachement du symptôme à une application reste inconnu.

Dans replies.json, reprendre les clés exactes de l’export et conserver les contenus JSON bruts des messages des deux rôles avant traduction des alias. Exemple de forme, sans valeur de référence pour les décisions :

```json
{
  "<empreinte>": {
    "ANALYST": {"candidate_id":"C001","evidence_ids":["E001","E002"],"reference_reviews":{"R001":"UNCERTAIN","R002":"UNCERTAIN"},"verdict":"SELECT_CANDIDATE"},
    "CRITIC": {"candidate_id":null,"evidence_ids":[],"reference_reviews":{},"verdict":"ABSTAIN"}
  }
}
```

Ne pas ajouter de Critic après une abstention Analyst. Une clé inconnue ou dupliquée invalide le lot. La clé assure la correspondance déclarée avec un contexte, sans authentifier la provenance du message. Les avis déjà traduits du registre ne contiennent pas le format brut requis.

Sur les paires complètes, paired_guide_matches exige que les deux rôles retiennent le guide cible et rejettent le guide étranger. chronology_matches compte les contestations du Critic. Toujours lire complete et statuses avec ces compteurs. Sans réponses, les 24 cas restent NOT_RUN. Le choix de la prochaine vérification de P0.18 reste NOT_SCORED car E25 ne l’émet pas.

Les tests simulent les réponses HTTP de Nemotron et Qwen. L’adaptateur ne contacte aucun modèle et ne collecte aucun avis de production. LAB, PROD DENY, L4 HOLD.
