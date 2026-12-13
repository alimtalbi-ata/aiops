# Raccord Mattermost au parcours Enterprise signé b35854e1

## Contrôle effectué le 13 décembre

Le [reçu original n8n/Core/PG](https://github.com/alimtalbi-ata/aiops/actions/runs/49170570947/artifacts/16699927622) fournit le Run `RUN-F4CA5251F5B9841D` et l'incident synthétique `INC-N8N-LAB-VCENTER_API_DOWN-INSTALLED1` sur le kit `b35854e1`. État Core `CREATED`, aucun Worker, aucune admission. Ce Run est historique : il ne doit ni activer un callback ni servir à créer un ticket.

Deux branches de lecture se révèlent incompatibles avec ce reçu :

- [Relais natif](../mattermost-native-relay.py) : l'identité de son contexte est épinglée à `RUN-CI-CONTEXT`, y compris au contrôle précédant l'ouverture du socket. Elle est différente du Run reçu.
- [Contexte dynamique GAMMA](../../vertical/lab_context.py) : le Run canonique satisfait le format `RUN-[A-F0-9]{16}`, mais sa référence incident ne satisfait pas `INC-CI-INGEST-[a-f0-9]{32}`. Aucun renommage du Run ou de l'incident ne rendrait la preuve authentique.
- [Précontrôle de liaison](../release-lab/mattermost_binding_preflight.py) : le répertoire privé ne doit contenir que `binding.json` et `gamma.sock`. Le relais de fixture place aussi `expected.json` dans ce répertoire. Conserver l'inventaire strict ; enregistrer un éventuel témoin dans le dossier de preuves du récepteur, hors du montage du callback.

## Raccord suivant, sans nouvelle autorité

1. B fournit le contexte natif relu sur le nouveau Run de la recette conjointe : Run, incident, locataire synthétique, cible et au moins un objet Evidence vérifié par contenu et provenance. Tant que ce reçu n'existe pas, conserver `NOT_STARTED_UNBOUND`. Les compteurs agrégés du tableau de bord ne remplacent pas Evidence.
2. Le raccord de lecture GAMMA reçoit les mêmes identifiants depuis le contexte actif du récepteur signé, pas depuis une option libre de slash-command ni depuis un dossier exporté. Il vérifie l'égalité Run/incident/locataire/cible entre Core, Evidence et la liaison interne. Une preuve absente, modifiée ou étrangère interdit la publication de la réponse ; ne pas élargir le validateur générique ni utiliser un Run statique de remplacement.
3. Réutiliser le callback existant sur son socket privé et son canal LAB vérifié. Réponse éphémère, limitée à l'incident et aux preuves permises, cause `UNKNOWN` sauf preuve suffisante, décision `DENY`. Aucun droit Policy nouveau, aucune action Worker ni ouverture d'un port supplémentaire.
4. Recette ciblée : un cas positif sur le même Run vivant que Core/GLPI/Evidence, puis lectures refusées (Run étranger, empreinte altérée, canal étranger). Vérifier que la lecture n'ajoute ni incident, ni ticket, ni exécution. Capture native uniquement quand le raccord donne la vraie réponse.

Le [lot GLPI natif](https://github.com/alimtalbi-ata/aiops/actions/runs/49171516892) reste indépendant de cette préparation. D rend son verdict sur les originaux exacts. Cette note n'autorise ni publication Mattermost, ni activation du callback, ni qualification Enterprise.
