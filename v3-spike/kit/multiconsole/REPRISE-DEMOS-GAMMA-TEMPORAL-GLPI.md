# Démo : mêmes incidents dans GAMMA, Temporal et GLPI après redémarrage

[Recette source LAB 47703134747](https://github.com/alimtalbi-ata/aiops/actions/runs/47703134747), job 146251506832, source `b88db0f6228b66854bce8face3afe67c6adb50e5`. [Archive originale](https://github.com/alimtalbi-ata/aiops/actions/runs/47703134747/artifacts/16010054545) : 12 251 013 octets, SHA-256 `0ccf3c66670e8a138e21acac9cbc1212bbe31837a444540ad566a424c3f9fa8c` et CRC de 111 fichiers vérifiés. Tous les cas sont synthétiques sur cibles LAB.

| Scénario | Run commun | GLPI | Sondes OK (normal → panne → après) | Verify |
|---|---|---:|---|---|
| vCenter | RUN-877FBD533A37BBF3 | 2 | 5 → 0 → 5 | Rétabli |
| vCenter | RUN-0FF059F9EB7C63A0 | 3 | 5 → 0 → 0 | Non rétabli |
| NAS | RUN-52FD58166339D6FD | 4 | 5 → 0 → 5 | Rétabli |
| NAS | RUN-333908295384C8F7 | 5 | 5 → 0 → 0 | Non rétabli |
| Réseau | RUN-9886F4C0207AE7F2 | 6 | 5 → 0 → 5 | Rétabli |
| Réseau | RUN-CD1A47FCEEB9FCC5 | 7 | 5 → 0 → 0 | Non rétabli |

Audit local : huit services mêmes IDs, nouvelles dates de démarrage ; relecture sans nouveau workflow ni action ; onze événements par workflow, même empreinte d’historique ; 42 références Evidence (sept par ticket, comparaison incluse) concordantes avec les rapports. Vérifiés aux reçus : six captures Temporal et six GLPI à 1920 × 1080, dix-huit captures GAMMA au viewport bureau 1920 × 1080 (panneaux recadrés en pixels). Les empreintes canoniques des rapports de campagne et de redémarrage concordent avec les reçus GLPI et Temporal, distinctes de l’empreinte des fichiers JSON formatés.

**Montage conseillé :** juxtaposer vCenter #2 et NAS #5. Pour chaque Run, GAMMA indique l’état mesuré, Temporal montre l’historique du workflow, GLPI donne le dossier du même incident. Montrer que Temporal terminé ne signifie pas que le service est rétabli. Réutiliser les PNG originaux, sans rejouer. `enterprise-gamma-captures/`, `enterprise-temporal-captures/<Run>/temporal-history.png`, `glpi-proof/historical-capture/glpi-history-<Run>.png`.

**Périmètre exact :** LAB source, pas le paquet OCI installé, ni E17/E32. Les décisions présentées ne sont pas une admission indépendante en production. Mattermost ignoré ; ne pas présenter Grafana, Prometheus, n8n ou écran PostgreSQL d’autres Runs comme preuve de ceux-ci.
