# n8n : seuil de publication de l’écran de résultat

Lot dédié : [47450746951](https://github.com/alimtalbi-ata/aiops/actions/runs/47450746951) sur `27616e767b12357b92affcca555fbdd91b48a2a2`. C’est un **LAB source synthétique distinct** du parcours GLPI installé. Aucun résultat n’est déduit du test de connexion [47450244616](https://github.com/alimtalbi-ata/aiops/actions/runs/47450244616), qui prouve uniquement la lecture du workflow après redémarrage.

## Avant d’insérer le plan
1. Ouvrir les trois artefacts de **la même exécution** : `v3-n8n-one-native-seed`, `v3-n8n-one-native-result`, `v3-n8n-one-ui-checkpoints`. Relire leurs identités, empreintes ZIP et CRC. Une archive manquante ou un job interrompu ne qualifie pas le résultat.
2. Exiger le SHA complet et le même Run entre `receipt.json` de la semence et celui du dossier de capture. Le postcheck doit indiquer 1 reçu avant, 2 après, lignes canoniques inchangées et `browser_result_qualified=true`. Le reçu de capture doit attester une requête d’exécution UI, un rejeu rattaché au même Run et aucune autorisation de production.
3. Vérifier les SHA-256 des deux PNG natifs : contexte (canvas) et résultat (panneau visible). Ouvrir le résultat à 100 % : le Run, le nœud et le résultat doivent être lisibles ; aucun secret, champ de connexion ni donnée étrangère ne doit être visible. Regarder aussi le frame exporté.
4. Si conforme, présenter « le même Run revient après un rejeu, sans doublon ni remédiation » et non « le workflow n8n a réparé vCenter ». Placer ce plan près de la légende de LAB source, pas dans le bloc GLPI installé.
5. Si échec, enregistrer le premier point observé : connexion, lecture du workflow, canvas, activation native ou panneau de résultat. Reprendre uniquement à ce point, sans relancer les lots réussis. L’éditeur seul reste une preuve distincte et ne remplace jamais le résultat.
