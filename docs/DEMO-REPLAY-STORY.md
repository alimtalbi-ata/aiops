# Demo / Replay / Story

The mode belongs to the Run, not to a global switch. This prevents a global `simulation_only` flag from accidentally changing the safety semantics of another Run.

- **DEMO**: deterministic synthetic scenario, visually optimized for demonstration.
- **REPLAY**: deterministic reproduction of an earlier event sequence.
- **STORY**: scripted narrative using the same execution model.
- **LIVE**: production evidence only; synthetic mutation endpoints are rejected by design.


## Presenter-first Demo Studio

The Portal exposes a static presenter aid at `/demo/studio`. It provides a five-minute French-language walkthrough for the synthetic ACME SAN P1 → Payments P2 scenario, linking the existing impact view, Explore/Story timeline and read-only ITSM handoff.

The Studio is deliberately static: it does not load fixtures, call Core/GLPI/NOC, create Runs or tickets, store credentials, or trigger actions. It repeats the simulation boundary and presenter narration so an operator can explain the demo consistently. Its route test is included in the quality workflow. This is presentation guidance, not evidence of runtime integration or qualification.

## Encart présentateur : quand le paiement ralentit (1 min 15)

À insérer comme **exemple LAB indépendant** après les checkpoints, ou à montrer seul. Utiliser uniquement les écrans Chromium Full HD déjà capturés ; ne cliquer sur aucune commande pendant cet encart. Ne pas monter les preuves ci-dessous comme la suite du Run SAN d'ACME.

| Temps | Écran original | Commentaire à dire |
| --- | --- | --- |
| 00:00–00:20 | [Diagnostic GAMMA](https://github.com/alimtalbi-ata/aiops/blob/070cc7157d1fe43ce76727f26291a768d0bf95f7/docs/gamma/845-50573774584/02-diagnosis.png) | « Un utilisateur signale que le paiement ralentit. GAMMA rassemble quatre signaux pour le même incident et montre deux nœuds potentiellement touchés. On a des indices, pas encore une cause confirmée. » |
| 00:20–00:40 | [Chronologie native](https://github.com/alimtalbi-ata/aiops/blob/070cc7157d1fe43ce76727f26291a768d0bf95f7/docs/gamma/845-50573774584/d-50577120353/06-timeline.png) | « Sur une seconde exécution de la même simulation, on voit la latence passer de 40 à 160 ms, puis le signalement et l’alarme. Ces chiffres sont simulés ; ce n’est pas le temps d’un vrai paiement. » |
| 00:40–00:55 | [Simulation Policy](https://github.com/alimtalbi-ata/aiops/blob/070cc7157d1fe43ce76727f26291a768d0bf95f7/docs/gamma/845-50573774584/03-policy.png) | « De retour au premier dossier : la politique permet de simuler, pas d’agir. Le retour affiché à 40 ms est une projection, pas une mesure de rétablissement. » |
| 00:55–01:15 | [Suivi de la vérification](https://github.com/alimtalbi-ata/aiops/blob/070cc7157d1fe43ce76727f26291a768d0bf95f7/docs/gamma/845-50573774584/04-progress.png) | « Rien n’a été envoyé au Worker. Sans mesure indépendante après une intervention, on ne peut pas déclarer le service rétabli. » |

**Cartons à garder à l’écran :** `RUN-425FFEE7B7F3E569` pour les écrans diagnostic, décision et vérification ; `RUN-91376C7ED0197A8C` pour la chronologie de la seconde exécution. Ne pas attribuer au premier dossier les preuves de la seconde exécution. Si l’on mentionne le redémarrage, utiliser [son reçu séparé](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/artifacts/17346012312) : les quatre preuves restent identiques après redémarrage, mais l’image est antérieure et aucune restauration depuis sauvegarde n’est prouvée.
