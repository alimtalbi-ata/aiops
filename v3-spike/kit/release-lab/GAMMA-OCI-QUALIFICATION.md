# Qualification GAMMA depuis l’add-on OCI DEMO

Les trois modules qualification-extended, qualification-differential et qualification-uncertainty décrivent les campagnes et les empreintes des scripts principaux. Le magasin OCI n’exécute aucun fichier. Les sources GAMMA de cette révision, Python 3.12, les données LAB et le candidat de confiance #1197 à la révision 077328de1b4ae9cfdab93e0097d0c0468a3680c9 doivent être disponibles séparément. Vérifier la révision du candidat avant de charger ses modules Python.

Depuis la racine du dépôt, après installation de la configuration DEMO dans un magasin LAB privé, utiliser son chemin absolu STORE et le champ active du reçu d’installation comme ACTIVE. Choisir un répertoire de résultats inédit.

```bash
export GITHUB_SHA=$(git rev-parse HEAD)
python3 v3-spike/kit/release-lab/demo_addon_qualify.py "$STORE" "$CANDIDATE_ROOT/v3-spike/vertical" qualification-01 --expected "$ACTIVE"
```

Importer qualification-01/dashboard.json dans Qualification RCA · Rejeu LAB. Pour une campagne seule, ajouter --only extended, --only differential ou --only uncertainty. Les campagnes absentes restent distinctes des cas sans réponse. La CI construit un OCI temporaire, active sa configuration puis lance les trois campagnes hors ligne. Les 413 essais restent NOT_RUN.

Pour les appels réels, ajouter --live-lab uniquement dans le LAB configuré selon GAMMA_COLLECT.md. Les parcours historiques de 24 cas ne sont pas exécutés dans ce mode. Le code 2 signale au moins une campagne réelle incomplète, même si d'autres cas ont une réponse valide. Les rapports partiels sont conservés et les campagnes concernées figurent dans addon.incomplete. Le code 0 signifie que chaque cas demandé a une paire complète ou une abstention validée, pas que chaque réponse est juste. Consulter les rapports par campagne. Si la configuration active change, le lanceur refuse de publier le tableau final. Aucun modèle, binaire ou déploiement n’est inclus.

## Pilotage depuis GAMMA (P0.30.1)

Sur le serveur LAB loopback existant, activer explicitement `GAMMA_OCI_UI=LAB_OFFLINE` et renseigner `GAMMA_OCI_STORE`, `GAMMA_OCI_CANDIDATE`, `GAMMA_OCI_ACTIVE` et `GITHUB_SHA` selon les prérequis ci-dessus. Dans **Qualification RCA · Rejeu LAB**, lancer les trois campagnes ou sélectionner Scénarios et incidents (203), Diagnostics concurrents (60), Abstentions et ambiguïtés (150).

Le POST vide sur `/api/v1/gamma/qualification` conserve le contrat same-origin et `X-Gamma-Lab: offline`. L'en-tête facultatif `X-Gamma-Campaign` accepte uniquement `all` (par défaut), `extended`, `differential`, `uncertainty`. Une valeur invalide ou dupliquée est refusée (400) ; une exécution concurrente retourne le travail actif (409). Le GET retourne son identifiant, les campagnes sélectionnées et la progression `done/total` basée sur les rapports de campagne produits. Une consolidation est nécessaire avant publication du tableau. Le rapport est vérifié contre la sélection, la révision, le digest OCI demandé et les compteurs hors ligne.

Les campagnes non sélectionnées sont affichées comme absentes ; les essais sélectionnés sont préparés, mais demeurent NOT_RUN pour l'inférence. Les compteurs de progression ne mesurent ni la justesse des diagnostics ni l'avancement individuel des inférences. L'état est limité au dernier travail en mémoire ; l'historique persistant et les appels réels restent hors périmètre de cette évolution. Les modules OCI et les binaires applicatifs ne changent pas. LAB uniquement, PROD DENY, L4 HOLD, CENTRAL inchangée.

