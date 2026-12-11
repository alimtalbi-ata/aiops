# Recette GAMMA V2 : lier le statut installé aux 24 images restaurées

Ce contrôle complète `RECETTE-GAMMA-STATUT-INSTALLE.md` au commit `48e247fd`. Il ne lance pas le récepteur, ne publie pas un second statut et ne rejoue aucun incident.

Après la restauration à froid du producteur V2 `8fd050c6` par C, utiliser GAMMA de la **base signée avec port loopback**, et non du profil nommé privé sans exposition. Conserver les preuves du même moteur. Publier le statut une fois selon la procédure existante, puis lancer la sonde existante `verify_installed_gamma_status.py` en mode `fresh`, et après cinq minutes en mode `expired --previous fresh.json`. Garder les deux sorties privées.

Depuis le répertoire release-lab, lier ensuite ces lectures au reçu de restauration et au BOM vérifié :

    python3 bind_gamma_v2_status_acceptance.py ../../../.github/lab-pins/gamma-status-v2-8fd050c6.json RECEIVER fresh.json expired.json --authorized-lab

Le contrôle refuse les anciennes réceptions, les inventaires incomplets et les substitutions de moteur, conteneur, image et statut. Il ne valide pas seul une signature : il contrôle les octets du BOM avec le verrou vérifié et se joint au reçu de restauration contenant les preuves de signature. Les tests de cette branche emploient des reçus fictifs, pas une installation réelle. Le verdict L4 reste séparé.
