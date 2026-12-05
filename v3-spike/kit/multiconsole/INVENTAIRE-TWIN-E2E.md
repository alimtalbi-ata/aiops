# Annexe : actifs et liens Twin canoniques

Extraction des trois semences SQL incluses dans le [bundle signé unifié pour le LAB](https://github.com/alimtalbi-ata/aiops/actions/runs/47445450016/artifacts/15900027506), sans exécuter SQL. **52 nœuds, 90 liens**, aucun lien orphelin dans l’extraction. Chiffres d’inventaire déclaré, non de l’instance active ni du test de charge à grande échelle.

Le démarrage stock du récepteur n’a chargé que la semence de base ; la présence des autres fichiers n’établit pas leur chargement. Vérifier le graphe réel avant une recette ; n’ajouter une semence signée que si l’actif requis manque dans le profil LAB. Ne pas refaire de nœud ou renommer un scénario déjà versionné.

## Nœuds

| Identifiant | Type | Libellé | Site | Semence |
| --- | --- | --- | --- | --- |
| NODE-CI-CHILD | service | Synthetic dependency | — | poc-seed.sql |
| NODE-CI-ENT-APP-CRM | application | Customer CRM | PAR | poc-seed.sql |
| NODE-CI-ENT-APP-HR | application | HR portal | LYO | poc-seed.sql |
| NODE-CI-ENT-APP-PAY | application | Payments | PAR | poc-seed.sql |
| NODE-CI-ENT-ASSET-LYO | asset | Lyon application host | LYO | poc-seed.sql |
| NODE-CI-ENT-ASSET-PAR | asset | Paris application host | PAR | poc-seed.sql |
| NODE-CI-ENT-BACKUP-LYO | backup | Lyon backup service | LYO | poc-seed-expanded.sql |
| NODE-CI-ENT-CACHE-PAY | cache | Payments Redis cache | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-COMPANY | enterprise | ACME enterprise (fictional) | NULL | poc-seed.sql |
| NODE-CI-ENT-DB-CRM | database | CRM database | PAR | poc-seed.sql |
| NODE-CI-ENT-DB-HR | database | HR database | LYO | poc-seed.sql |
| NODE-CI-ENT-DB-PAY | database | Payments PostgreSQL | PAR | poc-seed.sql |
| NODE-CI-ENT-DNS-PAR | dns | Enterprise resolver | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-ESXI-PAR | esxi_host | Paris ESXi host | PAR | poc-seed-datacenter.sql |
| NODE-CI-ENT-FW-PAR | firewall | Paris perimeter firewall | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-GROUP-FIN | user_group | Finance | PAR | poc-seed.sql |
| NODE-CI-ENT-GROUP-HR | user_group | Human resources | LYO | poc-seed.sql |
| NODE-CI-ENT-GROUP-SALES | user_group | Sales | PAR | poc-seed.sql |
| NODE-CI-ENT-IDENTITY | identity | Shared enterprise directory | PAR | poc-seed.sql |
| NODE-CI-ENT-INFRA-LYO | infrastructure | Lyon compute and network | LYO | poc-seed.sql |
| NODE-CI-ENT-INFRA-PAR | infrastructure | Paris compute and network | PAR | poc-seed.sql |
| NODE-CI-ENT-K8S-PAR | container_platform | Paris Kubernetes cluster | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-LB-PAR | load_balancer | Paris application ingress | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-LINUX-PAR | compute | Linux payments runtime | PAR | poc-seed.sql |
| NODE-CI-ENT-NAS-LYO | nas_share | Lyon NAS share | LYO | poc-seed-datacenter.sql |
| NODE-CI-ENT-NET-LYO | network | Lyon access switch | LYO | poc-seed.sql |
| NODE-CI-ENT-NET-PAR | network | Paris access switch | PAR | poc-seed.sql |
| NODE-CI-ENT-NEUTRON-LYO | virtual_network | Lyon OpenStack network | LYO | poc-seed-datacenter.sql |
| NODE-CI-ENT-NOVA-LYO | nova_compute | Lyon OpenStack compute | LYO | poc-seed-datacenter.sql |
| NODE-CI-ENT-OBJECT-LYO | object_storage | Lyon object storage | LYO | poc-seed-expanded.sql |
| NODE-CI-ENT-OBJPOOL-LYO | object_pool | Lyon object pool | LYO | poc-seed-datacenter.sql |
| NODE-CI-ENT-PC-FIN-01 | endpoint | Finance workstation 01 | PAR | poc-seed.sql |
| NODE-CI-ENT-PC-HR-01 | endpoint | HR workstation 01 | LYO | poc-seed.sql |
| NODE-CI-ENT-PC-SALES-01 | endpoint | Sales workstation 01 | PAR | poc-seed.sql |
| NODE-CI-ENT-POD-PAY | container | Payments workload | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-QUEUE-CRM | message_broker | CRM event broker | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-REGISTRY-PAR | registry | OCI registry | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-SAN-PAR | san_path | Paris SAN path | PAR | poc-seed-datacenter.sql |
| NODE-CI-ENT-SITE-LYO | site | Lyon office | LYO | poc-seed.sql |
| NODE-CI-ENT-SITE-PAR | site | Paris office | PAR | poc-seed.sql |
| NODE-CI-ENT-STORAGE-LYO | storage | Lyon storage pool | LYO | poc-seed.sql |
| NODE-CI-ENT-STORAGE-PAR | storage | Paris storage pool | PAR | poc-seed.sql |
| NODE-CI-ENT-TLS-PAY | certificate | Payments TLS certificate | PAR | poc-seed-expanded.sql |
| NODE-CI-ENT-USER-DIRECT-01 | user | Synthetic direct payments user 01 | LYO | poc-seed.sql |
| NODE-CI-ENT-USER-FIN-01 | user | Synthetic finance user 01 | PAR | poc-seed.sql |
| NODE-CI-ENT-USER-FIN-02 | user | Synthetic finance user 02 | PAR | poc-seed.sql |
| NODE-CI-ENT-USER-HR-01 | user | Synthetic HR user 01 | LYO | poc-seed.sql |
| NODE-CI-ENT-USER-SALES-01 | user | Synthetic sales user 01 | PAR | poc-seed.sql |
| NODE-CI-ENT-VPN-LYO | vpn | Lyon remote access gateway | LYO | poc-seed-expanded.sql |
| NODE-CI-ENT-WAN | network | Inter-site WAN | PAR | poc-seed.sql |
| NODE-CI-ENT-WIN-LYO | compute | Windows HR runtime | LYO | poc-seed.sql |
| NODE-CI-ROOT | service | Synthetic application | — | poc-seed.sql |

## Relations

| ID | Source | Relation | Cible | Semence |
| --- | --- | --- | --- | --- |
| EDGE-CI-01 | NODE-CI-ROOT | depends | NODE-CI-CHILD | poc-seed.sql |
| EDGE-CI-DC-01 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-ESXI-PAR | poc-seed-datacenter.sql |
| EDGE-CI-DC-02 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-ESXI-PAR | poc-seed-datacenter.sql |
| EDGE-CI-DC-03 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-NOVA-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-04 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-NOVA-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-05 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-NEUTRON-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-06 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-NEUTRON-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-07 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-SAN-PAR | poc-seed-datacenter.sql |
| EDGE-CI-DC-08 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-SAN-PAR | poc-seed-datacenter.sql |
| EDGE-CI-DC-09 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-NAS-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-10 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-NAS-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-11 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-OBJPOOL-LYO | poc-seed-datacenter.sql |
| EDGE-CI-DC-12 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-OBJPOOL-LYO | poc-seed-datacenter.sql |
| EDGE-CI-ENT-01 | NODE-CI-ENT-COMPANY | contains | NODE-CI-ENT-SITE-PAR | poc-seed.sql |
| EDGE-CI-ENT-02 | NODE-CI-ENT-COMPANY | contains | NODE-CI-ENT-SITE-LYO | poc-seed.sql |
| EDGE-CI-ENT-03 | NODE-CI-ENT-SITE-PAR | contains | NODE-CI-ENT-INFRA-PAR | poc-seed.sql |
| EDGE-CI-ENT-04 | NODE-CI-ENT-SITE-LYO | contains | NODE-CI-ENT-INFRA-LYO | poc-seed.sql |
| EDGE-CI-ENT-05 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-ASSET-PAR | poc-seed.sql |
| EDGE-CI-ENT-06 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-ASSET-LYO | poc-seed.sql |
| EDGE-CI-ENT-07 | NODE-CI-ENT-ASSET-PAR | hosts | NODE-CI-ROOT | poc-seed.sql |
| EDGE-CI-ENT-08 | NODE-CI-ENT-APP-PAY | depends_on | NODE-CI-ROOT | poc-seed.sql |
| EDGE-CI-ENT-09 | NODE-CI-ENT-APP-CRM | depends_on | NODE-CI-ROOT | poc-seed.sql |
| EDGE-CI-ENT-10 | NODE-CI-ENT-APP-HR | depends_on | NODE-CI-ENT-ASSET-LYO | poc-seed.sql |
| EDGE-CI-ENT-11 | NODE-CI-ENT-GROUP-FIN | uses | NODE-CI-ENT-APP-PAY | poc-seed.sql |
| EDGE-CI-ENT-12 | NODE-CI-ENT-GROUP-SALES | uses | NODE-CI-ENT-APP-CRM | poc-seed.sql |
| EDGE-CI-ENT-13 | NODE-CI-ENT-GROUP-HR | uses | NODE-CI-ENT-APP-HR | poc-seed.sql |
| EDGE-CI-ENT-14 | NODE-CI-ENT-USER-FIN-01 | member_of | NODE-CI-ENT-GROUP-FIN | poc-seed.sql |
| EDGE-CI-ENT-15 | NODE-CI-ENT-USER-FIN-02 | member_of | NODE-CI-ENT-GROUP-FIN | poc-seed.sql |
| EDGE-CI-ENT-16 | NODE-CI-ENT-USER-SALES-01 | member_of | NODE-CI-ENT-GROUP-SALES | poc-seed.sql |
| EDGE-CI-ENT-17 | NODE-CI-ENT-USER-HR-01 | member_of | NODE-CI-ENT-GROUP-HR | poc-seed.sql |
| EDGE-CI-ENT-18 | NODE-CI-ENT-USER-DIRECT-01 | uses | NODE-CI-ENT-APP-PAY | poc-seed.sql |
| EDGE-CI-TECH-01 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-NET-PAR | poc-seed.sql |
| EDGE-CI-TECH-02 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-NET-LYO | poc-seed.sql |
| EDGE-CI-TECH-03 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-WAN | poc-seed.sql |
| EDGE-CI-TECH-04 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-LINUX-PAR | poc-seed.sql |
| EDGE-CI-TECH-05 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-WIN-LYO | poc-seed.sql |
| EDGE-CI-TECH-06 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-DB-PAY | poc-seed.sql |
| EDGE-CI-TECH-07 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-DB-CRM | poc-seed.sql |
| EDGE-CI-TECH-08 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-DB-HR | poc-seed.sql |
| EDGE-CI-TECH-09 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-STORAGE-PAR | poc-seed.sql |
| EDGE-CI-TECH-10 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-STORAGE-LYO | poc-seed.sql |
| EDGE-CI-TECH-11 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-IDENTITY | poc-seed.sql |
| EDGE-CI-TECH-12 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-PC-FIN-01 | poc-seed.sql |
| EDGE-CI-TECH-13 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-PC-HR-01 | poc-seed.sql |
| EDGE-CI-TECH-14 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-PC-SALES-01 | poc-seed.sql |
| EDGE-CI-TECH-15 | NODE-CI-ENT-ASSET-PAR | requires | NODE-CI-ENT-LINUX-PAR | poc-seed.sql |
| EDGE-CI-TECH-16 | NODE-CI-ENT-ASSET-LYO | requires | NODE-CI-ENT-WIN-LYO | poc-seed.sql |
| EDGE-CI-TECH-17 | NODE-CI-ENT-LINUX-PAR | requires | NODE-CI-ENT-NET-PAR | poc-seed.sql |
| EDGE-CI-TECH-18 | NODE-CI-ENT-WIN-LYO | requires | NODE-CI-ENT-NET-LYO | poc-seed.sql |
| EDGE-CI-TECH-19 | NODE-CI-ENT-NET-PAR | requires | NODE-CI-ENT-WAN | poc-seed.sql |
| EDGE-CI-TECH-20 | NODE-CI-ENT-NET-LYO | requires | NODE-CI-ENT-WAN | poc-seed.sql |
| EDGE-CI-TECH-21 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-DB-PAY | poc-seed.sql |
| EDGE-CI-TECH-22 | NODE-CI-ENT-APP-CRM | requires | NODE-CI-ENT-DB-CRM | poc-seed.sql |
| EDGE-CI-TECH-23 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-DB-HR | poc-seed.sql |
| EDGE-CI-TECH-24 | NODE-CI-ENT-DB-PAY | requires | NODE-CI-ENT-STORAGE-PAR | poc-seed.sql |
| EDGE-CI-TECH-25 | NODE-CI-ENT-DB-CRM | requires | NODE-CI-ENT-STORAGE-PAR | poc-seed.sql |
| EDGE-CI-TECH-26 | NODE-CI-ENT-DB-HR | requires | NODE-CI-ENT-STORAGE-LYO | poc-seed.sql |
| EDGE-CI-TECH-27 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-IDENTITY | poc-seed.sql |
| EDGE-CI-TECH-28 | NODE-CI-ENT-APP-CRM | requires | NODE-CI-ENT-IDENTITY | poc-seed.sql |
| EDGE-CI-TECH-29 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-IDENTITY | poc-seed.sql |
| EDGE-CI-TECH-30 | NODE-CI-ENT-USER-FIN-01 | uses_device | NODE-CI-ENT-PC-FIN-01 | poc-seed.sql |
| EDGE-CI-TECH-31 | NODE-CI-ENT-USER-HR-01 | uses_device | NODE-CI-ENT-PC-HR-01 | poc-seed.sql |
| EDGE-CI-TECH-32 | NODE-CI-ENT-USER-SALES-01 | uses_device | NODE-CI-ENT-PC-SALES-01 | poc-seed.sql |
| EDGE-CI-V2-01 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-K8S-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-02 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-POD-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-03 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-REGISTRY-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-04 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-DNS-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-05 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-LB-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-06 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-FW-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-07 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-TLS-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-08 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-CACHE-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-09 | NODE-CI-ENT-INFRA-PAR | contains | NODE-CI-ENT-QUEUE-CRM | poc-seed-expanded.sql |
| EDGE-CI-V2-10 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-BACKUP-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-11 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-OBJECT-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-12 | NODE-CI-ENT-INFRA-LYO | contains | NODE-CI-ENT-VPN-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-13 | NODE-CI-ENT-POD-PAY | requires | NODE-CI-ENT-K8S-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-14 | NODE-CI-ENT-POD-PAY | requires | NODE-CI-ENT-REGISTRY-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-15 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-POD-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-16 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-LB-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-17 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-TLS-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-18 | NODE-CI-ENT-APP-PAY | requires | NODE-CI-ENT-CACHE-PAY | poc-seed-expanded.sql |
| EDGE-CI-V2-19 | NODE-CI-ENT-LB-PAR | requires | NODE-CI-ENT-DNS-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-20 | NODE-CI-ENT-LB-PAR | requires | NODE-CI-ENT-FW-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-21 | NODE-CI-ENT-FW-PAR | requires | NODE-CI-ENT-NET-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-22 | NODE-CI-ENT-APP-CRM | requires | NODE-CI-ENT-QUEUE-CRM | poc-seed-expanded.sql |
| EDGE-CI-V2-23 | NODE-CI-ENT-QUEUE-CRM | requires | NODE-CI-ENT-LINUX-PAR | poc-seed-expanded.sql |
| EDGE-CI-V2-24 | NODE-CI-ENT-APP-HR | requires | NODE-CI-ENT-VPN-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-25 | NODE-CI-ENT-VPN-LYO | requires | NODE-CI-ENT-NET-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-26 | NODE-CI-ENT-BACKUP-LYO | requires | NODE-CI-ENT-OBJECT-LYO | poc-seed-expanded.sql |
| EDGE-CI-V2-27 | NODE-CI-ENT-OBJECT-LYO | requires | NODE-CI-ENT-STORAGE-LYO | poc-seed-expanded.sql |

## Nomenclature signée : 17 images

Données de l’artefact 15900027506, liées au manifeste signé. Les quatre appliances ont été importées et vérifiées, mais **non exécutées** par le récepteur unifié.

| Rôle | Démarré dans la recette stock | Digest de manifeste OCI |
| --- | --- | --- |
| `alertmanager` | Oui | `sha256:84967b9b7ba45e38a9278d3e594305f43d4993c310df3905b51138b816c365f3` |
| `capacity-client` | Non : appliance de qualification | `sha256:403a81c61c229181d1d059ad6515eed59eb0a0fc139d451597ad36c24e1beb54` |
| `core` | Oui | `sha256:cb4ef0a048dd0ba568c1cf9af70c5f516018d0750fcc55d4498e9ec7bee2ab80` |
| `e17-target` | Non : appliance de qualification | `sha256:e25dbf920ed266987128a6a9f50a488a8ee2a278e6f3aae60237ec1fe0c5a06a` |
| `enterprise-browser` | Non : appliance de qualification | `sha256:fff1b0b44ecda1d8e4fc89c73c32ab4936648e2a3195a39084bfa590f89b30ea` |
| `enterprise-owner` | Non : appliance de qualification | `sha256:082f45ac90d644dc3364da87eb5749d225d1ff2c029619cd825c3f1c44a2d8cd` |
| `evidence` | Oui | `sha256:1dd98db64e46e79758bdbecec8e076fb67ac52712527b6227b1e13760366779e` |
| `gamma` | Oui | `sha256:c3d8c8c8456f9172e97a553cdf4d50ddd5d44941aac8d6f8fa64c27fa38101ca` |
| `grafana` | Oui | `sha256:9924c7fe0effe4a5fea08b3451905de54f09fde9d1589463a5f2d02d9ec158bc` |
| `policy` | Oui | `sha256:50ef2cac83a0a747d36561ae039b85da1d29983461e7ad91c7c38dcca7bbfc47` |
| `postgres` | Oui | `sha256:9d9e487c1bd6413c52ccb3c02f46c8e37fa1e1d1a32a84519eb4e68d0ad1da30` |
| `prometheus` | Oui | `sha256:e906cef998316bbe319f98711e1b4d8613ad37e14b08ff831d7036e77b7464f9` |
| `temporal` | Oui | `sha256:e6177198ce6031f289bf24d80c42bf6b50f19768a8833d043eb74422430b054e` |
| `temporal-postgres` | Oui | `sha256:9d9e487c1bd6413c52ccb3c02f46c8e37fa1e1d1a32a84519eb4e68d0ad1da30` |
| `temporal-ui` | Oui | `sha256:aff544a25dcde6e1a3b1f397109eb261224dd73406d2fd831cb1c670f768f487` |
| `twin` | Oui | `sha256:5c87b34d4cb506838c32a7c2ed297e2eb122daa8cbb07743799cefec65b07282` |
| `worker` | Oui | `sha256:c8384589586d58b18ae4c615463b7829944a7005bde27267597f9daf80c8096f` |
