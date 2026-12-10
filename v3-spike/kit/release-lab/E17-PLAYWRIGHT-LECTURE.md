# Recette navigateur E17, lecture seule

Complément au [témoin HTTPS déjà acquis](https://github.com/alimtalbi-ata/aiops/actions/runs/48486854748/artifacts/16374735634). Ce client Playwright est une sonde côté récepteur ; il ne modifie aucun conteneur applicatif du producteur signé.

- C : instancier le navigateur Chromium sur le réseau interne du récepteur,
  images résolues par digest, sans port publié. La CA du LAB doit être
  réellement approuvée par Chromium. Ne pas désactiver la vérification TLS.
- Reprendre le provisionnement éphémère du compte synthétique du LAB. Monter
  uniquement les données d'authentification nécessaires au navigateur, en
  lecture seule. Pas de clé privée, écran de connexion, trace, HAR, URL OIDC
  ou cookie dans les artefacts.
- La sonde prend `read-empty RUN… INC…` ou `read-granted RUN… INC…`
  et observe `/dossier`. Le seul POST du navigateur autorisé est le
  formulaire d'authentification du fournisseur d'identité du LAB. L'application
  n'en reçoit aucun. Reprendre sur le même dossier : 403 sans droit, 200
  avec droit, puis 403 après révocation. L'anonyme doit rester en 401.
- Sur 200 seulement, la capture native Full HD relie le Run, l'incident et
  la gravité. Le récepteur valide l'enveloppe, le SHA-256 et la dimension
  avant de conserver le PNG. Conserver source, digests du paquet et du
  navigateur, job, Run, incident et verdict.
- Deux tests unitaires hors ligne passent en modes normal et optimisé :
  frontière réseau et enveloppe PNG. **Pas encore de Chromium exécuté, de
  PNG réel ni de geste humain**. Une session synthétique scriptée ne
  qualifie pas l'approbation humaine.
