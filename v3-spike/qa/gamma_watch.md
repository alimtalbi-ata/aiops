# Supervision GAMMA en LAB

Ouvrir GAMMA-Supervision-P060.html hors ligne dans Chromium. Lire le premier avis, comparer référence et seuil, puis choisir « Contradiction suivante ». Le contrôle disparaît. Exporter le relevé pour conserver la justification. La recherche « verrou SQL » consulte séparément les guides et ne modifie aucun avis.

Le générateur Enterprise produit trois séquences de 120 instants. La frise affiche la séquence complète. Le tri lit chaque instant dans l’ordre avec les seules observations publiques. Il regroupe par actif et indicateur, écarte les doublons et oublie une référence après cinq minutes ou une contradiction. Un retour dans la plage ne prouve pas le rétablissement du service. Les liens applicatifs proviennent de la CMDB et ne démontrent aucune causalité.

Les 16 formulations en français mesurent le rang du guide attendu dans le catalogue connu. Le rang zéro signifie absent des cinq premiers. Le nouveau classement utilise aussi les intitulés et les indicateurs. Ces essais ne mesurent ni un modèle de langage ni la précision sur des incidents de production. Les observations successives ne sont pas indépendantes.

Depuis la racine du dépôt, avec Python, Node et Playwright Chromium installé pour le dernier contrôle

```bash
export PYTHONPATH=v3-spike/vertical:v3-spike/qa:v3-spike/kit
python3 -B -m gamma_watch /tmp/watch "$(git rev-parse HEAD)"
node v3-spike/qa/test_gamma_watch.cjs /tmp/watch
node v3-spike/qa/check_gamma_watch.cjs /tmp/watch
```

LAB uniquement. PROD DENY, L4 HOLD, CENTRAL inchangée. Aucun envoi à un exécuteur.
