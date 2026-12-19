# CENTRAL · File unique de démonstration #845 · 19 décembre 2026

**HOLD L4.** Sélection du scénario de paiement lent de #845. Seul le paquet [50346794493](https://github.com/alimtalbi-ata/aiops/actions/runs/50346794493) est admis dans cette recette. Source `19b752ae6429ca9b847b78ce6b30865d3e87e235`. Le récepteur dérive de #1099. Aucune reconstruction ni substitution de GAMMA. Le SHA du récepteur est enregistré dans latency-845/report.json et celui des images est contrôlé séparément.

## Réconciliation

- #1097 a été fusionnée avec HEAD `ee94c1b2a4595885ed1578f76ef18b17e5a2c91e` sur base `e18662afc896ad4fa8c6c5df8d6c6254c9c2219f`. Sa branche a ensuite avancé à `c7aaf427ff55370867acabec8a5579024b364eda`.
- #1099 a été fusionnée avec HEAD `cff10019246ecf7c00b67fee1f1a0880aeb2a50a` sur la base historique `9d8b4f2afb3a79c0004f5926dd7311c53b302fb3`. Son [démarrage](https://github.com/alimtalbi-ata/aiops/actions/runs/50489812011) concerne uniquement le paquet ci-dessus.
- #1100 a le HEAD `c4485c7ed4769d5f7d030db975ecbf9b8fc2d1ef` et la base `e960942453223261ff18dca723ad636aca41f5e2`. Sa [recette source](https://github.com/alimtalbi-ata/aiops/actions/runs/50490150882) ne prouve pas une navigation sur le paquet signé. La PR a une base différente du récepteur testé.
- CENTRAL `138bb53b75fbc7a50d7a7df72713743ea9f41c6f` reste distincte. Aucun verdict transféré. Les campagnes NAS/vCenter (#1111 et #1114) utilisent un autre producteur. Le [reçu 17329693113](https://github.com/alimtalbi-ata/aiops/actions/runs/50537086014/artifacts/17329693113) contient un refus en admission vCenter et un succès historique NAS. Cette branche ne relance pas cette campagne.

## Qualification par critère

| Critère | Propriétaire | Preuve et portée | Prochain contrôle |
|---|---|---|---|
| T1 | C | #1099, ZIP 17309749950, import OCI sur moteur rootless neuf | Ubuntu vierge et chemins des volumes |
| T2 | C | Même reçu, 13 services techniques et 6 métier, qualification globale fausse | Relire combined-startup et les états des conteneurs sur ce SHA |
| T3 | CENTRAL | Générateur intégré, deux métriques 40 et 160 ms, un log et un événement synthétiques | Compter 4 signaux, 1 incident, 4 preuves et +1 Run. Déduplication de doublons à qualifier séparément |
| T4 | B | Le diagnostic de ce paquet est à règles | Vérifier les citations, RCA inconnue et absence de causalité. Puis tester abstention et IA réelle multifamille |
| T5 | A | #1100 sur source, distinct de la démo installée | Comparer les captures HD et le Run du rapport, sans mobile |
| T6 | B et C | Lecture de simulation Policy seulement | DENY opérationnel, puis isoler les contrôles HITL, rejeu et ACL |
| T7 | C | Aucune restauration applicative certifiée par cette démo | Reprise PostgreSQL et Temporal, persistance Learn et vérification après redémarrage |
| T8 | D | Les reçus sont attachés au job de cette branche | Recalculer les SHA-256 des captures, comparer les identités Git et OCI, contrôler les logs et la preuve négative avant verdict |

Le job n’autorise qu’un POST de création synthétique dans le navigateur. Les requêtes suivantes consultent le contexte et la simulation. Les captures HD ne démontrent ni intervention Worker, ni récupération, ni apprentissage. Aucune fusion avant validation D et contrôles obligatoires sur la révision retenue.
