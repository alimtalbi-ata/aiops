# CENTRAL · File unique #845 · 20 décembre 2026

**Démonstration LAB du paiement lent rejouable jusqu’à la simulation et au redémarrage. L4 HOLD · production DENY.** Aucun verdict de fusion. CENTRAL reste à `138bb53b75fbc7a50d7a7df72713743ea9f41c6f`. La [PR #1114](https://github.com/alimtalbi-ata/aiops/pull/1114) suit les diagnostics sur `feb94069897c78aeaf8c524d3fb78136be8fd532`, distinct des SHA ci-dessous.

## Preuves de référence

- Produit [50549280079](https://github.com/alimtalbi-ata/aiops/actions/runs/50549280079) · `e4e006cff5cd36828135a31c550b767aaad444d3`. [Pin recalculé](../../.github/lab-pins/full-enterprise-e4e006c.json) identique. Signature du manifeste vérifiée, BOM `sha256:9ec41497f75002481cbc22dd99b2810cdfbf572fd25320cf1ce008bfdcf37b6c`.
- Premier parcours [CENTRAL](https://github.com/alimtalbi-ata/aiops/actions/runs/50573774584/artifacts/17344911603) · `2872aa50c70ff0f7957167e192e3c88c6e84d890`. [Galerie A](https://github.com/alimtalbi-ata/aiops/tree/af2f4ab0a284eeb4ebdb2aed0089749dcc1af762/docs/gamma/845-50573774584) de ce Run uniquement.
- [Relecture B](https://github.com/alimtalbi-ata/aiops/actions/runs/50575357364/artifacts/17344673867) · `336a06317ce91d5e9bb5090fa13558987533d4bc`. Contrôle HTTP synthétique jetable séparé du produit.
- [Recette D](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/job/156061896408) · `cbc42307127be48cf0ae7f0c66b2051a6e1ddb0e`. [Archive](https://github.com/alimtalbi-ata/aiops/actions/runs/50577120353/artifacts/17346012312) SHA-256 `94ccf7a54579427805586f1055b7e0d46256e1e566bbc75d027d2361c2d5917a`. Run indépendant `RUN-91376C7ED0197A8C`, même incident `INC-CI-INGEST-748eb90dfaeebece2b9a31daedfcd46a`. Les empreintes restent propres à chaque exécution.
- [Réception C](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/job/156065206586) · `3d06ba2e2276a5c30fa73ee3cc1aeb6f1215396d`. [Procédure](C-845-ENTERPRISE.md). NAS/vCenter permettent de contrôler le Worker et les modèles sur le même paquet. Ils ne remplacent pas le paiement lent.

- [Restauration D](https://github.com/alimtalbi-ata/aiops/actions/runs/50603767952/artifacts/17357391615) · `0962563c77c2398701dc13e82aaeb6b9dffd2a75`. Volume PostgreSQL vierge sur le même démon, 20 tables et 110 lignes, 4 preuves conservées, 5 contrôles de restauration. Aucune reprise Temporal ou Learn déduite.
- [Profil rendu par C](https://github.com/alimtalbi-ata/aiops/actions/runs/50605151575/artifacts/17357765728) · `3b44aefe88dd68138864dd68fec83b86570fcc70`. Dix images liées au manifeste. Le dossier de simulation ne possède aucun droit E17.
- [A · Présentation HD](https://github.com/alimtalbi-ata/aiops/actions/runs/50602677728/artifacts/17356805777) · `884d1cec06ea11ac1ba560885aeff18bc4b380da`. Sept vues du Run D précédent. [B · Contrôle des citations](https://github.com/alimtalbi-ata/aiops/actions/runs/50601392388/artifacts/17355374960) · `170ec0e0d48047caf35e9ad751b35d9d53f45a9b`. Réponses simulées, aucune cause de contestation établie.

## Nouvelle recette de paiement mesuré

Le [workflow dédié](../../.github/workflows/v3-central-845-e17-payment.yml) réutilise la cible signée et le lanceur privé. Aucun droit ajouté au Run GAMMA simulé. Le nouvel épisode porte sur la même application de paiement avec latence HTTP injectée sur cible jetable. Les identifiants sont propres à cette exécution. Le fournisseur d'identité Keycloak de test est externe à la BOM, épinglé par digest. Identités et autorisation synthétiques limitées à ce LAB. Aucun port publié.

D doit rapprocher payment-845.json, les deux Run, les empreintes des preuves, le refus sans droit, le reçu Worker et les événements Temporal. A vérifie les captures GAMMA et Temporal en lecture seule. B vérifie les mesures et la provenance, sans attribuer au paiement les modèles de NAS/vCenter. Un échec de console laisse la preuve de mesure distincte. La recette ne qualifie ni approbation humaine réelle ni IA réelle ni Learn. Le verdict final est consigné sur #1114.

## Limites du parcours de simulation

Le [lanceur GAMMA](../kit/gamma-container.py#L120-L137) ne passe ni `ai_providers` ni `e17_operator`. Le [serveur](../vertical/http_demo.py#L850-L856) exclut explicitement le profil conteneur pour cet opérateur. Le [runtime IA](../vertical/http_demo.py#L912-L919) reste absent sans fournisseurs. [Contrôle source hors ligne](../kit/release-lab/check_central_845_boundary.py) limité aux trois fichiers épinglés du produit. Les quatre refus du dispatcher sans opérateur ne sont pas des requêtes HTTP installées.

C et B doivent d’abord établir une liaison vérifiable entre le dossier de paiement et une cible E17 appartenant à la recette. Conserver la séparation de l’opérateur et les contrôles d’identité. Le [test E17 existant](../kit/poc-e17-product-worker-smoke.py#L786) distingue le Run de la sonde applicative du Run de service. Vérifier la relation et les preuves de chacun avant de présenter un avant/après. Une simple variable Compose ne suffit pas.

## Critères et prochains contrôles

| Critère | Propriétaire | Preuve et limite | Prochain contrôle |
|---|---|---|---|
| T1 | C | D, réception rootless à froid, 24 images relues | Racine configurable, écritures, refus rootful |
| T2 | C | D, 13 services techniques et 6 métier, identité vérifiée | Migrations et idempotence sur racine vierge |
| T3 | B | D, 2 métriques, log et événement vers un dossier et 4 preuves. B déduplique hors ligne | Préserver le lien avec la cible mesurée |
| T4 | B | D, cause inconnue, critique à règles. B sans preuve UNKNOWN / DENY hors ligne | Avis réels cités et désaccord sur la lenteur |
| T5 | A | D, 7 captures HD incluant la chronologie. Parcours partiellement anglais | Afficher les reçus du bon Run et les limites en français |
| T6 | C et B | D, SIMULATE, opération DENY, contexte absent refusé deux fois en HTTP 503 | Vérifier ACL, nonce, approbation, Worker Temporal, escalade et Verify sur cible LAB |
| T7 | C puis D | D, PostgreSQL, Evidence, Core et GAMMA redémarrés, dossier et quatre empreintes conservés | D a restauré le schéma sur volume neuf. Contrôler API, Temporal et Learn |
| T8 | D | D, 3/3 contrôles XML de reprise, logs UTC, captures et digests | Examiner séparément le reçu C et qualifier le SHA d’intégration |

## Campagne complémentaire

**Échec sur 1 des 2 cas.** [Archive C 17346567410](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/artifacts/17346567410) vérifiée, SHA-256 `196816028cd98d06ac653999aaea4d7332908cf85209366bbae2c6bf270f5306`. L’import de 24 manifestes sur démon indépendant a réussi. Le [contrôle d’admission](../qa/enterprise_proxy_product_worker_campaign.py#L193-L206) bloque vCenter avant Worker. Analyst SELECT_CANDIDATE, Critic CHALLENGE_CANDIDATE, tous deux validés, état DISPUTED, ordre correct et délai disponible. Le résumé ne donne pas la raison de la contestation. Le refus précédent sur 7efedfa avec un appel non validé ne décrit pas cet essai.

NAS a terminé le cas négatif attendu NOT_RECOVERED avec accord des modèles. Total de la campagne partielle, 4 appels validés, 7 preuves, 1 reçu Worker et 1 historique Temporal. Pas de preuve finale du redémarrage de cette campagne ni de sa galerie.

B a contrôlé la sérialisation locale et les refus de citations invalides. C conserve le refus et prépare une trace bornée des compteurs et empreintes si nécessaire. D vérifie le ZIP sans relancer le producteur. Ne pas forcer l’accord. Aucun changement de modèle ni de seuil.

## Historique

- #1097 `ee94c1b2a4595885ed1578f76ef18b17e5a2c91e` et #1099 `cff10019246ecf7c00b67fee1f1a0880aeb2a50a` sont les deux parents du commit `c7aaf427ff55370867acabec8a5579024b364eda`. La base historique de #1099 était `9d8b4f2afb3a79c0004f5926dd7311c53b302fb3`. [Démarrage précédent](https://github.com/alimtalbi-ata/aiops/actions/runs/50489812011) et [navigation #1100](https://github.com/alimtalbi-ata/aiops/actions/runs/50490150882) sur `c4485c7ed4769d5f7d030db975ecbf9b8fc2d1ef` concernent des versions antérieures.

## Présentation HD

File → Créer un exemple modélisé → Diagnostic → identifiants Evidence → Décision → simulation Policy → Vérification → lecture du cycle et Learn → Learn → Read selected Run timeline. Les 40 puis 160 ms sont synthétiques. Le retour à 40 ms reste projeté. Aucun Worker demandé ni résolution apprise pour ce paiement.
