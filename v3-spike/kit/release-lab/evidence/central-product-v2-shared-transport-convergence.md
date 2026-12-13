# Convergence ciblée du transport OCI LAB

Base commune : [CENTRAL `d4c0baefad5bb91e816786cbaa1a5f03fece263c`](https://github.com/alimtalbi-ata/aiops/commit/d4c0baefad5bb91e816786cbaa1a5f03fece263c). Entrées : [E32 PR #1038 `107287a5`](https://github.com/alimtalbi-ata/aiops/commit/107287a5e85be0cc2aaf7cee838cf4a03210333e) et [candidat signé E34 `172f00da`](https://github.com/alimtalbi-ata/aiops/commit/172f00da2ececaeef99b0406c15037f616adc1a0). Les deux branches divergent sur 10 fichiers qu'elles ont toutes deux modifiés ; ce n'est pas une liste de conflits textuels.

Ce delta combine deux fichiers sur base E34 : profils et fusion Enterprise+Console existants d'E32, sélection NovaShop explicite et vérification d'enveloppe d'E34. La fusion des inventaires n'accepte ni sources différentes ni identités communes divergentes. Aucun registre externe, rebuild, incident, autorisation produit ou verdict Enterprise.

| Fichier modifié par les deux branches | État |
|---|---|
| `app/policy/main.py` | À examiner ; aucun choix implicite |
| `app/worker/v3_boundary.py` | À examiner ; aucun choix implicite |
| `app/worker/v3_boundary_workflow.py` | À examiner ; aucun choix implicite |
| `v3-spike/kit/poc-image-bom.py` | À examiner ; aucun choix implicite |
| `v3-spike/kit/release-lab/distribution_manifest.py` | À examiner ; aucun choix implicite |
| `v3-spike/kit/release-lab/oci_envelope.py` | Transport réconcilié ici |
| `v3-spike/kit/release-lab/oci_transport.py` | Transport réconcilié ici |
| `v3-spike/kit/release-lab/stage-e17-target.py` | À examiner ; aucun choix implicite |
| `v3-spike/vertical/ai_invocation_ledger.py` | À examiner ; aucun choix implicite |
| `v3-spike/vertical/http_demo.py` | À examiner ; aucun choix implicite |

Le transport LAB sur loopback est volontairement distinct du registre durable nécessaire pour qualifier le BOM produit. Les autres recouvrements demandent un arbitrage sur candidat exact. Conserver les preuves E32/E34 existantes sans les rejouer ni les transférer vers la future image commune.
