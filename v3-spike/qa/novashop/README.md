# NovaShop — profil de recette Docker Swarm

Sous-ensemble versionné du kit NovaShop v1.1: API métier, catalogue huit produits, PostgreSQL, Redis, Nginx, Prometheus, Blackbox et stockage S3 SeaweedFS. La page web est un profil de recette simplifié (pas le panier complet de l'archive). Grafana provisionné avec 22 panneaux et capture réelle en CI. L'autoscaler autonome complet reste dans le kit externe; pas d'équivalence binaire attestée. 

Exécuter uniquement sur un hôte LAB jetable et mono-nœud, ports 8080, 9090 et 3000 libres, sans données réelles. Les identifiants sont fictifs. Ne pas exposer les ports sur Internet. 

Le workflow PR crée un Swarm éphémère, vérifie la récupération Redis puis la disparition/remplacement d'une tâche API et la persistance métier. La campagne utilise l'adaptateur NovaShop existant et ne revendique ni action Worker, ni reçu Verify AIOPS, ni haute disponibilité de PostgreSQL.

## Stockage objet S3 — images, descriptions et vidéos
Le service `s3` utilise SeaweedFS 4.54 en mode mini, volume persistant `novashop_s3data` et bucket `novashop-media`. L'endpoint `http://s3:8333` reste interne à l'overlay. Les clés LAB sont exclusivement des identifiants fictifs. L'API Python lit les objets via S3 authentifié, sans cache des médias ; une panne S3 ne doit pas rendre le processus API non sain. Pas de réplication multi-hôte ni de sauvegarde attestée.

Après démarrage du stack et disponibilité du bucket, initialiser **explicitement** les 24 médias de démonstration (8 PNG originaux, 8 descriptions TXT, 8 objets MP4 contenant une courte vidéo de test) :
```bash
API=$(docker ps -q --filter label=com.docker.swarm.service.name=novashop_api | head -n1)
docker exec "$API" python /app/media_store.py seed
```
Le seed n'écrase pas les objets existants et n'est jamais lancé lors d'un redémarrage. Pour remplacer un média de test par un fichier local compatible (4 Mio maximum par objet dans ce profil de recette) :
```bash
docker exec -i "$API" python /app/media_store.py put-stdin products/1/image.png < image.png
docker exec -i "$API" python /app/media_store.py put-stdin products/1/description.txt < description.txt
docker exec -i "$API" python /app/media_store.py put-stdin products/1/demo.mp4 < demo.mp4
```
Les clés visibles par défaut sont `products/{1..8}/image.png`, `description.txt`, `demo.mp4`. Pas d'upload anonyme, ni de publication du port S3. Le proxy prend en charge les requêtes HTTP Range pour les vidéos courtes ; les gros fichiers, streaming S3 direct et droits fins relèvent d'une évolution ultérieure.

Recette physique (runner jetable exclusivement) : `python3 v3-spike/qa/novashop_s3_campaign.py --execute-lab`. Elle injecte la panne S3 par scale 0/1, vérifie les HTTP 503 des médias et les commandes PostgreSQL, compare SHA-256 avant/après y compris un objet témoin aléatoire non réensemencé, puis teste un objet absent (404) et sa restauration exacte. Le seuil de latence S3 est surveillé mais aucune injection de lenteur n'est revendiquée. Le rapport `s3.json` est une preuve de recette physique et de corrélation locale, pas un reçu Worker/Verify de production.

Les réponses 503 attendues sur `/api/media/` sont conservées par un upstream Nginx distinct : elles ne déclenchent pas l'éviction des réplicas API métier. La campagne contrôle la disponibilité du catalogue et des commandes avant et après les erreurs médias. Les lectures S3 et la sonde de santé ont un délai applicatif borné à 4 s ; le délai du proxy média est de 10 s.

## Lenteur réseau S3 (LAB)
Le proxy TCP `s3-latency` ajoute 800 ms à la première réponse de chaque connexion vers S3, sans changer les objets ni les métriques. Le trafic normal ne passe pas par lui. La campagne `novashop_s3_latency_campaign.py --execute-lab` redéploie les deux API vers ce proxy, mesure la latence et la disponibilité, vérifie les empreintes des trois médias et la commande persistante, puis rétablit l'endpoint direct. L'injection est réseau, pas une preuve de saturation disque. La qualification physique reste à confirmer.

## Digital Twin et publication historique S3
Le seed optionnel `v3-spike/kit/poc-seed-novashop.sql` ajoute 10 nœuds et 16 liens au Twin canonique du LAB source. Les liens fournisseur → capacité correspondent à la traversée de `/api/twin/impact`. Ils représentent une exposition potentielle, pas un état mesuré. Le préfixe Twin `NODE-CI-NOVASHOP-` est distinct des identités historiques `NODE-CI-ENT-NOVASHOP-` des événements ; une projection explicite relie les deux, sans étendre le Graph legacy. Les scénarios S3 affectent potentiellement images, textes et vidéos, pas directement les commandes. La CI publie les trois observations physiques historiques (indisponibilité, objet manquant et lenteur réseau) via Core/Evidence/Policy existants, puis relit le Twin et les Evidence après redémarrage. Pas de preuve d'une cause racine, pas d'action autorisée, pas de qualification GAMMA/Worker/IA. Les anciens incidents et leurs identités ne changent pas.

La publication Twin prend les deux rapports `s3.json` et `s3-latency.json`, vérifie séparément leurs empreintes SHA-256, contrôle les trois phases de la lenteur (stockage toujours joignable, médias inchangés, commande idempotente), et exige trois Runs distincts. Aucune nouvelle injection n'est nécessaire au-delà des campagnes déjà présentes.

## Revue IA historique des trois incidents S3
La recette réutilise le transport `dual_model_advisory`, les validations de reçus et les empreintes des modèles Ollama déjà utilisés par AIOPS. Le domaine `NOVASHOP_ARCHIVE_V1` (prompt E33_V1) ne juge que la comparaison numérique observée. Chaque cas est lié à son Run et à son Evidence vérifiée dans Core/Evidence, relus avant et après inférence. Les états UNKNOWN, DISPUTED, OBSERVATION_SUPPORTED ne prouvent ni causalité, ni fraîcheur opérationnelle, ni autorisation. `ai-review.json` référence les reçus du ledger IA SQLite existant (namespace NovaShop historique), conservé dans le répertoire privé de la recette ; aucune route GAMMA de relecture n'est encore intégrée. Le job ne qualifie la revue positive que si les six appels sont VALIDATED et les trois comparaisons soutenues. Les modèles sont démarrés après la recette physique afin de libérer les ressources NovaShop, sans nouvelle injection de panne.

Le ledger réutilise EnterpriseClock/InvocationLedger, réserve une tentative unique par Run avant l'inférence, refuse les mutations de l'Evidence et relit les reçus sans appeler les modèles après leur arrêt. La CI exporte la base du ledger et compare le rapport relu octet pour octet. La persistance sur l'installation distribuée reste à qualifier.

## GLPI natif : transfert des incidents historiques
La recette réutilise le profil GLPI 12.0.2 et le fixture natif existants. Trois tickets LAB ouverts, nommés `[SYNTHETIC] RUN-…`, sont créés par REST uniquement après relecture des Runs et Evidence dans Core. Chaque ticket contient le scénario, la mesure, le seuil, les identifiants et empreintes des preuves, RCA UNKNOWN et Policy DENY. La relecture exige un ticket unique par Run et compare les rapports avant/après redémarrage GLPI. Pas de modification de statut, d'ajout de suivi, de déclenchement Worker ni de réutilisation du workflow n8n LIVE historique. Les identifiants GLPI sont générés uniquement dans le runner jetable. Qualification à confirmer.

## n8n — référence historique NovaShop
Le workflow reprend la structure manualTrigger → HTTP Request et le mécanisme de credential temporaire de l'intégration V3 existante. Il lit exclusivement les trois liaisons Run/Evidence/ticket validées après redémarrage GLPI. La passerelle est sans identifiants Core/GLPI, sans réseau backend et sans route d'exécution. Quatre appels CLI (trois Runs et une répétition) doivent restituer exactement les mêmes reçus, et une nouvelle relecture GLPI doit rester identique. Ce chemin ne crée pas d'incident, ne constitue pas une admission et ne pilote pas Temporal. Qualification réelle non encore confirmée.

## Pré-action S3 — observation uniquement
La campagne S3 existante vérifie immédiatement avant le nettoyage opérateur le service Swarm exact (identité/version/spec, image, volume), les trois réponses 503, la fraîcheur Prometheus et PostgreSQL disponible. La preuve `preaction` ne délivre aucun droit d'action (`max_attempts=0`, DENY). Le nettoyage `finally` reste opérateur, y compris si la pré-action échoue. Aucun Worker ni Policy E32 n'est détourné. Le futur adaptateur devra disposer d'une admission dédiée et d'une vérification au point d'effet.

## E33_V2 — calibration de la revue IA
La première recette réelle E33_V1 (run 49029185216) valide quatre réponses, mais observe deux abstentions Analyst sur les métriques booléennes 0/1. E33_V2 clarifie les comparaisons strictes et le fait que zéro est une mesure valide. L'abstention et le désaccord restent disponibles, sans retry ni autorisation. Les reçus V1 restent lisibles. Une CI séparée rejoue uniquement l'inférence sur les trois archives figées par SHA-256 du run précédent ; ce résultat n'atteste ni une relecture des services en direct ni la persistance du ledger produit.

La qualification des modèles et celle de la persistance sont distinctes : une revue complète avec abstention (exit 1) déclenche néanmoins l'arrêt des modèles puis la relecture du ledger et la comparaison exacte. Le verdict positif demeure FAIL si les trois observations ne sont pas soutenues. Les erreurs incomplètes, expirations et corruptions ne sont pas acceptées. Aucun nouvel appel IA n'est effectué.

### Correction de l'appel CLI n8n 2.40.6
Le diagnostic du run 49032847038 confirme EXECUTE_1, code 1, zéro requête et zéro rejet de la passerelle. Le script docker-entrypoint.sh du tag n8n@2.40.6 exécute `n8n "$@"` : passer `n8n execute` derrière l'image répète le nom du binaire. Le driver utilise maintenant `--entrypoint n8n IMAGE execute ...` et laisse inchangés la passerelle, les contrats et les preuves. La qualification réelle doit confirmer cette correction.
