# GAMMA · Mesures Capacity du dossier actif

Dans Vérification, utiliser « Lire le suivi et les connaissances ». La vue RECOVERED montre les mesures de référence, de défaut et après intervention pour un même identifiant de cible. Le délai relie les horodatages du défaut et du dernier relevé. Il ne représente ni une durée de panne client ni une preuve de causalité.

| Capture de test | Référence | Incident | Après action |
|---|---|---|---|
| capacity-cpu.png | Charge inactive | Active | Inactive |
| capacity-disk.png | 64 Kio libres | 4 Kio | 64 Kio |
| capacity-sql.png | 0 connexion | 3, requête en échec | 0, requête réussie |

Les captures Chromium à 1440 × 900 emploient des réponses de test synthétiques et un délai fictif de 12 secondes. Le pool SQL est simulé, le quota est logique et le CPU suit uniquement le processus de charge. Déplier les empreintes Temporal et Policy pour rapprocher les reçus. L’interface compare des champs et ne vérifie pas la signature du journal. Les empreintes seules ne démontrent pas l’identité du Worker.

La recette Playwright de test_gamma_http.py utilise le dossier B du catalogue. Pour chaque famille, remplacer séparément l’incident, la cible, la référence d’historique puis la référence de revue par une valeur étrangère. Les cartes doivent disparaître, le statut doit rester DENY et aucun POST ne doit partir. Vérifier également l’effacement au changement de sélection.

Ce candidat source modifie HTML et CSS. Réinstaller et qualifier les nouvelles empreintes en LAB avant livraison OCI. Le contrôle de la version précédente reste associé à son SHA.