## Historique local des qualifications (P0.30.2a)

L'historique est facultatif. Pour l'activer, créer un répertoire **dédié**, absolu, privé (mode 0700, propriétaire du serveur LAB), distinct du magasin OCI et des sources du candidat, puis définir `GAMMA_OCI_HISTORY` sur ce chemin avant de démarrer le serveur LAB loopback. Sans ce paramètre, le comportement en mémoire de P0.30.1 est conservé. Un répertoire non conforme ou un lien symbolique est refusé.

Le serveur conserve les 20 derniers rapports hors ligne vérifiés et terminés dans une base SQLite locale (mode 0600, limite de 2 Mo par rapport). L'identifiant de travail, la sélection, la révision source, l'empreinte OCI et la date UTC sont associés au rapport dans une transaction, avec une empreinte de cohérence du contenu relue à l’ouverture. Une erreur d'écriture empêche la publication comme réussite. Les travaux interrompus ou échoués ne sont pas archivés. La liste survit au redémarrage du serveur ; elle ne reprend pas une exécution interrompue.

Depuis **Qualification RCA · Rejeu LAB**, utiliser **Actualiser l’historique LAB** puis ouvrir le rapport voulu. Le GET existant accepte l'en-tête facultatif `X-Gamma-History` : `list` pour les métadonnées, ou l'identifiant hexadécimal (24 caractères) pour un rapport précis. Aucune écriture ni exécution via ce GET. Les rapports historiques sont relus contre leur propre révision et digest, non ceux de l'OCI courant ; un format incompatible est refusé. Ils restent NOT_RUN pour l'inférence, ne prouvent pas la justesse réelle des modèles et ne sont pas une attestation cryptographique.

Le stockage est hors OCI (aucun nouveau binaire/layer). LAB uniquement, PROD DENY, L4 HOLD, CENTRAL inchangée. La progression par scénario et la comparaison de résultats d'inférence réelle restent hors de cet incrément.

### Intégrité de la liste et export du rapport

La liste des archives vérifie également l'empreinte liant métadonnées et contenu de chaque rapport avant affichage ; une incohérence refuse la liste entière (503), sans afficher de révision douteuse. **Exporter le rapport JSON** télécharge localement le rapport validé actuellement affiché, y compris un rapport historique, avec sa révision dans le nom du fichier. Le bouton est désactivé après effacement ou échec de validation. L'export ne déclenche aucun nouveau travail ni aucune inférence. Le contrôle HTTP vérifie la réouverture des quatre rapports après création d'un nouveau serveur avec le même répertoire privé.

## Parcours opérateur après les trois installations LAB

Le workflow v3-poc-lab-kit-install.yml enchaîne les installations préparées,
l’activation de la configuration OCI dans un magasin neuf et la qualification
hors ligne. Pour reproduire la dernière partie, extraire les répertoires
install-1 à install-3 de l’artefact v3-prepared-lab-kit dans RECEIPTS.
Utiliser les sources DEMO de la révision source_sha des reçus, et une copie
Git propre du candidat indiqué ci-dessus dans CANDIDATE_ROOT. LAYOUT, STORE
et OUTPUT désignent trois chemins distincts et neufs.

```bash
set -eu
export GITHUB_SHA=$(git rev-parse HEAD)
kit=v3-spike/kit/release-lab
python3 "$kit/demo_addon.py" build "$LAYOUT" >/dev/null
activation=$(python3 "$kit/demo_addon_install.py" install "$LAYOUT" "$STORE" --expected NONE --environment LAB)
active=$(printf '%s' "$activation" | python3 -c 'import json,sys; print(json.load(sys.stdin)["active"])')
python3 "$kit/demo_addon_qualify.py" "$STORE" "$CANDIDATE_ROOT/v3-spike/vertical" "$OUTPUT" --expected "$active" --lab-receipts "$RECEIPTS"
```

