# Conservation privée des ZIP OCI originaux

**Copie non confirmée.** Liste vérifiée directement dans les métadonnées GitHub Actions le 5 décembre, cycle 13 h 20 Paris. Les valeurs sont celles des **ZIP téléchargés depuis Actions**, pas des fichiers extraits. Ce registre n’atteste aucun transfert. C conserve la responsabilité du transfert ; ne pas lancer de deuxième copie concurrente. Le raccourci GitHub exige une session autorisée. Ne pas envoyer les ZIP dans ChatGPT et ne pas les publier.

| ZIP original | Nom GitHub | Octets | Expiration, heure de Paris | SHA-256 du ZIP |
| --- | --- | ---: | --- | --- |
| [15859657056](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15859657056) | v3-enterprise-content-payload | 1 516 032 158 | 05/12 17:00:48 | `3bf8a56eaa3ddba055e1b83fb3312621e111b47c997984e8846caf04fb3497e2` |
| [15860115620](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860115620) | v3-enterprise-signed-distribution | 5 016 662 | 05/12 17:00:45 | `6ad0c4595112d1bbca5cf12c5f00d1b4acbdeeb57027744ebba931538d5a6609` |
| [15859950227](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15859950227) | v3-e17-runtime-support | 115 669 | 05/12 17:01:09 | `1e6c44c62a07cd5adabaceab0ea831d3e2cb5790fd3555bea01a84cc10f56dde` |
| [15859492535](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15859492535) | v3-e17-signed-distribution | 2 925 833 | 05/12 17:01:07 | `2151ce6a77755bba99e66fdcb67e9fcaff34e1aecb994e411550c0f104a7b466` |
| [15859432749](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15859432749) | v3-e17-content-payload | 491 008 144 | 05/12 17:01:11 | `80d182c4328c324f52f066b9a8f222c9fbc8d8fb7481ec95ffd9ccf9f41c01cc` |
| [15887939508](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15887939508) | v3-console-release-oci-content | 1 139 428 016 | 05/12 22:04:24 | `146545ad1e9af4a1a08f758e9a962dfee403ba536f7f8b872fc9ad298af76cb7` |
| [15888393921](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15888393921) | v3-console-release-signed-producer | 2 766 273 | 18/12 22:04:21 | `b20e0abed330e001712b8df01ccc0170b1de9b62eb0d171280410318a2a149f6` |
| [15900256320](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900256320) | v3-enterprise-console-release-oci-content | 2 158 895 780 | 06/12 00:24:22 | `82d448b767cfdead0e61c2cf07c7d71276d902204062aa514450ba026dbc04a0` |
| [15900027506](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506) | v3-enterprise-console-release-signed-producer | 5 507 518 | 19/12 00:24:20 | `71982185849d7d041044cf556adb975e2d26ee4481480fe86a18a4882b9f8aac` |

Traiter les **cinq premières lignes ensemble** : préserver le contenu, les deux distributions signées et le support E17. L’archive seule ne suffit pas pour reproduire une validation à froid. Les trois grands ZIP n’ont pas la même identité et ne sont pas interchangeables. Les preuves et signatures plus petites restent des originaux distincts.

1. Sauvegarder depuis GitHub vers un espace privé autorisé, sans ouvrir/recompresser les ZIP. Conserver assez de place et éviter l’envoi à un espace partagé de destination inconnue.
2. Pour confirmer chaque copie sur Windows, calculer `Get-FileHash -Algorithm SHA256 -LiteralPath 'C:\chemin\archive.zip'` dans PowerShell ; sur Linux, `sha256sum 'archive.zip'`. Comparer les 64 caractères et vérifier la taille. Si une valeur diffère, ne pas qualifier la copie. Si le téléchargement approche de l’échéance, le lancer sans attendre que le contrôle des petits ZIP soit fini.
3. C enregistre côté projet un reçu donnant l’ID GitHub, la taille et l’empreinte constatées, l’heure et le périmètre privé du stockage, sans publier un lien d’accès ni le contenu.
4. Si un original expire sans copie, marquer `ORIGINAL_NOT_PRESERVED` ; une nouvelle archive est un autre objet. Conserver les preuves indépendantes déjà acquises, sans prétendre qu’elles recréent l’original.

## Continuité si un original expire sans copie confirmée

Le premier lot est toujours accessible au contrôle du cycle 15 h 50 Paris. Si la copie n’est pas attestée après expiration, garder « preuve d’origine non préservée » pour l’objet concerné ; les petits dossiers ci-dessous ont **une rétention distincte**, vérifiée dans Actions. Ils restent exploitables pour la documentation, l’analyse et une démonstration **historique**, jamais pour réinstaller les octets du lot perdu ou transférer une qualification.

