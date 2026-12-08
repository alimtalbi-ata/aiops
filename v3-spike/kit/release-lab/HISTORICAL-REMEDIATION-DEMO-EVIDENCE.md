# Patrimoine de démonstration — remédiation LAB historique

Contre-audit du ZIP original [15781277336](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329/artifacts/15781277336), run [47217456329](https://github.com/alimtalbi-ata/aiops/actions/runs/47217456329), source `da6a2f48d9cfa4e5a9eb9a8b220f04cf1b1c4d0b`. Il ne s'agit pas de la qualification de b812ad4b. Archive téléchargée : 9 463 868 octets, SHA256 `53646089428157f039f83cfd40d49105bb7d9fb0ff1f3533e59b3433f27b6687` conforme à GitHub, CRC sans erreur, 95 fichiers. Cinq empreintes des preuves référencées dans enterprise-cold-runtime-status.json recalculées et conformes.

## Parcours existants à réutiliser

| Scénario proxy synthétique | Run action LAB | Verify | Learn historique |
|---|---|---|---|
| VCENTER_API_DOWN | RUN-424D0FF89E3235E3 | RECOVERED | Référence présente |
| VCENTER_API_DOWN | RUN-E01A22D485509119 | NOT_RECOVERED | Pas de référence |
| NAS_PROTOCOL_UNAVAILABLE | RUN-49F1D455DD10993F | RECOVERED | Référence présente |
| NAS_PROTOCOL_UNAVAILABLE | RUN-A88EC343D094C4F0 | NOT_RECOVERED | Pas de référence |
| NETWORK_PACKET_LOSS | RUN-EAB49E3558BEA6C1 | RECOVERED | Référence présente |
| NETWORK_PACKET_LOSS | RUN-1217EDC11EFA46B9 | NOT_RECOVERED | Pas de référence |

Le reçu historique indique 12 Runs (six campagnes et six comparaisons), 42 Evidence, 12 appels IA validés, 6 reçus Worker, 6 historiques Temporal, trois références Learn positives et trois absences. Le reçu de redémarrage porte PASS et owner_and_models_stopped=true. Le rapport indique explicitement action FIXTURE_ACTION_COMPLETED, worker_action_verified=false, independent_policy_service=false, independent_restore_domain_attested=false, learn_eligible=false, production_authorized=false et l4_ready=false. Les comparaisons Learn sont des enregistrements historiques de fixture, pas une autorisation d'apprentissage opérationnel ni une preuve de causalité ou de remédiation physique.

## Inventaire des captures réelles

72 PNG vérifiés individuellement (72 signatures PNG et 72 SHA-256 concordants avec enterprise-gamma-captures/receipt.json). 24 vues overview ont exactement la résolution de viewport déclarée. 48 captures dossier/Learn sont des captures de sous-éléments, non des écrans desktop complets : ne pas leur appliquer un test d'égalité à la taille du viewport. Exemple dossier vCenter récupéré au viewport 1920x1080 : image 787x769 ; Learn : 787x527. Les captures sont associées aux Run historiques dans le reçu.

Pour démonstration : utiliser les originaux de l'archive, afficher la source et le Run et ne pas les présenter comme captures du candidat b812ad4b. Séquence proposée : overview → dossier → Learn pour vCenter récupéré, puis dossier et absence Learn pour non-récupéré. Les deux autres familles illustrent la généralisation des proxies.

## Suite technique sans réimplémenter

Réutiliser enterprise_oci_campaign.sh et enterprise_proxy_product_worker_campaign.py. Le profil unified-two existant sélectionne vCenter RECOVERED et NAS NOT_RECOVERED. Le mode console de ce lanceur est actuellement lié à l'ancien récepteur 17 images et à une branche spécifique ; il refuse donc le reçu 24 images de b812ad4b. Ne pas changer simplement le nombre d'images ni fabriquer un reçu 17 images. Une adaptation explicite du contrat de réception doit préserver l'identité des rôles et les digest originaux, la séparation des projets, l'absence de build et les protections du LAB. Le parcours de diagnostic n8n–GLPI actuellement qualifié est DENY et ne constitue pas un déclenchement Worker/Verify. Ne pas fusionner ses preuves avec celles de l'ancien parcours.

Recette active [48173619051](https://github.com/alimtalbi-ata/aiops/actions/runs/48173619051) : préserver l'installation en cours, aucun nouveau replay ni nouveau build. Ce document est une exploitation de patrimoine, pas une qualification du candidat actuel.
