# Récepteur E32 cache LAB : modèle de workflow prêt, non activé

Modèle hors de `.github/workflows` : `v3-e32-signed-cache-action-lab.yml.in`. Aucun retour CI n'est revendiqué. La procédure de démarrage rootless est reprise du récepteur signé précédent au SHA `aa147f1d16959b7afd2f992e6070f01e4ae0b707`, sans changer le workflow historique.

Pour C uniquement, et après le succès et la vérification des originaux du nouveau producteur :

1. Vérifier la révision choisie, les archives et le tuple réel suivant [le contrat](./E32-PRODUCTEUR-RECEPTEUR-PINS.md). Créer `.github/lab-pins/e32-cache-action.json` avec ces pins revus. Ne pas mettre de secret dans ce fichier.
2. Appliquer le [patch froid](./e32-cache-action-cold-receiver-rebind.patch) sur le candidat propre. Copier le modèle vers `.github/workflows/v3-e32-signed-cache-action-lab.yml`, contrôler le diff, puis publier une seule fois sur `qa/v3-e32-cache-action-installed-20261207`. Aucun autre nom de branche ni entrée automatique depuis le producteur.
3. Vérifier le catalogue d'étapes : checkout exact sans sources produit, réponse Run et deux archives authentifiées par ID, vérification des ZIP avant leur extraction dans le récepteur, contrôle froid du contenu et de la signature, puis une seule action cache et son Verify sur le même Run et daemon. Le dossier de sortie ne contient ni pins de jetons ni archives brutes.
4. Si l'essai métier rend une réponse ambiguë, ne pas relancer le job ou pousser un nouveau déclenchement pour récupérer un PASS. Examiner d'abord les reçus du Run et le point réellement atteint. Une seconde exécution ne constitue pas une preuve de reprise.

Qualification locale : 16 tests en Python normal et optimisé (pins et staging), YAML/sections shell analysés, archive historique de métadonnées 16007149054 répertoriée et extraite sur fichier privé après contrôle de ses octets. L'ancien producteur reste refusé par le contrôle d'admission du nouveau workflow. Aucun daemon ni incident lancé.