Lire operator.json dans OUTPUT et importer dashboard.json dans GAMMA.
Le statut BLOCKED conserve la dernière étape engagée. Vérifier les reçus
et leur révision pour INSTALL_RECEIPTS, le dépôt candidat pour ENTERPRISE_SOURCE,
le digest actif et les modules pour OCI_ACTIVE, les tests du routeur pour
DGX_ROUTING_OFFLINE et les variables LAB pour DGX_LAB_PROFILE. Après correction,
relancer uniquement la qualification avec un autre OUTPUT et le même digest
si le magasin est inchangé.

OFFLINE_ONLY indique que les fournisseurs ont été simulés pour le test de
routage et que les campagnes restent non exécutées. Le contrôle vérifie les
déclarations des reçus sans authentifier leur émetteur. Les installations CI
sont jetables. Aucun service en fonctionnement n’est attesté par ce rapport.

En LAB équipé et configuré selon GAMMA_COLLECT.md, ajouter explicitement
--live-lab à la dernière commande. INCOMPLETE (code 2) conserve les résultats
partiels. COLLECTED confirme une collecte terminée. Consulter les écarts,
la couverture et les fichiers replay.json avant de conclure sur la justesse.

### Comparaison automatique des diagnostics hors ligne

Avec GAMMA_OCI_HISTORY activé, lancer une ou trois campagnes dans GAMMA.
Le panneau « Diagnostics hors ligne » compare le rapport au précédent de
même sélection. En rouvrant une archive, seuls les relevés antérieurs encore
conservés sont utilisés (20 rapports au total). Le premier relevé sert de
référence. L’export de comparaison gamma.diagnostics.v1 est séparé du rapport
original. Pour chaque couple scénario et variante, history suit les indices
de runs du plus récent au plus ancien. Une entrée nulle indique un cas absent,
un critère nul une absence de notation.

Sur les 301 cas ROOT, une régression correspond au passage de vrai à faux
pour la détection, les contrôles ou les consignes. La transition inverse indique
une correction. Un même cas peut présenter les deux. Si l’entrée, la topologie,
les alertes ou contrôles attendus changent, le cas devient non comparable.
Une sortie modifiée seule ne constitue pas une régression. Ces mesures
déterministes ne qualifient ni les 413 essais IA préparés ni une RCA en production.

### Justesse par famille

Dans **Qualification RCA · Rejeu LAB**, ouvrir **Justesse par famille**.
Les nouveaux rapports de gamma_dashboard.py contiennent la correspondance
entre les 59 scénarios et les 16 domaines du catalogue. Pour les anciens
rapports, GAMMA conserve les résultats déjà ventilés et affiche les réponses
sans correspondance sous « Non classé ». Une correspondance présente mais
incomplète ou contenant un domaine inconnu invalide le rapport.

Chaque ligne sépare une famille et un parcours. La couverture divise les
résultats évalués par les résultats prévus. La justesse divise les résultats
conformes par les résultats évalués. Elle reste indéterminée sans évaluation.
Les essais non lancés, les paires incomplètes et les contrôles sans décision
exploitable ne sont pas notés. Une réponse CMDB ou RAG soumise et jugée
invalide compte comme un écart. Une abstention attendue est conforme.
Seul EXCESS_ABSTENTION alimente le compteur des abstentions excessives.

Les 301 références déterministes, les campagnes de 413 essais, les réponses
CMDB avec ou sans signaux et les parcours IA, RAG et E25 gardent leurs propres
dénominateurs. Un guide et une chronologie tous deux incorrects sur un essai
comptent pour un seul écart. Les colonnes de motifs ne sont pas additives.

Filtrer les lignes en écart puis ouvrir un compteur pour examiner les motifs
et les références disponibles. **Exporter les familles JSON** conserve aussi
les lignes masquées par le filtre, les volumes, les taux et la révision du
rapport. L’export gamma.family-quality.v1 reste en lecture seule.

### Évolution par famille et priorités de correction

