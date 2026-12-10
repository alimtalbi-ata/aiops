# Directive de livraison AIOPS V3 Enterprise — 10 décembre 2026

Décision PO : aucune cible de réduction de taille OCI. Priorité à la modularité, à la simplicité d'installation, de configuration, d'utilisation et d'exploitation.

## Contrat cible

- Un point d'entrée opérateur aiops, avec aide, prérequis, installation, configuration, état, démarrage, arrêt, redémarrage, diagnostic, sauvegarde/restauration et mise à jour. Ne déclarer disponibles que les commandes réellement implémentées et qualifiées.
- Socle obligatoire et extensions activables selon leurs dépendances : observabilité, intégrations métier, IA, orchestration, remédiation et LAB/QA. Préserver les interfaces nécessaires aux démonstrations.
- Configuration centralisée, secrets séparés, migrations et ordre de démarrage automatisés, messages d'erreur actionnables. Préserver les volumes lors de l'arrêt.
- GAMMA : point d'entrée opérateur, inventaire et santé des modules, navigation vers les consoles réelles, incidents et preuves, administration selon les droits.
- Réutiliser les mécanismes existants ; aucune réécriture sans besoin démontré. Recettes strictement nécessaires, liées au SHA et au périmètre exact.
- LAB isolé uniquement. Ne pas élargir les autorisations du propriétaire E17 nominatif ni transférer les PASS entre candidats. Production DENY.

## Répartition

CENTRAL : arbitrage et convergence, contrat unifié, suppression des doublons.
A : GAMMA et démonstrations, accès aux consoles utiles.
B : chaîne incident/IA, décisions et remédiation vérifiées.
C : runtime, intégration des modules et configuration centralisée.
D : qualification indépendante du candidat exact, installation/exploitation et persistance.

## État de départ

Kit signé ab91c2c9 : 24 images, intégrité hors ligne et rendu de profil confirmés par 48540136018. Import autonome non qualifié ; rejet registry-image localisé par 48542085057, correctif edcaa888 à qualifier. Le nouveau point d'entrée aiops (58b9e8cf) couvre le socle synthétique ; ni le propriétaire nominatif ni les extensions ne sont encore intégrés à cet installateur. Ne pas présenter ces fonctions comme livrées. L4 HOLD.
