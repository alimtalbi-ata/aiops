# Simulateur SAN AIOPS V3 · LAB uniquement

Un service séparé et facultatif, hors du kit OCI signé. Trois profils de
simulation SAN : commandes de style Brocade FOS et Cisco MDS sur un modèle
de double fabric A/B, plus chemins iSCSI modélisés. Le moteur StorageCraft
est épinglé, sans dépendance npm et sans firmware constructeur. Le service
ne contacte ni équipement, ni cible iSCSI réelle, ni API d'un tiers.
Le même conteneur inclut des scénarios de baie pour quatre profils modélisés.

## Démarrer sur un hôte Docker Compose dédié au LAB

Depuis ce dossier, avec un compte habilité et un moteur LAB :

```bash
umask 077
mkdir .secrets
openssl rand -hex 32 > .secrets/sim_observer
openssl rand -hex 32 > .secrets/sim_controller
chmod 0444 .secrets/sim_observer .secrets/sim_controller
docker compose -p v3-san-sim-lab up --build -d --wait
docker compose -p v3-san-sim-lab exec -T san-sim node --input-type=module < smoke.mjs
docker compose -p v3-san-sim-lab exec -T san-sim node --input-type=module < array-smoke.mjs
```

Le dossier secret reste en 0700 ; les fichiers sont lisibles dans le
conteneur non-root et exclus du contexte de build. Ne les recopier ni dans
Git ni dans les journaux. Le smoke est à lancer une fois sur une instance
vide ; la première recette utilise deux Run préfixés `RUN-1A10`,
la recette des baies six Run préfixés `RUN-1A20`.
Pas de port hôte, pas de socket Docker, racine en lecture seule et réseau
Compose interne. Les états sont en mémoire : un redémarrage les efface ;
jusqu'à 32 Run sur une instance. Rien n'est ajouté au runtime standard.

## Contrat de raccordement

Endpoint interne `http://san-sim:8080`. Aucun routage vers la production.
Intégrer ultérieurement un lecteur AIOPS sur ce réseau privé avec **le
jeton observateur seul**. Ne pas monter le jeton contrôleur dans GAMMA,
Prometheus, n8n ou un Worker générique. Injecter/remettre en état le
modèle via le contrôleur LAB ; aucun raccord automatique à Policy/Worker
n'est livré ici et aucun shell libre n'est exposé.

| Accès | Méthode et route | Effet |
|---|---|---|
| Public dans le réseau interne | `GET /healthz` | Disponibilité du processus seulement |
| Observateur | `GET /v1/catalog` | Profils, cibles et sondes CLI autorisées |
| Observateur | `GET /v1/runs/{run}` | État, chemins, phase et révision |
| Observateur | `GET /v1/runs/{run}/events` | Journal synthétique JSON et ligne de style syslog, sans push UDP |
| Observateur | `GET /v1/runs/{run}/cli/{device}/{probe}` | Commande, stdout/stderr et code retour ; liste fermée |
| Observateur | `GET /metrics` | Scrape Prometheus ; nombre de chemins et révision par Run |
| Contrôleur LAB | `PUT /v1/runs/{run}` | Corps `{"profile":"fc"}` ou `{"profile":"iscsi"}`. Jamais de reset d'un Run existant |
| Contrôleur LAB | `POST /v1/runs/{run}/fault` puis `/restore` | Une transition du modèle, avec `{"revision":1}` puis `{"revision":2}` |

Hormis `healthz`, envoyer le jeton du rôle dans `Authorization: Bearer …`.
Les mutations exigent `Content-Type: application/json`. Utiliser un Run
au format `RUN-0123456789ABCDEF`. Un Run extérieur, une sonde inconnue,
un jeton du mauvais rôle et une mutation périmée sont refusés. Les
observations CLI, le journal et les métriques sont dérivés du même Run et
de son état. Un lecteur Verify peut mesurer à nouveau le modèle :
**2→1→2** après restauration et **2→1→1** en cas de refus ou d'absence
de restauration. Ce n'est pas une validation physique d'I/O.

## Scénarios de baie

