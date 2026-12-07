# E32 cache LAB : passage du producteur signé au récepteur métier

État : préparation sur qa/v3-e32-producer-rebind-prepared-20261207. Aucun build, import, essai métier, ni statut PASS d'installation.

## Producteur : deux verrous ensemble

Base relue : `efd64ae0cbb36a18b0f4c3df8b2217c714e510b8`. Le fichier `e32-cache-action-producer-rebind.patch` est inerte : il ne modifie aucun workflow actif. Il remplace exactement la branche du déclencheur du producteur et celle vérifiée par son script par `qa/v3-e32-cache-action-signed-20261207`. C contrôle que le candidat conserve la pile E32, vérifie le diff indexé (`git apply --index --check`, puis `git apply --index`), et garde la publication du nouveau producteur. Ne pas utiliser de glob, ne pas appliquer à la branche historique et ne pas changer les filtres de chemins. Les deux checkouts restent à `GITHUB_SHA`. Conserver les anciens originaux sans relancer leur CI.

## À remplir exclusivement après le succès du nouveau producteur

| Champ | Source à contrôler |
| --- | --- |
| Dépôt, workflow, branche | `alimtalbi-ata/aiops`, `.github/workflows/v3-console-release.yml`, `qa/v3-e32-cache-action-signed-20261207` |
| Run GitHub et SHA complet | Métadonnées GitHub du push exact, succès terminé ; le SHA de la source est aussi le SHA du checkout producteur |
| ZIP de métadonnées signé | `v3-enterprise-console-release-signed-producer` : ID, octets, SHA-256 du ZIP et expiration |
| ZIP de contenu OCI | `v3-enterprise-console-release-oci-content` : ID, octets, SHA-256 du ZIP et expiration ; ID différent |
| Clé publique DER, daemon producteur, BOM, TAR OCI | SHA-256 de `proof/auth/public.der`, identifiant du manifeste signé, SHA-256 du BOM Entreprise, SHA-256 des octets de `content.tar` ; confirmer le reçu et la signature à partir du tuple revu par C |
| Copie durable | Les deux ZIP originaux, empreintes et conservation vérifiées avant qualification |

Ne pas déduire le pin de confiance d'un fichier présenté au récepteur comme unique source. Le SHA-256 du ZIP GitHub OCI n'est **pas** le SHA-256 du TAR signé qu'il contient. Contrôler les deux niveaux. Aucun numéro, hash ni verdict du producteur précédent ne vaut pour ce candidat. Refuser un tuple incomplet, un ZIP expiré ou une provenance qui ne concorde pas.

## Récepteur séparé, stock puis métier

Branche réservée : `qa/v3-e32-cache-action-installed-20261207`. Lancer le workflow propre au récepteur uniquement après relecture du tuple réel ; son propre verrou de branche et celui de `console-cold-receiver.py` doivent correspondre à cette branche, en mode `--enterprise` sans `--business`. Le script froid présent sur la base est encore verrouillé sur la branche runtime historique. Le workflow readback de référence `aa147f1d16959b7afd2f992e6070f01e4ae0b707` a un autre verrou et ne doit ni être déclenché ni servir de preuve nouvelle.

Entrée stock : `--expected-tuple SOURCE_SHA PRODUCER_CHECKOUT_SHA PUBLIC_DER_SHA256 PRODUCER_DAEMON_ID BOM_SHA256 CONTENT_TAR_SHA256 PRODUCER_RUN`. Exiger deux artefacts originaux conformes, signature correcte, un daemon froid rootless distinct, 17 images et 13 services d'origine, sans code produit ni reconstruction. Vérifier le ZIP téléchargé par ID avant extraction ; les métadonnées GitHub ne remplacent pas le contrôle des octets ni de la signature.

Entrée métier : utiliser les mêmes `SOURCE_SHA` et `PRODUCER_RUN` dans `E32_SIGNED_EXPECTED_SOURCE_SHA` et `E32_SIGNED_EXPECTED_PRODUCER_RUN`. Installer `PyYAML==6.0.2` pour le récepteur, vérifier que les deux phases partagent le même daemon, puis appeler uniquement `run_e32_signed_cache_action_ci.sh`. Le script ne doit pas être raccordé au récepteur readback historique. Garder la preuve jointe Policy → Temporal → Worker → Verify sur le même Run ; ne pas relancer une action si la réponse est ambiguë. Une installation stock réussie ne valide pas le parcours métier ; aucune autorisation de production.
