# GAMMA — Tableau de qualification IA et RAG

Dans le workflow GAMMA independent RCA regression, télécharger l’artefact gamma-e25 de la révision choisie. Ouvrir Qualification RCA · Rejeu LAB dans GAMMA et importer dashboard.json. Le fichier reste dans le navigateur. Les anciens fichiers qualification.json restent lisibles.

Chaque ligne du tableau correspond à 24 variantes. IA couvre la piste numérique et ses signaux, RAG le choix contraint et sa citation, E25 la pertinence des guides pour les deux rôles et la chronologie. Ouvrir le filtre IA/RAG puis une variante pour revoir le statut, les détails déclarés et les preuves de référence. Un écart E25 signifie qu’au moins un des trois contrôles a échoué. Les erreurs de format ou d’exécution sont classées parmi les résultats incomplets.

Pour réassembler des résultats depuis v3-spike/vertical avec la même révision et les rapports produits par les programmes de qualification :

```bash
GITHUB_SHA=$(git rev-parse HEAD) python gamma_dashboard.py --advisory advisory.json --rag rag-offline.json --e25 e25-offline.json > dashboard.json
```

Omettre une option signale un rapport absent. Les rapports E25 doivent inclure input_by_context. Les rapports CI hors ligne portent NOT_RUN. Aucun résultat n’atteste l’identité du fournisseur ni la provenance du fichier. Les détails proviennent du rapport, les signaux et guides de référence du rejeu synthétique. LAB, PROD DENY, L4 HOLD.

## P0.28 — Synthèse des campagnes

Dans l’artefact gamma-e25, importer dashboard.json comme précédemment. Pour intégrer des exécutions LAB, ajouter à la commande ci-dessus les options suivantes, avec les fichiers de la même révision :

```bash
--extended extended/extended.json --differential differential/differential.json --uncertainty uncertainty/uncertainty.json
```

Les 203 et 60 essais évaluent séparément le choix des guides et la chronologie sur les réponses complètes des deux rôles. Les 150 essais d’abstention évaluent uniquement les décisions valides de l’Analyst, y compris si le Critic échoue ensuite. Les colonnes peuvent donc se recouper. Vérifier la couverture avant de comparer les proportions. Aucun taux global ne mélange ces tâches. Un tiret indique une absence de mesure ou une métrique sans objet. Les campagnes hors ligne ne fournissent aucune estimation de la justesse réelle.
