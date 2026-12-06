# Régie de démo AIOPS V3 : trois histoires, aucun raccord fictif

**Règle de projection.** Une application apparaît seulement si elle apporte un fait que l'opérateur utilise. Pour la présenter comme une étape du parcours, afficher le même Run ID (ou un identifiant secondaire déjà lié par un reçu vérifié), le même environnement et la fenêtre pertinente. Une preuve peut être un écran natif, un reçu vérifié ou un schéma : les nommer comme tels. Un écran d'un autre Run illustre une capacité séparée, jamais la suite du scénario en cours.

| Parcours | Histoire opérateur | Preuves à montrer | Frontière |
| --- | --- | --- | --- |
| **vCenter indisponible, puis récupéré** — `RUN-F03281064118977D` | Détection et impact Twin ; l'analyse soutient l'observation, sans cause racine établie. La fixture termine ; Verify fait passer la sonde de **5/5 → 0/5 → 5/5**. Référence Learn historique. | **GAMMA** : dossier Run, contexte, observations, résultat Verify et référence Learn. **Temporal** : reçu serveur du même Run, 11 événements, 1 tentative, reçu d'action concordant avant/après redémarrage. **Grafana** : relecture native des trois mesures du même Run. | Proxy HTTP LAB, pas vCenter client. Aucune causalité indépendante, pas d'identité Worker attestée ni d'autorisation production. Pas de capture Temporal native de ce Run. |
| **Partage NAS inaccessible et toujours en panne** — `RUN-681C32A54C6ECEB4` | Le workflow termine et l'action de test a un reçu, **mais la sonde reste à 0/5** : référence 5/5 puis 0/5 puis 0/5. L'opérateur garde l'incident ouvert et demande une escalade. Aucune référence Learn positive. | **Temporal** : reçu du même Run, également 11 événements/1 tentative et état de workflow terminé. **GAMMA** : dossier et verdict `NOT_RECOVERED`. **Grafana** : même Run et mêmes mesures, en relecture. | Ce n'est pas un refus avant action ; c'est un échec du rétablissement après une fixture. Sonde de lecture de partage simulée, pas de NAS client. |
| **Admission d'un incident et rejeu rejeté** — `RUN-78770B43CDDD8FD5` | Un événement n8n est admis dans **GAMMA**, le rejeu est refusé. **GLPI** montre son ticket #1. Le chaînage permet à l'opérateur de suivre l'incident sans déclencher de remédiation. | **n8n** : résultat CLI existant (pas un écran de sortie natif). **GAMMA et GLPI** : même incident et deux empreintes Evidence, identiques au reçu n8n après normalisation. **PostgreSQL** : liaison Run/incident/mode, zéro exécution ; pas de comparaison SQL de ces deux hashes dans ce Run. | Installation technique à froid + briques complémentaires séparées. Pas une distribution unique portant toutes les consoles ; pas d'action Worker ni de parcours de récupération. |

## Ce qui fait la différence à l'écran

1. **Comparer Temporal à Verify sur le même Run**, plutôt que présenter Temporal comme un écran vert de clôture. Les deux workflows historiques se terminent ; les sondes ne rendent pourtant pas le même verdict. Dans le montage actuel, montrer le reçu annoté avec le Run, pas l'UI Temporal d'un autre incident.
2. **Montrer l'impact, la décision puis la preuve** : contexte Twin et chronologie dans GAMMA, plan de mesure Grafana en contexte puis gros plan sur les trois valeurs. Pour NAS : « action terminée » et « incident non récupéré » doivent être lisibles ensemble. Horodatage en UTC et bandeau de relecture visibles.
3. **Séparer puis annoncer les capacités transverses.** Prometheus/Alertmanager prouvent collecte et état technique, et Mattermost la notification de son propre exemple LAB. Sans liaison exacte au Run, ils restent des chapitres indépendants. Idem pour le dossier PostgreSQL d'un autre Run si l'on souhaite illustrer la vérification d'empreintes SQL.
4. **Rendre l'abstention utile au public.** Les tests cache/broker fournissent un chapitre distinct sur preuve périmée, défaut disparu et cible remplacée. Présenter ces décisions comme des tests ou schémas, sans simuler une capture de l'application.

