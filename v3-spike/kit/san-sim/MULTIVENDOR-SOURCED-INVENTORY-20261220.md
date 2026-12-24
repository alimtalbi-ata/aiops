# AIOps V3 Demo — inventaire multiconstructeur sourcé (20 décembre 2026)

> Audit de code et documentation, **pas** qualification runtime ni certification constructeur. Enterprise reste autonome ; tous les modules Demo sont optionnels et installés séparément. Ne pas modifier le produit Enterprise pour accueillir Demo.

## Sources exactes vérifiées

| Source | Référence Git / blob SHA | Constat |
|---|---|---|
| SAN README actuel | `feat/v3-demo-lab-oci-addon-20261220` / `e67515adb6d0f4dfa9317d919e9ac17eb69b4018` | Profils FC/iSCSI, baies bloc, NAS, sécurité, contrats observateur et reçus |
| Contrat mock actuel | même branche / `1d038d5d00c85e414fe1773bca79b4fed72bb1e7` | API lecture `/mock/v1/{profile}/runs/{run}/bundle` et sous-vues |
| Adaptateur catalogue | même branche / `a8cfb2e2f86d66b22a35c962ac4b2531aef4856e` | 32 entrées de matrice déclarées ; générateur Datacenter séparé |
| Compatibilité Enterprise | même branche / `8f1e7592d9cdb429d49c276644d74ced6c10791d` | Contrat proposé major=1, `synthetic_ingest=1`, `evidence_read=1` ; `connected=false` |
| README NAS historique | `archive/v3-storage-nas-profiles-20261211` / `bb1c07985682417c0083ab9c32d990543573b8d8` | Reprise de profils NAS existants |
| Mock historique | `archive/v3-storage-mock-api-20261211` / `0ea89fcdd6e40831276f4ec1e7bdf8a02a046e00` | Contrat mock antérieur |
| SAN historique | `archive/v3-san-simulator-container-20261211` / `d0ba613fbbed0a7f5b1f196c84bcc67fd4d1fb62` | Modèle SAN initial |

## Couverture établie par README et limites

| Famille | Profils identifiés | Scénarios / signaux | Nature prouvée |
|---|---|---|---|
| Baies bloc | Dell PowerMax, PowerStore ; Pure FlashArray ; NetApp ONTAP | 4 × 6 = 24 scénarios : capacité, perte de chemin, lien et retard réplication, snapshot, copie distante ; CLI neutre `lab-array`, vues API, métriques et événements synthétiques | **Simulation logique**, pas CLI constructeur natif, ni I/O réelle |
| NAS | NetApp ONTAP NAS ; Pure FlashBlade ; Dell PowerScale | 18 cas NAS indiqués dans le README courant ; vérifier chaque ID/sonde dans la matrice avant revendication de couverture détaillée | **Simulation logique** ; émulation API à qualifier par profil |
| SAN | Brocade FOS, Cisco MDS, iSCSI | Double fabric A/B, chemins, commandes de style constructeur, journaux et métriques | **Simulation logique + sorties CLI de style équipement**, pas protocole FC/iSCSI réel |
| Mock et observation | façade `storage-mock-api`, observateur `storage-observer` | GET santé, bundle, capacity, paths, replication, snapshots, copies ; reçus SHA-256, identité instance/révision | **Émulation HTTP de lecture**, sans publication Core/Evidence automatique |

Le moteur StorageCraft est réutilisé et épinglé, sans firmware, SDK, SSH, matériel ni cible iSCSI. Les commandes de style constructeur ne prouvent **pas** une émulation fidèle du protocole natif. Aucune mesure d'I/O physique n'est attestée par ces sources.

## Recherche de profils supplémentaires : résultat borné

Recherche de code GitHub sur la **branche par défaut** de `alimtalbi-ata/aiops` : `Primera`, `Alletra`, `3PAR`, `Hitachi`, `FlashSystem`, `Unity`, `PowerVault`, `StorageCraft` : **aucun résultat retourné par l'index**, ce qui **ne prouve pas l'absence** dans les branches historiques, les dépôts tiers ou les fichiers non indexés. Recherche des noms de branches `hpe` et `hitachi` : aucun résultat ; branches `storage` et `san` historiques trouvées et échantillonnées ci-dessus. L'audit de tous les dépôts personnels, toutes les branches et tous les blobs n'est **pas terminé**.

Candidats **non qualifiés, non déclarés implémentés** : HPE 3PAR/Primera/Alletra ; Hitachi/HDS VSP ; IBM FlashSystem/SVC ; Dell Unity/PowerVault ; autres marques à découvrir. Rechercher d'abord leur code, interfaces et licences dans l'historique et les autres dépôts, puis décider **réutiliser / adapter / recoder**, sans fabriquer de compatibilité native.

## Recherche inter-dépôts complémentaire (20 décembre 2026)

