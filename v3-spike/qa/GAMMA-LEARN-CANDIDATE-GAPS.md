# GAMMA Learn candidate `int/enterprise-gamma-learn-convergence` — écarts (gaps)

Date : 2026-12-23. Branche : `int/enterprise-gamma-learn-convergence` (HEAD `94f063140b` + modifications d'autorisation ci-dessous).
Objet : autoriser le candidat OCI GAMMA Learn signé sans reconstruire le producteur Enterprise.

## Modifications apportées (commit local uniquement, ni push, ni déploiement)

1. `.github/workflows/v3-full-enterprise-release.yml` (allowlist YAML) :
   - `int/enterprise-gamma-learn-convergence` ajouté à `on.push.branches`.
   - `int/enterprise-gamma-learn-convergence` ajouté au calcul `V3_NAMED_E17_SCHEMA`.
   - `int/enterprise-gamma-learn-convergence` ajouté aux conditions `stage-e17-target` et à l'audit E34 Core package (`novashop-e34-core-package.json`, 7 fichiers, PASS).

2. `v3-spike/kit/release-lab/console-release-ci.sh` (allowlist shell) :
   - `int/enterprise-gamma-learn-convergence` ajouté au `case` du schéma E17 nommé (profile `full-enterprise`).
   - `int/enterprise-gamma-learn-convergence` ajouté à la condition d'audit du Core package E34.

3. `.github/lab-pins/full-enterprise-19b752ae.json` et `.github/lab-pins/full-enterprise-7001b19.json` (nouveaux) :
   - PINS SHA exact du producteur OCI plus récent observé sur `origin/test/learn-qualification` (`184937ea7d`) : `source_sha`, `bom_sha256`, `content_tar_sha256`, `public_der_sha256`, digests des artefacts signés (`v3-full-enterprise-release-signed-producer`, `v3-full-enterprise-release-oci-content`) et `producer_run`.
   - Référence uniquement (aucune reconstruction d'image, aucun digest modifié).

## Préservé (non reconstruit)

- 24 images OCI signées, contrats et signatures du producteur Enterprise : inchangés (`console-release-ci.sh` produit toujours `images: 24`, `result: PASS`, `production_authorized: false`).
- Contrôles Grafana, E17, E34 et SHA exact : conservés (dashboard Grafana, `stage-e17-target`, audit Core package E34, `source_sha == GITHUB_SHA`).

## Deux tests en échec — vérifiés, non désactivés

Ces deux échecs sont pré-existants, d'origine environnementale, et indépendants des modifications d'autorisation ci-dessus. Ils ne doivent PAS être désactivés.

### Écart 1 — `test_oci_envelope.py` / `test_member_bound_tracks_largest_exact_profile`

- Assertion attendue : `MAX_MEMBERS == 4387`.
- Mesuré : `MAX_MEMBERS == 6193`.
- Cause : `MAX_MEMBERS = max(map(len, PROFILES.values())) * (256 + 2) + 1` (voir `oci_transport.py`). Le plus grand profil (`FULL_ENTERPRISE_SERVICES`) a grandi, donc la borne membre a augmenté.
- Donnée manquante : données de registre / inventaire de profils à jour pour confirmer la nouvelle borne attendue.
- Statut : échec vérifié, environnement (borne de membre), non désactivé.

### Écart 2 — `test_e17_named_target_context.py` / `test_exact_private_inventory_and_staged_imports`

- Échec : `KeyError: 'E17_WHEELHOUSE'` sur `os.environ["E17_WHEELHOUSE"]`.
- Cause : le test importe depuis le contexte E17 nommé staged et requiert le chemin du wheelhouse E17 (roue privée), non provisionné dans ce LAB hors-ligne.
- Donnée manquante : variable d'environnement `E17_WHEELHOUSE` (chemin du wheelhouse E17).
- Statut : échec vérifié, environnement (wheelhouse absent), non désactivé.

## Tests hors-ligne passés (contrôles conservés)

`test_oci_transport`, `test_named_e17_signed_render`, `test_named_e17_signed_console_images`, `test_named_e17_signed_observability`, `test_named_e17_signed_companion`, `test_named_e17_retained_delivery`, `test_assemble_gamma_enterprise_status`, `test_cold_gamma_v2_receiver`, `test_gamma_v2_installed_ci`, `test_stage_gamma_v2_originals`, `test_gamma_status_producer_transport`, `test_console_addon`.

Autres échecs pré-existants non liés à cette branche : `test_novashop_ocr_transport.py::test_restore_exact_registry_protocol` (`V3_E17_CONTENT_RESTORE != V3_NOVASHOP_CONTENT_RESTORE`), `test_consensus_diagnostics.py` (import). Non touchés par ce commit.

## Prochaine action

Valider les deux écarts ci-dessus avec les données manquantes (registre/profil pour `MAX_MEMBERS` ; `E17_WHEELHOUSE` pour le contexte E17 nommé), puis décision du propriétaire sur le push/PR/intégration à CENTRAL (recette D : SHA exact + contrôles verts requis).
