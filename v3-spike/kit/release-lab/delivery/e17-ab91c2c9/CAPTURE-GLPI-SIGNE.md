# Capturer le ticket GLPI du même incident n8n

Ce raccord complète l’outil Playwright existant. Il n’installe pas le LAB, ne crée pas de ticket et ne rejoue pas le scénario. L’ancien pilote de connexion de la fixture historique n’est pas destiné au récepteur signé.

1. Pendant la prochaine recette métier justifiée, conserver les deux reçus originaux `n8n-installed-intake.json` et `glpi-installed-ticket.json` sans les reformater. Vérifier l’identité du daemon et de GLPI via le récepteur, puis retenir l’identifiant du Run attendu depuis le dossier d’incident. Ne pas prendre ces identités d’un second environnement.
2. Préparer une page Playwright dédiée de **1920 × 1080**, déjà authentifiée en lecture sur le GLPI du récepteur signé, à `http://127.0.0.1:18081`. Le contexte doit bloquer les service workers et rester sur ce service LAB en boucle locale. Ne pas exporter de cookie ou d’identifiant pour ce raccord.
3. Appeler `capture_retained_page(page, intake_raw, ticket_raw, verified_daemon, run_id)` dans le lanceur Playwright existant. Conserver les octets PNG et le reçu retourné **ensemble** dans le dossier du même Run. Ce reçu contient aussi l’empreinte des deux reçus, celle du ticket REST original et celle du PNG ; il ne prétend pas refaire une lecture REST.

La capture est refusée si la page ne présente pas le ticket et l’incident exacts et leurs marqueurs : Core `CREATED`, RCA `UNKNOWN`, décision `DENY`, aucune exécution Worker et aucun rétablissement établi. Une redirection, un écran non authentifié ou un échec de navigation ne doit produire aucune image. Le contrôle avant capture ne déclenche aucun nouveau diagnostic ni aucune action.

La [recette Chromium de ce raccord](https://github.com/alimtalbi-ata/aiops/actions/runs/48625721919) utilise les vrais reçus du LAB signé, mais un DOM intercepté. Son résultat ne remplace jamais une capture native du ticket ni une recette sur le service GLPI exact.