La recherche des dépôts accessibles dont le nom ou la description contient `hpe`, `hitachi`, `ibm` ou `storage` a identifié deux dépôts pour `storage` : [StorageScope-Architecte](https://github.com/alimtalbi-ata/StorageScope-Architecte) et [openobserve](https://github.com/alimtalbi-ata/openobserve). Aucun dépôt n'a été retourné pour les trois autres termes. Cela **ne représente pas un inventaire exhaustif des dépôts** : un dépôt pertinent peut porter un autre nom.

Recherche de code **sur les branches par défaut uniquement** de ces deux dépôts, pour `3PAR`, `Primera`, `Alletra`, `VSP`, `FlashSystem`, `PowerVault`, `Unity`, `SVC` : aucun fichier retourné par l'index. **Absence non démontrée** dans les branches historiques, fichiers non indexés et dépôts non retrouvés. Ne pas inférer qu'un profil manque à partir de ces seuls résultats.

Étape suivante : explorer les branches et arborescences historiques de StorageScope-Architecte, puis les autres dépôts d'infrastructure/observabilité, avant toute nouvelle implémentation.

## Découverte historique concrète : StorageScope-Architecte

La branche `feature/storagescope-v6.202-frozen-vendor-cli-20261023` contient `03-Sources/vendor_snapshot_import_v6201.py`, blob SHA **`86fe991a79a75dd36c931c8b11cb3e2fa1e682d0`**. Son code `VENDORS` gère `netapp_ontap`, `dell_powerscale`, `pure_flashblade`. Contrat source `storagescope.vendor-snapshot.v1`, sortie `storagescope.storage-topology.v1` et rapport `storagescope.vendor-import-report.v1`. Lecture de snapshots JSON fournis par opérateur uniquement, limite 5 Mo / 1000 systèmes / 10 000 partages ; clés JSON dupliquées et nombres non finis refusés ; contrôles identités, octets capacité/quota, NFS/SMB, horodatage UTC, quarantaine des ambiguïtés et `automatic_changes=0`.

Le point d'entrée historique `03-Sources/storagescope_windows.py` de la même branche (blob SHA **`3b7db0867b5e9ae6e512958b8aace260a309b6b4`**) expose l'import de snapshot NAS et une commande `--vendor-snapshot-file`. La branche `feature/storagescope-v6.201-offline-vendor-snapshots-20261023` possède aussi cette intégration (blob SHA **`c6b3bf20feec0f1719edf7e495b64f47efe989f6`**).

**Réutilisation candidate** : extraire ou adapter le normaliseur en module de lecture **optionnel Demo**, conserver les champs source/UTC/quarantaine et son schéma d'origine ; ne pas importer le frontend Tkinter/Windows dans l'OCI, ni publier de vraies Evidence sans liaison explicite de Run. Avant copie de code : vérifier licence et tests d'origine, comparer schémas avec le mock actuel, qualifier les fixtures positives et négatives. Cela n'ajoute **aucun** profil HPE/Hitachi/IBM ; la recherche de ces familles demeure ouverte.

## Contrôle de provenance/licence avant extraction

Inspection ciblée de `alimtalbi-ata/StorageScope-Architecte` à `feature/storagescope-v6.202-frozen-vendor-cli-20261023` : `LICENSE` et `LICENSE.md` à la racine non trouvés (HTTP 404). Le module `03-Sources/vendor_snapshot_import_v6201.py` (blob `86fe991a79a75dd36c931c8b11cb3e2fa1e682d0`) porte une mention d'auteur mais aucune licence explicite dans son en-tête. Les chemins de tests ciblés `03-Sources/test_vendor_snapshot_import_v6201.py` et `tests/test_vendor_snapshot_import_v6201.py` n'ont pas été trouvés : **les tests peuvent exister ailleurs**.

**Décision : extraction de code différée** jusqu'à vérification du statut de licence et localisation des tests. La présence d'un dépôt GitHub ne suffit pas à autoriser la redistribution d'un module dans une OCI. Une implémentation indépendante du contrat de snapshots reste possible, mais doit conserver ses propres tests et une provenance distincte. Ne pas importer Tkinter ni le runtime Windows.

## Architecture d'intégration et critères d'admission

1. **OCI Demo optionnel** : modules `demo-storage-block`, `demo-storage-nas`, `demo-san-fabric` et `demo-storage-observer` ; dépendances uniquement internes à Demo et adaptateur sortant. Aucun service Enterprise ne doit importer un module, une image ou un secret Demo. Images, BOM, signatures et installation indépendants ; pas de port public implicite.
2. **Contrat versionné** : négocier les capacités réellement exposées par Enterprise, refuser version inconnue ; ne pas assimiler `COMPATIBILITY_DOCUMENT_ONLY` à une connexion. Observateur en lecture seule ; contrôleur LAB isolé ; aucune autorité Worker déduite d'un reçu.
3. **GAMMA desktop** : catalogue filtrable constructeur / famille / panne / impact ; afficher `MODEL_GENERATED`, `HTTP_MOCK`, `REAL_IO` seulement avec preuve correspondante ; Run, tenant, révision, source, horodatage, état avant/panne/après, limites et liens Evidence/Verify. Pas d'affichage `REAL_IO` par défaut.
4. **Evidence / Verify** : lier `sim_run_id` à un **vrai** `run_id` Enterprise par contrat explicite ; SHA-256 des octets observés, identité d'instance, révision et relecture indépendante ; rejeter rejeu, révision périmée, locataire étranger, faux positif et absence de récupération. Un `STORAGE_EVIDENCE_DRAFT_ONLY` n'est pas une Evidence publiée.
5. **Scénarios transverses** : fabric A/B → ports et zoning → baie/contrôleur → LUN/volume → multipath hôte → VM/DB → application métier. Pour chaque famille, produire observations cohérentes métrique/log/événement/CLI, cause racine différenciée des symptômes, remédiation LAB autorisée, nouvelle mesure Verify et reçus horodatés. Les scénarios `SAN→baie→hôte→application` sont **à qualifier**, pas déjà PASS.
6. **Qualification minimale par famille** : un scénario panne/récupération avec readback, un refus d'accès ou de révision, un scénario non restauré ; test de non-dépendance Enterprise→Demo et installation Demo à froid. Rejouer uniquement les tests touchés, réutiliser les CI existantes.

## Décision de développement

**Ne pas coder de nouveaux profils constructeurs avant inventaire historique et inter-dépôts.** Priorité au raccord read-only des profils déjà existants, à la provenance des reçus et à la preuve de lecture GAMMA. Ne jamais présenter des sorties CLI synthétiques comme des réponses d'équipements réels.