Activer GAMMA_OCI_HISTORY puis ouvrir **Diagnostics hors ligne** après une
campagne ou à la relecture d’une archive. Cliquer sur une famille pour
consulter ses relevés, du plus récent au plus ancien. Le rapport sélectionné
est comparé au précédent de même périmètre, dans la limite des 20 rapports
conservés. Une archive ouverte ne voit aucun résultat ultérieur.

La couverture et la justesse décrivent chaque relevé. La variation en points
de pourcentage utilise seulement les variantes évaluées aux deux dates avec
les mêmes entrées, la même topologie, les mêmes attentes, la même famille et
la même présence du contrôle SRE. Sans paire comparable, elle reste nulle
au sens JSON (null). Les anciens rapports sans classement sont regroupés
séparément. Une variante échoue si au moins un contrôle applicable échoue,
y compris la vérification des preuves SRE. Un passage de conforme à en écart
compte une fois par variante, même si plusieurs critères se dégradent.
Les corrections et régressions restent visibles quand leur solde est nul.

Les scénarios en écart sont triés par nombre décroissant de régressions,
puis d’écarts persistants, puis d’écarts sans référence comparable. Les
égalités suivent l’identifiant du scénario. Cliquer sur une variante ouvre
le détail des critères. Ce classement technique ne mesure pas la criticité
métier. L’export de comparaison inclut family_history, dont les séries
suivent les indices de runs. Il couvre les références déterministes LAB.
Les réponses IA importées et les campagnes préparées sans inférence restent
distinctes de cet historique.

### Historique IA, RAG et SRE dans GAMMA

Dans **Qualification RCA · Rejeu LAB**, importer un premier `dashboard.json`, ouvrir
**Historique IA, RAG et SRE**, puis **Conserver comme référence**. Importer le rapport
suivant et exporter la comparaison JSON avant de poursuivre. Conserver les rapports
dans l’ordre des essais. L’onglet garde au maximum 20 références en mémoire et
ignore les doublons de révision et de résultats. **Effacer**, **Oublier les références**
ou le rechargement de la page supprime cette mémoire. Aucun appel de modèle.

Les ratios avant et après portent sur les seuls cas communs évalués avec le même
contexte et le même référentiel. Une erreur répétée exige le même écart sur des
rapports consécutifs. Un cas absent ou incomplet interrompt la série. Le parcours
SRE mesure la conformité des vérifications déterministes. RAG mesure la réponse
complète, vérification et citation incluses. E25 et les campagnes doubles restent
séparés. Pour la CMDB, le Run, le scénario, la condition et le rôle doivent correspondre.
Les anciens agrégats sans détail par cas ne permettent pas de calculer des récurrences.

Les noms, versions de modèles et versions de prompts sont des déclarations distinctes,
sans attestation du fournisseur. Un rejeu RAG sans reçu reste sans attribution.
Un changement de score ne prouve pas que le changement de modèle en est la cause.
Les références de cette vue sont indépendantes de l’historique SQLite hors ligne.

### Retrouver un scénario joué

Dans **Bilan d’exécution**, choisir **Conserver le bilan actif**. Le navigateur
stocke uniquement le bilan du dossier courant dans IndexedDB, même si une autre
référence est ouverte. Les bilans contiennent les identifiants du Run et des
preuves, les contrôles du générateur, du Twin et du smoke disponibles, les avis
IA et les mesures de reprise disponibles. Seuls les repères et références de la
capture figurant dans le bilan sont conservés, sans média. Le stockage est local
au profil et à l’origine du navigateur. Sur poste partagé, supprimer les bilans
après usage. Les données peuvent disparaître si le navigateur efface le site.

**Afficher les bilans locaux** relit les 20 derniers bilans distincts. Un bilan
strictement identique ne prend pas de nouvelle place. **Comparer** réutilise le
contrôle de scénario et de preuves des imports JSON. Un autre Run reste descriptif,
même avec des preuves identiques. Une empreinte SHA-256 détecte les altérations
accidentelles sans authentifier le contenu. Aucun bilan ne déclenche de rejeu,
d’inférence ou d’action. **Supprimer** retire le bilan local et sa comparaison
ouverte. Les exports JSON et l’historique de qualification restent indépendants.

