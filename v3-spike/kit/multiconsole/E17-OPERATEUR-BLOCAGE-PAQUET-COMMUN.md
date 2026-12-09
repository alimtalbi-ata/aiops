# E17 : le clic du navigateur n'atteste pas l'identité de l'opérateur

Périmètre : source exacte du producteur signé 24 images [b812ad4b](https://github.com/alimtalbi-ata/aiops/commit/b812ad4b412b55571aadc262c4fdd3e6d490e252). Les essais E32 restent valides pour leurs propres Run. Aucun nouveau conteneur, incident ou appel Worker ici.

| Frontière | Observation |
|---|---|
| GAMMA installée | [Les trois appels au serveur](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/kit/gamma-container.py) n'injectent pas le service E17. Le profil standard passe `container_lab=True`. |
| Épisode E17 de recette | [Le serveur](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/http_demo.py#L828-L834) réserve l'adaptateur à un épisode séparé, non conteneur standard et port éphémère. Le contrôle sans service donne 404 / DENY sur disponibilité, demande, décision et soumission. |
| Approbation du navigateur | [Le test Playwright](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/kit/e17_live_operator_browser.py#L68-L104) attend `SIMULATE_ONLY` et vérifie l'absence du header Authorization. [L'adaptateur de décision](https://github.com/alimtalbi-ata/aiops/blob/b812ad4b412b55571aadc262c4fdd3e6d490e252/v3-spike/vertical/e17_scoped_submission.py#L54-L62) reçoit le Run, la demande et le booléen, pas l'identité d'un opérateur. Contrôler Host/Origin et produire un vrai clic ne remplace pas l'authentification. |

## Condition de reprise

1. **A / GAMMA :** identifier le fournisseur de session réel et réutiliser l'écran existant. Ne pas injecter le service interne dans le profil standard pour supprimer le 404.
2. **B / frontière décision :** vérifier côté serveur une identité avec droit de décision sur le tenant et l'incident exacts. Lier cette décision au Run, à la demande, au plan et aux preuves d'origine. Ne jamais accepter le nom de l'opérateur fourni par le navigateur comme preuve d'identité.
3. **C / paquet :** qualifier le chemin refusé sans session, refusé pour lecteur seul, puis décision opérateur et exécution autorisée une seule fois par la Policy du LAB. Conserver la preuve de l'absence d'action avant approbation et la mesure Verify après action sur le même Run.
4. **D / indépendance :** rapprocher les reçus de session et décision, la demande Policy, le Run, l'exécution Temporal et le verdict mesuré. Aucune preuve transférée depuis un scénario simulé, E32, ou un autre daemon.

Le script associé évalue les sources originales exactes et les refus sans service, pas les routes d'une installation en fonctionnement ni les octets d'une image relue. Ce résultat isole un blocage de livraison ; il ne valide pas une authentification.
