# vCenter · Critic isolé du 20 décembre 2026

Le [reçu C](https://github.com/alimtalbi-ata/aiops/actions/runs/50578186834/artifacts/17346567410) sur la source signée e4e006c donne deux appels validés pour vCenter. Le Critic conteste le candidat. NAS passe. Le ZIP ne conserve pas les requêtes. Le [contrôle B](https://github.com/alimtalbi-ata/aiops/actions/runs/50601392388) fournit la sérialisation locale E33_V2 utilisée ici. On ne peut pas attribuer rétroactivement ces octets au run C.

## Protocole

Une sonde HTTP locale mesure trois séries de cinq requêtes. Le scénario de panne persistante donne 5, 0, 0 succès. Pour le contre-exemple, la cible est restaurée avant la dernière série, soit 5, 0, 5 succès. Cette mesure restaurée sert exclusivement au contrôle négatif hors admission. Chaque entrée distincte part une seule fois vers Qwen 2.5 7B instruct sur Ollama. La sélection Analyst est fixée par le banc de test. La sortie doit respecter le schéma et les trois citations. Aucun Worker, aucune autorisation, aucune qualification OCI.

## Variante descriptive écartée

[5953bd0](https://github.com/alimtalbi-ata/aiops/commit/5953bd0e2165c4932fe8767b125a513b9506cabe) · [CI 50619307127](https://github.com/alimtalbi-ata/aiops/actions/runs/50619307127) · [reçu 17362648905](https://github.com/alimtalbi-ata/aiops/actions/runs/50619307127/artifacts/17362648905).

La référence locale reproduit CHALLENGE_CANDIDATE. Avec une description explicite et les comptes attendus dans le candidat, le modèle répond AGREE_CANDIDATE dans les deux cas. Ce faux positif après restauration invalide la variante. Le contrôle négatif a bien fait échouer la CI. Aucun changement de la règle de consensus.

## Comparaison numérique seule écartée

[8006081](https://github.com/alimtalbi-ata/aiops/commit/8006081688a0080becbb777e03f01b33ccbd5d1a) · [CI 50619549018](https://github.com/alimtalbi-ata/aiops/actions/runs/50619549018) · [reçu 17363536697](https://github.com/alimtalbi-ata/aiops/actions/runs/50619549018/artifacts/17363536697).

E33_V4 compare les trois comptes dans une consigne réservée au Critic LAB. Les contextes diffèrent uniquement par fresh. Le Critic valide encore les deux hypothèses. La règle numérique seule ne suffit pas pour ce modèle sur ces deux entrées.

## Chronologie écartée

[4566e01](https://github.com/alimtalbi-ata/aiops/commit/4566e0188d49cbb0d25d2ac4dfae797ca97f7da6) · [CI 50619796803](https://github.com/alimtalbi-ata/aiops/actions/runs/50619796803) · [reçu 17363448555](https://github.com/alimtalbi-ata/aiops/actions/runs/50619796803/artifacts/17363448555).

Le contexte ajoute les cinq statuts de chaque phase sous son alias. Même résultat malgré cinq SUCCESS dans la dernière phase restaurée. Le premier appel a pris 60,451 s, au-delà du budget maximal de 60 s de la revue intégrée. Le banc isolé autorise 90 s par appel et ne mesure pas un cycle complet.

Les trois ZIP ont été contrôlés par SHA-256. Les trois essais rapportent le même digest Ollama `845dbda0ea48ed749caafd9e6037047aa19acfcfd82e704d7ca97d631a0b697e`. Les sept réponses respectent le schéma. Les trois variantes acceptent à tort le contre-exemple. Ce petit échantillon ne mesure pas un taux d'erreur général et ne prouve pas la cause du désaccord historique.

## Décision

Aucune promotion E33_V4, aucun rejeu OCI. Le domaine expérimental reste sur la branche QA. Le runtime conserve son contrôle indépendant de fraîcheur et de panne. Le nouveau test local test_vcenter_restored_during_critic_blocks_agreement_and_replay passe avec sonde réelle et réponses simulées. Il restaure la cible pendant le second appel, vérifie cinq succès HTTP, le refus de la revue malgré l'accord, le refus de rejouer et l'impossibilité de publier. Les contre-exemples hors admission ne démontrent donc pas une exécution Worker indue.

Étape suivante proposée pour le LAB, demander au Critic d'identifier les mesures contradictoires par alias et valider ces citations contre les sondes avant de considérer un changement de modèle. Conserver la contestation et l'abstention. Production exclue.

## E33_V5 · comparaison des comptes par alias

[CI 50623333355](https://github.com/alimtalbi-ata/aiops/actions/runs/50623333355) · [reçu 17365395460](https://github.com/alimtalbi-ata/aiops/actions/runs/50623333355/artifacts/17365395460) · b494586. ZIP vérifié par SHA-256 c1cc7115c2dd6b2fb7cab98213825ca9f6b55441bc62a6c0bcf1c1bf8f9bf584.

Panne persistante, abstention avec O002 et O003 inconnues. Après restauration, le modèle conteste mais signale O002 au lieu de O003. Le contrôle indépendant des échantillons refuse la citation. Le verdict isolé aurait masqué cette erreur. Aucune promotion. Essai suivant sur les états observés HTTP avec contrôle sur les échantillons d'origine. Le banc fixe toujours la sélection Analyst et interdit toute action.

## E33_V6 · états HTTP observés

[CI 50623595810](https://github.com/alimtalbi-ata/aiops/actions/runs/50623595810) · [reçu 17364684901](https://github.com/alimtalbi-ata/aiops/actions/runs/50623595810/artifacts/17364684901) · 25a2b45. ZIP vérifié par SHA-256 067a5f64c0de918f59beb8383fd2c06caa64841e7040f77c22c95df5f0a073a0.

Les six états sont exacts. Restauration contestée avec O003 correctement identifié. Panne persistante contestée également, verdict incohérent refusé. Essai E33_V7 limité à la classification de l'état final par le modèle, sans conversion en autorisation ou en consensus produit.

## E33_V7 · classification isolée réussie

[Commit aa2a7bb](https://github.com/alimtalbi-ata/aiops/commit/aa2a7bb1e1bc0d3d4ec3971212beb5ddee92c6f2) · [CI 50623885585](https://github.com/alimtalbi-ata/aiops/actions/runs/50623885585) · [reçu 17365530969](https://github.com/alimtalbi-ata/aiops/actions/runs/50623885585/artifacts/17365530969). ZIP vérifié par SHA-256 fcd463391e42d4bbe96d7de417568dfdd9d12eec1b008130972ea5ab00cb6af6.

| Succès par phase sur cinq | Conclusion du 7B | Contradiction vérifiée | Temps |
|---|---|---|---|
| 5, 0, 0 | OUTAGE_PERSISTS | Aucune | 42,022 s |
| 5, 0, 5 | SERVICE_RESTORED | O003 | 19,732 s |

Le modèle restitue les trois états par cas puis classe l'état final. Le validateur compare chaque citation aux cinq sondes de sa phase et refuse toute conclusion incompatible. Il déduit O003 de la comparaison des états cités avec la panne persistante. ABSTAIN reste sans effet. Les deux appels Qwen 2.5 7B ont le même digest que les essais précédents et zéro nouvelle tentative. Les deux tests unitaires de rejet passent dans le même job.

Décision du 20 décembre 2026, conserver E33_V7 comme candidat LAB. Cette paire ne mesure ni la répétabilité ni le consensus avec un Analyst actif. La sonde est un proxy HTTP local. Aucun Worker ni changement du domaine d'admission Enterprise. Avant intégration, mesurer la paire réelle sous le délai partagé et vérifier le refus de toute conclusion périmée ou contradictoire. Conserver les deux états métier séparés de la permission de remédier. La qualification Enterprise reste ouverte.