### Parcours opérateur et suivi de qualification

Dans **Scénarios**, sélectionner un nouveau dossier puis **Lancer en LAB**, ou
choisir une archive CMDB ou NovaShop chargée et **Relire dans Core**. Suivre les
étapes Preuves, Smoke métier, Twin, Diagnostic, Vidéo et Bilan. La capture reste
facultative et demande un consentement. Dans Bilan, **Conserver le bilan actif**
enregistre la référence locale.

**Scénarios joués** affiche les bilans lisibles du navigateur dans le même
sélecteur. **Comparer** dans le parcours actif filtre cette liste par scénario.
L’aperçu indique les contrôles conformes parmi les contrôles évalués dans le
bilan sauvegardé. Une mesure absente reste non évaluée. La sélection seule
ne lance aucun appel à Core.

- **Comparer au dossier actif** conserve le Run courant et compare localement
  ses résultats à ceux du bilan sélectionné. Deux Runs distincts restent descriptifs.
- **Relire et comparer dans Core** demande une lecture du Run enregistré avec
  contrôle de l’incident et des preuves. La comparaison exige aussi un scénario
  et une liaison compatibles. Si Core ne confirme pas le dossier, aucune
  comparaison automatique ne remplace la vérification manquante.

Le bilan local ne réinjecte aucune réponse IA, mesure, archive ou vidéo dans
le dossier actif. Recharger les sources correspondantes pour compléter ce dossier.

### Campagne de rejeu IA et SRE des scénarios joués

Dans **Scénarios**, ouvrir **Campagne de rejeu IA et SRE** puis **Évaluer les
bilans enregistrés**. Une seule lecture traite les 20 bilans locaux au maximum.
Le rapport exportable indique les bilans illisibles et conserve une ligne par
Run. Il ne contient ni vidéo ni texte libre des réponses.

- Avec un rapport CMDB chargé dans **Qualification IA**, la campagne rapproche
  chaque dernier bilan des résultats du rapport par Run, scénario et empreinte
  de liaison. Un Run absent du rapport reste sans évaluation actuelle.
- Sans rapport CMDB, elle relit les avis du dernier bilan et prend le précédent
  du même Run comme référence, dans l’ordre des sauvegardes. Une comparaison
  exige les mêmes preuves, le même incident et le même périmètre Twin.
- Dans les deux cas, les corrections et régressions exigent deux avis évalués,
  le même mode de collecte, rôle, condition et identifiant de cas. Les bilans
  anciens sans identifiant de cas contribuent uniquement à la couverture et
  aux résultats descriptifs.

Les colonnes Smoke, Twin et Reprise mesurent la présence des contrôles du
dernier bilan par Run. Le détail donne leur résultat. Les ratios SRE et
abstention portent séparément sur les avis évalués avec et sans signaux.
Une erreur récurrente touche au moins deux Runs distincts pour une même
condition et un même type d’écart, même si les deux rôles se trompent.
Les familles NovaShop proviennent du composant attendu dans le Twin.
Sans correspondance disponible, la famille reste non classée.

Les documents locaux ne sont pas authentifiés. La campagne recalcule les
indicateurs à partir des décisions conservées. Elle ne relance ni panne,
ni appel Core, ni inférence. Pour mesurer de nouvelles réponses, charger
leur rapport CMDB avant la campagne. Les résultats sont effacés lors du
remplacement du rapport CMDB ou de la modification des bilans dans cet onglet.

### Rejeu automatisé dans l’add-on OCI DEMO

Le mode CMDB du lanceur consolide les 43 Runs Datacenter et Expanded dans
`dashboard.json` sous `cmdb_replay.campaign`. La préparation sans réponses donne
des cas incomplets, jamais des succès. La mise à jour de la source du barème
modifie le module existant `qualification-extended`. Reconstruire l’add-on et
activer sa nouvelle configuration LAB avant d’utiliser ce lanceur.

