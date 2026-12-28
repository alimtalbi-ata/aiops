-- Optional modeled datacenter extension. Apply only to disposable expanded LAB.
BEGIN;
INSERT INTO aiops.twin_nodes(node_id,type,name,site) VALUES
('NODE-CI-ENT-ESXI-PAR','esxi_host','Paris ESXi host','PAR'),
('NODE-CI-ENT-NOVA-LYO','nova_compute','Lyon OpenStack compute','LYO'),
('NODE-CI-ENT-NEUTRON-LYO','virtual_network','Lyon OpenStack network','LYO'),
('NODE-CI-ENT-SAN-PAR','san_path','Paris SAN path','PAR'),
('NODE-CI-ENT-NAS-LYO','nas_share','Lyon NAS share','LYO'),
('NODE-CI-ENT-OBJPOOL-LYO','object_pool','Lyon object pool','LYO'),
('NODE-CI-ENT-SITEPOWER-PAR','site_power','Paris site supply','PAR'),
('NODE-CI-ENT-UPS-PAR','ups','Paris rack UPS','PAR'),
('NODE-CI-ENT-PDU-PAR','pdu','Paris rack PDU','PAR'),
('NODE-CI-ENT-PSU-PAR','power_supply','Paris ESXi power supply pair','PAR'),
('NODE-CI-ENT-COOLING-PAR','cooling','Paris rack cooling','PAR')
ON CONFLICT (node_id) DO NOTHING;
INSERT INTO aiops.twin_edges(edge_id,source_id,target_id,relation_type,confidence) VALUES
('EDGE-CI-DC-01','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-ESXI-PAR','contains',1),
('EDGE-CI-DC-02','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-ESXI-PAR','requires',1),
('EDGE-CI-DC-03','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-NOVA-LYO','contains',1),
('EDGE-CI-DC-04','NODE-CI-ENT-APP-HR','NODE-CI-ENT-NOVA-LYO','requires',1),
('EDGE-CI-DC-05','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-NEUTRON-LYO','contains',1),
('EDGE-CI-DC-06','NODE-CI-ENT-APP-HR','NODE-CI-ENT-NEUTRON-LYO','requires',1),
('EDGE-CI-DC-07','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-SAN-PAR','contains',1),
('EDGE-CI-DC-08','NODE-CI-ENT-APP-PAY','NODE-CI-ENT-SAN-PAR','requires',1),
('EDGE-CI-DC-09','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-NAS-LYO','contains',1),
('EDGE-CI-DC-10','NODE-CI-ENT-APP-HR','NODE-CI-ENT-NAS-LYO','requires',1),
('EDGE-CI-DC-11','NODE-CI-ENT-INFRA-LYO','NODE-CI-ENT-OBJPOOL-LYO','contains',1),
('EDGE-CI-DC-12','NODE-CI-ENT-APP-HR','NODE-CI-ENT-OBJPOOL-LYO','requires',1),
('EDGE-CI-DC-13','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-SITEPOWER-PAR','contains',1),
('EDGE-CI-DC-14','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-UPS-PAR','contains',1),
('EDGE-CI-DC-15','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-PDU-PAR','contains',1),
('EDGE-CI-DC-16','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-PSU-PAR','contains',1),
('EDGE-CI-DC-17','NODE-CI-ENT-INFRA-PAR','NODE-CI-ENT-COOLING-PAR','contains',1),
('EDGE-CI-DC-18','NODE-CI-ENT-UPS-PAR','NODE-CI-ENT-SITEPOWER-PAR','requires',1),
('EDGE-CI-DC-19','NODE-CI-ENT-PDU-PAR','NODE-CI-ENT-UPS-PAR','requires',1),
('EDGE-CI-DC-20','NODE-CI-ENT-PSU-PAR','NODE-CI-ENT-PDU-PAR','requires',1),
('EDGE-CI-DC-21','NODE-CI-ENT-ESXI-PAR','NODE-CI-ENT-PSU-PAR','requires',1),
('EDGE-CI-DC-22','NODE-CI-ENT-ESXI-PAR','NODE-CI-ENT-COOLING-PAR','requires',1)
ON CONFLICT (edge_id) DO NOTHING;
COMMIT;
