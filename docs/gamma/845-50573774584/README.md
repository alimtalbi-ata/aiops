# GAMMA · Paiement lent · Démo desktop 1920 × 1080

**LAB synthétique uniquement · Production DENY · L4 HOLD**

GAMMA installé, navigateur Chromium réel. Cette galerie reprend les six PNG originaux du [job Playwright](https://github.com/alimtalbi-ata/aiops/actions/runs/50573774584/job/156051416713). Elle permet de présenter le parcours hors ligne sans créer un autre incident. La recette de [#1100](https://github.com/alimtalbi-ata/aiops/pull/1100) et la version du produit installé ont des SHA distincts.

## Fil conducteur

1. **File** → **Créer un exemple modélisé** une seule fois dans le LAB jetable prévu. Le dossier s’ouvre. Dans la galerie, passer directement au diagnostic.
2. **Diagnostic** → **Evidence identifiers and SHA-256**. Compter quatre preuves pour un incident. Deux nœuds sont potentiellement touchés. Les règles confirment les observations. La cause reste inconnue.
3. **Décision** → **Demander une décision de simulation Policy**. Lire SIMULATE et DENY. S’arrêter avant toute demande E17.
4. **Vérification** → **Read lifecycle and Learn together**. Aucun envoi au Worker. Aucun historique Temporal d’exécution démontré.
5. **Learn** → lire le message portant le même Run. Zéro résolution mesurée. Le panneau NovaShop plus bas appartient à un historique distinct.

Le [jeu partagé avec B et D](https://github.com/alimtalbi-ata/aiops/blob/336a06317ce91d5e9bb5090fa13558987533d4bc/v3-spike/qa/latency_845.json) donne la chronologie UTC du 1er janvier 2026. À 09:00:00 la latence vaut 40 ms. Elle passe à 160 ms dix secondes après. Le log puis l’événement arrivent à +11 et +12 s. Ces données sont synthétiques. Le bouton « Read selected Run timeline » est visible mais la chronologie détaillée n’a pas été ouverte dans ce run. Les commandes restent partiellement en anglais.

## Captures originales

### 1 · File avant création

Le catalogue n’est pas chargé. Utiliser le bouton au bas du panneau.

![File du LAB avant la création](01-queue.png)

### 2 · Impact et diagnostic

Le Twin indique une dépendance potentielle. Aucune inférence IA nouvelle. La confirmation par règles ne prouve aucune causalité.

![Impact potentiel et diagnostic à règles](02-diagnosis.png)

### 3 · Citations

Comparer les quatre références et leurs empreintes au [reçu](report.json).

![Quatre identifiants Evidence et SHA-256](02-citations.png)

### 4 · Simulation Policy

Le retour de 160 à 40 ms est une projection. Aucune cible active sur ce parcours.

![Simulation sans autorisation opérationnelle](03-policy.png)

### 5 · Vérification

Aucune mesure après intervention. Ne pas attribuer les mesures HTTP séparées de B au candidat installé.

![Aucun envoi autonome sur le Run](04-progress.png)

### 6 · Learn

Aucune référence de résolution mesurée pour ce Run.

![État Learn du dossier actif au-dessus de l’historique distinct](05-learn.png)

## Traçabilité

- [Producteur Enterprise 50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079) · `e4e006cff5cd36828135a31c550b767aaad444d3`
- [Script du récepteur](https://github.com/alimtalbi-ata/aiops/blob/2872aa50c70ff0f7957167e192e3c88c6e84d890/v3-spike/kit/release-lab/installed_latency_845.py) · `2872aa50c70ff0f7957167e192e3c88c6e84d890`
- `RUN-425FFEE7B7F3E569` · `INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a`
- [Archive 17344911603](https://github.com/alimtalbi-ata/aiops/actions/runs/50573774584/artifacts/17344911603) · SHA-256 `5ebc69441731e2993bbab62902738eec4e4bf7b1242679beafc996551b17047d`

Pour contrôler les octets et les dimensions depuis ce dossier, lancer `python3 -I verify.py chemin/vers/17344911603.zip`. Ce contrôle hors ligne ne démarre aucun service.
