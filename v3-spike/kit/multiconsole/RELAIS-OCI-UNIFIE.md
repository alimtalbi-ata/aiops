# Relais de qualification : transport OCI unifié

## Point d’arrêt confirmé

La [CI 47444999901](https://github.com/alimtalbi-ata/aiops/actions/runs/47444999901) s’est arrêtée avant la production de l’archive signée : 70 tests sur 71 réussis. L’unique échec, `test_member_bound_tracks_largest_exact_profile`, attendait la limite de l’ancien profil (3 355 membres) alors que le profil unifié de 17 images calcule `17 × 258 + 1 = 4 387`. Ne pas relancer ce SHA en l’état.

## Preuves réutilisables

Sur le descendant [e11f21a0](https://github.com/alimtalbi-ata/aiops/commit/e11f21a0c27b06be83544b62a799d1fe7070657c), les **16 tests ciblés passent en local**, en exécutant le code exact extrait du dépôt :

```sh
cd v3-spike/kit/release-lab
python3 -m unittest -v \
  test_oci_envelope.EnvelopeTests.test_member_bound_tracks_largest_exact_profile \
  test_oci_transport
```

La limite de membres suit le plus grand profil exact, et les tests vérifient le transport du BOM de 17 images ainsi que le rejet d’une source étrangère, d’une identité d’image commune contradictoire ou d’une console manquante. Les objets des tests sont des fixtures, pas une archive runtime à distribuer.

## Producteur et réception à froid confirmés

- Producteur [47445450016](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016), commit `8a08bef13c054a7c88418992de5614d6b0b073cf` : 17 images. [Reçu du producteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506) : ZIP contrôlé, signature Ed25519 vérifiée indépendamment.
- Récepteur [47446807586](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586), commit `c4698a3d341eb59e0d4d6968c69bde6083897dd8` : même archive et même BOM, 17 images reçues, 13 services démarrés sans sources ni recompilation, cinq cibles de supervision et huit comparaisons de métriques. Les quatre images de recette ne sont pas exécutées dans ce passage. [Reçu du récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/47446807586/artifacts/15899628709) : SHA/CRC du ZIP contrôlés.
- [Archive de distribution exacte](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900256320), 2 158 895 780 octets, échéance GitHub le **6 décembre à 00 h 24, heure de Paris**. L’empreinte déclarée pour le ZIP est `82d448b767cfdead0e61c2cf07c7d71276d902204062aa514450ba026dbc04a0` ; pas de copie durable vérifiée dans ce contrôle. L’empreinte de l’archive interne reliée par les deux reçus est `b969462a4f2e5a49d0e929afdc4065c1533f4f309bdc608c76d54d77002e1ada`.

Ne pas rejouer le producteur ni sa réception pour reproduire des preuves déjà présentes. Préserver les octets originaux par le circuit C autorisé. Ce passage ne qualifie ni une campagne métier ou des appliances, ni un scan de vulnérabilités, ni le L4 de la PR #1035, ni la production.
