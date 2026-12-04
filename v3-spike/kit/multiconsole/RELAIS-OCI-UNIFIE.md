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

## Décision de reprise

Faire qualifier **le prochain SHA exact par le producteur**, une seule fois après contrôle de la file. En cas de succès, vérifier le manifeste, la signature LAB et les reçus de l’archive, puis exécuter sa réception à froid sans sources. Ne pas transférer la preuve des 13 images techniques, des 20 services assemblés en LAB, ni des contrats locaux au nouveau paquet unifié. Le passage D/C et le refus de production restent inchangés.