Pour rejouer les réponses locales, fournir les deux archives de lecture de la
même révision et le lot de réponses indexé par cas aveugle puis par rôle.
La commande suivante utilise aussi deux options indépendantes et facultatives.

```bash
KIT=v3-spike/kit/release-lab/demo_addon_qualify.py
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/cmdb-comparison" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK" \
  --cmdb-answers "$ANSWERS" --cmdb-baseline "$PREVIOUS_ANSWERS" \
  --saved-campaign "$EXPORTS/gamma-campagne-locale.json"
```

- `--saved-campaign` limite la préparation, la collecte et le classement aux 1 à 20 Runs CMDB de l’export
  GAMMA. Le kit vérifie Run, scénario et empreinte de liaison puis recalcule
  tous les scores. Il refuse un doublon, un Run étranger ou un bilan sans
  liaison, notamment NovaShop. Omettre cette option pour traiter les 43 Runs.
  Les compteurs généraux de `cmdb_replay.score` restent ceux des 86 cas.
- `--cmdb-baseline` fournit les réponses antérieures aux mêmes cas. Une
  comparaison exige une réponse des deux lots pour le même rôle et le même
  cas. Les réponses manquantes sont exclues des corrections et régressions.
  La référence nécessite `--cmdb-answers` ou une collecte explicite `--live-lab`.

Le fichier opérateur `cmdb-campaign.json` contient les résultats par famille,
les changements par rôle et la file `replay_queue`. Les régressions passent
avant les causes non étayées et les choix sans signal, puis viennent les écarts
récurrents, les autres erreurs et les dossiers incomplets. Une récurrence exige
deux Runs distincts pour le même écart et la même condition. Les Runs conformes
sur les quatre avis restent hors file. Les empreintes des réponses portent sur
les objets JSON réencodés par le kit.

Pour une réévaluation ciblée, transmettre uniquement `cmdb-retry-blind.json`
aux évaluateurs. Il contient les deux variantes de chaque Run retenu, sans
classement, identifiants de Run ni corrigé. Les réponses de ce sous-ensemble
ne remplacent pas un lot complet. Les autres cas restent sans mesure si leurs
réponses ne sont pas fournies. Le code de sortie décrit l’exécution du lanceur,
pas la conformité des avis.

### File de rejeu OCI dans GAMMA

Dans **Qualification RCA · Rejeu LAB**, importer le fichier opérateur
`dashboard.json` produit avec `--cmdb`. Ouvrir **File de rejeu OCI** dans
la section CMDB. Les Runs conformes sont exclus de la file. Un rapport sans
campagne reste consultable avec ses résultats CMDB habituels.

Les filtres isolent les régressions, les contrôles SRE à corriger, les
abstentions à revoir et les avis manquants. Un même Run peut satisfaire
plusieurs filtres. Les erreurs récurrentes se comptent par Run distinct
et par condition. Ouvrir **Voir les avis** pour lire le résultat par rôle,
le contrôle de référence fourni par le rapport et, si disponible,
le résultat précédent. Les anciens rapports sans guide sont signalés.

Cocher jusqu’à 20 Runs, puis **Exporter la sélection OCI**. Les coches
sont conservées entre filtres. Utiliser le fichier `gamma-selection-oci.json`
avec `--saved-campaign` et les réponses locales. Cette sélection ne contient
ni corrigé ni réponse. Elle ne lance pas de collecte. Le fichier destiné aux
évaluateurs reste `cmdb-retry-blind.json`.

GAMMA recalcule les priorités et les récurrences à partir des avis et vérifie
la liaison des cas avec les résultats CMDB. Ces contrôles de cohérence ne
garantissent pas l’authenticité du rapport ou du lot antérieur déclaré.

### Rejeu ciblé et comparaison des modèles

