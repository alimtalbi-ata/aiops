# Reprise du flux de supervision en LAB

Depuis la racine du dépôt, avec Node 24 et Python, générer le catalogue vérifié et lancer les essais isolés.

```bash
export PYTHONPATH=v3-spike/vertical:v3-spike/qa:v3-spike/kit
python3 -B -m gamma_watch /tmp/watch "$(git rev-parse HEAD)"
node v3-spike/qa/test_gamma_watch_stream.cjs /tmp/watch
script="$PWD/v3-spike/qa/gamma_watch_stream.cjs"
cd /tmp/watch
node "$script" --etat suivi.sqlite -
```

Le dernier programme lit une ligne JSON par instant sur l’entrée standard. Chaque ligne doit avoir la même source LAB, un instant UTC strictement croissant espacé de cinq secondes au minimum, et des indicateurs du catalogue. Exemple pour deux lancements consécutifs sur la même base locale, une ligne par lancement.

```json
{"environment":"LAB","source":"LAB-01","at":"2027-01-02T08:59:40Z","values":[{"resource":"NODE-CI-ENT-OBJENDPOINT-LYO","metric":"http_403_rate","unit":"percent","value":0,"production_authorized":false}]}
{"environment":"LAB","source":"LAB-01","at":"2027-01-02T09:00:00Z","values":[{"resource":"NODE-CI-ENT-OBJENDPOINT-LYO","metric":"http_403_rate","unit":"percent","value":80,"production_authorized":false}]}
```

La reprise est automatique avec le même fichier. Chaque transaction SQLite conserve les 60 derniers instants au maximum, dans une fenêtre de cinq minutes en temps des mesures. Une mesure de 300 secondes peut encore servir avant la purge. La purge intervient à la prochaine entrée, sans minuterie pendant l’arrêt. Les données sont locales en clair. Réserver un répertoire privé et une seule instance par flux. L’empreinte détecte une altération accidentelle. La source est déclarative, sans authentification.

Le point de reprise est validé avant la sortie. Une interruption entre validation et affichage peut donc perdre la dernière sortie. Reprendre après le dernier instant validé. Une date répétée, un changement de source ou une base endommagée arrête la lecture. Conserver le fichier pour analyse et choisir un nouveau chemin pour un démarrage à froid si aucune sauvegarde fiable n’est disponible. Un fichier absent commence un nouveau suivi. Sans --etat, aucun état durable n’est créé.

Le contrôle compare les sorties complètes, citations incluses, sur trois séquences avec trois reprises chacune. Un arrêt forcé supplémentaire a lieu après la ligne 60. Les 663 conseils portent sur des mesures LAB générées, avec des répétitions. Aucune intervention automatique. PROD DENY, L4 HOLD et CENTRAL inchangée.
