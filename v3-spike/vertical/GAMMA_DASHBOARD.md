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

## P0.30 — Lancement local hors ligne

Sur le serveur GAMMA de développement lié à 127.0.0.1, configurer avant démarrage GAMMA_OCI_UI=LAB_OFFLINE, GAMMA_OCI_STORE (chemin absolu du magasin privé), GAMMA_OCI_ACTIVE (digest actif), GAMMA_OCI_CANDIDATE (chemin absolu vers v3-spike/vertical du candidat de confiance #1196 à la révision 2ffdf919e60fb19ff157670b43f2cb5c30782abf) et GITHUB_SHA (révision de GAMMA). Les sources complètes de la PR avec le kit OCI sont requises. Le profil conteneur et les écouteurs dédiés aux collecteurs et à E17 sont exclus.

Dans Qualification RCA · Rejeu LAB, choisir Lancer les 3 campagnes hors ligne. La progression compte les fichiers de campagne produits avant consolidation. Le dernier rapport est conservé en mémoire jusqu’au lancement suivant ou à l’arrêt du serveur. Effacer retire le résultat de la vue sans arrêter le travail. Un autre navigateur local peut consulter le dernier rapport en ouvrant le panneau. Le navigateur ne choisit aucun chemin ni fournisseur. Pour les inférences réelles utiliser le lanceur LAB en ligne de commande.


## Catalogue OCI DEMO actif

Dans le centre des incidents, ouvrir **Catalogue OCI DEMO actif** sous les cartes de démonstration. La même configuration locale `GAMMA_OCI_UI=LAB_OFFLINE` est requise. L’API GET `/api/v1/gamma/demo/catalog` lit le magasin et la révision active, sans générer d’incident.

Le panneau affiche le nombre total de modules dans la configuration et le sous-ensemble des entrées exposées au catalogue. Les catégories séparent les scénarios guidés, instrumentés et historiques, les campagnes de qualification et la couverture déclarée. La recherche porte sur les noms des modules et leurs dépendances déclarées. Sélectionner une entrée pour voir son empreinte et la liste transitive des modules requis. Une entrée de qualification propose un lien vers le panneau de qualification existant.

La présence d’un module atteste uniquement sa présence dans le catalogue de configuration vérifié par le serveur. Elle n’atteste ni son exécution, ni sa couverture mesurée, ni une action autorisée. Une réponse non conforme, un digest actif devenu obsolète ou un serveur non configuré efface la liste. Actualiser le catalogue relit le magasin. Aucun POST n’est envoyé par cette vue.
