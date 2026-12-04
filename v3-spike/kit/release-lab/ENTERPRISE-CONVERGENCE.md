# Enterprise — cartographie de convergence CENTRAL (04/12/2026)

Analyse statique exhaustive des arbres Git non tronqués. Source Enterprise qualifiée LAB : `c1e4a4f4b371fcdf7b9ce409b401d99fc668e09d` (run 47369546120). Merge #1035 : `bd9c4bd59e762a65184ebc07844cdc13efe40d1f`. CENTRAL : `ef8dc21b052416f2e1fdc9e5dba449b464505fe4`. #1037 : `5c8541497de3da5adf5c34b598050d1195954957`.

**Aucun transfert de PASS, aucune fusion, aucune autorisation de production.**

Comparaison directe des objets Git (SHA, mode, type), pas seulement des commits depuis l'ancêtre commun. Le candidat Enterprise a 59 fichiers ajoutés, 46 modifiés et aucune suppression par rapport au merge #1035. Par rapport à CENTRAL : 75 ajoutés, 49 modifiés, aucune suppression. Par rapport à #1037 : 58 ajoutés, 45 modifiés, aucune suppression. L'absence de suppression ne prouve pas l'absence de régression.

| Domaine | Ajoutés | Modifiés | Supprimés |
|---|---:|---:|---:|
| CI | 13 | 10 | 0 |
| App | 2 | 3 | 0 |
| Kit | 5 | 17 | 0 |
| QA | 26 | 3 | 0 |
| Vertical | 13 | 13 | 0 |

## Réconciliation spécifique #1037

Différences #1037 par rapport à son parent logique #1035 head ; identité blob/mode, pas certification comportementale :

| Fichier | Présence dans Enterprise |
|---|---|
| `.github/workflows/v3-e32-local-verify-monotonic.yml` | Différent : revue à effectuer |
| `.github/workflows/v3-e32-product-worker.yml` | Différent : revue à effectuer |
| `v3-spike/vertical/dependency_admission_journal.py` | Identique octet pour octet / mode |
| `v3-spike/vertical/recovery_verify.py` | Différent : revue à effectuer |
| `v3-spike/vertical/test_dependency_policy_preflight.py` | Identique octet pour octet / mode |

## Ordonnancement C/D/CENTRAL

1. Préserver le tuple #1035 et la décision indépendante de D ; aucune fusion anticipée.
2. C utilise [manifest JSON](enterprise-convergence-manifest.json) pour examiner les écarts et les intersections avec #1037. Réutiliser les objets existants, ne pas recréer les composants.
3. D choisit les seules preuves manquantes sur le tuple cible ; le run Enterprise ne valide pas automatiquement les autres branches.
4. Prometheus/Grafana et n8n restent des extensions distinctes ; ne pas les rendre prérequis du candidat Enterprise déjà démontrable. Éviter la multiplication de variantes de runtime.
5. Conserver les archives OCI en espace privé autorisé ; pas de publication de données brutes dans le dépôt public.

Aucun nouvel essai produit ; cet inventaire ne garantit ni une fusion sans conflit ni la qualification L4.

## Revue des trois différences #1037 (comparaison Git directe)

- `v3-e32-local-verify-monotonic.yml` : une seule différence de déclenchement, ajout de la branche po-qualified-lots-convergence-20261203 ; aucun changement de test.
- `v3-e32-product-worker.yml` : quatre conditions étendues à la branche GAMMA all-modeled-twin-links, avec modèles réels et restart imposés. Pas de modification des commandes de recette dans ce diff.
- `recovery_verify.py` : ajout de verify_enterprise_proxy_fixture (73 lignes ajoutées au diff), aucune suppression ni modification du code E32 préexistant. La fonction ajoutée lie owner, admission, reçu, contexte, revue et horloges ; Verify local ne déclare ni causalité indépendante, ni action autorisée, ni Learn éligible. Ne pas confondre avec la preuve L4.

Conclusion statique : les trois écarts sont des extensions, pas des réimplémentations concurrentes d'E32. Préserver les cinq changements #1037 dans la convergence ; C vérifie les parents et le tuple réel, D décide de la qualification strictement nécessaire. Aucun merge effectué.

## Extensions non bloquantes : preuves conservées

- n8n source 8ba28838, run 47382859219, artefact 15866010468 : SHA256 13bf17614e90483288dc81ce0bb3903f930b9c9e335b5bedbab02cee564b035f, CRC PASS. Trois incidents et Runs distincts, SQL PASS, zéro reçu d'exécution. CLI non certifiée (sortie vide ou hors borne selon le contrôle, distinction non établie). Ne pas relancer uniquement pour obtenir un reçu CLI sans nouvelle stratégie de preuve.
- Observabilité source d27a3140, run 47382332954, artefacts 15865272024 et 15865580954 : SHA256 et CRC PASS, 5 cibles, 10 métriques, comptages SQL inchangés. Aucun PNG valide. Diagnostic JS Prometheus : Invalid language tag: en-US@posix. Grafana timeout sans cause précise. Correctif 15ae13b8 locale en-US explicite et phase diagnostique, soumis à qualification distincte. Aucune preuve transférée à Enterprise.
