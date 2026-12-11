# Recette réseau NAS jetable : NFSv3 et SMB

Cette recette lit le **même fichier synthétique** au travers de deux
protocoles réseau, sans monter de volume noyau. Client libnfs pour NFSv3,
smbclient avec protocole minimum SMB2 pour SMB. Serveurs : UNFS3 0.11.0
épinglé et service SMB de test fourni par Debian. Elle ne parle à aucune
baie constructeur et ne valide ni authentification de production, ni
débit, ni quota physique.

Les trois images fonctionnent en utilisateur 1000, sans capacités Linux,
avec racine en lecture seule et réseau Compose interne, sans port hôte.
Le partage de test est anonyme dans ce réseau privé. Ne jamais le connecter
à un réseau externe. Le contenu fixe ne contient aucune donnée utilisateur.
Aucun accès à Docker depuis les conteneurs, aucun montage noyau NFS/CIFS
ni mode privilégié. Le protocole est testé depuis un troisième conteneur.

La recette GitHub vérifie d'abord les octets des deux lectures. Elle
arrête NFS, vérifie l'échec côté client et le succès de SMB, redémarre NFS
et vérifie les octets. Elle répète ensuite le même exercice pour SMB sans
modifier NFS. Un échec du client ne prouve pas une cause racine ; ici,
la cause est connue parce que l'arrêt a été provoqué par la recette.

Cette preuve est distincte du modèle NetApp ONTAP, FlashBlade et PowerScale,
et ne doit jamais être présentée comme une E/S faite sur ces baies.
Aucun raccord au runtime AIOPS ni action sur un système existant.
