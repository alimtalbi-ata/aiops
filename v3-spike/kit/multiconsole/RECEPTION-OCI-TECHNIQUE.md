# Réception du paquet OCI technique LAB — 13 services

## Référence à recevoir, sans rebuild

- **Code source mis en paquet** : `5d2c44a6fbf96bd6f5b4ebcd6042f69cd201c9a6`.
- **Producteur et preuve** : `dc0ab01978ede5be8fab3536ebe92b8d06109906`, [run 47424226909](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909), job `145360429506` SUCCESS.
- **[ZIP signé et bundle](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15888393921)** : SHA-256 `b20e0abed330e001712b8df01ccc0170b1de9b62eb0d171280410318a2a149f6`. Audit indépendant hors ligne : CRC OK, 53 entrées uniques, signature Ed25519 valide avec la clé publiée pour cette recette, manifeste modifié rejeté, 26 fichiers du bundle et 13 rapports SPDX conformes à leurs empreintes. Cela ne constitue pas un ancrage de confiance indépendant ni un scan de vulnérabilités.
- **[ZIP des images d’origine](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15887939508)** : 1 139 428 016 octets, SHA-256 GitHub `146545ad1e9af4a1a08f758e9a962dfee403ba536f7f8b872fc9ad298af76cb7`, expiration 05/12/2026 22 h 04 Paris. Non téléchargé par cet audit. Le `content.tar` intérieur est un objet distinct, SHA-256 signé `41856b3f043e54d9318a4e21c030b1447a910d1166178052528fa62830c4e6c8`.
- **Clé publique LAB** : SHA-256 `bb74b7533b36197fb3ee9560d4cbbe8b619755e964fac1198f089ce13ed8200d`. Le réceptionnaire doit obtenir l’empreinte par un canal indépendant de l’archive reçue. Aucune clé privée n’est nécessaire.

## Ancien lanceur : incompatible, récepteur dédié utilisé

Le fichier embarqué `install-ci.py` est le lanceur du **socle neuf services**. Son manifeste historique ferme la liste des fichiers ; le bundle technique ajoute **douze fichiers hors de cette liste**. Sur un démon acceptable, le lanceur rejetterait le bundle intact avec `unexpected bundle content` avant Compose. Il ne charge d’ailleurs que `compose.yml` et compare le BOM de base à neuf entrées. Ne pas supprimer les fichiers du bundle pour obtenir un faux succès ; conserver le lanceur comme preuve et support du socle, et réutiliser les contrôles d’import et de démarrage dans un récepteur dédié.

Le récepteur dédié [`2ddc2725`](https://github.com/alimtalbi-ata/aiops/commit/2ddc2725aff4c5c15754f1d41a737be111b40aa0) a été exécuté sur les octets du producteur, sans modifier ce paquet ni utiliser le lanceur historique.

## Recette minimale du récepteur

1. **Avant Docker** : vérifier le ZIP de preuve et le ZIP des images séparément, vérifier le TAR intérieur et la signature avec l’empreinte attendue hors bande ; vérifier l’index SPDX et les empreintes des fichiers. Sans l’original, ne pas annoncer un cold install sur ce candidat.
2. **Importer** sur un second démon rootless vide, distinct du producteur, en réutilisant le transport du dépôt et le registre local à digest signé. Vérifier les 13 références et leurs digests de manifestes/config ; ne pas construire ni récupérer les images produit des registres externes.
3. **Démarrer** dans un projet LAB jetable avec `compose.yml` et `compose.consoles.yml`, BOM combiné `console-distribution-bom.json`, secrets LAB privés générés pour cette installation et ports en boucle locale. Exiger exactement 13 services, réseaux internes, aucune construction, aucun privilège ajouté et aucun port public.
4. **Attester** les 13 services, la relecture GAMMA et les interfaces Temporal UI, Prometheus, Grafana et Alertmanager. Conserver le SHA producteur, l’identité du démon récepteur et les reçus de démarrage. Aucun replay des six épisodes ni nouvel appel IA nécessaire pour ce contrôle d’installation.

**Verdict actuel** : production signée LAB confirmée ; réception à froid et runtime non exécutés par cet audit. Ce paquet **n’inclut pas** GLPI, n8n ou Mattermost. Il n’autorise pas la production.
