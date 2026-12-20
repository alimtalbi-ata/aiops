# vCenter : qualification LAB de la paire réelle E33_V2 / E33_V7

Date : 20 décembre 2026. Parent exact : `29a433a5bd4d63c4b06dd746795e1ed6ecdb9689`.
Source Enterprise historique : `e4e006cff5cd36828135a31c550b767aaad444d3`.

## Delta PO
E33_V7 isolé avait déjà discriminé deux états mesurés (CI 50623885585), avec une sélection Analyst fixée. Ne pas rejouer ce test. Nouvelle expérience : Analyst E33_V2 réel, Critic E33_V7 réel, deux cibles HTTP LAB indépendantes, une tentative par rôle et par cas, budget commun de 60 s incluant la sonde de contrôle finale. Le deuxième cas restaure après l'Analyst, avant le Critic ; O003 est remesuré, les deux bindings restent distincts. Ce n'est pas un consensus sur un jeu de preuves identique. Un résultat tardif, une abstention, une citation incompatible ou un contrôle final incohérent ne passe pas.

- Code : [a4c7509](https://github.com/alimtalbi-ata/aiops/commit/a4c7509a3cae051a3a1dcc1211a00fd17ae766a4)
- Contrôle sonde finale : [aead6cb](https://github.com/alimtalbi-ata/aiops/commit/aead6cb06a0887588d72740a2e82a89755d06df9)
- CI exacte : [1ae8be9](https://github.com/alimtalbi-ata/aiops/commit/1ae8be9f94c31cae90f6cf95ddff9c0398918c2b) / [50624843130](https://github.com/alimtalbi-ata/aiops/actions/runs/50624843130)
- Syntaxe Python locale PASS ; 2 tests de fonctions de délai et cohérence sur extraction AST PASS. Les imports, les appels et les sondes du banc complet ne sont pas validés localement. CI observée IN_PROGRESS à la publication. Attendre le reçu pair.json exact pour qualifier la paire.
- Digest Critic imposé, digest Analyst lu et rapporté (non épinglé par ce banc), identité provider non attestée. Le délai partagé inclut le chargement du modèle lors de l'appel si applicable ; aucune garantie d'interruption serveur sur timeout.

Aucun changement des services produits, aucune admission, aucun Worker ni Learn, aucun déploiement. Pas de promotion E33_V7. Prochaine décision après lecture du reçu exact : si échec, distinguer délai, sélection, citation ou état final avant toute nouvelle expérience ; si succès, préparer un raccord contrôlé à l'owner sans confondre classification et autorisation.

## Résultat de la paire réelle et raccord au contrôleur

[Reçu 17365219151](https://github.com/alimtalbi-ata/aiops/actions/runs/50624843130/artifacts/17365219151) relu et vérifié par SHA-256 1326baf0b3c6fffdd1401150425b5708644ae2a8e88d66f372dc150353a018c9. Deux cas réussis, quatre appels validés. Panne persistante en 45,711611 s et rétablissement entre rôles en 21,090777 s avec O003 contradictoire. Les deux rôles avaient chacun une mesure fraîche distincte.

Le banc vcenter_owner_pair.py conserve une seule O003 et deux représentations dérivées des mêmes sondes. Le délai démarre avec la détection de panne par EnterprisePreactionOwner. Une relecture avant et après chaque rôle vérifie la persistance sans remplacer O003. Les empreintes des deux modèles sont fixées à celles du reçu précédent. Le test local vérifie accord, restauration pendant le Critic, citation incohérente, abstention, refus de rejeu et refus de publication. Les réponses locales sont simulées. La CI dédiée utilise les vrais modèles uniquement sur la panne persistante. Le résultat ne délivre aucun droit d'action.

## Contrôleur réel, observation commune validée

[Code 03c00f3](https://github.com/alimtalbi-ata/aiops/commit/03c00f323e77781547451ff25899210fdc1a9e70) · [CI 50625209751](https://github.com/alimtalbi-ata/aiops/actions/runs/50625209751) · [reçu 17365363523](https://github.com/alimtalbi-ata/aiops/actions/runs/50625209751/artifacts/17365363523). ZIP contrôlé par SHA-256 1f13ae2a442353092fed79b935121300b6a7fdc28e94babb0e59b6030e33cdf2.

Panne HTTP persistante mesurée, 5/5 puis 0/5 puis 0/5. Analyst SELECT_CANDIDATE en 2,719 s et Critic OUTAGE_PERSISTS en 32,968 s. Deux appels validés sans rejeu, cycle de 36,099 s et 23,901 s restantes. OBSERVATION_SUPPORTED. La relecture indépendante retrouve la même empreinte des trois alias pour les deux appels. Les empreintes des modèles et des requêtes correspondent au cas persistant de 50624843130. Les modèles reçoivent des projections des mesures. Les empreintes des échantillons sont liées par le contrôleur local.

Ce succès couvre un seul cas positif avec le contrôleur. La restauration en cours de revue a été testée ici avec réponses simulées. Aucune publication Evidence ou admission Policy, aucun Worker. La prochaine intégration doit conserver la version réelle de chaque prompt et la classification du Critic dans le registre et ses validateurs avant une nouvelle recette OCI. Production exclue.