Exporter la sélection depuis la file OCI de GAMMA. Conserver le lot de réponses
ayant servi à produire cette file. Si la sélection contient l’empreinte des
réponses, le lanceur vérifie la référence fournie avant tout appel de modèle.
Les anciennes sélections sans empreinte restent utilisables. Le contrôle
porte sur les réponses JSON réencodées, sans attester l’identité du fournisseur.

Avec le profil LAB existant explicitement configuré et le candidat Enterprise
vérifié, utiliser une nouvelle destination privée pour chaque collecte.

```bash
KIT=v3-spike/kit/release-lab/demo_addon_qualify.py
SELECTION="$EXPORTS/gamma-selection-oci.json"
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/targeted" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK" \
  --saved-campaign "$SELECTION" --cmdb-baseline "$PREVIOUS_BATCH" --live-lab
```

Sans `--live-lab` ni référence, le kit prépare seulement les cas sélectionnés.
Pour chaque Run, les deux rôles examinent séparément les variantes avec et sans
signal. Le code 2 indique qu’au moins un avis demandé manque. Les cas non
sélectionnés restent sans réponse dans le tableau global. Les tentatives
de repli ne sont pas comptées comme des évaluations supplémentaires.

La collecte produit `cmdb-batch.json` avec les réponses et le modèle déclaré par
la dernière tentative reçue de chaque rôle. Conserver ce fichier côté opérateur.
Pour rejouer ce lot hors ligne, utiliser les mêmes archives et la même référence.

```bash
python3 "$KIT" "$STORE" "$CANDIDATE" "$RUNS/targeted-replay" \
  --expected "$ACTIVE" --cmdb "$DC_READBACK" "$EXPANDED_READBACK" \
  --saved-campaign "$SELECTION" --cmdb-baseline "$PREVIOUS_BATCH" \
  --cmdb-answers "$RUNS/targeted/cmdb-batch.json"
```

Importer le nouveau `dashboard.json` dans **Qualification RCA · Rejeu LAB**.
La **File de rejeu OCI** compare les résultats par paire de modèles déclarés,
rôle et condition, y compris quand tous les Runs sont désormais conformes.
Les corrections et régressions sont comptées sur les mêmes cas. Les fichiers
bruts `cmdb-replies.json` restent acceptés mais sans attribution de modèle.
Un changement de score ne démontre pas à lui seul un effet du modèle.

### Pilotage Enterprise

Dans le studio **Scénarios**, ouvrir **Pilotage Enterprise**. Les panneaux
restent indépendants. Ouvrir le tableau seul ne lance ni collecte, ni
inférence, ni lecture de dossier. Les boutons donnent accès aux vues sources.

- **Voir la qualification** permet de charger un rapport. La couverture SRE
  compte les scénarios distincts avec au moins une vérification évaluée.
  La justesse compte les contrôles conformes parmi les contrôles évalués,
  séparément pour chaque parcours. Les régressions CMDB portent sur les avis
  comparables de la sélection OCI. Sans paire, la valeur reste indéterminée.
- **Voir le catalogue OCI** charge la configuration active. Garder le catalogue
  ouvert pour comparer son empreinte complète à celle déclarée dans le rapport.
  L’écran abrège les empreintes. Fermer le catalogue retire la comparaison.
  Des empreintes identiques ne prouvent pas la qualification en fonctionnement.
- **Preuves du Run actif** reprend les contrôles Twin, les sondes métier et la
  reprise du dossier courant. Le nombre de nœuds potentiels ne mesure pas
  l’impact métier. Les résultats du dossier ne modifient pas le rapport importé.
- **Voir la campagne locale** permet d’évaluer les bilans enregistrés. La
  couverture porte sur le dernier bilan de chaque Run distinct. Un contrôle
  mesuré en écart compte pour la couverture, pas pour la conformité.

**Exporter le pilotage JSON** produit `gamma-enterprise.json` au format
`gamma.enterprise.v1`. Une source absente est représentée par `null`.
Ce relevé local contient les indicateurs, identifiants et empreintes disponibles,
sans réponses libres, contenu vidéo ou autorisation d’action.
