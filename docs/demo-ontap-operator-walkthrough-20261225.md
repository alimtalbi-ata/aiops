# ONTAP Demo — parcours opérateur en un fichier (25 décembre 2026)

## Usage

Depuis `v3-spike/kit/san-sim`, exécuter `python3 make_synthetic_ontap_operator_bundle.py`, ouvrir `observed_source_timeline.html` dans Chromium, puis choisir **Charger un parcours complet** et sélectionner `ui_synthetic_ontap_operator_bundle.json`. Le parcours charge les trois phases et les compteurs de chemins 2/1/2 sans accès réseau ni écriture Enterprise. Le fichier est une **fixture UI entièrement synthétique**, construite pour la recette visuelle ; son empreinte de play est fictive et ne représente pas un reçu d'exécution ONTAP.

Pour une projection issue d'un véritable play du simulateur, appeler `project_ontap_path_symptoms(receipt)` sur le reçu d'origine. Le module réexécute `bind_play_receipt` et rejette les divergences entre signaux et paquets source. Ce résultat est uniquement une télémétrie de simulation. Le parcours UI autonome accepte également les imports séparés d'un reçu source-only et d'une projection de symptômes, sous réserve d'une identité de simulation compatible.

## Frontières de confiance

- Les correspondances de Run et les contrôles de schéma côté navigateur ne prouvent **ni l'authenticité**, ni la provenance Enterprise, ni la validité cryptographique de la projection importée.
- Les chemins actifs ne mesurent pas la disponibilité applicative. Aucune cause racine, remédiation exécutée, autorisation production, admission Core ou intégration GAMMA n'est établie.
- Le HTML autonome ne doit pas être présenté comme une page GAMMA native ; l'accès GAMMA réel exige une autorisation serveur de l'acteur, du tenant et du Run, et une lecture Evidence qualifiée.
- OCI Enterprise reste indépendante. L'extension Demo n'impose ni dépendance, ni redéploiement, ni modification du cœur.

## Qualification ciblée

`python3 -m unittest -v test_ontap_path_symptoms test_observed_source_timeline` et workflow `v3-demo-observed-http-adapter.yml` pour les contrats. Le workflow `v3-demo-ontap-timeline-chromium.yml` génère le bundle et contrôle le parcours en Chromium 1920×1080 et 1440×900. Les commits et les résultats CI doivent être reliés à la PR #1173 ; aucun PASS n'est revendiqué avant publication du reçu GitHub Actions.

## Suite

1. Déduire les dépendances d'infrastructure des données réelles du Twin, sans inventer d'applications impactées.
2. Concevoir le pont GAMMA tenant/Run côté serveur après validation ACL.
3. Enregistrer captures Chromium et reçus exact-SHA ; conserver la séparation des preuves synthétiques et Enterprise.

## Standalone desktop distribution

The Chromium workflow now stages the two existing HTML assets as the `demo-operator-ui` artifact after successful qualification. Download that artifact from the successful workflow run, extract both files into the same directory, and open `index.html` in Chromium. Select ONTAP and load the local operator bundle as described above. No Python runtime, Enterprise restart, registry or browser credentials are required to view the HTML. Bundle generation remains a separate operation.

For updates, extract the new artifact into a new directory and open its index. Retain the previous directory for rollback. The HTML artifact is not an OCI package and is not yet integrated with democtl or native GAMMA. The new catalog navigation tests have been added but their results must be checked before declaring qualification.
