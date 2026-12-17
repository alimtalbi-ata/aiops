# NovaShop S3 — contrôle de réutilisation privée (#845)

Source LAB [E34](https://github.com/alimtalbi-ata/aiops/actions/runs/50095433661), commit `785d062ecd9143fd98f504f043009b8aaf7e5ac2`.
Conserver le ZIP original 17135877176. Une recompression ou un remplacement échoue au contrôle SHA-256. Après expiration de l'artefact, utiliser la copie exacte hors ligne.

Depuis la racine du dépôt, avec Python 3.12 et SQLite compatible deserialize, exécuter

```sh
export PYTHONPATH=app:v3-spike/vertical:v3-spike/qa
python3 -m unittest -v test_learned_rag_references test_rag_model_advisory.RagModelTest test_novashop_s3_learn
python3 -O v3-spike/qa/check_s3_reuse.py /chemin/17135877176.zip
```

Le contrôle lit la base privée en mémoire et rapproche les deux Runs du catalogue, de la comparaison et du rapport. Le cas ne peut servir de référence si le candidat partage un identifiant de preuve historique, même sous un autre Run avec une empreinte différente. Un contexte incohérent est refusé. La vérification de l'authenticité des preuves courantes reste à la charge du service amont.

Seule la recherche suivante est simulée. Elle doit rendre une citation historique distincte des observations, sans action ni causalité. Aucun nouvel appel IA, incident physique ou entraînement. Le Verify privé ne vaut pas attestation globale. HOLD L4.
