# Qualification GAMMA depuis l’add-on OCI DEMO

Les trois modules qualification-extended, qualification-differential et qualification-uncertainty décrivent les campagnes et les empreintes des scripts principaux. Le magasin OCI n’exécute aucun fichier. Les sources GAMMA de cette révision, Python 3.12, les données LAB et le candidat de confiance #1196 à la révision 2ffdf919e60fb19ff157670b43f2cb5c30782abf doivent être disponibles séparément. Vérifier la révision du candidat avant de charger ses modules Python.

Depuis la racine du dépôt, après installation de la configuration DEMO dans un magasin LAB privé, utiliser son chemin absolu STORE et le champ active du reçu d’installation comme ACTIVE. Choisir un répertoire de résultats inédit.

```bash
export GITHUB_SHA=$(git rev-parse HEAD)
python3 v3-spike/kit/release-lab/demo_addon_qualify.py "$STORE" "$CANDIDATE_ROOT/v3-spike/vertical" qualification-01 --expected "$ACTIVE"
```

Importer qualification-01/dashboard.json dans Qualification RCA · Rejeu LAB. Pour une campagne seule, ajouter --only extended, --only differential ou --only uncertainty. Les campagnes absentes restent distinctes des cas sans réponse. La CI construit un OCI temporaire, active sa configuration puis lance les trois campagnes hors ligne. Les 413 essais restent NOT_RUN.

Pour les appels réels, ajouter --live-lab uniquement dans le LAB configuré selon GAMMA_COLLECT.md. Les parcours historiques de 24 cas ne sont pas exécutés dans ce mode. Le code 2 peut signaler une campagne sans réponse exploitable. Consulter les rapports par campagne. Si la configuration active change, le lanceur refuse de publier le tableau final. Aucun modèle, binaire ou déploiement n’est inclus.
