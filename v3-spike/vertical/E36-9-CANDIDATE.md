# E36.9 — Candidat LAB sur images locales

Le ZIP e36-lab-source fournit SOURCE_SHA, SHA256SUMS et e36-lab.tar.gz. Contrôler le SHA source avec le run Actions. La somme vérifie l’intégrité du transfert, sans signature OCI. Depuis le répertoire extrait du ZIP, dans un emplacement dédié vide de toute précédente installation :

```bash
set -e
sha256sum -c SHA256SUMS
tar xzf e36-lab.tar.gz
cd e36/v3-spike/vertical
python3 -B e36_isolated_trial.py --models
```

Prérequis : Docker rootless du LAB, GAMMA E36 de qualification, GAMMA Enterprise de référence, Core et PostgreSQL existants, réseau aiops-e36-llm et accès aux modèles. Aucun téléchargement. Les trois conteneurs temporaires utilisent un réseau interne et des identifiants générés. Seul GAMMA rejoint aussi le réseau des modèles.

Sans --models, aucune inférence. Avec --models, après contrôle du catalogue, les sondes autonomes exécutent les deux rôles sur DGX puis Qwen et testent le routeur depuis GAMMA candidat. Chaque processus est limité à 480 secondes côté client Docker. Le contrôle final relit les états et le catalogue. Le succès ne prouve ni bascule effective, ni diagnostic vCenter en ligne, ni écriture Learn.

Pour conserver les conteneurs après validation, ajouter --install au même appel. Conserver le répertoire en place et noter le label E36_ISOLATED_INSTALLED. Une erreur avant conservation déclenche le nettoyage ciblé. Après interruption, retrouver le label avec `docker --context rootless ps -a --filter label=aiops.e36.trial`. La commande `python3 -B e36_isolated_trial.py --remove LABEL` supprime les données du candidat sélectionné. Aucun port hôte, aucun redémarrage automatique. L4 HOLD / PROD DENY.
