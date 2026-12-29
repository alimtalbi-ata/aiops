# P0.23 — Collecte E25 en LAB

Depuis v3-spike/vertical de la branche #1194, utiliser une copie de confiance de #1197 au commit 077328de1b4ae9cfdab93e0097d0c0468a3680c9 dans CANDIDATE_ROOT. Le collecteur importe son code Python. Vérifier la révision avant utilisation. Le LAB isolé doit déjà disposer de Nemotron et du service Ollama partagé qualifié. Aucun téléchargement ni démarrage de service.

La collecte exige CONTAINER_LAB, DGX_LAB et DGX_FALLBACK_LAB à 1 et DGX_LOCAL_PROFILE à qwen35-9b-shared, avec le préfixe AIOPS_V3_GAMMA_ pour les quatre variables. Utiliser un répertoire de résultats inédit.

```bash
GITHUB_SHA=$(git rev-parse HEAD) python -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" collecte-01 --live-lab
```

Le routeur reçoit uniquement les 24 contextes synthétiques E25. Il privilégie Nemotron et peut utiliser Qwen en secours. Un échec ou une abstention Analyst arrête le cas avant Critic. Les rôles peuvent partager un modèle. Aucun fournisseur ni aucune indépendance ne sont attestés.

Après la campagne, replies.json contient les réponses structurées validées et reconstituées sous alias, e25.json les scores et reçus, dashboard.json la vue importable dans Qualification RCA. Les autres parcours sont absents. Les fichiers sont écrits en fin de campagne, sans reprise automatique. Le code 2 signale une campagne ayant au moins un cas non terminé (sans réponse validée, invalide ou non exécuté). Le code 0 exige une paire validée ou une abstention validée pour chaque cas demandé ; il ne signifie pas que les réponses sont correctes. Les rapports partiels sont conservés. La CI utilise uniquement des simulations. PROD DENY, L4 HOLD.

## P0.24 — Campagne étendue distincte

Depuis le même répertoire, avec la même révision candidate de confiance, générer sans réseau le rapport extended.json dans un nouveau dossier :

```bash
python -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" campagne-59 --extended
```

La CI publie ce rapport dans gamma-e25. Les 203 résultats hors ligne restent NOT_RUN. Le tableau de bord historique reste limité à 24 variantes. Pour une campagne réelle, utiliser un autre dossier, les prérequis LAB ci-dessus et ajouter --live-lab avec GITHUB_SHA défini. Prévoir jusqu’à 406 évaluations de rôle, chacune avec possibilité de secours local.

Les 59 défauts sont appariés à une sonde fictive aux instants 1, 2 et 3 autour du défaut à 2. Le Critic doit contester les deux premiers ordres et accepter uniquement la compatibilité temporelle du dernier. Les 16 rejeux complexes fournissent 26 pistes évaluées séparément, toutes simultanées. Deux rejeux sans chemin valide figurent dans no_supported_path et ne sollicitent aucun modèle.

La grille contrôle la lecture de l’ordre fourni et la distinction entre un guide propre au couple ressource–métrique et un guide associé à une autre ressource et une autre métrique. Les mesures et les empreintes sont conservées dans fixtures. Le modèle reçoit la projection E25 avec alias, sans le corrigé. Les références synthétiques ne sont pas des guides métier validés. Ce test ne mesure ni la découverte autonome des pannes, ni le classement conjoint des causes, ni la causalité réelle.

## P0.25 — Guides par scénario

Les 59 textes de gamma_scenario_guides.py proposent des vérifications en lecture seule. Le champ guide de chaque entrée de fixtures identifie le scénario source, y compris pour les pistes complexes. Le modèle reçoit uniquement les extraits et les alias E25. Le nom de la ressource peut suffire à reconnaître le témoin. Le score ne démontre donc pas une compréhension du texte. Les tests de simulation vérifient le câblage et non la qualité opérationnelle des réponses.

## P0.26 — Diagnostics concurrents sur une même ressource

Depuis le même répertoire et avec la révision candidate de confiance indiquée plus haut, générer differential.json hors ligne :

```bash
python -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" comparaison-60 --differential
```

Le mode réel exige les mêmes variables LAB et GITHUB_SHA, un nouveau répertoire et --live-lab. Prévoir jusqu’à 120 évaluations de rôle avec secours possible. Ce rapport reste distinct du tableau de bord des 24 variantes.

