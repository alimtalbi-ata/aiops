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
