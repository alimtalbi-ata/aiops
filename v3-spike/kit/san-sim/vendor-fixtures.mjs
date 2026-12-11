// Narrow, vendor-shaped samples for parser tests. No vendor API or credential forwarding.
const LAB_UUID = '00000000-0000-4000-8000-000000000001';
const operations = Object.freeze({
  ontap: 'GET /api/storage/volumes',
  powerstore: 'GET /api/rest/volume?select=id,name,size',
  powermax: 'GET /univmax/restapi/{version}/sloprovisioning/symmetrix/{array}/srp/{pool}',
  flasharray: 'GET /api/2.60/arrays/space',
});
const VOL = 'volume-lab-01';
const GB = 1_000_000_000; // decimal conversion for this synthetic sample

export function vendorFixture(normalized, resource) {
  const { profile, data, ...envelope } = normalized;
  const cap = data.capacity;
  let operation = operations[profile];
  let payload;
  if (resource === 'vendorreplication' && profile === 'ontap') {
    operation = 'GET /api/snapmirror/relationships';
    const r = data.replication;
    payload = { records: [{ uuid: LAB_UUID, healthy: r.volume_link_up && r.volume_state === 'SYNCED',
                           lag_time: 'PT' + r.volume_lag_seconds + 'S',
                           source: { path: 'svm-lab:' + VOL },
                           destination: { path: 'svm-dr-lab:' + VOL } }], num_records: 1 };
  } else if (resource === 'vendorcapacity') {
    switch (profile) {
      case 'ontap':
        payload = { records: [{ uuid: LAB_UUID, name: VOL, space: { size: cap.usable_bytes,
                                  available: cap.free_bytes, used: cap.used_bytes } }], num_records: 1 };
        break;
      case 'powerstore':
        // Provisioned volume size is not physical capacity or occupancy.
        payload = [{ id: LAB_UUID, name: VOL, size: cap.usable_bytes }];
        break;
      case 'powermax':
        payload = { srpId: 'SRP_LAB', total_usable_cap_gb: cap.usable_bytes / GB,
                    total_used_cap_gb: cap.used_bytes / GB };
        break;
      case 'flasharray':
        payload = { items: [{ name: 'flasharray-lab-01', capacity: cap.usable_bytes,
                              space: { total_physical: cap.used_bytes } }], total_item_count: 1 };
        break;
    }
  }
  if (!payload || !operation) throw Error('unsupported vendor sample');
  return { ...envelope, profile, resource, reference_operation: operation,
           fixture: 'synthetic-parser-sample/v1', vendor_api_compatible: false, data: payload };
}