## Couverture vérifiée et plus petit écart à fermer

- [Exécution et relecture Enterprise historiques](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752) : SHA/CRC contrôlés. Pour les deux Runs, l'identité Temporal correspond exactement au Run GAMMA et au reçu d'action ; les empreintes des historiques et les verdicts correspondent après redémarrage, sans nouveau lancement, action ni inférence de relecture.
- [Captures Grafana natives](https://github.com/alimtalbi-ata/aiops/actions/runs/47497971041/artifacts/15923267565) et [admission n8n/GAMMA/GLPI](https://github.com/alimtalbi-ata/aiops/actions/runs/47443072930/artifacts/15899081942) vérifiées. Ces trois ensembles ne sont pas un même déploiement.
- Prochain incrément : **une relecture Temporal native portant le Run NAS exact** si la session ou la sauvegarde autorisée permet de reprendre son historique original. C'est l'écran qui explique pourquoi « workflow terminé » ne suffit pas. Si l'historique original n'est pas accessible, garder les reçus à l'écran, et réserver la capture native au prochain Run qualifié ; ne pas recréer une chronologie plausible. **Pas de nouvelle campagne pour obtenir une image** tant que les preuves existantes suffisent.
- Pour démontrer le tout sur le paquet unifié, appliquer séparément le [raccord au paquet signé](./RELAIS-OCI-UNIFIE.md) et attendre deux Runs nouveaux du même tuple avec preuves. La régie ne valide pas ce candidat et ne change pas le HOLD de #1035.

## Nouvelle campagne historique à six épisodes · ne pas mélanger avec V12

[Campagne originale 47531239748 / ZIP 15937889083](https://github.com/alimtalbi-ata/aiops/actions/runs/47531239748/artifacts/15937889083), source `cd6e3dba`, et [rendu natif 47535523062 / ZIP 15939287436](https://github.com/alimtalbi-ata/aiops/actions/runs/47535523062/artifacts/15939287436), source `369038f6`. Les deux originaux ont été lus, SHA et CRC vérifiés. [Audit reproductible](https://github.com/alimtalbi-ata/aiops/blob/d3d3f2ad54c7cda6499b72b9ccfd8247d39d3c6c/v3-spike/kit/multiconsole/check_native_metrics_same_run.py) : les 90 résultats de sondes Verify correspondent aux 180 valeurs (succès + durées) réimportées puis relues dans le vrai Prometheus. Les 18 phases affichées correspondent à ces six Runs :

| Famille | Récupéré | Non récupéré |
| --- | --- | --- |
| vCenter | `RUN-8A6AF9FCA1915225` | `RUN-69952BE5B244FC7E` |
| NAS | `RUN-8C022C29CD4DAC7A` | `RUN-C8E424DE1D38BF1D` |
| Réseau | `RUN-7379BFFAFB26A443` | `RUN-85EDB463B9F9383A` |

- Deux captures Grafana et trois captures Prometheus natives 1920 × 1080 vérifiées par empreinte. Le tableau Grafana de succès montre les familles, verdicts et valeurs, mais **pas les Run ID sur les cartes** ; le volet Prometheus par famille les rend visibles et fait la transition vers GAMMA puis Temporal. Afficher l’identifiant lisible dans le montage, pas dans une fausse capture. Chaque famille montre 5/5 → 0/5 → 5/5 et 5/5 → 0/5 → 0/5.
- Six écrans Temporal natifs liés aux empreintes réelles d’historique des mêmes Runs, six captures natives GLPI vérifiées. Ces interfaces relisent la campagne ; elles ne démarrent pas de nouvelles actions. Mattermost : reçu de lecture, **navigateur non qualifié**. Pas de n8n natif de ce lot.
- Cette rediffusion métrique ne mesure pas un flux direct et ne qualifie pas le paquet OCI unifié. Les deux Run ID de V12 et de la fiche vCenter/NAS restent inchangés : si le montage passe à ce lot, remplacer la séquence complète de preuves, pas deux écrans isolés.

## Capsule NAS livrée · quatre consoles, un seul Run

Clip français sans narration, 36 s, 1920 × 1080 : `AIOPS-V3-NAS-un-meme-incident-quatre-consoles.mp4`, SHA-256 `80c39427c2cfa124804165cb904e29ab9e74adf037f4de3a799807e779765765`. `RUN-C8E424DE1D38BF1D` reste visible à chaque plan. Les images sont les véritables captures issues des deux ZIP ci-dessus ; les recadrages et titres sont distincts des interfaces.

| Temps | Écran | Fait à montrer |
| --- | --- | --- |
| 00:00 | GAMMA | Dossier natif : constat étayé, cause racine inconnue, intervention LAB enregistrée et Verify 0/5 après action. |
| 00:09 | Temporal | Historique natif : `COMPLETED`, 11 événements, une tentative d'activité. Cela prouve l'exécution, pas le rétablissement. |
| 00:18 | Prometheus | Même Run : 5/5 avant, 0/5 pendant, 0/5 après ; la variante NAS récupérée apparaît à 5/5 après. |
| 00:27 | GLPI | Ticket historique n° 5 : statut administratif « Closed », verdict technique `NOT_RECOVERED`. |

Ce clip réutilisable n'est pas une nouvelle V12 ni un test du paquet unifié ; pas de preuve attachée ici pour n8n ou PostgreSQL.

## NAS · la preuve de persistance et la limite PostgreSQL

Le [contrôle hors ligne](https://github.com/alimtalbi-ata/aiops/blob/d3c42c47ff8f365fb4ecd529b472e94443928bf7/v3-spike/kit/multiconsole/check_nas_restart_readback.py) relit six reçus de l’archive originale du Run `RUN-C8E424DE1D38BF1D`. Les reçus « avant » et « après » sont identiques, `NOT_RECOVERED` et les sept références Evidence restent liées (quatre originales, trois de comparaison), l’historique Temporal garde onze événements et une tentative d’origine. Huit services ont été arrêtés puis redémarrés, dont les deux PostgreSQL. La relecture ne soumet ni inférence ni action nouvelle.

Les **19 empreintes inchangées** appartiennent à SQLite et aux journaux locaux (dont les trois du NAS). Le reçu de redémarrage des PostgreSQL ne contient ni résultat SQL par Run ni capture de console PostgreSQL. Présenter cette séquence comme preuve de relecture après redémarrage, pas comme preuve d’une lecture SQL directe du NAS. Prochain delta : reçu SQL en lecture seule sur le même Run et la même installation, dans une recette autorisée qui possède encore le volume ; ne pas relancer l’incident pour une image et ne pas emprunter la capture d’un autre Run.

## Choix de la source Grafana/Prometheus pour le montage

Deux recettes ont relu **la même** campagne `cd6e3dba`, et non deux nouvelles campagnes : [a488673f/15938720925](https://github.com/alimtalbi-ata/aiops/actions/runs/47533817526/artifacts/15938720925) et [369038f6/15939287436](https://github.com/alimtalbi-ata/aiops/actions/runs/47535523062/artifacts/15939287436). Les deux archives originales ont été contrôlées par SHA-256 et CRC. Le reçu de campagne, le contrat Grafana, l’export des sondes et la relecture native des séries sont identiques octet pour octet ; même liste de six Runs. La capture de durée est aussi identique ; la capture de succès diffère et reste liée à son propre reçu natif.

**Sélectionner 15939287436 pour le montage.** Il contient, en plus, le contrôle d’accès à la source de données (Prometheus direct et via le proxy Grafana : HTTP 200 au premier essai) et les trois écrans Prometheus par famille avec Run ID. N'utiliser ni un autre identifiant de campagne ni le PASS navigateur du studio GAMMA modélisé comme preuve d’un incident mesuré. Aucune CI relancée et aucune mesure en direct démontrée.

## Relais A / B · le digest canonique diffère du SHA du fichier JSON formaté

Pour le [point B de 18 h 15](https://github.com/alimtalbi-ata/aiops/issues/845#issuecomment-7441996090), la différence relevée entre les SHA des fichiers JSON bruts et les champs des reçus n'est pas une divergence de contenu. Le [contrôle existant](https://github.com/alimtalbi-ata/aiops/blob/d3d3f2ad54c7cda6499b72b9ccfd8247d39d3c6c/v3-spike/kit/multiconsole/check_native_metrics_same_run.py) lit les deux JSON du ZIP d'origine, sérialise leurs objets avec clés triées, séparateurs `(',', ':')`, ASCII et nombres non finis refusés, puis calcule le SHA-256. Les valeurs obtenues concordent avec les reçus de **15938720925 et 15939287436** :

| Objet de campagne | SHA-256 canonique |
| --- | --- |
| `enterprise-measured-binding.json` | `3edf1dd7dfe63369fd857e4d7d2790cdbfaa7299a29031dcf4b4c3b5ed021615` |
| `enterprise-worker-report.json` | `4200906571ce0654dd9bce00120b31b08200b6faababce24cf3739d0acd3899e` |

A : monter les nouveaux Runs seulement avec les écrans de leur campagne ; ne pas relier à l'ancien NAS. Le [correctif de titres Run ID](https://github.com/alimtalbi-ata/aiops/blob/ffd51121dc25dc948493a03fb6d7fc2de37eebb7/v3-spike/kit/multiconsole/grafana-visible-run-id.patch) conserve les 36 requêtes ; utiliser le PNG d'origine tant qu'une capture réelle n'a pas qualifié les nouveaux titres. B : [lecture PostgreSQL préparée](https://github.com/alimtalbi-ata/aiops/blob/9bcabac11d79143860171f945a70aa66922ad99b/v3-spike/kit/multiconsole/nas_historical_postgres_readback.sql), à reprendre uniquement sur le volume d'origine autorisé. Ce contrôle canonique n'atteste ni une lecture PostgreSQL, ni l'isolation tenant, ni la qualification OCI.

## Nouveaux titres Run ID vérifiés sur le vrai Grafana

[Recette isolée 47550305128 / 15945771247](https://github.com/alimtalbi-ata/aiops/actions/runs/47550305128/artifacts/15945771247), source `b60af4181ac486997df0149fb01a24121f29617a`. ZIP `ee2144efbba322c389129d71ea325da6d67f4a1830f27591cdc1263d5bc9915b`, CRC et empreintes des deux PNG vérifiés. **Sous-étape Grafana PASS** : 12 panneaux, 180 points historiques, deux PNG 1920 × 1080. L'observation visuelle de la capture « succès » confirme les six Run ID complets à côté des mesures 5/5, 0/5 et 5/5 ou 0/5 selon le cas. Le contrat des 36 requêtes, les points exportés et leur relecture sont identiques octet pour octet au lot 15939287436.

**Job global FAIL**, après les captures Grafana : la sonde navigateur Prometheus reste volontairement réservée à sa branche d'origine (erreur `disposable CI only`). Le lot **15939287436** demeure la référence pour les trois écrans Prometheus natifs ; le lot **15945771247** fournit les nouveaux écrans Grafana. Même source historique, aucun nouvel incident ni relance nécessaire pour ce montage. Aucun PASS de produit unifié ni télémétrie live.

## Séquence comparative prête à intégrer au montage

`AIOPS-V3-vCenter-NAS-execution-et-retablissement.mp4` : 54 s, 1920 × 1080, légendes françaises, sans narration, SHA-256 `189de9a5d3e37ebee51ae013dae46968ab5f5f711c2ff374c4713c7d65d99409`.

| Temps | Plan natif | Run ou périmètre |
| --- | --- | --- |
| 00:00 | Grafana, repérage des mesures | Six Runs de 15945771247 ; deux choisis pour le récit. |
| 00:09 | GAMMA Verify rétabli | vCenter `RUN-8A6AF9FCA1915225`. |
| 00:18 | Temporal terminé | Même Run vCenter. |
| 00:27 | Temporal terminé aussi | NAS `RUN-C8E424DE1D38BF1D`. |
| 00:36 | GAMMA Verify non rétabli | Même Run NAS. |
| 00:45 | Learn, deux constats | Référence historique vCenter ; aucune pour le NAS. |

Recadrages étiquetés, PNG d'origine relus par empreinte. Les deux dossiers métier appartiennent à 15937889083. Cette séquence complète la capsule NAS quatre consoles sans remplacer V12. Elle ne contient pas de sortie n8n ou de console PostgreSQL ni de preuve du paquet unifié ; ne pas combler ces écarts avec des écrans d'autres Runs.

## Témoin PostgreSQL installé : preuve distincte et directement exploitable

[Qualification 47466212630 / archive originale 15909431753](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630/artifacts/15909431753), receiver `b7fa6e27c42317092e09effdc2b33718cef76207`, base produit `5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6`. ZIP téléchargé, SHA-256 `56d9bf7adc6dc578232b0416ebfd853bf1862b6ef22302e55355169bd6491555` conforme API, CRC OK, quatre reçus JSON lus.

- Run `RUN-5CD2DBF83A2A616E`, incident `INC-CI-INGEST-9c7b08ab75168e1533cbda25c1bf1b2c`, mode DEMO. Les trois reçus GAMMA/SQL/conjoint portent les mêmes deux identifiants Evidence et hashes, le même Run et incident, receiver SHA et daemon identiques. Transaction PostgreSQL en lecture seule, zéro reçu d'exécution, aucune soumission, aucune répétition de workflow, production DENY.
- Dossier de preuve documentaire, pas une capture native SQL. Les add-ons ne sont pas démarrés pour ce contrôle ; GLPI, Mattermost et Temporal ne sont pas relus sur ce Run. Le reçu technique mentionne 13 conteneurs/images, cinq cibles de scrape, huit comparaisons métriques, pas de campagne métier, signature EPHEMERAL_LAB et scan NOT_RUN. Tenant canonique non attesté.
- **Ne pas joindre ce Run aux six incidents mesurés, ni à RUN-78770B43CDDD8FD5.** Montrer séparément l'admission et le contrôle de persistance du paquet installé. Le manque SQL du NAS historique reste ouvert.

## n8n natif et GAMMA NOC : limites des nouvelles qualifications

[Canary n8n 47553841364](https://github.com/alimtalbi-ata/aiops/actions/runs/47553841364), source `5da81df2145ad8081b233bdeae65fa91831fd670`, résultat JSON du job 145779356392 : HTTP 200, exactement un clic natif et un POST transmis, marqueur local visible, aucune exécution métier. Ne pas présenter cette preuve comme une sortie de l'admission métier ni comme une capture (aucun PNG attesté).

[GAMMA NOC 47548807611](https://github.com/alimtalbi-ata/aiops/actions/runs/47548807611), source `e1ada10b8259ef8ff3ba20439697da67dd234455` : quatre viewports qualifiés, archive Operations Studio 15944423962 (deux incidents de fixture, pas une file Enterprise). [Quatre épisodes Twin modélisés 15944629184](https://github.com/alimtalbi-ata/aiops/actions/runs/47548807611/artifacts/15944629184) : 32 ticks, Core non qualifié, pas de récupération mesurée. Réserver ces plans au chapitre Digital Twin distinct. Prochain incrément visuel : lecture du catalogue riche réellement disponible dans l'installation, sans fabriquer de Run ni de criticité et sans rejouer une campagne pour une seule capture.

### PostgreSQL : où reprendre la capture, sans rejouer l’admission

Le [workflow témoin exact](https://github.com/alimtalbi-ata/aiops/blob/b7fa6e27c42317092e09effdc2b33718cef76207/.github/workflows/v3-installed-postgres-witness.yml) reçoit le **contenu OCI technique original 15887939508** et son compagnon signé du producteur 47424226909. Ce n’est ni le paquet unifié 15900256320 ni le LAB source n8n. À l’expiration de l’original, la recette ne peut pas reprendre telle quelle depuis Actions ; ne pas remplacer son entrée par une reconstruction ou un autre paquet. Le petit ZIP de résultats 15909431753 reste une preuve distincte, pas une image OCI.

La frontière de capture est le callback [`postgres-installed-ci.py:on_started`](https://github.com/alimtalbi-ata/aiops/blob/b7fa6e27c42317092e09effdc2b33718cef76207/v3-spike/kit/release-lab/postgres-installed-ci.py#L11-L43), **après** la comparaison GAMMA/PostgreSQL et **avant** l’arrêt de la recette. Lors d’une prochaine recette par C, réutiliser [la lecture existante](https://github.com/alimtalbi-ata/aiops/blob/b7fa6e27c42317092e09effdc2b33718cef76207/v3-spike/kit/release-lab/installed_sql_witness.py), bornée à un Run validé et ses deux références Evidence. Si une console native existe déjà, cadrer seulement la sortie vérifiée dans la session du même LAB : Run et incident exacts, mode DEMO, transaction read-only, deux références et zéro reçu d’exécution. Aucun écran de connexion, port exposé, dump ou compte ajouté pour filmer. Ne pas rappeler `installed_incident` pour faire la capture : cet appel créerait une admission. En l’absence du volume d’origine ou de cette session, présenter le reçu comme reçu, pas comme capture. Cette note n’exécute aucun SQL.

## Échéances des sources de démonstration vérifiées le 6 décembre 2026

| Source originale (non expirée à la vérification) | Échéance Actions, Paris | Usage |
|---|---|---|
| [15939287436](https://github.com/alimtalbi-ata/aiops/actions/runs/47535523062/artifacts/15939287436) | 19/12 16:20:28 | Prometheus natif et correspondance avec les mesures historiques |
| [15945771247](https://github.com/alimtalbi-ata/aiops/actions/runs/47550305128/artifacts/15945771247) | 19/12 18:53:03 | Grafana natif, six Run ID lisibles |
| [15951303559](https://github.com/alimtalbi-ata/aiops/actions/runs/47563737729/artifacts/15951303559), [15950703922](https://github.com/alimtalbi-ata/aiops/actions/runs/47563737729/artifacts/15950703922), [15950414404](https://github.com/alimtalbi-ata/aiops/actions/runs/47563737729/artifacts/15950414404) | 19/12 21:12:32 à 21:12:35 | Résultat n8n natif, checkpoints et semence ; LAB distinct |
| [15937889083](https://github.com/alimtalbi-ata/aiops/actions/runs/47531239748/artifacts/15937889083) | 05/03/2027 15:33:53 | Mesures et historiques des six Runs source |

A conserve les originaux de tournage avec leurs reçus et empreintes sur le stockage privé déjà prévu pour la régie, sans publier de captures non recadrées ni relancer de scénario. Une vidéo livrée ou un PNG recadré ne remplace pas un ZIP de preuve natif ; l’état Actions à ce contrôle n’atteste aucune conservation durable. Ce lot média est distinct du paquet OCI sous responsabilité C.
