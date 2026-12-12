# Storage P2 — raccordement LAB source (candidat, non qualifié OCI)

Le coordinateur est un processus ponctuel du poste LAB, pas un service permanent et pas GAMMA. Il nécessite Python et Node.js 24 (le simulateur utilise déjà Node 24), des ports loopback Core/Evidence/Twin et deux fournisseurs locaux explicitement configurés. Ne pas utiliser un kit signé antérieur à la route Storage et au lecteur GAMMA.

1. Préparer un répertoire privé dédié (0700), appartenant à l'opérateur LAB non-root. Déposer les fichiers `ai-runtime.json` et `storage-binding.json` en 0600. Le premier suit le contrat existant `ai_runtime.read_config`. Le second doit être produit par le coordinateur d'admission de confiance, avec tuple Core exact, référence Evidence, référence Twin et empreinte du graphe ; ne pas inventer ni dériver automatiquement une liaison.
2. Sur un candidat Core compatible, activer explicitement `AIOPS_V3_STORAGE_READBACK=1`. Créer et publier **une seule** observation P2 via le parcours de confiance existant, avant la revue. Les ports restent en boucle locale.
3. Exécuter le coordinateur existant via son adaptateur CLI :

```sh
export AIOPS_V3_STORAGE_COORDINATOR_LAB=1
# V3_LAB_TOKEN est fourni par le mécanisme LAB privé, jamais dans la commande.
python3 -B v3-spike/vertical/storage_native_coordinator.py \
  --root "$STORAGE_PRIVATE_ROOT" --core-port "$CORE_PORT" \
  --evidence-port "$EVIDENCE_PORT" --twin-port "$TWIN_PORT"
```

La fenêtre de fraîcheur de 60 s s'applique à toute la revue. Un désaccord est conservé. Un Run réservé ne doit pas être rejoué. Aucun accès Docker ni PostgreSQL direct n'est donné au coordinateur.

4. Exporter le reçu exact dans un nouveau répertoire dédié, sous un parent privé. L'export est en lecture seule côté source et ne copie pas les autres reçus.

```sh
python3 -B v3-spike/vertical/storage_history_export.py \
  --source "$STORAGE_PRIVATE_ROOT" --destination "$V3_STORAGE_HISTORY_ROOT" \
  --run-id "$RUN_ID"
```

Le répertoire exporté doit être accessible par l'UID 1000 dans GAMMA (à préparer dans le LAB, sans assouplir les droits). Utiliser `compose.gamma-storage-history-lab.yml` uniquement avec un candidat compatible, en complément de sa composition existante. Il active la lecture Core et monte le snapshot en lecture seule à `/state/storage`, sans créer le répertoire ni publier de port. L'export n'est pas une sauvegarde globale.

5. Ouvrir GAMMA depuis le port loopback existant, puis **Storage / AI history**. Saisir le Run. Le dossier montre contexte, Evidence, exposition potentielle et revue historique; il ne prouve ni disponibilité actuelle ni action Worker, ni autorisation Policy.

Statut : intégration source uniquement; pas de nouveau BOM, signature, installation OCI, modèle réel sur services natifs ou qualification L4 dans ce document. La recette intégrée doit vérifier les identités d'images, les ports, la persistance, le montage RO et la capture GAMMA réelle.
