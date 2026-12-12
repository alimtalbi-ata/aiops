# NovaShop — état des preuves et convergence L4, 12 décembre 2026

Périmètre : LAB jetable, PR #1042, branche d'intégration NovaShop. Ne pas confondre preuve historique, test de contrat, et qualification d'une chaîne installée simultanément. Production : DENY.

| Fonction | Preuve | Verdict et limite |
|---|---|---|
| Swarm, Redis, API, S3 et captures Grafana | [49028511125](https://github.com/alimtalbi-ata/aiops/actions/runs/49028511125) | PASS physique, restauration par opérateur CI |
| Core/Evidence/Twin, trois incidents S3, restart | même run | PASS historique |
| GLPI natif, trois tickets et restart | [49029914993](https://github.com/alimtalbi-ata/aiops/actions/runs/49029914993), artefact 16641041867 | Étape GLPI PASS; workflow global FAIL sur couverture IA |
| IA réelle E33_V1 | [49029185216](https://github.com/alimtalbi-ata/aiops/actions/runs/49029185216) | 4 réponses validées; 1/3 observations soutenues; 2 abstentions |
| IA réelle E33_V2 | [49031021356](https://github.com/alimtalbi-ata/aiops/actions/runs/49031021356), artefact 16640309111 | 6 réponses validées; 2/3 observations soutenues; 1 désaccord. FAIL du gate positif, pas une RCA |
| SQLite historique E33_V1 relu par le validateur E33_V2 | [49033152746](https://github.com/alimtalbi-ata/aiops/actions/runs/49033152746), artefact 16641543091 | SUCCESS, 2 bases, 6 reçus, 12 mutations refusées, 0 nouvel appel modèle. Pas de relecture Core en direct ni de recalcul du binding des endpoints |
| Contrats n8n et pré-action S3 | [49031886681](https://github.com/alimtalbi-ata/aiops/actions/runs/49031886681) | PASS tests, pas de qualification physique pré-action |
| n8n réel | [49032847038](https://github.com/alimtalbi-ata/aiops/actions/runs/49032847038) | FAIL avant HTTP; correctif CLI c4f0dac4 |
| n8n corrigé | [49033255871](https://github.com/alimtalbi-ata/aiops/actions/runs/49033255871), artefact 16642112455 | SUCCESS, 4 appels réels sur archives, pas de runtime simultané |
| Admission S3, Temporal, Worker, Verify, Learn | aucune preuve produit NovaShop | NON QUALIFIÉ |

## Ordre de convergence (critères et dépendances)

1. Lire le résultat n8n corrigé. Si PASS, conserver les quatre reçus et les trois identités distinctes. Si FAIL, corriger la phase exacte du diagnostic. Ne pas rejouer le LAB physique pour un défaut de CLI.
2. Préparer l'intégration de la branche dans #1042 après ce contrôle, avec comparaison des changements CENTRAL et du head de la PR. Aucun merge CENTRAL sans qualification du candidat.
3. Ne pas recycler les reçus IA E33 historiques comme autorisation. Le standard change S3 doit avoir un owner vivant, une identité de service Swarm et de volume contrôlée, une preuve fraîche de la panne, une lecture indépendante Core/Evidence et une revue IA pré-action liée à cette incarnation. Réutiliser le journal Policy existant (unicité, consommation atomique et TTL) et le pattern E32 de contrôle au point d'effet, sans élargir les scopes E17/E32.
4. Si les modèles s'abstiennent, se contredisent ou dépassent la fenêtre de fraîcheur, escalader HITL. Le temps Critic E33_V2 (~48 s en moyenne) impose de mesurer le budget complet. Le délai ne doit pas être renouvelé artificiellement après revue.
5. Le Worker ne doit recevoir qu'une admission serveur unique et l'action fixe restaurer un réplica S3 (0 vers 1), jamais une commande Docker arbitraire. Vérifier la version du service au point d'effet; une réponse ambiguë interdit le retry. Enregistrer séparément les effets du Worker et le nettoyage de secours opérateur.
6. Verify : relire trois médias HTTP 200, SHA-256 inchangés, témoin unique persistant, catalogue disponible, commande rejouée sans duplication, métriques S3 revenues à la normale. Un échec Verify ne déclenche pas Learn. Vérifier aussi un parcours de refus et un parcours de non-récupération. Aucun effet de production.

La qualification minimale suivante couvre le nouveau parcours d'effet une fois, plus ses cas négatifs strictement nécessaires. Les preuves existantes restent valides dans leurs périmètres respectifs. Le prochain résultat doit être un reçu de remédiation produit vérifié, et non une accumulation de tests de même nature.

## Candidat admission S3 privé
`novashop_s3_admission.py` réutilise `AdmissionJournal` : profil S3 distinct, propriétaire vivant avec délai monotone non renouvelable, contrôle des trois références, revue E34_V1 (contrat réservé), consommation unique et relecture physique au verrou de transaction. Les tests emploient uniquement des fixtures, aucun droit d'exécution ou route n'est installé. Le producteur de revue E34 et son ledger, le loader Core/Evidence authentifié et l'adaptateur Worker restent à raccorder. Les reçus historiques E33 sont explicitement rejetés.

E34 contrat de revue : SUCCESS [49034219644](https://github.com/alimtalbi-ata/aiops/actions/runs/49034219644). Le publisher privé `novashop_s3_evidence.py` réutilise la création Core et la route Evidence existantes, réserve avant écriture, publie exactement trois documents liés au même Run, vérifie les empreintes et le contenu retourné par les services. Le lecteur indépendant `read_exact` est destiné au journal de revue et à Policy. Pas de nouvelle route ni de gate d'exécution. CI de contrat en attente ; qualification physique E34 toujours nécessaire.

Publication Core/Evidence E34 : contrat PASS [49034842391](https://github.com/alimtalbi-ata/aiops/actions/runs/49034842391). Nouvelle recette physique ciblée : un seul incident S3, modèles chargés avant injection, trois preuves exactes, revue E34 et émission Policy sans consommation ni effet. Mesure du budget monotone, nettoyage opérateur explicite et vérification des médias/témoin/commande. Aucun rejeu historique GLPI/n8n/Redis/latence. Verdict positif uniquement si admission réellement émise avant échéance et modèles inchangés.

Adaptateur d'effet privé `novashop_s3_effect.py` : candidat non activé, réservé au runner jetable, second opt-in, consommation du journal avant effet, mise à jour CAS de la version Swarm (seul changement Replicas 0→1), aucun retry, reçu persistant distinct d'une récupération. Pas de socket Docker monté dans le Worker ni d'activité Temporal enregistrée. Tests fixture uniquement; ne pas activer avant qualification physique E34.

E34_V1 physique [49035578426](https://github.com/alimtalbi-ata/aiops/actions/runs/49035578426), artefact 16642627410 : 3 Evidence, Run RUN-7A9F992799460C5B, 2/2 invocations VALIDATED (Analyst 4,026 s, Critic 48,089 s, 693 tokens), publication+revue 56,988 s. Critic ABSTAIN, HITL_REQUIRED, aucune admission. Nettoyage opérateur : médias 200, empreintes et témoin inchangés, transaction rejouée. E34_V2 compacte les mesures sous trois tableaux et réserve 8 s du délai initial de 60 s pour la décision/effet. Aucun consensus forcé, aucun retry, aucun renouvellement du délai. Réception d'une réponse valide sans accord ou budget suffisant => HITL_REQUIRED (pas encore un workflow HITL réel). L'adaptateur d'effet a réussi la CI de contrat 49035910445 mais reste désactivé. La fenêtre réservée est un choix de recette à mesurer, pas un SLA qualifié.

Contrats E34_V2 PASS [49036247595](https://github.com/alimtalbi-ata/aiops/actions/runs/49036247595). Candidat Worker : profil NovaShop distinct, workflow et activité Temporal dédiés, une seule tentative, transport fixe vers novashop-target:819, lecture indépendante Core, admission et reçu. Désactivé par défaut. La passerelle owner et son déploiement réseau privé restent à fournir; aucun montage du socket Docker dans le Worker. Les tests de transport utilisent les fixtures existantes, ne prouvent pas encore l'exécution Temporal ni l'effet physique.
