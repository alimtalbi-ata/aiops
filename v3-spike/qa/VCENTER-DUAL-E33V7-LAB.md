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
