# E36.8 — Contrôle du modèle local

Reprise sélective de 62776667e1ee95fa96abc62bc4e58b0c7cbb00a4 avec conservation du contrôle des deux rôles de 6ec57fb2.

Depuis v3-spike/vertical sur le LAB rootless, utiliser `bash e36-models.sh` pour contrôler l’inventaire sans inférence. Le code de sortie vérifie uniquement la présence unique du modèle Qwen 3.5 9B avec l’empreinte de e36_backend.DIGEST. Les sorties DGX et GAMMA de ce mode sont informatives.

Pour les sondes du LAB, `bash e36-models.sh --infer` teste directement DGX puis Qwen et `bash e36-models.sh --route-qwen35` teste le routeur. Un échec du contrôle initial interdit l’appel à Qwen. Un changement d’empreinte au contrôle final invalide le résultat. Un succès du routeur seul ne prouve pas une bascule. L’inventaire ne prouve pas quel modèle a servi une requête.

CI sur réponses simulées, sans accès aux modèles installés. Aucun changement de routage Enterprise. L4 HOLD / PROD DENY.
