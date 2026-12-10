# E17 — transfert du témoin Chromium vers la session opérateur LAB

## Acquis exact, lecture seule

Producteur ab91c2c9e84a390145c46cb45c00e7cd3ccccb3f / 48478999083, récepteur 27d0275b6077a8bceaf3b3f438b229458ca0538b / 48499492036. [Archive 16380688168](https://github.com/alimtalbi-ata/aiops/actions/runs/48499492036/artifacts/16380688168) : RUN-CF97FBB3B5D01446, 401/403/200/403, zéro grant de décision et zéro commande. Contre-expertise locale sur les ZIP originaux : SHA-256, OpenSSL Ed25519, 42 fichiers scellés, 24 images, CRC et scanlines PNG 1920×1080. Voir JSON adjacent.

## Blocage réel

Le récepteur est un programme réservé au runner GitHub-hosted rootless, avec contrôle du nom de branche et de la racine Docker. Le navigateur est lancé headless avec une identité de test. Le finally supprime l'IdP et le projet avec ses volumes. La session ne peut donc pas être remise à un opérateur après le job. Le GET /dossier est minimal et son contenu est en lecture seule. La capture montre uniquement Run, incident, gravité : ne pas la présenter comme une console de décision enrichie.

## Conditions de livraison du chantier déjà ouvert (pas de nouveau train)

- C : fournir un LAB privé persistant et accessible par navigateur, réutilisant les images exactes admises et la topologie interne ; accès aux deux origines HTTPS e17-operator.lab.test et e17-idp.lab.test avec CA de LAB validée, aucune exposition publique ni contournement Host/Origin/TLS. Identités et secrets éphémères gérés hors artefacts. Séparer la vie du LAB et la destruction explicite de la session ; durée bornée, nettoyage attesté.
- A : conserver le GET /dossier strictement en lecture seule et les frontières OIDC ; enrichissement ergonomique du dossier distinct de la qualification de l'autorisation. Interface de décision explicite seulement après raccord des commandes et contrôle serveur par B.
- B : ne pas confondre e17:read et e17:decide ; preuve de décision humaine via grant nominatif exact, demande, décision puis soumission séparées, relecture du même Run. Le GO de développement n'est jamais une approbation d'incident. Pas de clic scripté pour attester une personne.
- D : contre-expertise avant/après, identité de l'instance et de l'acteur, décision unique, Temporal/Verify/Core/PG, aucun secret en preuve. Si refus, péremption, interruption ou soumission ambiguë, ne pas rejouer automatiquement.

Le nouveau kit reste qualifié pour la lecture privée Chromium uniquement à ce stade. Le kit historique multiconsole et E32 n'est pas assimilé à ce candidat. L'hôte LAB réutilisable n'est pas fourni par l'archive et n'a pas été créé par cette contre-expertise. Aucun rebuild ni replay, aucune modification du runtime actif, aucune autorisation de production.
