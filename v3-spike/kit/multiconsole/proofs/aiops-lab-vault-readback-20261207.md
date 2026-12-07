# Contrôle de relecture privée des originaux LAB

Le [dépôt GitHub public](https://github.com/alimtalbi-ata/aiops) et sa [rétention temporaire E32](https://github.com/alimtalbi-ata/aiops/actions/runs/47813613286/artifacts/16055679425) ne constituent pas un coffre privé durable. Ce contrôle ne télécharge ni ne transfère rien. Le propriétaire du stockage doit choisir une destination privée durable et en vérifier les droits et la durée. Après copie depuis une session approuvée, nommer les cinq ZIP originaux par leur ID (pas l'enveloppe groupée de rétention) et exécuter `python3 audit_release_vault.py CHEMIN_DU_DOSSIER` sous Linux/WSL avec un répertoire `0700` et les fichiers `0600`.

| Lot | Métadonnées | OCI | Preuve métier |
|---|---:|---:|---:|
| E17 [producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47672261739) | 15997237843 | 15997432534 | – |
| E32 [producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47780479679) et [récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47792973691) | 16043296306 | 16043351432 | 16046873955 |

Le contrôle lit les SHA/tailles épinglés et vérifie les CRC sans extraction. Les permissions locales strictes, liens, substitutions et changements pendant lecture sont contrôlés, mais la durabilité, les ACL distantes et le chiffrement ne sont **jamais** inférés. Les deux originaux OCI seuls totalisent 4 317 967 589 octets ; prévoir une destination autorisée avec de la marge de stockage. Pas de reproduction des images, ni de remplacement par une réédition.

Tests : trois vrais petits originaux vérifiés en zone de travail, résultats réel 3/5 avec deux OCI manquants (exit 2 normal/-O) ; fixture, lien symbolique, permissions trop larges et altération à taille identique contrôlés. Aucun des deux OCI n'a été recopié ni relu sur une destination privée. Le reçu d'accès au stockage durable reste à confirmer par C. Rien n'est déployé ; #1035 HOLD indépendant.
