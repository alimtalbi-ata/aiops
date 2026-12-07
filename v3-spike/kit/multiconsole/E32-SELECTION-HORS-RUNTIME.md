# E32 : sélection hors runtime
Sélecteur détaché, parent transaction Core 471236da. Un unique fournisseur interne de lecture doit être lié par le serveur à l'installation LAB courante, pas au client. Le module demande un instantané une fois, refuse une source absente, étrangère ou ambiguë, et délègue le verdict mesuré au planificateur existant. Il ne contient aucun fournisseur, route, import d'archive, commande, écriture ou activation. Aucun proxy, token, réseau, volume ou image n'est modifié.

Avant d'intégrer : CENTRAL doit attester le vrai fournisseur et l'identité de l'installation indépendante de l'instantané. C doit vérifier dans la même transaction de persistance le Run, l'incident, le périmètre et la version canoniques; ne pas transformer une validation mémoire en autorisation. Pas de greffe sur n8n ni sur le paquet signé existant. Les protections de rejeu exact de la transaction restent inchangées; ce sélecteur traite un nouveau rapprochement en état CREATED.

Contrôle local : 9 nouveaux tests, 6 du planificateur existant, deux modes Python; le fournisseur est simulé. Pas de CI, pas de test runtime ou de qualification OCI.
