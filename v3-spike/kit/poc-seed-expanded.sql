-- Optional expanded fictional CMDB; load only into disposable LAB.
BEGIN;
INSERT INTO aiops.twin_nodes(node_id,type,name,site) VALUES
('NODE-CI-ENT-K8S-PAR','container_platform','Paris Kubernetes cluster','PAR'),
('NODE-CI-ENT-POD-PAY','container','Payments workload','PAR'),
('NODE-CI-ENT-REGISTRY-PAR','registry','OCI registry','PAR'),
('NODE-CI-ENT-DNS-PAR','dns','Enterprise resolver','PAR'),
('NODE-CI-ENT-LB-PAR','load_balancer','Paris application ingress','PAR'),
('NODE-CI-ENT-FW-PAR','firewall','Paris perimeter firewall','PAR'),
('NODE-CI-ENT-TLS-PAY','certificate','Payments TLS certificate','PAR'),
('NODE-CI-ENT-CACHE-PAY','cache','Payments Redis cache','PAR'),
('NODE-CI-ENT-QUEUE-CRM','message_broker','CRM event broker','PAR'),
('NODE-CI-ENT-BACKUP-LYO','backup','Lyon backup service','LYO'),
('NODE-CI-ENT-OBJECT-LYO','object_storage','Lyon object storage','LYO'),
('NODE-CI-ENT-VPN-LYO','vpn','Lyon remote access gateway','LYO')
ON CONFLICT (node_id) DO NOTHING;
INSERT INTO aiops.twin_edges(edge_id,source_id,target_id,relation_type,confidence) VALUES
('EDGE-CI-V2-01','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-K8S-PAR','contains',1),
('EDGE-CI-V2-02','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-POD-PAY','contains',1),
('EDGE-CI-V2-03','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-REGISTRY-PAR','contains',1),
('EDGE-CI-V2-04','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-DNS-PAR','contains',1),
('EDGE-CI-V2-05','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-LB-PAR','contains',1),
('EDGE-CI-V2-06','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-FW-PAR','contains',1),
('EDGE-CI-V2-07','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-TLS-PAY','contains',1),
('EDGE-CI-V2-08','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-CACHE-PAY','contains',1),
('EDGE-CI-V2-09','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-QUEUE-CRM','contains',1),
('EDGE-CI-V2-10','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-BACKUP-LYO','contains',1),
('EDGE-CI-V2-11','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-OBJECT-LYO','contains',1),
('EDGE-CI-V2-12','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-VPN-LYO','contains',1),
('EDGE-CI-V2-13','NODE-CI-ENT-POD-PAY','NODE-CI-ENT-K8S-PAR','requires',1),
('EDGE-CI-V2-14','NODE-CI-ENT-POD-PAY','NODE-CI-ENT-REGISTRY-PAR','requires',1),
('EDGE-CI-V2-15','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-POD-PAY','requires',1),
('EDGE-CI-V2-16','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-LB-PAR','requires',1),
('EDGE-CI-V2-17','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-TLS-PAY','requires',1),
('EDGE-CI-V2-18','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-CACHE-PAY','requires',1),
('EDGE-CI-V2-19','NODE-CI-ENT-LB-PAR','NODE-CI-ENT-DNS-PAR','requires',1),
('EDGE-CI-V2-20','NODE-CI-ENT-LB-PAR','NODE-CI-ENT-FW-PAR','requires',1),
('EDGE-CI-V2-21','NODE-CI-ENT-FW-PAR','NODE-CI-ENT-NET-PAR','requires',1),
('EDGE-CI-V2-22','NODE-CI-ENT-APP-CRM','NODE-CI-ENT-QUEUE-CRM','requires',1),
('EDGE-CI-V2-23','NODE-CI-ENT-QUEUE-CRM','NODE-CI-ENT-LINUX-PAR','requires',1),
('EDGE-CI-V2-24','NODE-CI-ENT-APP-HR','NODE-CI-ENT-VPN-LYO','requires',1),
('EDGE-CI-V2-25','NODE-CI-ENT-VPN-LYO','NODE-CI-ENT-NET-LYO','requires',1),
('EDGE-CI-V2-26','NODE-CI-ENT-BACKUP-LYO','NODE-CI-ENT-OBJECT-LYO','requires',1),
('EDGE-CI-V2-27','NODE-CI-ENT-OBJECT-LYO','NODE-CI-ENT-STORAGE-LYO','requires',1)
ON CONFLICT (edge_id) DO NOTHING;
COMMIT;
