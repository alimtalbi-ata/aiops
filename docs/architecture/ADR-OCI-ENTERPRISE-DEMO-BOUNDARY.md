# ADR — OCI Enterprise autonome et OCI Demo optionnelle

**Date :** 2026-12-20  
**Statut :** décision d'architecture à appliquer aux nouveaux travaux ; qualification d'intégration encore requise.  
**Portée :** AIOps V3 Enterprise, Demo LAB, packaging, intégration et recette.

## Décision non négociable

1. **OCI Enterprise est le cœur autonome de la solution.** Son installation, son démarrage, sa mise à niveau, sa qualification et son exploitation ne dépendent jamais de l'OCI Demo, de ses images, de ses volumes, de ses scénarios ni de sa disponibilité.
2. **OCI Demo est une seconde distribution OCI, indépendante et facultative.** Elle s'adapte à l'Enterprise déjà installé via des interfaces explicites et versionnées. Elle ne remplace ni ne reconstruit les services du cœur.
3. **Dépendance à sens unique :** Demo → contrats publics Enterprise. Aucune dépendance Enterprise → Demo.
4. **Cycle de publication séparé :** BOM, manifestes, signatures, SBOM, archives, reçus, CI et versions distincts pour Enterprise et Demo. Une recette d'interopérabilité valide la paire de versions.
5. **Aucune modification implicite :** installer, mettre à jour ou désinstaller Demo ne doit ni recréer, ni arrêter, ni migrer, ni effacer les conteneurs, données, volumes, bases ou configurations Enterprise.

## Périmètres

**Enterprise :** Core, Evidence, Twin, Analyst/Critic, RAG, Policy, Worker, Temporal, Verify, Learn, GAMMA, observabilité, interfaces d'intégration ITSM et orchestration. Les services tiers éventuellement fournis dans le produit Enterprise restent gouvernés par son BOM.

**Demo :** simulateurs SAN/NAS/array/réseau, scénarios Datacenter, NovaShop et ses dépendances de démonstration, générateurs de charge, jeux de données et déclencheurs de pannes. Les composants de démonstration peuvent être éphémères ; ils ne sont pas requis pour démarrer Enterprise.

## Contrat d'installation et de compatibilité

- Préflight Demo **lecture seule** : identifier la version Enterprise, ses capacités et ses endpoints autorisés ; comparer à une matrice de compatibilité versionnée ; refuser proprement une combinaison incompatible.
- Ne pas supposer de noms de conteneurs, de réseaux Compose, de chemins hôtes, de ports ou de credentials codés en dur. Les valeurs sont découvertes par contrat ou fournies explicitement.
- Projets Compose, secrets, volumes, noms de ressources et ports de Demo séparés. Réseaux partagés seulement sur opt-in explicite et avec permissions minimales.
- Demo ne possède pas le socket Docker Enterprise, les volumes de bases Enterprise, ni de droits d'administration sur le cœur.
- Les incidents Demo sont ingérés via les APIs/événements Enterprise existants ; les Run IDs, Evidence IDs, décisions, reçus Worker/Temporal et Verify restent traçables sans code spécifique Demo dans le moteur.
- Les capacités absentes déclenchent un mode dégradé explicite ou un refus ; jamais de contournement des règles Policy/HITL.
- Les mises à niveau Enterprise respectant les contrats n'imposent pas de reconstruction Demo ; les changements incompatibles exigent une nouvelle matrice de compatibilité et une recette ciblée.

## Critères d'acceptation et preuves minimales

| ID | Critère | Preuve exigée |
| --- | --- | --- |
| ENT-01 | Enterprise s'installe et fonctionne sans Demo | installation à froid et santé des services, BOM signé Enterprise seul |
| DEM-01 | Demo s'installe sur Enterprise déjà opérationnel | préflight compatibilité et démarrage de ses seuls services |
| DEM-02 | Demo ne redéploie pas Enterprise | comparaison avant/après des IDs, digests, volumes et configurations Enterprise |
| DEM-03 | Incident Demo traverse la chaîne Enterprise | un Run corrélé avec Evidence, diagnostic, décision, action si admise, Verify et Learn si éligible |
| DEM-04 | Désinstaller Demo laisse Enterprise intact | invariants Enterprise avant/après et persistance des données |
| DEM-05 | Mises à jour et refus incompatibles maîtrisés | matrice de versions, cas compatible et refus fail-closed |
| OCI-01 | Artefacts autonomes et vérifiables | deux BOM/signatures/SBOM/reçus distincts, plus reçu d'interopérabilité |
| SEC-01 | Pas d'escalade ni d'accès implicite aux ressources du cœur | inspection des montages, réseaux, ports, identités et permissions |

Les preuves doivent être liées au SHA source, au digest d'archive, aux images et aux identifiants de Run. Réutiliser les preuves historiques pour les éléments inchangés ; ne rejouer que les tests strictement nécessaires.

## Gouvernance et PR existantes

- **#1136** : propriétaire de la fabrication de l'addon Demo. Ne pas modifier sa branche ni reproduire ses simulateurs ; lui demander d'aligner le packaging et la recette sur cet ADR.
- **#1135 / #843** : inventaire historique à réutiliser ; ne pas confondre code archivé et fonction intégrée.
- **#1134** : Grafana Enterprise : un changement de source n'est pas une preuve de livraison dans le bundle signé.
- **#1130** : convergence des lignées Enterprise, sans fusion aveugle des reçus d'autres SHA.
- **CENTRAL** : arbitre les interfaces, versions et matrice de compatibilité.
- **A/B** : assurent l'expérience et la chaîne incident du cœur sans couplage aux simulateurs.
- **C** : assure adaptateur, découverte, coexistence et contrats.
- **D** : contre-audit indépendant des deux distributions et de leur interopérabilité.

## Interdictions de conception

- Ajouter Demo comme dépendance obligatoire au Compose Enterprise.
- Introduire les scénarios, les simulateurs ou des credentials Demo dans le démarrage du cœur.
- Réutiliser ou supprimer les volumes Enterprise pendant le cycle de vie Demo.
- Promouvoir une preuve de build OCI en qualification d'installation ou de runtime.
- Confondre simulation, mesures physiques, décision IA et règle déterministe dans l'interface.

## État au 20/12/2026

Le producteur Enterprise OCI #50654416833 est SUCCESS mais son reçu ne qualifie pas encore à lui seul l'installation/runtime complet. L'addon #1136 est en cours de fabrication, avec des preuves partielles et sans qualification de coexistence globale. **Aucune qualification de la paire Enterprise + Demo n'est revendiquée par ce document.**

## Ordre de réalisation

1. Geler les contrats publics Enterprise et inventorier les interfaces réellement disponibles.
2. Produire le manifeste de compatibilité Demo et le préflight en lecture seule.
3. Installer l'addon dans un projet isolé sur un Enterprise déjà opérationnel.
4. Exécuter un parcours E2E réaliste et vérifier les invariants avant/après.
5. Publier les deux distributions et le reçu d'interopérabilité, sans modifier l'Enterprise pour rendre Demo installable.
