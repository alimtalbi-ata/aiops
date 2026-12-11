# Recette du statut GAMMA installé

À exécuter après vérification indépendante des originaux du nouveau producteur et mise à jour des pins du récepteur. Le récepteur signé historique ne possède pas le portail natif. Aucun montage de code, aucune activation d’incident, aucune seconde publication pendant la mesure.

1. Depuis un LAB isolé autorisé, installer le candidat exact selon la recette OCI existante. Confirmer l’image GAMMA et le Compose signé. Utiliser un projet dédié, sans autre publication de statut concurrente.
2. Appeler une fois `aiops status-publish RECEIVER PROJECT --authorized-lab`. Conserver `collected_at` du reçu, le SHA source OCI et l’identité de l’installation. Le script ci-après ne publie rien.
3. Avant les cinq minutes, lancer `python3 verify_installed_gamma_status.py RECEIVER PROJECT SHA COLLECTED_AT fresh --authorized-lab` depuis le répertoire du kit et conserver le JSON dans `fresh.json` (fichier privé).
4. Une fois les cinq minutes écoulées, lancer la même commande avec `expired --previous fresh.json --authorized-lab`. Le script exige le même moteur, conteneur, image et contenu du volume ; il contrôle le repli HTML sans ancien lien et le 503 JSON des clients automatiques.
5. Conserver les deux reçus privés et, si nécessaire, les captures natives avec le Playwright existant. Ce contrôle ne qualifie ni l’IA, ni une remédiation, ni l’intégralité du produit.
