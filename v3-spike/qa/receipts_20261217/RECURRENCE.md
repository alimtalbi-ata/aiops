# Relecture des avis sur une référence Learn · LAB Capacity

La sélection d’un candidat et l’applicabilité d’une ancienne résolution sont deux décisions distinctes. Sur [5472719](https://github.com/alimtalbi-ata/aiops/actions/runs/50036678447), la récidive CPU RUN-123C4461B6EF7B10 a conservé le candidat. Analyst recommandait de vérifier la référence du Run RUN-05C355D792295E0E. Critic l’a jugée inapplicable. Aucune action n’a été soumise sur cette récidive.

Après reprise, le lecteur charge le cas Learn et la décision persistée. Il contrôle la famille, les identités de Run, le périmètre, la chronologie, les deux avis et les empreintes. Dans le reçu de chaque escalade ou récidive, le champ reuse_receipt reprend les deux avis et leur signification.

| Valeur | Interprétation |
|---|---|
| DISAGREEMENT | Les modèles divergent sur la référence. Vérifier les observations courantes. |
| CHECK_ONLY | Les deux modèles proposent de vérifier cette piste. |
| NO_REUSE | Les deux modèles ont le même avis sans retenir la piste. |

Aucun état ne vaut autorisation, preuve actuelle ou cause établie. Le statut de l’incident et la décision Policy restent séparés. Le contrôle CI compare les six relectures aux avis publiés avant reprise. Il refuse les changements de conclusion, d’empreinte, de Run source, d’autorisation ou de liste des rôles. Le fichier capacity-reread.json conserve le résultat. Les anciens reçus restent exploitables par les contrôles historiques sans leur attribuer cette nouvelle preuve.

Cette campagne concerne le kit source, sur incidents provoqués et modèles réels. Elle ne qualifie pas la distribution OCI ni une restauration après perte du stockage.