Créer un Run avec `{"profile":"powermax","scenario":"replication-link"}`.
Profils du modèle : `powermax`, `powerstore`, `flasharray`, `ontap`.
Les sorties CLI sont explicitement neutres (`lab-array`), pas des
réponses natives de ces marques. La cible de lecture est `lab-array-01`.

| Scénario | Sonde CLI | Condition à vérifier |
|---|---|---|
| `capacity` | `capacity` | Relire les octets libres et le seuil, pas seulement la fin de l'intervention |
| `path-loss` | `paths` | Deux chemins à nouveau actifs |
| `replication-link` | `replication`, `copies` | Lien restauré, puis retard effectivement revenu dans le RPO |
| `replication-lag` | `replication` | Le lien reste disponible, le retard redescend sous le RPO |
| `snapshot-failure` | `snapshots` | Nouveau snapshot local réussi et âge de la dernière réussite remis à jour |
| `snapshot-copy-lag` | `snapshots`, `copies` | Snapshot local réussi possible alors que la copie distante est hors RPO |

Pour les scénarios de réplication, `restore` ne réduit pas le retard : le
Run passe à `CATCHING_UP`. Le contrôleur LAB appelle ensuite
`POST /v1/runs/{run}/converge` avec la révision courante pour simuler la
fin du rattrapage. Une lecture séparée peut alors confirmer le retour
dans le RPO. Les compteurs, sorties CLI et journaux portent le même Run
et la même révision. `scenario_type: null` indique l'absence de
correspondance canonique vérifiée, pas la création d'un identifiant
AIOPS supplémentaire.

## Pas dans cette livraison

Simulate ONTAP et Cisco CML sont des environnements externes à brancher
séparément avec leurs images/licences officielles. Aucun backend, CLI ou
SDK constructeur n'est exécuté pour les quatre profils de baie. Pas de SSH
exposé, ni de faux endpoint constructeur. Aucun kit OCI signé ou incident
métier n'est rejoué.

## Option : façade mock API sur un réseau de lecture séparé

Créer en plus le jeton de lecture de la façade, avant son premier démarrage :

```bash
umask 077
openssl rand -hex 32 > .secrets/mock_api_reader
chmod 0444 .secrets/mock_api_reader
docker compose -p v3-san-sim-lab -f compose.yml -f compose.mock.yml up --build -d --wait
```

Le moteur reste sur le réseau interne sim ; la façade est la seule à
rejoindre aussi collector. Elle ne reçoit pas le jeton contrôleur.
Voir [contrat API](MOCK-API.md) et [plan de raccordement](PLAN-INTEGRATION-AIOPS.md).

## Lecteur AIOPS LAB, à invoquer explicitement

