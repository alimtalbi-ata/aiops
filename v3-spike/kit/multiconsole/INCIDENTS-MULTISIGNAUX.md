# Vérification d'intégration : logs, métriques et chaîne E32 existante

Ce relevé ne remplace ni la politique d'entreprise ni le code GitHub. Il distingue le chemin exécuté, les nouvelles entrées vérifiées et le raccord manquant.

## Chaîne déjà exécutée, sans nouveau test

[#1037, campagne 47161244115](https://github.com/alimtalbi-ata/aiops/pull/1037) au SHA `5c8541497de3da5adf5c34b598050d1195954957`. [Archive originale 15752469367](https://github.com/alimtalbi-ata/aiops/actions/runs/47161244115/artifacts/15752469367) : SHA-256 `d48094ce9771fbe7490e87794e19da326632d958998064acef60e8a12dc7bce4`, CRC contrôlé. Rapport et relecture : 8 appels modèles réels, 24 Evidence, 4 workflows Temporal et 4 actions de fixtures, une seule tentative chacun, 2 rétablis/2 non rétablis. Pour chacun, Run original, identifiant du workflow et empreinte du reçu d'action concordent. Relecture après redémarrage : aucune nouvelle inférence ou soumission Worker.

| Famille LAB | Rétabli | Non rétabli |
| --- | --- | --- |
| Défaillance cache TCP | `RUN-B4F6D9F07612E707` | `RUN-F0078AE23281787D` |
| Défaut consommateur de broker | `RUN-D34F782C67104A3F` | `RUN-77BEA4DF83903BFD` |

C'est un profil source jetable, pas une exécution Ansible ni une autorisation production. « Non rétabli » signifie ici une action testée mais insuffisante ; ce n'est pas le parcours HITL. Le [précontrôle existant](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/vertical/dependency_policy_preflight.py) ne constitue pas un grant et le [Worker E32 réel](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/app/worker/v3_dependency_activity.py#L16-L40) conserve ses barrières et sa cible privée.

## Premier raccord manquant sur le profil installé

La [surcharge E32 existante](https://github.com/alimtalbi-ata/aiops/blob/5c8541497de3da5adf5c34b598050d1195954957/v3-spike/kit/compose.dependency-lab.yml) et le harnais de 47161244115 enchaînent déjà propriétaire LAB → Worker → Temporal → Verify. Comparaison déclarative avec le [bundle unifié signé 15900027506](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506) : ni propriétaire `dependency-target` ni les quatre clés d'activation Worker E32 dans ce profil stock. Ce n'est pas une panne du profil stock ; l'option demeure volontairement fermée.

Réemployer le **profil de qualification LAB isolé** et le chemin existant du propriétaire, sans modifier la distribution de référence ni rouvrir de PR. Pour une démonstration complète, prouver dans un même LAB exact un changement standard explicitement admis ne demandant pas de validation humaine, et un cas nécessitant HITL qui ne produit aucun reçu d'exécution avant validation. Un refus explicite n'est jamais contourné. Ne pas relancer les quatre cas déjà passants ; n'exécuter que la preuve nouvelle qui ferme ce raccord.

## Nouvelles entrées multisignaux vérifiées localement

[`lab_log_metric_ingress.py`](./lab_log_metric_ingress.py) produit des logs **simulés** et des mesures HTTP monotones en boucle locale. Le [véritable adaptateur d'ingestion](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/vertical/ingestion_demo.py) a accepté les deux lots séparés : 7 et 5 signaux (logs + métriques), dossier unique par lot, doublon exact dédupliqué et médiane falsifiée rejetée. Les symptômes se ressemblent ; un lot ajoute une contradiction. Le premier a observé HTTP 200 → 503 → 200 après remise à zéro **par le harnais**, le second HTTP 200 → 503 sans remise à zéro. L'adaptateur seul conserve `RCA UNKNOWN / DENY` : les signaux ne sont pas encore raccordés aux modèles de ce Run ni à leur admission Policy. Ne pas injecter le nom du cas ou son attente dans les entrées de l'IA et ne pas fusionner ces lots : l'adaptateur groupe par locataire/ressource, pas par fenêtre causale.


## Raccord commun Worker : E17 HITL et E32 standard

La [campagne OCI froide historique E17](https://github.com/alimtalbi-ata/aiops/actions/runs/46263538588/job/141349597514), checkout `b2696b88dcf3cf893dd43697ff6b40745a7f8a84), prouve plus qu'un test d'interface : archive [15311024484](https://github.com/alimtalbi-ata/aiops/actions/runs/46263538588/artifacts/15311024484), SHA `ace3b5b4e83e5e4b229f1e3c612efb410898d9464e917ca42420616c52b24f89` et CRC relus, **sans checkout ni build**, HITL SQLite restauré en isolation. Deux reçus HITL liés aux mêmes reçus Worker/Temporal dans `RUN-C67ACE815263FD34` et `RUN-9B6D659C8E3967BA` ; ancienne approbation et rejeu rejetés, une activité chacun. La relecture GAMMA emballée porte sur un troisième Run `RUN-701ED77C7DEAFE25` et n'est pas une validation d'une nouvelle décision. Aucun résultat de ce reçu n'est transféré au paquet unifié.

[La surcharge source E17](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/kit/compose.e17-product-ci.yml) remplace l'image Worker et monte le checkout : **ne pas l'utiliser** pour un paquet froid signé. Le [receveur E17 historique](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/v3-spike/kit/release-lab/e17-runtime-ci.py#L72-L107) fournit déjà les deux paramètres Worker sans changer son image. [La surcharge de qualification commune](./compose.worker-qualification.yml) réemploie exclusivement ces deux paramètres et les quatre de la surcharge E32 : aucun conflit avec le Compose signé stock, ni ajout de service, ni port ni remplacement d'image. Elle ne contient pas de secrets et ne doit pas faire partie du bundle signé.

**Contrôle hors runtime sur les vrais gardes Worker :** stock → ni E17 ni E32 ; E17 seul → seul E17 ; E32 seul → seul E32 ; combinaison → les deux. Les formes exactes des reçus restent séparées : un reçu HITL ne satisfait pas le validateur E32, une admission E32 ne satisfait pas le validateur E17, un reçu absent est rejeté. Cela ne prouve ni disponibilité des deux cibles ni autorité Policy ; aucune exécution n'a eu lieu.

Garder le reçu de réception stock avant activation du profil d'essai. Pour l'essai installé, conserver les cibles sur le réseau interne, générer des jetons dédiés distincts et vérifier les images réellement importées. Utiliser l'appliance E17 déjà inventoriée par SHA. Vérifier comment fournir le propriétaire privé E32 depuis le harnais existant sans montage du dépôt produit dans les services. Le cas HITL doit montrer l'état attente et l'absence de reçu d'exécution avant décision ; l'autre Run doit utiliser un changement réellement admis par la règle standard. La qualification commune est encore ouverte, sans nouvelle CI et sans changement de #1035.
