# E36.11 — Bascule DGX vers Qwen

Parent E36.10 `26060a1d44d886860f5bf0a027f1ddba556c6333`. Suivre E36-9-CANDIDATE.md avec le nouvel artefact. La commande python3 -B e36_isolated_trial.py --models ajoute une troisième sonde après les paires directe et routée. Prévoir deux inférences locales supplémentaires, limitées à 120 s chacune. Sans --models, aucun appel supplémentaire.

La sonde déclenche immédiatement TimeoutError pour le transport DGX de chaque rôle dans un processus autonome. Elle ne modifie ni le réseau ni le circuit de GAMMA. Le routeur doit produire deux tentatives par rôle et obtenir une réponse Qwen 3.5 9B validée avec le bon rôle. Le contrôle de l’inventaire encadre la paire. Critic reçoit la sélection Analyst. Une contestation reste recevable comme preuve de fonctionnement du dialogue, une abstention bloque la qualification. Sans marqueur E36_SYNTHETIC_DGX_TIMEOUT_QWEN_PAIR_OK, le candidat ne peut être conservé avec --install --models.

La CI utilise le routeur réel et des réponses locales simulées. Sur Ubuntu LAB, la troisième sonde utilise le transport Qwen réel avec panne DGX simulée. Elle ne mesure pas les 60 s de délai réel. Les deux premières sondes nécessitent toujours le DGX pour la qualification complète. Le scénario VCENTER_API_DOWN en ligne avec Learn reste à valider séparément. Production DENY.
