# AIOPS V3 Enterprise — démarrage opérateur LAB

Candidat produit exact : `5b3c3a0efd0f1f11110053a6d483cfa2439616ed`, producteur [47819922463](https://github.com/alimtalbi-ata/aiops/actions/runs/47819922463), installation froide CI [47821450756](https://github.com/alimtalbi-ata/aiops/actions/runs/47821450756) PASS. Le nouveau lanceur local est un candidat non encore qualifié sur un hôte opérateur. LAB isolé uniquement, aucune autorisation de production.

## Préparer l'hôte

- Linux AMD64, utilisateur non-root dédié exclusivement à ce LAB ; Docker rootless, Compose v2, Python >= 3.11, OpenSSL, PyYAML et espace disque suffisant pour les ZIP, le TAR, les blobs et les volumes.
- Provisionner un daemon rootless **vide**, avec data-root exactement `$HOME/.local/share/aiops-v3-lab/docker-data`. Le dossier parent doit appartenir à l'utilisateur et être mode 0700. Ne pas modifier le daemon d'un utilisateur existant ni arrêter un autre projet.
- Le socket explicite est `unix:///run/user/$(id -u)/docker.sock`. Ne pas utiliser sudo pour les commandes de plateforme. Les ports 15080 et 18080 doivent être libres. L'installation initiale doit pouvoir obtenir l'image bootstrap du registry par digest ; elle n'est pas entièrement hors ligne.
- Le logiciel de démonstration utilise uniquement des données synthétiques ; accès local loopback. Ne pas publier ces ports vers Internet, un réseau d'entreprise ou un reverse proxy.

## Récupérer les originaux

Télécharger les deux archives sans les modifier :
- [Métadonnées signées, 16058399515](https://github.com/alimtalbi-ata/aiops/actions/runs/47819922463/artifacts/16058399515).
- [Contenu OCI, 16060900223](https://github.com/alimtalbi-ata/aiops/actions/runs/47819922463/artifacts/16060900223).
- Après expiration initiale, les originaux figurent aussi dans le [paquet de conservation 16060279345](https://github.com/alimtalbi-ata/aiops/actions/runs/47821901520/artifacts/16060279345), jusqu'au 7 mars 2027 ; extraire les deux ZIP internes exacts, pas le TAR directement.

Récupérer uniquement les scripts du lanceur sur la branche `qa/v3-enterprise-operator-lab-20261207`, par exemple via un checkout sparse du dossier `v3-spike/kit/release-lab`. Aucun build ni montage des sources applicatives.

## Installer et laisser les services actifs

```bash
export DOCKER_HOST="unix:///run/user/$(id -u)/docker.sock"
unset DOCKER_CONTEXT DOCKER_TLS_VERIFY
cd v3-spike/kit/release-lab
python3 enterprise-lab.py install /chemin/16058399515.zip /chemin/16060900223.zip
```

Le lanceur vérifie les deux ZIP, reprend le récepteur à froid existant, vérifie les signatures, l'identité des 17 images, les fichiers de support et démarre les 13 services. Le profil historique GAMMA est vérifié puis désactivé. En cas de succès, les services restent actifs. En cas d'échec, la qualification s'arrête et la reprise automatique est refusée ; conserver le dossier et examiner la cause, ne pas effacer les volumes.

## Utilisation quotidienne

```bash
python3 enterprise-lab.py status
python3 enterprise-lab.py stop
python3 enterprise-lab.py start
```

Les commandes ciblent les identités exactes des conteneurs du projet. Elles ne recréent pas les images, ne rejouent pas les incidents et ne suppriment aucun volume. Le statut affiche les URL locales réellement attribuées aux consoles. GAMMA : http://127.0.0.1:18080 ; les ports Grafana, Prometheus, Temporal UI et Alertmanager sont attribués dynamiquement en loopback. Les identifiants générés sont conservés dans `$HOME/.local/share/aiops-v3-lab/operator-credentials.json`, mode 0600. Grafana : utilisateur admin et valeur privée V3_GRAFANA_PASSWORD. Ne jamais partager ce fichier ou le mettre dans Git.

## Limites honnêtes

Le lanceur démarre le profil Enterprise standard, pas une remédiation automatique ou une nouvelle campagne IA. GLPI, n8n et Mattermost ont des preuves natives séparées mais ne font pas partie de ce BOM à 13 services. L'intégration commune, la démonstration E32 et la qualification locale de ce lanceur sont des étapes distinctes. Pas de production.