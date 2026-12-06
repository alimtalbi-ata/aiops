# E32 : raccord de la relecture Policy sur le candidat Console

Base produit signée : `459032dc5a0c4ee6730b702cf72f646071d36ae4`. Cette préparation est distincte du candidat E17 préapprobation et de la recette vCenter/NAS installée.

Les deux correctifs existants [lecture canonique](https://github.com/alimtalbi-ata/aiops/commit/c2b1fefcdf97a62c2cc248071705fc7a4485ea49) et [entrée isolée](https://github.com/alimtalbi-ata/aiops/commit/63923234aff30413d3a35be8d1c15f02d899b1fd) s'appliquent ensemble, sans contexte forcé, à la source exacte du lot. Les six fichiers Python modifiés/ajoutés compilent en mode normal et optimisé. Le parseur réel de la sonde Policy (`e9ebbac8093ef6f6e4d3ff96f5e96abf9dd3f77919ef5f13cdff877d4f25c080`) accepte l'identité canonique cache et refuse six altérations : asset CRM, SHA étranger, autorisation d'action, autorisation de production, fenêtre hors contrat et identifiant JSON en double. C'est un test de contrat hors runtime, pas la preuve que Policy ou Evidence ont lu le cache.

Les règles COPY et le stager E17 montrent les entrées OCI affectées par ces correctifs sous les recettes actuelles :

| Rôles | Entrée touchée |
|---|---|
| Evidence, Policy | Module copié par le Dockerfile applicatif |
| GAMMA | Arbre `vertical` |
| enterprise-owner, enterprise-browser, capacity-client | Arbre Policy, vertical et/ou QA |
| e17-target | `vertical/dependency_policy_preflight.py` dans la liste native |

Le Worker signé, Core et Twin ne changent pas en tant que sources copiées par cette paire. Cela n'atteste aucune réutilisation binaire. Les sept rôles fournisseurs ne sont pas modifiés par ces sources. L'appliance cible cache et les modèles sont des dépendances LAB séparées : ils ne deviennent pas inclus dans le BOM Console par ce test.

**Ordre de reprise B/C** : (1) qualifier un seul `CACHE_CONNECTION_FAILURE` sur `NODE-CI-ENT-CACHE-PAY`, avec Policy distincte et relecture réelle Evidence/cible, zéro Worker ; (2) réserver l'autorisation du changement standard à la route d'admission distincte, qui doit produire un reçu exécutable lié à la cible, la fenêtre et le Run. Le résultat de la sonde ci-dessus est `DENY`/lecture seule, jamais un prétexte pour lancer une action. Cas E17 en attente d'approbation séparé. Aucun daemon ni conteneur lancé, aucun changement de branche partagée.