Le fichier `compose.observer.yml` ajoute un lecteur éphémère au **seul**
réseau collector, avec le seul secret `mock_api_reader`. Il émet un reçu
JSON de collecte (SHA-256 du paquet lu, Run, instance, révision, signaux
et type d'incident candidat ou null) ; aucune écriture Core/Evidence
et aucune remédiation. À utiliser sur le stack mock déjà lancé :

```bash
docker compose -p v3-san-sim-lab -f compose.yml -f compose.mock.yml -f compose.observer.yml \
  --profile collect build storage-observer
docker compose -p v3-san-sim-lab -f compose.yml -f compose.mock.yml -f compose.observer.yml \
  --profile collect run --rm --no-deps -T storage-observer PROFILE RUN INSTANCE REVISION
```

Récupérer INSTANCE et REVISION dans le bundle de la façade. En cas de
réponse invalide, de révision périmée ou de redémarrage du moteur, la
commande échoue sans émettre de reçu. Ce reçu de LAB n'est pas encore
une Evidence Core ; le raccord au catalogue et à l'ingestion est une
étape séparée. Aucun port hôte supplémentaire ni démarrage par défaut.

## Recette élargie, sans équipement réel

La CI déroule quatre profils de baie × six familles de pannes en parallèle.
Chaque cas vérifie le changement attendu, le refus d'une écriture par
l'observateur, l'absence de mutation après un refus, et le retour à l'état
attendu. La réplication et la copie distante restent en rattrapage tant
que le modèle n'a pas reçu la transition distincte de convergence. Une
course de quatre injections sur la même révision accepte exactement une
mutation. À 32 Run, une création supplémentaire est refusée.

La recette lance aussi un faux serveur HTTP jetable en loopback du lecteur
pour contrôler douze réponses invalides (source étrangère ou ancienne,
RPO/capacité/chemins contradictoires, HTTP indisponible, redirection,
JSON invalide et réponse trop volumineuse). Aucune ne doit émettre de
reçu et le lecteur ne suit aucune redirection.

`matrix-smoke.mjs` suppose une instance jetable qui contient seulement les
cinq Run créés par `mock-seed.mjs`. Ne pas le lancer sur un LAB en cours
de démonstration ; la recette utilise délibérément les 32 emplacements.

## Préparer une preuve Evidence de LAB, sans l'envoyer

Ajouter `--prepare-evidence` à la commande du lecteur. Elle produit un
paquet `STORAGE_EVIDENCE_DRAFT_ONLY` avec `evidence_request` au format du
POST Evidence existant, mais **n'effectue aucun POST**. Le paquet conserve
les octets exacts de la réponse mock en Base64, leur SHA-256, le Run du
simulateur, l'identité de son instance et la révision. La même lecture
donne le même identifiant externe et le même payload ; l'heure de collecte
est séparée du payload. La confiance vaut 1 uniquement pour cette
observation simulée, sans diagnostic ni preuve d'E/S.

Le Run du simulateur reste `sim_run_id` ; aucun `provenance.run_id`
Core n'est inventé. Un profil de scénario non mappé conserve un type
candidat nul. Faire autoriser et vérifier le lien vers un vrai Run
AIOPS dans une recette LAB séparée avant toute publication.

## Profils NAS séparés des baies bloc

Les profils `ontap-nas` (NetApp), `flashblade` (Everpure) et `powerscale`
(Dell OneFS) partagent un modèle de services fichiers indépendant des
chemins SAN. Six scénarios par profil : NFS indisponible, SMB indisponible,
quota saturé, échec de snapshot, lien de réplication coupé et retard avec
lien actif. La reprise du lien et le retour dans le RPO sont deux étapes.
Les signaux NFS et SMB sont indépendants. Aucun partage NFS/SMB réseau,
API constructeur ni E/S physique n'est fourni par cette simulation.

Créer un Run du contrôleur avec par exemple
`{"profile":"flashblade","scenario":"nfs-unavailable"}`. Les preuves
du même état s'observent via CLI `lab-nas`, événements, métriques
`aiops_nas_sim_*` et vues filtrées de la façade. **FlashBlade n'est pas
FlashArray ; `ontap-nas` est distinct du profil ONTAP générique
précédent**. La recette couvre 18 combinaisons et vérifie les trois profils
à travers la façade. Le lecteur de collecte accepte ces trois profils
et le mode --prepare-evidence à l'identique, en liant octets et empreinte
au Run, à l'instance et à la révision. Les signaux NAS ne portent pas
d'indicateurs FC : disponibilité NFS/SMB, quota en octets, snapshot,
réplication et RPO. Un lien de réplication disponible avec retard
ne vaut pas un rétablissement. Le scénario de réplication NAS sans type
canonique concordant conserve un type candidat nul.
Aucune publication Evidence ni activation dans le kit principal.


## Catalogue multiconstructeur versionné pour GAMMA (métadonnées uniquement)

`python3 multivendor_catalog.py` produit `aiops.demo.storage-catalog.v1` avec 24 scénarios bloc et 18 NAS, et référence trois profils SAN. Chaque entrée est `LOGICAL_MODEL` et les qualifications I/O réelle, Evidence Enterprise, Verify Enterprise et lecture GAMMA sont `false`. Aucune panne ni Evidence n'est exécutée ou publiée par ce générateur ; GAMMA ne le charge pas encore.

Test ciblé : `cd v3-spike/kit/san-sim && python3 -m unittest -v test_multivendor_catalog.py`.


### Ouvrir le catalogue Demo hors ligne

Après extraction et vérification de la signature du paquet OCI Demo, dans son répertoire : `python3 serve_storage_catalog.py --port 18083`, puis ouvrir `http://127.0.0.1:18083/` sur le poste local. Le serveur ne se lance pas par défaut, ne publie que l'interface et son JSON, et refuse POST/PUT/DELETE. Le fichier `gamma-storage-view.json` doit provenir du paquet vérifié ; ne pas lancer ce serveur sur un répertoire non fiable. Cette interface **n'est pas** encore un onglet de GAMMA Enterprise et ne constitue pas une preuve de qualification runtime.


### Jouer une sélection depuis le paquet Demo vérifié

Sur une installation Demo Storage déjà démarrée, avec la clé publique
indépendamment approuvée fournie dans `DEMO_TRUSTED_PUBLIC_KEY` :

```bash
bash addonctl.sh play --scenario storage.block.ontap.path-loss > ontap-path-loss.json
bash addonctl.sh play --scenario storage.nas.ontap-nas.quota-saturated --stop-at-fault > ontap-quota-fault.json
```

La commande utilise le contrôleur existant dans le seul projet Compose
`aiops-demo-lab`, puis le lecteur éphémère avec son secret de lecture
distinct. Elle produit les brouillons Evidence des révisions BASELINE,
DEGRADED, CATCHING_UP si nécessaire, RESTORED (ou s'arrête explicitement
à DEGRADED). Le symptôme est vérifié indépendamment du libellé de phase.
Pas de port hôte, pas de pull ni build de l'observateur. Ce reçu de
simulation ne crée aucun Run Enterprise, ne confirme aucun type canonique
et n'autorise aucune action Enterprise ni I/O réelle.

Chaque exécution crée un Run distinct. L'instance conserve au plus 32 Run ;
aucune suppression ou réinitialisation automatique. Après une erreur ou
réponse ambiguë, noter le Run indiqué et inspecter l'état avant de
rejouer ; aucune relance automatique et aucun rollback implicite.


## Learn : enregistrement d'apprentissage après un play (maillon de la boucle)

Le premier maillon fonctionnel manquant de la boucle
Analyst → Critic → Policy → Temporal Worker → Verify → Learn pour les
scénarios de stockage était l'absence de persistance d'apprentissage après
un play (succès ou interruption). Le module `storage_learn.py` comble ce
maillon : il prend le reçu de `play` et persiste un enregistrement
d'apprentissage borné (scénario, famille, profil, phase finale, cause
d'interruption le cas échéant), sans retry, sans ingestion Enterprise,
sans admission d'incident canonique et sans `production_authorized`.

### Fichiers

| Fichier | Rôle |
|---|---|
| `storage_learn.py` | `learn_from_play(receipt, scenario_id)` et `read_learn(run)` ; écrit un enregistrement JSON dans `learn/<RUN>.json` |
| `test_storage_learn.py` | 3 tests : apprentissage après play réussi, apprentissage après interruption (refus), refus du scénario inconnu |

### Contrat de l'enregistrement d'apprentissage

Chaque enregistrement est classé `SYNTHETIC_LAB_LEARNING_RECORD` et porte :
`schema`, `scenario_id`, `family` (block=SAN ou nas=NAS), `profile`,
`simulator_scenario`, `sim_run_id`, `complete`, `last_observed_phase`,
`final_phase`, `cause`, `enterprise_ingested` (false),
`canonical_incident_admitted` (false), `physical_io_verified` (false),
`production_authorized` (false), `learned_at`.

Il couvre les familles du catalogue versionné (SAN via `block`, NAS via
`nas`) et est conçu pour rester extensible aux familles NovaShop, S3 et
Datacenter sans toucher aux images OCI ni au cycle Docker. Aucune preuve
d'I/O physique ni de qualification Enterprise n'est prétendue.

Test : `cd v3-spike/kit/san-sim && python3 test_storage_learn.py`.


## Learn : enregistrement d'apprentissage après un play (maillon de la boucle)