| Preuve indépendante | Source | Rétention Paris | Portée conservée |
| --- | --- | --- | --- |
| [15860346752](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120/artifacts/15860346752) | `c1e4a4f4` | 18/12/2026 17:12 | Reçus des six épisodes froids historiques et vérifications ; **pas** le ZIP OCI. |
| [15781277336](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/artifacts/15781277336) | `da6a2f48` | 17/12/2026 23:46 | Autre campagne froide et captures natives ; Run ID distincts de la vidéo V12. |
| [15322817487](https://github.com/alimtalbi-ata/aiops/actions/runs/46292204355/artifacts/15322817487) | `9b527e2d` | 27/02/2027 18:54 | Captures E17 et preuve historique HITL/standard ; pas de recette du paquet unifié. |
| [15752469367](https://github.com/alimtalbi-ata/aiops/actions/runs/47161244115/artifacts/15752469367) | `5c854149` | 03/03/2027 18:20 | Reçus historiques cache/broker, action et Verify ; aucun verdict Policy indépendant attribuable au paquet unifié. |
| [15899628709](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586/artifacts/15899628709) | `c4698a3d` | 19/12/2026 00:31 | Reçu d’import de 17 images et démarrage de 13 services ; aucun épisode métier exécuté. |
| [15886446307](https://github.com/alimtalbi-ata/aiops/actions/runs/47419226703/artifacts/15886446307) | `79217890` | 18/12/2026 21:34 | Les cinq applications relisent le même incident ; aucune remédiation. |
| [15923267565](https://github.com/alimtalbi-ata/aiops/actions/runs/47497971041/artifacts/15923267565) | `63c9ab28` | 19/12/2026 09:15 | Captures Grafana de relecture ; pas de télémétrie live. |

**Ordre de reprise :** C vérifie d’abord une copie ou un reçu privé avec le même SHA-256. Sans ces octets, ne pas refaire le paquet en le présentant comme l’original. Poursuivre la régie historique depuis les preuves et vidéos déjà conservées. Pour le prochain essai installé, utiliser le paquet unifié **seulement** si sa propre copie originale est confirmée, puis identifier séparément son éventuel candidat de recette E17/E32. Sinon, proposer un nouveau tuple de qualification distinct au lieu de déclarer l’ancien rejouable. D garde le verdict indépendant.

**Vérification locale du premier lot.** [Utilitaire optionnel](https://github.com/alimtalbi-ata/aiops/blob/cb9cbbe33a34520e1a18c5d0e4faba03220e40ff/v3-spike/kit/multiconsole/check_oci_private_copies.py) : donner une ou plusieurs paires `ID_DU_ZIP=chemin-local` après téléchargement. L’outil recalcule les tailles et SHA-256 sans réseau et ne révèle pas les chemins. Une seule copie correcte donne `PARTIAL_COPY_BYTES_MATCH` ; seul le contrôle des cinq fichiers peut donner `PASS_ALL_ORIGINAL_COPY_BYTES_MATCH`. Même ce deuxième verdict atteste les octets, pas la durabilité du stockage : C garde le reçu privé à part. Neuf tests locaux réussis avec de petits fichiers de test, aucune copie des grands ZIP déclenchée.

## Point après échéance · 5 décembre 2026, 17 h 07 Paris

La [liste Actions du run 47369546120](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120) ne retourne plus les cinq IDs du premier lot (15860115620, 15859657056, 15859492535, 15859950227, 15859432749). Elle retourne toujours deux artefacts distincts, 15860346752 et 15857509731. Le [dernier reçu de C](https://github.com/alimtalbi-ata/aiops/issues/845#issuecomment-7434925181) ne confirme aucune copie privée : **absents du listing Actions, conservation privée non attestée**. Ne pas déduire qu'aucune copie n'existe. Seul un reçu C démontrant les octets exacts et le périmètre de stockage permet de lever cette réserve.

| Toujours listé et non expiré | Échéance Paris | Utilisation |
| --- | --- | --- |
| [15887939508](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15887939508) | 05/12 22:04:24 | Contenu du paquet technique distinct ; conserver avec son producteur signé 15888393921. |
| [15900256320](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900256320) | 06/12 00:24:22 | Contenu du paquet unifié ; conserver avec son producteur signé 15900027506. |
| [15899628709](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586/artifacts/15899628709) | 19/12 00:31 | Reçu du récepteur unifié, pas un paquet d'installation. |
| [15937889083](https://github.com/alimtalbi-ata/aiops/actions/runs/47531239748/artifacts/15937889083) + [15939287436](https://github.com/alimtalbi-ata/aiops/actions/runs/47535523062/artifacts/15939287436) | 05/03/2027 15:33 et 19/12 16:20 | Campagne et mesures natives historiques vérifiées, réutilisables pour la démo ; aucun remplacement des images d'installation. |

C reste responsable de la conservation des deux contenus encore listés. Pas de transfert concurrent, de reconstruction de substitution ou de requalification du paquet unifié à partir de ces reçus. L'accès aux preuves historiques permet de poursuivre la documentation sans attendre.

## Point après échéance du paquet technique · 5 décembre, 22 h 20 Paris

Le [producteur technique 47424226909](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909) ne liste plus le contenu OCI **15887939508** (échéance 22:04:24). Il liste toujours son compagnon signé [15888393921](https://github.com/alimtalbi-ata/aiops/actions/runs/47424226909/artifacts/15888393921), qui ne contient pas les octets du paquet. Le [reçu de C](https://github.com/alimtalbi-ata/aiops/issues/845#issuecomment-7434925181) ne confirme toujours pas de copie privée. **Ne pas écrire « détruit » ni « copie disponible ».**

Impact : la [recette PostgreSQL installée](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630) ne peut plus recevoir son paquet technique original via ce producteur Actions. Le [reçu de résultat 15909431753](https://github.com/alimtalbi-ata/aiops/actions/runs/47466212630/artifacts/15909431753) est distinct, toujours listé jusqu’au **19/12 03:16:10 Paris**. Le résultat archivé (lecture seule, même Run avec GAMMA) reste exploitable, mais il ne permet ni réinstallation ni nouvelle capture native. Ne pas substituer le paquet unifié ni reconstruire un original.

Le contenu unifié [15900256320](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900256320) et son compagnon signé [15900027506](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506) sont toujours listés. C reste seul propriétaire ; priorité de conservation avant **dimanche 00:24:22 Paris**. Une copie attestée doit correspondre à la taille et au SHA-256 en tête de registre ; la disponibilité sur Actions n’atteste pas cette copie.

### Contrôler séparément le lot technique et le lot unifié

La [version étendue du contrôleur](https://github.com/alimtalbi-ata/aiops/blob/dc9d993400d0473391ee00f41157259980daf83f/v3-spike/kit/multiconsole/check_oci_private_copies.py) conserve le comportement du lot historique par défaut et accepte `--lot technique` ou `--lot unifie`. Exemple après transfert privé, depuis l’emplacement où les deux ZIP sont enregistrés :

```text
python check_oci_private_copies.py --lot unifie 15900256320=contenu.zip 15900027506=producteur-signe.zip
```

Une copie partielle ne vaut pas PASS ; un ID d’un autre lot ou répété est rejeté. Le résultat ne transmet aucun chemin, n’atteste pas la durabilité du stockage et ne qualifie pas l’installation. Contrôles sur fichiers de test en Python normal et optimisé : tailles, SHA, liens symboliques, trois périmètres, jeux partiels/en double, lot incompatible et confidentialité du chemin. Aucun des contenus OCI originaux téléchargé ni contrôlé par ce passage. C reste seul propriétaire du reçu de conservation.

## Prévenir une nouvelle expiration au prochain candidat

Vérifié au code : les producteurs [technique](https://github.com/alimtalbi-ata/aiops/blob/dc0ab01978ede5be8fab3536ebe92b8d06109906/.github/workflows/v3-console-release.yml#L70-L86) et [unifié](https://github.com/alimtalbi-ata/aiops/blob/8a08bef13c054a7c88418992de5614d6b0b073cf/.github/workflows/v3-console-release.yml#L76-L92) donnent **1 jour** au contenu OCI et **14 jours** au compagnon signé. La même asymétrie est encore présente dans [le successeur e1ada10b](https://github.com/alimtalbi-ata/aiops/blob/e1ada10b8259ef8ff3ba20439697da67dd234455/.github/workflows/v3-console-release.yml#L76-L92), blob identique au producteur unifié. Le run peut donc rester vert alors que l'entrée du récepteur disparaît. Le [workflow de conservation #1035](https://github.com/alimtalbi-ata/aiops/commit/40a4f2ba7a1546b10150d65ea1950e14e0fcb57e) est borné à d'autres IDs ; il ne répare pas cette perte.

**À la prochaine publication, sans rejouer les incidents :** C relève dès la fin du producteur les deux IDs, l’heure d’expiration du contenu et les empreintes des ZIP. Conserver ces deux fichiers privés et vérifier le reçu hors ligne avant d’engager une recette dépendante. Un reçu manquant à T−2 h vaut escalade ; à échéance, sans copie attestée, marquer la recette non rejouable sur cet original plutôt que relancer un producteur. Si la destination privée ne peut pas absorber le contenu en un jour, décider du périmètre et du stockage avant d’ouvrir un nouveau tuple. Aucune modification de rétention, transfert ou CI déclenchée pour ce constat.

## Point après échéance du paquet unifié · 6 décembre, 00 h 50 Paris

Après l’échéance de **00:24:22 Paris**, la liste des artefacts du [producteur 47445450016](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016) ne retourne plus **15900256320**. Elle ne contient plus que le [compagnon signé 15900027506](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506). Aucun nouveau reçu de conservation de C n’est publié dans les registres de suivi. Conclusion limitée : **original absent d’Actions, copie privée non attestée**. L’absence de toute copie privée n’est pas démontrée.

Le [reçu récepteur 15899628709](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586/artifacts/15899628709) est encore accessible : **17 images importées, 13 services démarrés**, aucun parcours E17/E32 exécuté après ce démarrage. Il ne contient pas les octets nécessaires à une nouvelle installation. Les trois originaux E17 conservés sous [15753051653](https://github.com/alimtalbi-ata/aiops/actions/runs/47159310904/artifacts/15753051653) constituent une preuve d’un autre lot ; ils ne rouvrent pas le paquet unifié.

**Reprise conditionnelle :** C valide une éventuelle copie privée avec le SHA exact `82d448b767cfdead0e61c2cf07c7d71276d902204062aa514450ba026dbc04a0` et le compagnon signé avant tout essai. Faute de copie, C ne redémarre pas l’ancienne recette depuis les reçus : préparer un candidat LAB distinct et conserver d’abord un reçu utilisable avant toute qualification. Pour B, les [cinq bases des patchs de lecture E32 sont inchangées sur le successeur](https://github.com/alimtalbi-ata/aiops/blob/35ef4311aa025b3402fc7ff28f73e525e6b8805e/v3-spike/kit/multiconsole/INVENTAIRE-E2E.md) ; cela ne transfère aucun PASS. Aucun transfert, reconstruction, CI ou changement des PR.

## Nouveau paquet produit · 6 décembre, 01 h 50 Paris

[Producteur 47588279809 / job 145888373883](https://github.com/alimtalbi-ata/aiops/actions/runs/47588279809/job/145888373883), SHA `f4c710de13d132ea7e90ed1cd127329d7b3984ba` : **SUCCESS**, étapes de production et de publication des deux artefacts réussies, sans rejeu métier. Les deux ZIP sont listés avec une rétention d’environ quatorze jours. **Nouveau contenu, nouveau tuple ; ce n’est pas une copie de 15900256320.**

| ZIP Actions | Octets | Expiration, heure de Paris | SHA-256 déclaré du ZIP |
|---|---:|---|---|
| [15961278792](https://github.com/alimtalbi-ata/aiops/actions/runs/47588279809/artifacts/15961278792) | 2 158 926 779 | 20/12/2026 01:40:09 | `3dcebfe505f1ebdd158859f676080d6b35978a45ec30819343860c73df8c158c` |
| [15961931539](https://github.com/alimtalbi-ata/aiops/actions/runs/47588279809/artifacts/15961931539) | 5 508 392 | 20/12/2026 01:40:07 | `a1c6240c101f076aecee84252293c26703244d9d1c29d7bc4d0077a946b86303` |

C relève le reçu privé et fait vérifier le compagnon signé avant de raccorder le récepteur à **ce** producteur ; aucune copie privée attestée au présent contrôle. Les hashes du tableau proviennent des métadonnées, pas d’un téléchargement PO. L’ancien mode `--lot unifie` contrôle les **anciens** IDs, jamais ce nouveau lot. Le [navigateur GAMMA 47588279796](https://github.com/alimtalbi-ata/aiops/actions/runs/47588279796) est green au même SHA, mais c’est le profil synthétique distinct, pas une preuve d’installation du ZIP. Les témoins E17/E32 modifiés ne sont pas dans ce producteur. Aucun transfert, nouvelle CI ou second build déclenché par ce contrôle.

### Vérifier la copie privée du nouveau lot : `unifie-f4c710de`

Le [contrôleur figé à `86f8fbf7`](https://github.com/alimtalbi-ata/aiops/blob/86f8fbf7d1bec898d5541e397934f19ddd7d4bd6/v3-spike/kit/multiconsole/check_oci_private_copies.py) distingue les deux publications. Une fois les deux ZIP originaux enregistrés par C sur la destination privée :

```text
python check_oci_private_copies.py --lot unifie-f4c710de 15961278792=contenu.zip 15961931539=producteur-signe.zip
```

Le ZIP signé original seul produit `PARTIAL_COPY_BYTES_MATCH` (code 3) ; le récepteur partiel et les IDs de l’ancien lot sont rejetés. Ces vérifications ont été refaites en Python normal et optimisé. Le [journal du récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47589944996) confirme le SHA du téléchargement de contenu, pas sa conservation durable. Même `PASS_ALL_ORIGINAL_COPY_BYTES_MATCH` atteste les octets lus, pas la durabilité du lieu de stockage ni l’installation ; C consigne séparément la conservation, sans publier le chemin privé.
