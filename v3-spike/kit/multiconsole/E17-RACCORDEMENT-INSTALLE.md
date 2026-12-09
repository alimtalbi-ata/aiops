# E17 — raccordement installé : décisions et patrimoine à réutiliser

09/12/2026 — audit de source, pas de qualification runtime. Complément de E17-ROLE-ET-IDENTITE.md. Candidat examiné : b812ad4b412b55571aadc262c4fdd3e6d490e252. A/B/C : ne pas reproduire le moteur OIDC ni contourner les gardes LAB.

## Frontières exactes

- [http_demo.py L828–834](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/http_demo.py#L828-L834) : activation ScopedSubmission seulement sur épisode disposable, port=0, uid=1000, GITHUB_ACTIONS, même horloge et DurableApprovalGate ; container_lab explicitement interdit.
- [http_demo.py L865–879](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/http_demo.py#L865-L879) : container écoute 0.0.0.0:18080 ; e17_operator stocké après le contrôle. Ne pas supprimer la garde pour le rendre accessible.
- [e17_operator_http.py](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/e17_operator_http.py) : trois POST et disponibilité GET ; service absent => 404/DENY ; service présent mais adresse non-loopback => refus. Host/Origin et schéma ne prouvent pas une personne.
- [gamma-container.py](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/kit/gamma-container.py) : aucune injection e17_operator dans le serveur installé ; historiques n8n et E32 séparés, à maintenir en lecture seule.
- [e17_scoped_submission.py](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/e17_scoped_submission.py) : réutiliser résolution serveur du contexte, Policy simulation, reçu et journal, contrôle indépendant de cible. Aucun sujet humain ni tenant dans le contrat de contexte actuel.

## Donneurs à examiner, non qualifiés sur V3

| Source historique | Réutilisation ciblée | Limite |
|---|---|---|
| [#237](https://github.com/alimtalbi-ata/aiops/pull/237) 015b078eb9c8e76817e94c0f6f588c268511be63 | oidc_identity.py, oidc_session.py, vérification RS256/JWKS, PKCE, session opaque | identité seulement, store éphémère |
| [#241](https://github.com/alimtalbi-ata/aiops/pull/241) 1d5b6a4fb02e970bde46bceff4212e120f336f89 | core_acl_consumer.py, identité serveur et liaison exacte ressource | UNKNOWN seulement, ACL positive absente |
| [#262](https://github.com/alimtalbi-ata/aiops/pull/262) a3b476daca767d753c96657feaa5c865d1721a7c | actor_replay_fence.py, 013 nonce/revocation | pas d'ALLOW, migration à vérifier |
| [#273](https://github.com/alimtalbi-ata/aiops/pull/273) 2c2cda0a6dfcbf526bca491338dd40e9054aba7a | relecture session avant consommation | négatif TLS uniquement |
| [#332](https://github.com/alimtalbi-ata/aiops/pull/332) 5dcedd4f9561f713a35f881757f44512e4cfa526 | refus cookies ambigus, HTTPS navigateur | ancien portail, aucun port historique à modifier |

Les PR sont des pistes de réutilisation, pas des autorisations de fusion. Vérifier blobs, dépendances, identité/ACL et fermeture OCI avant portage sélectif. Ne pas appeler un service UNKNOWN comme s'il délivrait ALLOW.

## Séquence minimale proposée

A : identifier le fournisseur de session réel disponible en LAB, valider côté serveur subject et tenant, interdire les valeurs navigateur comme autorité. B : autorisation explicite sur incident/Run/target et permission de décision, revalider immédiatement avant consommation, conserver liaison Policy/HITL/Worker/Verify. C : composition privée d'un épisode E17 distinct de profils historiques, service interne loopback non exposé ; GAMMA authentifié en frontal avec contrôle serveur et transport interne borné. Préserver garde du dispatcher et ne pas déplacer les ports historiques. Choix final de topologie après revue A/B/C ; pas de nouveau composant autonome sans besoin établi. D : un seul parcours positif installé et refus absence session, lecteur, jeton interne, autre tenant, révocation avant consommation ; aucune nouvelle tentative sur refus, état/mesures et journal intacts. Reprendre recette E17 existante, pas de rejeu des campagnes E32.

Statut : SOURCE_REVIEWED, intégration et fournisseur réel non qualifiés, pas de changement runtime, HOLD L4, DENY production.
