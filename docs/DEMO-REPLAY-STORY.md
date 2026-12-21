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

À montrer seul ou en bonus, après la fin du récit Camille ou après les checkpoints de la présentation ACME. C’est un **dossier LAB indépendant**, ni la suite du cas Camille ni celle du Run SAN. Les quatre plans ci-dessous proviennent du **même dossier** `RUN-91376C7ED0197A8C`, filmé via des captures natives Chromium Full HD avant redémarrage. Ne pas déclencher de commande.

| Temps relatif | Plan original | Sous-titre ou commentaire |
| --- | --- | --- |
| 00:00–00:20 | [Diagnostic GAMMA](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/02-diagnosis.png) | Un utilisateur signale que le paiement ralentit. GAMMA rassemble quatre signaux pour le même incident et montre deux nœuds potentiellement touchés. Ce sont des indices, pas une cause confirmée. |
| 00:20–00:40 | [Chronologie native](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/06-timeline.png) | Dans le scénario, la latence passe de 40 à 160 ms. Le journal signale un paiement lent, puis l’alarme apparaît. Les valeurs sont simulées, pas mesurées pendant un vrai achat. |
| 00:40–00:55 | [Décision Policy](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/03-policy.png) | La règle permet de simuler, pas d’agir. Le retour affiché à 40 ms est une projection, pas une mesure de rétablissement. |
| 00:55–01:15 | [Suivi de la vérification](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/04-progress.png) | Rien n’a été envoyé au Worker. Sans mesure indépendante de rétablissement, ce dossier ne peut pas être présenté comme résolu. |

**Carton :** « Paiement lent · autre dossier LAB · RUN-91376C7ED0197A8C ». La [galerie hors ligne](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/README.md) comporte sept vues originales et a passé le [contrôle Chromium](https://github.com/alimtalbi-ata/aiops/actions/runs/50602677728/job/156140943997). Le [reçu distinct de redémarrage](https://github.com/alimtalbi-ata/aiops/blob/884d1cec06ea11ac1ba560885aeff18bc4b380da/docs/gamma/845-50577120353/d-restart.json) conserve les mêmes quatre références et empreintes sur ce Run. Une conservation après redémarrage n’est pas une restauration de sauvegarde : ne pas attribuer à ce dossier le résultat d’une autre recette. La première galerie, `RUN-425FFEE7B7F3E569`, reste archivée mais n’entre plus dans ce montage. Aucun changement de statut L4, aucune nouvelle voix ni vidéo créée par cette mise à jour.

## Chapitre historique distinct : rétablissement E17 en LAB

Le dossier `RUN-636A6156A9694FCB`, issu de la source signée `e4e006cff`, a obtenu le verdict `RECOVERED` dans la [recette LAB 50640330916](https://github.com/alimtalbi-ata/aiops/actions/runs/50640330916). Ce résultat ne s’applique ni au parcours paiement ni à une autre installation.

| Capture native conservée | Ce qu’elle montre |
| --- | --- |
| GAMMA, contexte — 1920 × 1080 | Le dossier et le contexte d’investigation E17. |
| GAMMA, Verify — 1920 × 1080 | Le verdict de rétablissement sur ce même Run. |
| GAMMA, Verify — 1440 × 900 | Le même verdict à une autre résolution desktop. |
| Temporal, historique — 1920 × 1080 | L’historique d’exécution associé au dossier E17. |

Grafana, Prometheus, GLPI et n8n disposent de reçus concordants, pas de captures présentées ici. Cette recette ne démontre ni approbation par un véritable opérateur nommé, ni Learn, ni qualification L4. Aucun rejeu n’est nécessaire pour présenter cet historique.
