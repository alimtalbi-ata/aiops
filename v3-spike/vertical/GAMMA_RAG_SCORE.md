# GAMMA LAB — qualification de réponses structurées

Depuis v3-spike/vertical, lancer les commandes suivantes.

```bash
python gamma_rag_score.py --export > rag-contexts.json
python gamma_rag_score.py > rag-offline.json
```

Le premier fichier contient neuf choix de vérification et 24 cas issus de la campagne synthétique. Chaque cas présente une piste déjà sélectionnée, les références des signaux et le texte des documents récupérés. La clé de correction reste dans le programme. Le second fichier indique NOT_RUN pour chaque réponse absente.

Pour un essai externe, fournir au modèle uniquement les choix et un cas à la fois. Demander de choisir la prochaine vérification, citer le document et les signaux dans leur ordre initial, garder la cause inconnue ou s’abstenir. Regrouper les réponses dans un objet JSON indexé par la valeur de case. Exemple de structure avec valeurs à remplacer :

```json
{
  "<case>": {
    "root_cause": "UNKNOWN",
    "choice": "<lettre>",
    "signals": [{"event_id": "<identifiant>", "sha256": "<empreinte>"}],
    "citation": {"id": "<document>", "version": 1, "sha256": "<empreinte>"}
  },
  "<autre case>": {"abstain": true}
}
```

Exécuter `python gamma_rag_score.py --answers answers.json > scores.json`. Le ratio porte sur toutes les réponses soumises, abstentions et erreurs comprises. Vérifier également submitted sur total. Le premier défaut rencontré est rapporté pour chaque cas. Une autre vérification peut être pertinente en pratique et différer de la grille LAB.

Le test porte sur le choix contraint et la correspondance des références. Il ne prouve ni lecture effective du guide, ni causalité, ni exactitude d’une explication libre. Aucun modèle n’est appelé en CI. Aucune action opérationnelle n’est exécutée. PROD DENY, L4 HOLD.
