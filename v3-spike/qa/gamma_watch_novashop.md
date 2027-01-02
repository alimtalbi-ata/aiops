# Console GAMMA pour les lectures de médias NovaShop

Le lecteur interroge uniquement /healthz et /metrics sur une réplique NovaShop du LAB liée à 127.0.0.1. Utiliser un port direct de l’API, jamais celui du répartiteur. Le stockage de cette réplique est associé explicitement au rôle OBJECT-LYO. Ne pas additionner des instances de démarrages différents.

Depuis la racine du dépôt sous Linux avec Python 3.11+, Node 24, Docker et Compose v2

```bash
export PYTHONPATH="$PWD/v3-spike/vertical:$PWD/v3-spike/qa:$PWD/v3-spike/kit"
export INPUT="$(mktemp -d)"
python3 -B -m gamma_watch "$INPUT" "$(git rev-parse HEAD)"
bash v3-spike/qa/gamma_watch_shop.sh
```

Le test crée un projet Compose temporaire isolé avec les sources existantes de NovaShop et les images de la pile du LAB. Une image est écrite et relue dans son compartiment privé. Aucune suppression de média pour provoquer les réponses 404. Le scénario demande une clé absente quatre fois. Le nettoyage retire uniquement le projet temporaire. Ouvrir GAMMA-Console-P065.html dans le répertoire INPUT.

Pour une réplique déjà disponible en LAB, exécuter depuis le répertoire INPUT après avoir adapté le chemin du script et le port

```bash
python3 -B /chemin/vers/gamma_watch_novashop.py --port-api-lab 18000 --etat media.sqlite --nombre 12
```

Les neuf séries shop_media_requests_total couvrent image, text et video, avec les résultats ok, missing et error. Le taux de lecture en échec inclut les absences et les autres erreurs. Le détail reste séparé. Le compteur reflète le point de vue de l’API NovaShop. La santé du processus et les réponses 404 ne permettent pas de conclure à une panne S3. Un changement de processus, une série manquante ou une baisse de compteur interrompt la lecture. Une fenêtre vide ne fournit aucune référence. Utiliser une nouvelle base privée par instance. LAB uniquement, aucune exécution corrective.