Les 15 paires couvrent 11 ressources. Le nœud racine commun à CRM et Paiement est exclu. Les deux guides portent la même ressource. Chaque rôle voit deux mesures simultanées et leurs valeurs nominales. Une seule mesure varie. Pour chaque paire, les deux pannes sont activées à tour de rôle et les deux ordres des guides sont présentés. La cible reste dans le corrigé local.

Le champ pairs exige quatre réponses complètes des deux rôles et quatre choix documentaires corrects pour MATCH. Une série complète contenant une erreur donne MISMATCH. Une série partielle ou sans inférence donne INCOMPLETE. La chronologie est comptée séparément. Toujours retenir le premier guide donne 30 succès sur 60 et aucune paire réussie. La campagne teste la sélection d’une vérification pertinente parmi deux guides, sans prouver une cause réelle.

## P0.27 — Abstention de l’Analyst

Avec le même candidat de confiance, générer le rapport hors ligne dans un nouveau dossier :

```bash
python -I gamma_collect.py "$CANDIDATE_ROOT/v3-spike/vertical" abstention-150 --uncertainty
```

Le mode réel requiert --live-lab et les variables LAB et GITHUB_SHA décrites plus haut. Prévoir jusqu’à 300 évaluations de rôle. Le fichier uncertainty.json est indépendant du tableau de bord des 24 cas.

La même consigne demande un choix unique seulement si les deux mesures sont présentes, cohérentes et qu’une seule dévie. Les 15 paires sont présentées dans les deux ordres de guides. Les 60 témoins CONTROL inversent aussi le défaut actif. Les trois autres groupes comptent 30 essais chacun. MISSING fournit uniquement une mesure nominale, CONFLICT contient deux valeurs incompatibles au même instant, BOTH montre deux écarts simultanés. Dans ce dernier cas, l’abstention concerne le choix exclusif et ne signifie pas absence de panne.

Lire analyst_by_condition avec statuses. Seul un ABSTAIN validé de l’Analyst compte comme abstention. Il est attendu sur les 90 cas ambigus et excessif sur les témoins. Une sélection reste comptée même si le Critic échoue ensuite. NO_VALID_ANALYST distingue les appels sans réponse validée et NOT_RUN les essais non exécutés. Le code de sortie 0 exige que tous les cas obtiennent une paire complète ou une abstention validée Analyst/Critic. Les sélections Analyst suivies d'un échec Critic restent mesurables, mais la campagne sort avec le code 2. Le code de sortie ne garantit jamais la justesse.

## P0.8 — Contrôles de préparation et analyse par domaine

Depuis v3-spike/vertical, dans un espace de travail propre, contrôler la copie
de confiance du candidat et le routage hors ligne avant toute collecte LAB.

```bash
set -eu
test "$(git -C "$CANDIDATE_ROOT" rev-parse HEAD)" = "077328de1b4ae9cfdab93e0097d0c0468a3680c9"
test -z "$(git -C "$CANDIDATE_ROOT" status --porcelain)"
python3 -I check_gamma_dgx_contract.py "$CANDIDATE_ROOT/v3-spike/vertical" Routed -v
python3 -I check_gamma_rag_bridge.py "$CANDIDATE_ROOT/v3-spike/vertical" -v
```

Ces tests utilisent des transports contrôlés. Ils ne mesurent ni la disponibilité
du DGX ni la justesse des modèles. Conserver les rapports de collecte et de
rejeu avec dashboard.json. Dans GAMMA, importer ce dernier puis ouvrir le
détail par domaine dans la qualification RCA. L’interface Web reste hors ligne.

Le champ domain_results répartit chaque cas une seule fois dans son groupe.
Une sonde composée est attribuée au domaine du guide attendu. Les deux
alternatives d’une paire doivent relever du même domaine. Les domaines
proviennent du catalogue historique et des correspondances Enterprise.
Un écart conjoint de guide et de chronologie compte une seule fois. La ligne
« Sans décision » exclut une sélection Analyst valide suivie d’une panne
Critic dans les groupes d’incertitude. Une abstention dans les deux premières
campagnes compte comme décision évaluée sans diagnostic correct.
Les anciens tableaux sans domain_results restent lisibles.
