# Intégrations métier — contrat de raccordement LAB
Réutiliser les profils signés compose.n8n.yml, compose.glpi.yml et compose.mattermost.yml, déjà admis par verify-full-enterprise-support.py. Aucun téléchargement ni build des images applicatives.
## n8n
Extension du projet Core, profil n8n-lab explicitement activé. Générer et conserver V3_N8N_ENCRYPTION_KEY et V3_N8N_INTAKE_TOKEN dans un fichier privé 0600. Réutiliser V3_LAB_TOKEN du socle sans le publier. Réseau n8n_integration interne, aucun port hôte dans le profil signé. Volume v3-n8n-data. Importer le workflow signé n8n-incident-to-run.json par le mécanisme existant de qualification; vérifier un incident synthétique via la passerelle, sans autoriser une remédiation. Ne pas exposer l'éditeur par modification non signée.
## GLPI
Projet Compose indépendant, secrets GLPI_LAB_DB_PASSWORD et GLPI_LAB_ROOT_PASSWORD privés, GLPI_LAB_PORT loopback libre. Le profil signé ne définit pas de volumes nommés explicites pour MariaDB ou GLPI : vérifier les montages réellement créés et leur conservation avant de revendiquer une persistance. Ne pas attacher des données clients. Vérifier HTTP et création/lecture d'un ticket synthétique.
## Mattermost
Projet indépendant, MM_DB_PASSWORD privé, MM_LAB_PORT loopback libre. Volume v3-mattermost-db. MM_LAB_BINDING_DIR doit provenir d'un mécanisme qualifié de binding et de relais GAMMA réel, jamais d'un fichier fictif. Vérifier le callback et la lecture du dossier sans action non autorisée. Pas de démarrage tant que le binding privé n'est pas prêt.
## Qualification
Observabilité active : run 48553349909. Socle persistant : run 48548824527. Ne pas transférer ces verdicts aux intégrations métier. Chaque module doit prouver ses identités d'images, disponibilité effective, conservation du socle et persistance applicable. Aucun PASS métier revendiqué ici. Production DENY.
