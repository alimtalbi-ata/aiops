# Enterprise / Storage — complément de preuves de livraison, 12 décembre 2026

Statut : registre PO informatif, non signé, non exécutable. Base du registre existant : b9c9fb3ef0b9cab18fdf414c82b1aa2fc7c549a5, fichier enterprise-storage-lab-lock.json. Aucun changement de lock, de produit, de signature ou de contrat. Ne jamais agréger ces résultats en un PASS d'installation commune.

| Domaine | Source produit | Récepteur / workflow | Archive originale (ID, SHA-256, octets) | Verdict limité |
|---|---|---|---|---|
| Storage compagnon NAS | 16c2ab56a81f48a77866c1433eee5c65a4100982 ; support 0a1dc34638f86de85dffc06f4ed433d7a8bf9c65 | [48900266318](https://github.com/alimtalbi-ata/aiops/actions/runs/48900266318), job 150389207842 | 16582204066 ; 124c21f09ed21f838de3ed565bd6a5d523505bb8b55b6104e1fb8ec1e3fad44f ; 1049 | Signature support, activation NAS, NFS/SMB du compagnon. Le champ signed_receiver_pending du lock historique est dépassé au niveau CI. |
| Storage P2b joint | 1b71a83499a1c7b82c5dd70e3c406034cc13e8db | 93b62f0c395014a2a09b3f7081c35b385a2e1b34 / [48924777970](https://github.com/alimtalbi-ata/aiops/actions/runs/48924777970), job 150472474624 | 16594849052 ; b3bc08c2249cde58075611b4febc5015422e56d76ea8b029b231d251634053bb ; 13558 | Restauration 24 images, observation P2b sans remédiation. |
| E32 Owner offline | 1b71a83499a1c7b82c5dd70e3c406034cc13e8db | c91c25d4d57830f1f2c8283ee7b9a8c55fb2383e / [48930399420](https://github.com/alimtalbi-ata/aiops/actions/runs/48930399420), job 150490987492 | 16597273798 ; 41377f6abdfacc5b14584f099e9e64b3597ee9bbe2dd9c2a3be25be860dbed99 ; 12931 | Profil installé hors réseau, pas action métier. |
| E32 récupération | 5fcc6c3ee0a60b9fa6d4349a19c92ac77fe23048 | aa8ffc4edc51328aaf8219d91e83e650386367bf / [48943934824](https://github.com/alimtalbi-ata/aiops/actions/runs/48943934824), job 150535190137 | 16603594895 ; 50c39e453260cc772c2eddae14d41bb7516c2f538478070a42204651f81cf86a ; 18260 | CI récepteur RECOVERED et checkpoint SUCCESS, audit indépendant original à confirmer. |
| E32 non-récupération | 5fcc6c3ee0a60b9fa6d4349a19c92ac77fe23048 | 02752f2a67b3fc4a76a5cb6a57b994f34125eac6 / [48951937032](https://github.com/alimtalbi-ata/aiops/actions/runs/48951937032), job 150560980337 | 16607642297 ; af39f062df02cb7eacf80d35a632d4c7d6caa9b4b476591cdb80e918a20a01f6 ; 18724 | D confirme 5/0/0 BLOCKED v4, CI FAILURE, PNG absent. |
| E17 lecture privée | ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f | ea186b7c48b35113cda5fdd4c1631f2d461390f0 / [48486854748](https://github.com/alimtalbi-ata/aiops/actions/runs/48486854748), job 148947777726 | 16374735634 ; 66e636789cb48019474d68272d62d4c728d3b314a0fb42a8ac25bb5bf0c9e63d ; 13571 | HTTPS lecture seule et témoin PostgreSQL ; aucune décision humaine ni soumission. |
| Temporal UI echo | 43ee86265797c48a80b285f453a02e32605b44c7 (fixture, pas source produit signé) | [48962118768](https://github.com/alimtalbi-ata/aiops/actions/runs/48962118768), job 150593486129 | 16611842153 ; 8371e8eece74727425ef42365fc3e0ace32da81395fdcbcde2e2123d9882a332 ; 255272 | Capture native 1920x1080, ECHO_ONLY_NOT_SIGNED_E32. |

Méthode : étapes CI relues, journaux et métadonnées API concordants pour les archives contrôlées ; aucun recalcul indépendant des ZIP par le rédacteur de ce complément. Le contre-audit D sur E32 négatif est référencé [ici](https://github.com/alimtalbi-ata/aiops/issues/1023#issuecomment-7648421050). Les reçus d'origine font autorité ; cette table n'est ni un reçu métier ni une autorisation d'exécution.

## Décisions d'intégration
- Ne pas requalifier le compagnon Storage déjà validé uniquement parce que le lock historique indique pending. Réviser le lock dans son processus normal, avec D et les consommateurs du schéma.
- Ne pas présenter Storage P2b sur 1b71a834 comme PASS sur 5fcc6c3e. Vérifier la fermeture des dépendances sur le candidat cible, puis uniquement le parcours impacté si nécessaire.
- Conserver les deux résultats E32 séparés, sans rejouer leurs identités. Utiliser le correctif UI déjà qualifié en fixture lors d'une recette requise, pas une campagne répétitive.
- E17 : disposer de l'origine HTTPS privée, IdP, grants, opérateur et témoin avant de créer l'épisode borné ; décision humaine réelle distincte de la soumission. Ne pas substituer Playwright à l'opérateur.
- Aucune équivalence entre reçus, aucun transfert de PASS entre sources, aucun GO production.

HOLD L4. combined_runtime_qualified=false. production_authorized=false.
