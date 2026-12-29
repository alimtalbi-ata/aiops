# P0.20 — Préparation de la convergence DGX en LAB

La PR #1194 cible la branche de #1193. La PR #1197 cible integration/v3-e35-gamma-final. Les deux modifient ai_runtime.py. La comparaison ci-dessous ne résout pas les conflits de #1196 et ne modifie aucun service.

Le job dgx-contract exécute deux interpréteurs isolés. Le premier vérifie que la qualification numérique de #1194 refuse le fournisseur partagé avant tout appel. Le second charge le routeur de #1197 au commit 077328de1b4ae9cfdab93e0097d0c0468a3680c9. Seuls le transport et le temps du disjoncteur sont simulés. Pour reproduire depuis v3-spike/vertical avec une copie séparée de cette révision :

```bash
python -I check_gamma_dgx_contract.py . Enterprise -v
python -I check_gamma_dgx_contract.py "$CANDIDATE_ROOT/v3-spike/vertical" Routed -v
```

| Parcours | Propriété vérifiée |
|---|---|
| Qualification numérique | Rejet du profil partagé avant inférence |
| RAG routé | Profil qwen35-9b-shared pour les deux rôles, un seul créneau d’inférence partagé, profils mixtes refusés |
| Indisponibilité primaire | Trois échecs consécutifs, appel local seul à 59 s, nouvelle tentative primaire à 60 s |
| Réponse primaire | Abstention validée ou rejet sans seconde tentative locale |
| Deux services indisponibles | Aucun verdict, statut UNAVAILABLE_OR_INVALID |

## Avant intégration

1. Réconcilier ai_runtime.py sur la branche cible et préserver le contrat numérique. Relancer les tests sur la révision réconciliée en actualisant la référence épinglée et ce document.
2. Vérifier en LAB isolé la version Ollama, le modèle et son empreinte, la mémoire et les délais. Vérifier les reçus distincts Analyst et Critic, leur persistance, la contestation et la reprise après expiration du délai.
3. Évaluer les réponses sur les cas de GAMMA_RAG_SCORE.md avec un adaptateur dédié. Le routeur actuel ne fournit pas directement le format de cette grille. Ne pas compter les simulations comme réponses réelles ou comme preuve d’indépendance des rôles.

Aucun modèle chargé, aucune bascule réelle. PROD DENY, L4 HOLD, CENTRAL inchangée.
