# Storage P2b : transport compagnon de recette

Périmètre : un coordinateur QA privé sur un récepteur LAB jetable. Le compagnon
ne s’installe pas dans la distribution et ne donne aucun droit au simulateur.
Il ne peut joindre que l’API Evidence du conteneur auquel le récepteur l’attache,
sur sa boucle locale. Il n’expose aucun port et n’utilise aucun jeton Core.
Il refuse les requêtes ou résultats hors du Run attendu, vérifie les octets bruts
et ne relance jamais une écriture dont le résultat est incertain. Le publisher P2b
continue de vérifier l’identité du Run et la ligne complète après écriture.

Avant une recette OCI : reprendre le contrôle de provenance du récepteur
`common_oci_cold_receiver.py` et les contrôles de projet et de conteneurs
d’`e17_lab_status.py`, sur les 24 images et signatures du candidat
`1b71a83499a1c7b82c5dd70e3c406034cc13e8db`. Épingler les octets de ce
compagnon et des deux adaptateurs du test source. Ne pas modifier le paquet
signé, monter le socket Docker dans le compagnon, ni publier de port Core,
Evidence ou PostgreSQL. L’admission du Run synthétique revient au coordinateur
autorisé, et la lecture d’autorité reste en transaction SQL en lecture seule
côté Core. Vérifier deux soumissions volontaires dont une dédupliquée, une seule
preuve atomique dans Evidence et aucun événement Core après `RUN_CREATED`.

Le test source 48915743503 qualifie ce dernier comportement sur Core, Evidence
et PostgreSQL jetables. Le test de ce compagnon seul vérifie uniquement ses
entrées, ses appels et ses réponses simulées. Il ne valide ni le raccord signé,
ni les baies physiques, ni une remédiation. Les écritures concurrentes sur
l’incident générique restent hors contrat ; une double lecture de sélection ne
constitue pas une transaction distribuée.
