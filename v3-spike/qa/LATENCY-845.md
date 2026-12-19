# B · Paiement lent #845 · 19 décembre 2026

**HOLD L4.** Le [jeu partagé](latency_845.json) contient les quatre entrées du générateur GAMMA de la source OCI et le rapport original. Les identifiants persistés ne servent qu’à relire cette exécution. Ne jamais les injecter dans un nouveau Run.

## Parcours installé

[Job 155964414529](https://github.com/alimtalbi-ata/aiops/actions/runs/50546070246/job/155964414529), [ZIP 17333511921](https://github.com/alimtalbi-ata/aiops/actions/runs/50546070246/artifacts/17333511921). Producteur 50346794493, source `19b752ae6429ca9b847b78ce6b30865d3e87e235`, récepteur `8d1e63273e09a7ec99c2fd804ba3602b67b65e58`. Le récepteur a contrôlé la signature, les 24 images, le démarrage de 13 services techniques et 6 métier, puis le navigateur 1920 × 1080.

- A retrouve `RUN-44FB328DD14DBD92` et `INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a` dans le dossier. Comparer les quatre identifiants et empreintes de installed.evidence. Les captures 01-queue, 02-diagnosis, 03-policy appartiennent à cette installation.
- B recalcule l’identité de l’incident depuis le JSON canonique corrélé. Deux métriques préétablies de 40 et 160 ms, un log et un événement donnent un incident, quatre preuves, deux nœuds potentiellement touchés et un compteur de Runs de 1 à 2. La relecture avec doublon reste à quatre signaux uniques. Le diagnostic déterministe INCIDENT_OBSERVED laisse la cause inconnue. La consultation Policy retourne SIMULATE et la décision opérationnelle reste DENY.
- C doit vérifier le statut de /api/v1/ai-runtime/status en lecture seule. Le [lanceur signé](https://github.com/alimtalbi-ata/aiops/blob/19b752ae6429ca9b847b78ce6b30865d3e87e235/v3-spike/kit/gamma-container.py) n’injecte ni ai_providers ni e17_operator au [serveur](https://github.com/alimtalbi-ata/aiops/blob/19b752ae6429ca9b847b78ce6b30865d3e87e235/v3-spike/vertical/http_demo.py). Le reçu ne mesure pas ce statut. Le chemin de revue historique exige plusieurs Runs distincts. Préserver l’incident unique, préparer la comparaison indépendante et le raccordement des deux modèles et du Worker avec leurs contrôles de portée. Aucune intervention sur un hôte existant.
- D contrôle séparément le SHA du récepteur, celui du paquet et celui du rejeu B. Vérifier les PNG et les compteurs. Sans preuve, le cas négatif doit produire UNKNOWN, aucune hypothèse de récupération et DENY. Ce contrôle négatif est local.

## Mesure séparée

Depuis la racine, exécuter `PYTHONPATH=v3-spike/vertical:v3-spike/kit/release-lab python3 -O v3-spike/qa/latency_845.py 17333511921.zip`. Le ZIP doit être l’original GitHub. Le programme réutilise la cible HTTP E17 sur un port éphémère local. Il mesure cinq requêtes par phase, injecte la lenteur dans ce seul processus puis remet la variable de délai à sa valeur initiale après une simulation locale. Vérifier que la médiane finale est au plus 1,5 fois la référence et inférieure à celle de l’incident. Les noms de signaux locaux ne sont pas des identifiants Evidence persistés.

Aucun modèle réel, envoi Temporal, apprentissage durable ou restauration du candidat n’est certifié par ce contrôle. E34 NovaShop reste séparé. Aucun GO ni fusion.
