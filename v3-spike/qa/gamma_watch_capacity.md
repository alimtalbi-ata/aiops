# Collecter le quota du LAB avant la première alerte

Le lecteur surveille un répertoire plat dédié nommé NODE-CI-ENT-STORAGE-PAR, avec un quota logique de 65 536 octets. Il additionne les tailles des fichiers ordinaires sans lire leur contenu. Utiliser un dossier LAB privé et le même chemin entre deux lancements. Les sous-dossiers, liens, dépassements de quota et changements d’identité interrompent la lecture. Le dossier doit rester stable pendant chaque relevé. La base SQLite se place à l’extérieur du dossier observé.

Avec Python 3.11+ et Node 24, depuis la racine du dépôt

```bash
export PYTHONPATH="$PWD/v3-spike/vertical:$PWD/v3-spike/qa:$PWD/v3-spike/kit"
work=$(mktemp -d)
python3 -B -m gamma_watch "$work" "$(git rev-parse HEAD)"
python3 -B v3-spike/qa/test_gamma_watch_capacity.py "$work"
script="$PWD/v3-spike/qa/gamma_watch_capacity.py"
cd "$work"
mkdir NODE-CI-ENT-STORAGE-PAR
python3 -B "$script" --dossier-lab NODE-CI-ENT-STORAGE-PAR --etat quota.sqlite --nombre 12
```

Le test utilise trois cibles temporaires CapacityFixture distinctes. Il effectue une mesure hors alerte et écrit 61 440 octets dans chaque cible avec la méthode fournie par la fixture. Chaque mesure en alerte est soumise au même moteur avec et sans référence antérieure. Le test Chromium vérifie que les longueurs 2, 5 et 3 correspondent aux séries de stockage sans référence du parcours P0.62. Il s’agit de nouvelles observations à 93,75 %, séparées des anciennes à 98 %. Aucune ancienne alerte n’est requalifiée.

La commande de surveillance lit uniquement le dossier indiqué. Chaque instant est traité dans un nouveau processus Node. Les références et les dates sont contrôlées par le moteur SQLite P0.62. Conservation de 60 instants et de 300 secondes au plus dans la fenêtre active. Les dates sont celles du flux. Une transaction peut précéder une sortie interrompue. Le fichier local est en clair, la source déclarative. Le quota ne mesure pas la saturation physique de la machine. Les sondes CPU et SQL utilisent des grandeurs ou des actifs différents et sont écartées.

LAB uniquement. PROD DENY, L4 HOLD, CENTRAL inchangée. Aucun appel réseau, aucune remédiation.
