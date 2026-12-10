# E17 LAB : conditionner le schéma de lecture privée

Parent qualifié en base jetable : `3bdf5b82475ac453948ffa94179d6591eadd8f82`
([test PostgreSQL réel](https://github.com/alimtalbi-ata/aiops/actions/runs/48455980616/job/148844043600)).
Ce lot ne modifie ni la migration, ni le GET, ni le stageur applicatif.

Le profil nommé du prochain candidat ajoute `012_e17_lab_read_grants.sql` à
l'inventaire exact du support, à l'assemblage et à la liste stricte des
montages PostgreSQL, après 011 et uniquement en lecture seule. Le profil de
base n'ajoute pas 012. L'assemblage depuis le support exporté (sans checkout)
conserve les octets et leur empreinte ; le validateur refuse 012 absente
ou montée en écriture et la vérification du support refuse des octets modifiés.
Tests ciblés : deux du kit nommé et treize du support, sans Docker ni rejouer
un incident.

- A : conserver le GET et sa revalidation séparés de ce lot.
- C : réunir ce delta et le GET avec les deux modules privés dans le stageur
  de l'image `e17-target`, vérifier les imports, puis sceller un nouveau candidat.
  Ne pas remplacer le support d'une ancienne archive : la vérifier avec le
  vérificateur de son propre SHA.
- Le montage d'initialisation ne migre pas un volume PostgreSQL déjà existant.
  Sur le candidat final, vérifier d'abord un volume LAB vierge. Pour un volume
  LAB existant, qualifier séparément une mise à niveau sur copie, incluant la
  préservation de 011 et l'absence de droits créés automatiquement.
- Aucun GO L4, lot signé, démarrage du navigateur ou approbation n'est attesté ici.
