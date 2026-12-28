# Qualification GAMMA depuis l’add-on OCI DEMO

Les trois modules qualification-extended, qualification-differential et qualification-uncertainty décrivent les campagnes et les empreintes des scripts principaux. Le magasin OCI n’exécute aucun fichier. Les sources GAMMA de cette révision, Python 3.12, les données LAB et le candidat de confiance #1196 à la révision 2ffdf919e60fb19ff157670b43f2cb5c30782abf doivent être disponibles séparément. Vérifier la révision du candidat avant de charger ses modules Python.

Depuis la racine du dépôt, après installation de la configuration DEMO dans un magasin LAB privé, utiliser son chemin absolu STORE et le champ active du reçu d’installation comme ACTIVE. Choisir un répertoire de résultats inédit.

```bash
export GITHUB_SHA=$(git rev-parse HEAD)
python3 v3-spike/kit/release-lab/demo_addon_qualify.py "$STORE" "$CANDIDATE_ROOT/v3-spike/vertical" qualification-01 --expected "$ACTIVE"
```

Importer qualification-01/dashboard.json dans Qualification RCA · Rejeu LAB. Pour une campagne seule, ajouter --only extended, --only differential ou --only uncertainty. Les campagnes absentes restent distinctes des cas sans réponse. La CI construit un OCI temporaire, active sa configuration puis lance les trois campagnes hors ligne. Les 413 essais restent NOT_RUN.

Pour les appels réels, ajouter --live-lab uniquement dans le LAB configuré selon GAMMA_COLLECT.md. Les parcours historiques de 24 cas ne sont pas exécutés dans ce mode. Le code 2 peut signaler une campagne sans réponse exploitable. Consulter les rapports par campagne. Si la configuration active change, le lanceur refuse de publier le tableau final. Aucun modèle, binaire ou déploiement n’est inclus.

## Pilotage depuis GAMMA (P0.30.1)

Sur le serveur LAB loopback existant, activer explicitement `GAMMA_OCI_UI=LAB_OFFLINE` et renseigner `GAMMA_OCI_STORE`, `GAMMA_OCI_CANDIDATE`, `GAMMA_OCI_ACTIVE` et `GITHUB_SHA` selon les prérequis ci-dessus. Dans **Qualification RCA · Rejeu LAB**, lancer les trois campagnes ou sélectionner Scénarios et incidents (203), Diagnostics concurrents (60), Abstentions et ambiguïtés (150).

Le POST vide sur `/api/v1/gamma/qualification` conserve le contrat same-origin et `X-Gamma-Lab: offline`. L'en-tête facultatif `X-Gamma-Campaign` accepte uniquement `all` (par défaut), `extended`, `differential`, `uncertainty`. Une valeur invalide ou dupliquée est refusée (400) ; une exécution concurrente retourne le travail actif (409). Le GET retourne son identifiant, les campagnes sélectionnées et la progression `done/total` basée sur les rapports de campagne produits. Une consolidation est nécessaire avant publication du tableau. Le rapport est vérifié contre la sélection, la révision, le digest OCI demandé et les compteurs hors ligne.

Les campagnes non sélectionnées sont affichées comme absentes ; les essais sélectionnés sont préparés, mais demeurent NOT_RUN pour l'inférence. Les compteurs de progression ne mesurent ni la justesse des diagnostics ni l'avancement individuel des inférences. L'état est limité au dernier travail en mémoire ; l'historique persistant et les appels réels restent hors périmètre de cette évolution. Les modules OCI et les binaires applicatifs ne changent pas. LAB uniquement, PROD DENY, L4 HOLD, CENTRAL inchangée.
