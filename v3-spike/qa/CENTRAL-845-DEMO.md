# CENTRAL · File unique #845 · 21 décembre 2026

**Démo LAB partielle · L4 HOLD · production DENY.** Le scénario reste la lenteur applicative contrôlée. L’épisode HTTP démontre une reprise mesurée sur cible synthétique. Le lien avec le paiement, les trois signaux et l’IA sur un même dossier reste à établir. Aucune fusion.

## Référence commune A/B/C/D

- [Produit #1140](https://github.com/alimtalbi-ata/aiops/actions/runs/50677159799/job/156374306588) `7b3b9c0b1d9d72a3209e8c60ccc960030e2e4c94`, [pin](https://github.com/alimtalbi-ata/aiops/blob/94587778dbae3e2b3cf088bc2607ee0281f60030/.github/lab-pins/full-enterprise-7b3b9c0b.json), BOM `sha256:8820abef0e60ab3e0c535a9d0185f7ccf60ffcd5d4da7e6d8bdc128191dc08d2`.
- [Récepteur](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/job/156438817967) `94587778dbae3e2b3cf088bc2607ee0281f60030`, parent `75040216859fd9f5e346da6e737b83eae9c8e7c6`. Job rouge à l’étape 20, étapes 21 et 23 vertes. Le code de correction postérieur n’a pas exécuté cette recette.
- [Reçus](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/artifacts/17395425721) `sha256:1749a2cac58e874521080bb63f34bc79d9fbf18aac28bbb84698d0f6c234d150`. [PNG et témoins de navigation](https://github.com/alimtalbi-ata/aiops/actions/runs/50697577840/artifacts/17395465679) `sha256:267ea2bb5220f78af423b56d118a6999784400e1a7dd4e59c82a7f69f8ed69d5`.
- Dossier `RUN-21CCEB0A51E95EA3`, comparaison `RUN-C464880C2E2A9051`. Baseline 10,507 ms, incident 120,890 ms, comparaison 10,548 ms. Baisse de 91,3 % entre incident et comparaison, sans attribution causale. Réseau privé, aucune exposition applicative, LAB éphémère nettoyé.

## File de qualification sur ce couple produit et récepteur

| Critère | Propriétaire | Preuve du job | Prochain contrôle |
|---|---|---|---|
| T1 | C | Démon rootless vierge distinct, 24 images relues et profil signé concordant. | Racine configurable, refus rootful et installation neuve hors du profil CI. |
| T2 | C | Neuf services sains, deux migrations, cible E17, IdP externe à la BOM. | Lever le blocage Grafana avant GLPI et n8n. |
| T3 | B | Mesure HTTP, quatre références, deux nœuds potentiellement touchés. | Relier métrique, log et événement au dossier et mesurer la déduplication. |
| T4 | B | Évaluation à règles, cause UNKNOWN, critique SUPPORTED. | Analyst/Critic réels cités, abstention et escalade traçable sur désaccord. |
| T5 | A | Quatre PNG vérifiés, dont trois 1920 × 1080. Policy DENY et historique Temporal visibles. | Publier la séquence de présentation de cet épisode et distinguer l’absence de Learn démontré. |
| T6 | C et B | RESET_LAB_HTTP_DELAY et Verify RECOVERED. Aucun droit opérationnel déduit. | Relier la simulation autorisée au rejet de rejeu et au refus intertenant. |
| T7 | C puis D | Arrêt et nettoyage. Reprise persistante NOT_RUN. | Vérifier le même dossier et Learn après redémarrage, puis restauration sur destination vierge. |
| T8 | D | ZIP, SHA et job ci-dessus. | Vérifier indépendamment les deux archives originales et les refus. Ne pas reprendre le verdict de l’audit 50696231156 antérieur. |

## Blocage immédiat

La [capture Grafana](https://github.com/alimtalbi-ata/aiops/blob/94587778dbae3e2b3cf088bc2607ee0281f60030/v3-spike/kit/release-lab/full-enterprise-retained-observability.py#L125) attendait exactement les identifiants 7 à 10. Le tableau signé comporte aussi les séries 13 à 16. Le contrôle historique échoue sur cet inventaire même si toutes les requêtes rendent deux points. Le marqueur HISTORY_RANGE ne prouve pas quelle assertion a échoué la première. Le contrôle hors ligne lit le tableau correspondant au support signé et utilise des réponses Prometheus simulées. Il garde le profil précédent à quatre séries temporelles et vérifie les huit panneaux et les quatorze requêtes du nouveau profil.

C est seul responsable du prochain contrôle natif, sur cette même BOM avec le récepteur corrigé. Ne pas reconstruire le produit. A, B et D exploitent les archives existantes. Aucun verdict six consoles avant les reçus correspondants.

## Historique et périmètre

[Campagne paiement antérieure](https://github.com/alimtalbi-ata/aiops/blob/94587778dbae3e2b3cf088bc2607ee0281f60030/v3-spike/qa/CENTRAL-845-DEMO.md) et [ancien suivi #1114](https://github.com/alimtalbi-ata/aiops/blob/0e7d374cbd0ae1e9c88006d46db3364910fc18b6/v3-spike/qa/CENTRAL-845-DEMO.md) sur e4e006c, [campagne NAS/vCenter](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834) 1/2. Les bases de #1097 et #1099 divergent de 14 et 30 commits depuis `19b752ae6429ca9b847b78ce6b30865d3e87e235`. La CI source [#1100](https://github.com/alimtalbi-ata/aiops/actions/runs/50490150882) ne qualifie pas #1140. CENTRAL `138bb53b75fbc7a50d7a7df72713743ea9f41c6f` reste distinct du produit et du récepteur.
