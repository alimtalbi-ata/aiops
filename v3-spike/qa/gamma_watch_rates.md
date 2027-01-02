# Compteurs de supervision du LAB

Depuis la racine du dépôt avec Python 3.11+ et Node 24

```bash
export PYTHONPATH="$PWD/v3-spike/vertical:$PWD/v3-spike/qa:$PWD/v3-spike/kit"
work=$(mktemp -d)
python3 -B -m gamma_watch "$work" "$(git rev-parse HEAD)"
python3 -B v3-spike/qa/test_gamma_watch_rates.py "$work"
script="$PWD/v3-spike/qa/gamma_watch_rates.py"
cd "$work"
python3 -B "$script" --linux-par-lab --etat cpu.sqlite --nombre 2
```

Le mode Linux associe explicitement la machine LAB locale au rôle LINUX-PAR. Vérifier ce rôle avant usage. Le moteur lit la ligne CPU agrégée de /proc/stat et lie la source au démarrage Linux. La variation de user, nice, system, irq et softirq est divisée par celle des huit premiers champs. Les temps guest sont déjà comptés. Il ne faut pas interpréter la mesure globale comme celle du seul conteneur. Aucun test de saturation de la machine.

Le mode objet utilise le fichier local d’un exporteur de compteurs cumulés du LAB.

```bash
python3 -B "$script" --objet-lyo-lab objet.json --etat objet.sqlite --nombre 12
```

Format attendu, avec at exprimé en secondes Unix UTC et une instance propre au démarrage du service

```json
{"environment":"LAB","resource":"NODE-CI-ENT-OBJECT-LYO","instance":"lecteur-1","requests":240,"errors":4,"at":1798880400,"production_authorized":false}
```

Remplacer le fichier atomiquement toutes les cinq secondes. Le lecteur accepte un export de 4 096 octets au maximum, vieux de 10 secondes au plus. Les fenêtres successives doivent durer entre 5 et 30 secondes. Une source qui change, une régression des compteurs ou des données invalides arrêtent la lecture. Sans activité, aucune valeur normale n’est inventée. Un redémarrage du service nécessite une nouvelle base pour la nouvelle instance. Les identités sont déclarées, sans authentification. Conserver les fichiers SQLite privés, hors des répertoires observés.

Le test de collecte utilise des lectures de fichiers locaux, dont quatre échecs provoqués, et un intervalle CPU réel sur Linux. Aucun appel S3. Les six séries supplémentaires utilisent des compteurs contrôlés pour comparer les conseils avec et sans référence sur 36 fenêtres. Elles reprennent les effectifs par série des alertes historiques sans les requalifier. LAB uniquement, PROD DENY, L4 HOLD, CENTRAL inchangée.
