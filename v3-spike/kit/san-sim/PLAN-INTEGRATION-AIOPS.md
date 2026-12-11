# Intégration du simulateur de stockage à AIOPS V3

**Décision :** module de test autonome. Ne pas importer les images dans le
BOM du kit principal, ni modifier la branche de distribution. La preuve
Docker de ce dossier est une preuve LAB, pas une recette constructeur.

## Frontières et versions

| Élément | Rôle | Droits au premier raccord |
|---|---|---|
| san-sim + modèles | Scénarios de panne et état versionné | Contrôleur LAB seulement, jamais monté côté AIOPS |
| mock-projections.mjs | Projections synthétiques versionnées par profil de baie | Fonctions pures : aucune E/S |
| storage-mock-api | Lectures AIOPS sur réseau privé séparé | Jeton façade distinct ; seul jeton observateur côté moteur |
| Collecteur futur | Valider le contrat, convertir en observations existantes | Lecture seule ; pas d'accès au réseau moteur |

```text
Contrôleur LAB ───► san-sim (sim, réseau interne)
                         ▲
                         │ GET uniquement, jeton observateur
                         │
                   storage-mock-api (sim + collector)
                         ▲
                         │ GET uniquement, jeton lecteur dédié
                         │
              Collecteur AIOPS (collector seulement, futur)
```

API propriétaire du LAB : aiops-storage-mock/v1. Elle **n'implémente pas**
les API officielles de PowerMax, PowerStore, FlashArray ou ONTAP. Ne
valider un connecteur constructeur qu'avec ses exemples autorisés
anonymisés, sa version d'API et, quand disponible, son lab natif. Le mock
AIOPS ne doit jamais être sélectionné comme backend de production.

## Ordre de raccordement et critères de passage

| Priorité | Livraison | Critère de passage |
|---|---|---|
| P0, livré ici | CI du moteur + façade sur deux réseaux internes ; scénarios isolés | Compose démarre les deux services ; quatre profils répondent ; aucun port hôte, aucune écriture depuis la façade |
| P1, livré dans le module LAB | Collecteur opt-in et reçu de lecture du bundle | Le lecteur rejoint seulement collector, lie la source simulée, le Run, l’instance, la révision, l’horodatage et le condensat du paquet. Un mauvais profil, un Run étranger, une révision périmée ou un moteur réinitialisé ne produit aucun reçu |
| P2a, contrat sans écriture | Raccord Evidence et vue de diagnostic | `storage-p2-evidence.mjs` revalide les octets et les métriques du collecteur, lie un Run LAB Core déjà sélectionné et garde le brut hors de la vue du modèle. Fixture testée : lien remonté, RPO non rétabli. Aucun appel réseau, aucune clôture. |
| P2b | Catalogue et publication Evidence LAB | Réutiliser SAN_CAPACITY, SAN_MULTIPATH_DEGRADED et SAN_REPLICATION_LAG ; NAS_SNAPSHOT_FAILURE pour le profil ONTAP. Si scenario_type n'est pas mappé, garder l'observation distincte sans inventer ni reclasser automatiquement un incident. Corréler au minimum CLI, état et métrique du même Run ; garder les bruts dans Evidence |
| P3 | Vérification métier sans action AIOPS | Déclencher les transitions par le contrôleur LAB séparé ; Verify relit l'état après reprise. Exiger capacité au-dessus du seuil, chemins rétablis, retard sous RPO et confirmation de la copie distante selon le cas. Tester le chemin négatif : lien remonté mais retard inchangé, snapshot local OK mais copie distante en retard |
| P4 | Action LAB gouvernée, optionnelle et séparée | Après accord Policy/HITL, passer un ticket signé à un exécuteur borné au Run, à l'instance et à la révision, sans déléguer le jeton contrôleur au collecteur. Contrôler une tentative, le refus/rejeu et Verify séparément avant clôture ; aucune action lorsque le diagnostic est incertain |
| P5 | Démo et qualification exacte | GAMMA et Grafana montrent le même Run et la provenance simulée. Deux chemins filmés : rétablissement confirmé et commande réussie sans reprise métier. Capture native du rendu, jamais transfert d'un verdict du mock à une baie réelle |

Arrêt sûr : retirer le profil de test et le montage du secret lecteur, sans
modifier le kit principal. Garder les reçus de test hors du runtime ;
un nouvel identifiant d'instance après redémarrage invalide les contextes
de comparaison précédents. État de simulation non persistant par conception.
