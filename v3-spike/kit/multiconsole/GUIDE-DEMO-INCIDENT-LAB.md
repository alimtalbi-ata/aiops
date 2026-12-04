# AIOPS V3 · Démontrer un incident partagé dans le LAB

Fiche d’architecture et mode opératoire pour la démonstration. Cette fiche documente des preuves existantes, ne crée aucun test et n’autorise aucune opération de production. Elle complète les guides d’architecture et d’utilisation ; elle ne remplace ni leur contenu ni la recette indépendante.

## 1. Architecture réellement démontrée

```mermaid
flowchart LR
    N["n8n natif<br/>admission LAB"] --> C["Core<br/>incident et Run canoniques"]
    C --> P[("PostgreSQL<br/>preuve persistée")]
    C --> G["GAMMA<br/>contexte + 2 Evidence"]
    G --> L["GLPI<br/>ticket 1, aperçu non publié"]
    G --> M["Mattermost<br/>réponse éphémère"]
    G -. "Relecture qualifiée sur le second Run" .-> T["Temporal<br/>lecture du contexte et de Policy"]
```

Le diagramme montre les échanges métier prouvés en LAB source, pas les connexions réseau directes entre applications. GAMMA fournit le contexte canonique au pont GLPI et au relais privé Mattermost. Le Run et l’incident identifient le même objet logique ; un nom de scénario, une heure proche ou un écran de connexion n’établissent pas cette identité.

| Couche | Preuve à montrer | Limite à annoncer |
|---|---|---|
| n8n | Admission native et reçu associé au Run du tableau ci-dessous ; répétition sans seconde publication | Un reçu API ne qualifie pas la capture du navigateur. |
| Core/PostgreSQL | Identifiants canoniques, deux Evidence avec empreintes ; six tables inchangées lors des consultations | L’égalité avant/après porte sur les consultations, pas sur l’admission initiale. |
| GAMMA | Contexte dynamique du même Run et mêmes Evidence | Réponse API qualifiée ; aucune nouvelle capture de ce Run dans cette recette. |
| GLPI | Ticket synthétique n° 1 et aperçu contextualisé | Aperçu uniquement, sans publication de suivi. |
| Mattermost | Réponse éphémère native, contexte et Evidence | Le reçu de transport n’est pas une capture de conversation. |
| Temporal | Sur le second Run, montrer la relecture du même contexte canonique | Un workflow terminé ne prouve ni remédiation ni rétablissement. |

### Référence immuable pour le parcours à quatre applications

- Commit : `0cf70ba8ddd7586bb88cc03c52da2fd4fe8c3fe3`, [recette 47417895008](https://github.com/alimtalbi-ata/aiops/actions/runs/47417895008), job `145338379245`.
- Run : `RUN-B4FFB90A5DDFFCCE` ; incident : `INC-CI-INGEST-58bec6232ad66e4a21dc8c4cc55b9615`.
- [Reçu d’origine 15885369669](https://github.com/alimtalbi-ata/aiops/actions/runs/47417895008/artifacts/15885369669) ; SHA-256 `edb0fb90c7889cf90be5f8c90a405164a4a382901701f37e971a38fd526dda79`.
- Deux Evidence synthétiques concordantes ; aucune exécution soumise ; ce Run n’atteste ni inférence réelle ni Learn. N’utiliser que le profil source LAB de ce commit pour une reproduction ; ne pas présenter cette preuve comme une qualification du paquet OCI Enterprise.

### Extension qualifiée : cinq applications sur le même Run

**Utiliser cette référence pour montrer Temporal.** C’est une exécution distincte du Run à quatre applications ci-dessus, même si l’identifiant d’incident de la fixture est identique.

- `7921789022c32557e5ae1ee140a427cb0092f060`, [recette 47419226703](https://github.com/alimtalbi-ata/aiops/actions/runs/47419226703), job `145343056574` : PASS. Le journal de CI rapporte le Run `RUN-5D9116094C10BB90` et deux Evidence synthétiques communes à n8n, GAMMA, GLPI, Mattermost et Temporal en relecture.
- [Reçu 15886446307](https://github.com/alimtalbi-ata/aiops/actions/runs/47419226703/artifacts/15886446307), SHA-256 déclaré par GitHub `0edba6981ababc154ba0ea2945a2fd4015604bd01a29e59da4eedec9b167616f`.
- **Temporal : relecture seulement.** Aucune exécution métier ni soumission de remédiation. Les captures n8n et Mattermost ne sont pas incluses dans cette preuve.

## 2. Mode opératoire : montrer le résultat sans rejouer la recette

1. **Avant la présentation** : ouvrir le résumé CI et le reçu, vérifier le SHA et préparer le carton d’introduction « LAB source, données synthétiques ». Ne montrer aucun jeton, secret, accès ou identifiant de connexion.
2. **Admission** : montrer le reçu n8n et pointer le Run. Si le montage affiche un canvas provenant d’un autre environnement, afficher « illustration de l’interface, Run distinct » et ne pas le monter comme une exécution de ce Run.
3. **Vérification** : afficher ce même Run dans le contexte GAMMA, puis montrer les deux références Evidence et leur concordance dans le reçu. En relecture SQL, n’afficher que Run, incident, statut et nombre d’exécutions ; ne pas afficher de chaînes de connexion.
4. **Opérations** : expliquer l’aperçu GLPI et la réponse éphémère Mattermost. Afficher ce qui n’a pas eu lieu : aucune publication GLPI et aucune soumission de remédiation. Une capture native d’un autre Run doit être légendée comme telle.
5. **Supervision** : [capture Alertmanager 15880521388](https://github.com/alimtalbi-ata/aiops/actions/runs/47407830116/artifacts/15880521388), `e77d5f02`, 1920 × 1080 : alerte active dans un LAB distinct ; la disparition est attestée par le reçu, pas par une seconde image. Grafana/Prometheus peuvent illustrer leurs métriques globales, mais un compteur global n’est pas la trace individuelle du Run.
6. **Fin du chapitre** : « Sur le second Run, cinq applications partagent le même incident ; Temporal ne fait que relire, aucune action n’a été exécutée. » Ne pas juxtaposer un écran Worker ou Learn d’un autre incident sans une coupure et une légende explicites.

## 3. Prochaine recette minimale : un incrément, un verdict

- **Temporal est qualifié en relecture.** Ne rejouer ni ce contrôle ni le démarrage de référence à 19 conteneurs pour illustrer le chapitre. Pour une capture du même Run, vérifier visuellement Run, incident, deux paires ID/empreinte, décision Policy et absence de soumission d’action.
- **Captures exploitables** : partir du Playwright du dépôt. Pour chaque plan ajouté, consigner le SHA ou digest, le run CI et le Run métier s’il existe, la résolution, le caractère synthétique et le hash du PNG. La [recette n8n](https://github.com/alimtalbi-ata/aiops/actions/runs/47422303429) échoue au repérage de « Manual LAB trigger » après le démarrage, et [Mattermost](https://github.com/alimtalbi-ata/aiops/actions/runs/47422098279) au repérage du champ d’identifiant avant la commande. Aucun nouveau plan qualifié ; ces erreurs UI ne remettent pas en cause les reçus métier.
- **Reproduction complète** : le [socle source commun](https://github.com/alimtalbi-ata/aiops/actions/runs/47413316731) et la [distribution OCI Enterprise](https://github.com/alimtalbi-ata/aiops/actions/runs/47369546120) sont deux qualifications distinctes. Ne déclarer le profil multiconsole installable depuis le paquet qu’après preuve sur l’installation du candidat exact, sans construire depuis les sources.
