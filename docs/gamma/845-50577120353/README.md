# GAMMA · Paiement lent · 7 vues du même dossier

**LAB synthétique · L4 HOLD · Production DENY**  
Chromium 1920 × 1080 sur Enterprise installé. [Recette D](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/job/156061896408) · [Archive originale](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/artifacts/17346012312) · [Producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079)

## Présenter hors ligne

Ouvrir `GAMMA-845.html` extrait de l’artefact de présentation, ou ouvrir [index.html](index.html) depuis une copie locale de ce dossier. Utiliser les flèches gauche et droite, puis Entrée sur la capture pour la lire à taille réelle. Échap revient à la vue complète. Le guide affiche les captures originales, sans envoyer de commandes à GAMMA.

## Recette sur le LAB jetable

### 1 · Ouvrir le dossier

**File → Créer un exemple modélisé**

Un seul clic crée le dossier du paiement lent. La capture montre la file avant création. Les quatre signaux sont synthétiques.

![Ouvrir le dossier](01-queue.png)

### 2 · Évaluer l’impact

**Diagnostic → Digital Twin**

Deux nœuds sont potentiellement touchés. Les règles confirment l’incident. La cause reste inconnue et aucune nouvelle inférence IA n’a eu lieu.

![Évaluer l’impact](02-diagnosis.png)

### 3 · Vérifier les sources

**Evidence identifiers and SHA-256**

Les quatre références du dossier actif correspondent aux deux métriques, au journal et à l’événement. Les cartes historiques en dessous ont un autre périmètre.

![Vérifier les sources](02-citations.png)

### 4 · Lire la décision

**Décision → Demander une décision de simulation Policy**

La latence passe de 40 à 160 ms dans le scénario. Le retour à 40 ms est une projection. Policy autorise la simulation et interdit toute action réelle.

![Lire la décision](03-policy.png)

### 5 · Contrôler l’exécution

**Vérification → Read lifecycle and Learn together**

Aucune demande au Worker. Aucun historique Temporal d’intervention sur ce dossier. Le rétablissement du paiement reste à mesurer.

![Contrôler l’exécution](04-progress.png)

### 6 · Consulter les résolutions

**Learn → Historique des résolutions mesurées**

Ce Run ne contient aucune résolution apprise. Le panneau NovaShop présente un historique distinct.

![Consulter les résolutions](05-learn.png)

### 7 · Relire les quatre signaux

**Read selected Run timeline → Timeline and historical references si nécessaire**

À 09:00:00 UTC, la référence est de 40 ms. À +10 s, elle monte à 160 ms. Le journal signale un paiement lent à +11 s, puis l’alarme arrive à +12 s.

![Relire les quatre signaux](06-timeline.png)

## Reprise et provenance

Les vues ont été prises avant le redémarrage. Le [reçu de reprise](d-restart.json) confirme la conservation du dossier et de ses quatre empreintes après redémarrage de PostgreSQL, Evidence, Core et GAMMA. Le contexte absent est refusé deux fois en HTTP 503. La restauration depuis une sauvegarde reste à qualifier.

- Source `e4e006cff5cd36828135a31c550b767aaad444d3`
- Récepteur `cbc42307127be48cf0ae7f0c66b2051a6e1ddb0e`
- [Reçu du parcours](report.json) · `RUN-91376C7ED0197A8C` · `INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a`
- SHA-256 de l’archive D `94ccf7a54579427805586f1055b7e0d46256e1e566bbc75d027d2361c2d5917a`

Pour vérifier les octets et générer le fichier autonome, exécuter `python3 -I verify.py chemin/vers/17346012312.zip` dans ce dossier. La [première galerie](../845-50573774584/README.md) reste attachée à un autre Run.
