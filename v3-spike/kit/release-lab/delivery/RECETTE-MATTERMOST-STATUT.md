# Statut natif de Mattermost en LAB

Depuis une installation signée autorisée où Mattermost est déjà actif :

```sh
bash v3-spike/kit/release-lab/aiops mattermost status RECEIVER PROJECT --verify-http --authorized-lab
```

La commande vérifie l’identité des conteneurs et le port loopback, puis utilise le [ping système natif de Mattermost](https://raw.githubusercontent.com/mattermost/mattermost-api-reference/master/v4/source/system.yaml) sans jeton. Elle ne démarre rien, ne poste rien et n’appelle pas le relais GAMMA. `http_verified=true` confirme uniquement la réponse HTTP de cette instance. La commande métier et la persistance restent à vérifier séparément. Le statut sans option et les commandes GLPI restent inchangés.

### Depuis une installation initiale

Avec Mattermost et sa liaison privée déjà configurés dans le fichier LAB :

```bash
bash aiops deploy CONFIG ARCHIVES NEW_RECEIVER --verify-mattermost-http --authorized-lab
```

Cette option vérifie le GET natif après les commandes de démarrage. Elle ne
contacte pas le relais et ne crée aucun ticket, message ou incident. Le
résultat `mattermost_http_verified` ne vaut pas qualification du parcours métier.
Si la phase `mattermost_http` échoue, l’installation déjà créée reste en place.
Ne relance pas `deploy` sur ce récepteur : réutilise la commande `mattermost
status … --verify-http` ci-dessus pour reprendre le contrôle en lecture seule.
