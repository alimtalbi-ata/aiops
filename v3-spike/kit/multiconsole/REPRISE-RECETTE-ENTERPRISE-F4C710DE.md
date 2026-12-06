# Reprise de recette Enterprise — f4c710de

## Identité vérifiée hors ligne

- Producteur : f4c710de13d132ea7e90ed1cd127329d7b3984ba / 47588279809.
- Compagnon signé : 15961931539, SHA256 a1c6240c101f076aecee84252293c26703244d9d1c29d7bc4d0077a946b86303.
- OCI : 15961278792, digest ZIP déclaré 3dcebfe505f1ebdd158859f676080d6b35978a45ec30819343860c73df8c158c ; TAR signé 557fd653a91ef30011019d622e8dbe5c53e90d896f231a21b2e79fe1c16ba378.
- Manifeste du bundle : SHA256 96c01316d66b214a914be57a91a549e50c9ad76e8e3e139ea77fa400a48341b8, égal au champ support_manifest_sha256 du manifeste signé. **27/27 fichiers** recalculés et égaux à son inventaire, CRC OK.
- BOM : DISPOSABLE_POC_ENTERPRISE_CONSOLE_IMAGE_BOM, 17 images, dont e17-target, capacity-client, enterprise-owner et enterprise-browser.

## Frontière de la recette métier

Le compagnon inclut compose.yml et compose.consoles.yml mais pas le runtime-support de la recette Enterprise E17 historique. Les trois chemins suivants, nécessaires au lanceur historique, sont absents de l'inventaire signé. Le code de référence existe au SHA producteur et a été relu :

| Fichier | Blob Git du producteur |
|---|---|
| v3-spike/kit/release-lab/enterprise_oci_campaign.sh | 9b236f25371bc8aac4f3356053c8194f70dc36fb |
| v3-spike/kit/compose.enterprise-proxy-lab.yml | 1e4b466c258300edd012751185c0d64a13ac44e1 |
| v3-spike/kit/compose.gamma-history-lab.yml | 63838eaa7bdedae83be0f3cad2d6d8cf6e0152f0 |
| v3-spike/kit/release-lab/runtime_payload.py (stage/verify existant) | 93f95eb861198654d2f84036d9cd603a368026ef |

Le lanceur historique exige DISPOSABLE_POC_ENTERPRISE_IMAGE_BOM (pas la classification console), enterprise-cold-pull.json et enterprise-cold-distribution-status.json, un manifeste runtime-support distinct, workspace vide, et crée un projet Compose dédié. **Ne pas le lancer directement sur le paquet console, ne pas fabriquer les reçus ni réétiqueter le BOM.** La recette historique est disjointe, pas une preuve du runtime unifié.

## Prochain raccord minimal (C/B)

1. Attendre le verdict du récepteur 47624474833 déjà déclenché. Aucun nouveau build ni recette métier tant que ce gate reste ouvert.
2. Si PASS, conserver son reçu et les deux originaux. Utiliser uniquement le support QA exact du SHA producteur, via le stage/verify runtime_payload existant, avec manifeste et empreinte indépendamment épinglés. Ce support est distinct du bundle signé : ne pas le présenter comme inclus ou signé par le producteur. Aucun montage source produit, aucune substitution d'image.
3. Adapter le contrôle d'entrée du lanceur à la vraie classification console et au reçu réel cold receiver, conserver les vérifications d'identité des 17 images et la clôture réseau/autorité. Utiliser les appliances déjà importées, le Compose signé et ses extensions LAB strictement vérifiées ; aucun reçu synthétisé, aucune suppression de contrôles existants. Un runner distinct ne peut pas réutiliser les volumes du récepteur précédent.
4. Qualifier une seule tranche métier minimale sur un tuple exact, sans relancer les six historiques pour obtenir une capture. Séparer preuves du parcours installé, captures et témoins historiques ; A ne présente pas une image historique comme native du nouveau paquet.
5. Conserver la séparation LAB et le gate indépendant D.

Statut : SUPPORT_HOST_NOT_IN_SIGNED_BUNDLE ; aucune qualification métier transférée, aucun runtime exécuté dans cet audit. L4 HOLD, production DENY.
