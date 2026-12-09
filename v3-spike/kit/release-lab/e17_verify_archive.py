"""Offline E17 evidence cross-check; never execute a workflow or unpack a ZIP."""
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import sys
import zipfile
import zlib
from datetime import datetime
from named_e17_native_readback import pins, validate_sql

BASE = {'e17-context-report.json', 'target-bom/image-bom.json', 'bom/image-bom.json',
        'named-profile/named-profile.json', 'named-base-ready.json', 'named-episode-proof.json',
        'named-denial-proof.json', 'named-submission-proof.json', 'named-verification.json',
        'named-installed-result.json'}
NATIVE = {'named-postgres-native.json', 'named-temporal-native.json'}
PNG = {'gamma-context-1920x1080.png': [1920,1080], 'gamma-verify-1920x1080.png': [1920,1080],
       'gamma-verify-1440x900.png': [1440,900], 'temporal-history-1920x1080.png': [1920,1080]}
OPTIONAL = NATIVE | set(PNG) | {'named-demo-images.json', 'named-console-capture.json', 'named-failure-diagnostic.json', 'named-core-reconciliation.json', 'named-glpi-draft.json', 'named-glpi-native-attempt.json', 'named-glpi-native-ticket.json', 'named-glpi-capture.json', 'glpi-e17-ticket-1920x1080.png'}
OBSERVABILITY = {'named-observability-render.json','named-observability-baseline.json','named-prometheus-native.json','grafana-retained-capture.json',
                 'grafana-retained-1920x1080.png','named-observability-result.json'}
OPTIONAL |= OBSERVABILITY
N8N_HANDOFF = {'named-n8n-handoff-attempt.json','named-n8n-handoff.json','named-n8n-handoff-failure.json','named-n8n-capture.json','named-n8n-capture-failure.json','n8n-e17-workflow-1920x1080.png'}
OPTIONAL |= N8N_HANDOFF
MEASURED = {'named-e17-measured-assets.json','named-e17-measured-prometheus.json',
            'named-e17-measured-grafana.json','grafana-e17-measured-1920x1080.png'}
OPTIONAL |= MEASURED
PROMETHEUS_CAPTURE = {'named-e17-prometheus-capture.json','prometheus-e17-targets-1920x1080.png'}
OPTIONAL |= PROMETHEUS_CAPTURE
POSTGRES_CONSOLE = {'named-postgres-console.json','postgres-e17-runs.csv'}
OPTIONAL |= POSTGRES_CONSOLE
ROLES = set('postgres core twin evidence policy temporal-postgres temporal worker gamma'.split())

def require(ok, label):
    if not ok:
        raise ValueError(label)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def digest(value):
    return sha(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())

def unique(pairs):
    out = {}
    for key, value in pairs:
        require(key not in out, 'duplicate JSON key')
        out[key] = value
    return out

def verify_png_chunks(png):
    # Validate the actual PNG chunk stream, not just its header.
    offset = 8
    chunks = []
    while offset < len(png):
        require(offset + 12 <= len(png), 'truncated PNG chunk')
        size = struct.unpack_from('>I', png, offset)[0]
        end = offset + 12 + size
        require(end <= len(png), 'truncated PNG payload')
        tag = png[offset+4:offset+8]
        require(re.fullmatch(rb'[A-Za-z]{4}', tag) is not None
                and zlib.crc32(png[offset+4:end-4]) & 0xffffffff == struct.unpack_from('>I', png, end-4)[0],
                'PNG chunk CRC mismatch')
        chunks.append(tag)
        if tag == b'IEND':
            require(size == 0 and end == len(png), 'PNG trailing bytes')
        offset = end
    require(chunks[0] == b'IHDR' and chunks.count(b'IHDR') == 1
            and b'IDAT' in chunks and chunks[-1] == b'IEND'
            and chunks.count(b'IEND') == 1, 'incomplete PNG stream')


def verify_capture_receipts(blobs, receipt, source, rid, other, action_sha, temporal):
    """Check all retained PNGs, including partial captures on an overall FAIL.

    This proves archive consistency, not screenshot provenance by itself.
    The CI browser remains the source of the capture.
    """
    names = set(blobs) & set(PNG)
    if receipt is None:
        require(not names, 'unreceipted PNG')
        return 'NOT_PRESENT', 0
    require(receipt.get('source_sha') == source and receipt.get('run_id') == rid
            and receipt.get('production_authorized') is False, 'capture identity mismatch')
    status = receipt.get('result')
    require(status in ('PASS', 'FAIL'), 'capture verdict')
    captures = receipt.get('captures', [])
    require(type(captures) is list and all(type(i) is dict and i.get('file') in PNG for i in captures)
            and len(captures) == len(names) and {i['file'] for i in captures} == names,
            'PNG inventory differs from capture receipt')
    if status == 'PASS':
        require(names == set(PNG), 'incomplete successful capture')
    if names:
        require(temporal is not None and receipt.get('comparison_run_id') == other
                and receipt.get('temporal_run_id') == temporal['temporal_run_id']
                and receipt.get('action_receipt_sha256') == action_sha
                and receipt.get('temporal_event_projection_sha256') == temporal['event_projection_sha256']
                and type(receipt.get('same_origin_write_attempts')) is int
                and receipt['same_origin_write_attempts'] == 0, 'capture dossier mismatch')
    for item in captures:
        name = item['file']
        png = blobs[name]
        require(len(png) > 24 and png[:16] == b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                and list(struct.unpack('>II', png[16:24])) == item['viewport'] == PNG[name]
                and item['run_id'] == rid and item['source_sha'] == source
                and sha(png) == item['sha256'], 'PNG binding mismatch')
        verify_png_chunks(png)
    return ('CROSSCHECK_PASS' if status == 'PASS' else 'FAIL'), len(captures)


def verify_native_history(temporal):
    """Check the semantic terminal event sequence and nanosecond order offline."""
    require(temporal.get('classification') == 'V3_E17_TEMPORAL_NATIVE_READBACK'
            and temporal.get('workflow_type') == 'E17ProductRecoveryWorkflow'
            and temporal.get('activity_type') == 'v3_e17_reset_lab_http_delay'
            and temporal.get('raw_payload_exported') is False
            and re.fullmatch(r'[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}', temporal['temporal_run_id'])
            and type(temporal['activity_attempt']) is int
            and temporal['activity_attempt'] == 1, 'native workflow type mismatch')
    events = temporal['events']
    require(type(events) is list and 5 <= len(events) <= 64
            and all(type(e) is dict and set(e) == {'event_id','event_type','event_time_utc'} for e in events),
            'native event inventory')
    kinds = [e['event_type'] for e in events]
    needed = ['EVENT_TYPE_WORKFLOW_EXECUTION_STARTED','EVENT_TYPE_ACTIVITY_TASK_SCHEDULED',
              'EVENT_TYPE_ACTIVITY_TASK_STARTED','EVENT_TYPE_ACTIVITY_TASK_COMPLETED',
              'EVENT_TYPE_WORKFLOW_EXECUTION_COMPLETED']
    permitted = set(needed) | {'EVENT_TYPE_WORKFLOW_TASK_SCHEDULED',
                               'EVENT_TYPE_WORKFLOW_TASK_STARTED','EVENT_TYPE_WORKFLOW_TASK_COMPLETED'}
    require(all(k in permitted for k in kinds) and all(kinds.count(k) == 1 for k in needed)
            and kinds[0] == needed[0] and kinds[-1] == needed[-1]
            and [kinds.index(k) for k in needed] == sorted(kinds.index(k) for k in needed),
            'native terminal event sequence mismatch')
    times = []
    for e in events:
        m = re.fullmatch(r'(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2})(?:\.(\d{1,9}))?Z', e['event_time_utc'])
        require(m is not None, 'invalid native event timestamp')
        times.append((datetime.fromisoformat(m[1]), int((m[2] or '').ljust(9, '0'))))
    require(times == sorted(times), 'native event time order mismatch')


def audit(path, expected_sha, source):
    require(re.fullmatch(r'[a-f0-9]{64}', expected_sha) and re.fullmatch(r'[a-f0-9]{40}', source), 'invalid pins')
    require(path.is_file() and not path.is_symlink() and 0 < path.stat().st_size <= 32*1024*1024, 'archive bound')
    raw = path.read_bytes()
    require(sha(raw) == expected_sha, 'archive digest mismatch')
    with zipfile.ZipFile(path) as z:
        infos = z.infolist()
        names = {i.filename for i in infos}
        require(len(names) == len(infos) and BASE <= names <= BASE|OPTIONAL, 'archive inventory')
        require(sum(i.file_size for i in infos) <= 32*1024*1024 and all(
            not i.is_dir() and not stat.S_ISLNK(i.external_attr >> 16) and i.file_size <= 4*1024*1024 for i in infos), 'archive member bound')
        require(z.testzip() is None, 'archive CRC')
        b = {name: z.read(name) for name in names}
    def get(name):
        value = json.loads(b[name], object_pairs_hook=unique)
        require(type(value) is dict and value.get('production_authorized') is False, 'invalid LAB receipt')
        return value
    base, target, context, profile, ready = map(get, ('bom/image-bom.json','target-bom/image-bom.json','e17-context-report.json','named-profile/named-profile.json','named-base-ready.json'))
    result, episode, denial, submission, report = map(get, ('named-installed-result.json','named-episode-proof.json','named-denial-proof.json','named-submission-proof.json','named-verification.json'))
    require(all(x['source_sha'] == source for x in (base,target,profile,ready,result)), 'source mismatch')
    require(set(base['images']) == ROLES and set(target['images']) == {'e17-target'} and set(ready['services']) == ROLES and ready['migrations'] == 2, 'runtime inventory')
    require(profile['target_bom_sha256'] == 'sha256:'+sha(b['target-bom/image-bom.json']) and profile['target_context_sha256'] == 'sha256:'+sha(b['e17-context-report.json']) and profile['published_host_ports'] == 0, 'profile digest or port mismatch')
    require(profile['target'] == result['target'] == target['images']['e17-target']['reference'] and profile['worker_base'] == context['worker_base'] == base['images']['worker']['reference'], 'image binding mismatch')
    projection = report['verification']; worker = projection['worker']; verify = projection['verification']; action = worker['action_receipt']; binding = action['binding']; approval = submission['approval']
    rid, other = episode['run_id'], verify['comparison_run_id']
    require(rid != other and all(re.fullmatch(r'RUN-[A-F0-9]{16}', v) for v in (rid,other)) and rid == result['run_id'] == denial['run_id'] == submission['run_id'] == report['run_id'] == worker['run_id'] == verify['original_run_id'] == binding['run_id'] == binding['workflow_id'] == approval['run_id'], 'run mismatch')
    require(episode['incident_id'] == binding['incident_id'] and episode['lab_action'] == binding['lab_action'] and episode['context_sha256'] == binding['context_sha256'] and all(approval[k] == binding[k] for k in ('receipt_id','receipt_sha256')), 'approval binding mismatch')
    require(denial['anonymous_refused'] is True and denial['without_grant_refused'] is True and submission['identity'] is True and submission['explicit_refusal'] is True and approval['decision'] == 'SIMULATE_ONLY' and submission['submission']['state'] == 'SUBMITTED' and submission['submission']['automatic_retry'] is False, 'authorization evidence mismatch')
    require(all(x.get('production_authorized') is False and x.get('operational_decision') == 'DENY' for x in (projection,worker,verify,action,approval,submission['submission'])), 'authority mismatch')
    require(result['result'] == 'PASS' and result['verification'] == verify['status'] == 'RECOVERED' and action['status'] == 'SIMULATED' and action['executed_on_host'] is False and verify['causality_established'] is False and worker['activities_completed'] == 1 and worker['history_events'] == report['history_events'] and 5 <= report['history_events'] <= 64 and worker['action_receipt_sha256'] == verify['action_receipt_sha256'] == digest(action) and action['receipt_id'] == verify['action_receipt_id'], 'recovery mismatch')
    refs = {rid: verify['original_evidence'], other: verify['comparison_evidence']}
    allrefs = [r for rows in refs.values() for r in rows]
    require(all(1 <= len(rows) <= 20 for rows in refs.values()) and len({r['evidence_id'] for r in allrefs}) == len(allrefs) and all(re.fullmatch(r'EVD-[A-F0-9]{16}', r['evidence_id']) and re.fullmatch(r'[a-f0-9]{64}', r['payload_hash']) for r in allrefs), 'Evidence binding mismatch')
    native = 'NOT_PRESENT'; capture = 'NOT_PRESENT'
    if NATIVE <= names:
        pg, temporal = map(get, sorted(NATIVE))
        require(pg['source_sha'] == temporal['source_sha'] == source and pg['run_id'] == temporal['workflow_id'] == rid and pg['comparison_run_id'] == other and pg['snapshot_sha256'] == digest(pg['snapshot']), 'native identity mismatch')
        require(sorted(pg['snapshot']['evidence'], key=lambda x:(x['run_id'],x['evidence_id'])) == sorted([{'run_id':k,**r} for k,rows in refs.items() for r in rows], key=lambda x:(x['run_id'],x['evidence_id'])), 'native Evidence mismatch')
        require(temporal['action_receipt_sha256'] == digest(action) and temporal['history_events'] == report['history_events'] == len(temporal['events']) and temporal['activity_attempt'] == 1 and temporal['event_projection_sha256'] == digest(temporal['events']) and [e['event_id'] for e in temporal['events']] == list(range(1,report['history_events']+1)), 'native history mismatch')
        require(pg.get('classification') == 'V3_E17_POSTGRES_NATIVE_READBACK', 'native SQL classification')
        validate_sql(pg['snapshot'], pins(episode, report))
        verify_native_history(temporal)
        native = 'CROSSCHECK_PASS'
    elif names & NATIVE:
        native = 'INCOMPLETE'
    reconciliation = 'NOT_PRESENT'
    if 'named-core-reconciliation.json' in names:
        rec=get('named-core-reconciliation.json')
        q=rec['receipt']; s=rec['native']
        require(native=='CROSSCHECK_PASS' and rec['source_sha']==source and rec['run_id']==q['run_id']==rid
                and rec.get('classification')=='V3_E17_CORE_NATIVE_RECONCILIATION_READBACK'
                and q.get('classification')=='V3_E17_CORE_RECONCILIATION_RECORDED'
                and q['incident_id']==episode['incident_id'] and q['tenant']==episode['tenant_id']
                and q['evidence']=={k:sorted(v,key=lambda x:x['evidence_id']) for k,v in refs.items()}
                and q['component_verdict']=='RECOVERED' and q['expected_version']==1
                and q['reconciliation_only'] is True and q['core_business_stages_qualified'] is False
                and q['causality_established'] is False and re.fullmatch(r'[a-f0-9]{64}',q['reservation_sha256'])
                and q['comparison_run_id']==other and q['status']=='RESOLVED' and q['final_version']==4
                and q['temporal_run_id']==temporal['temporal_run_id'] and q['temporal_history_sha256']==temporal['event_projection_sha256']
                and q['action_receipt_sha256']==digest(action) and q['verify_sha256']==digest(verify)
                and q['hitl_receipt_sha256']==binding['receipt_sha256'] and q['production_authorized'] is False
                and q['action_authorized'] is False and q['learn_eligible'] is False and q['idempotent'] is False
                and {r['run_id']:(r['status'],r['version']) for r in pg['snapshot']['runs']}=={rid:('RESOLVED',4),other:('CREATED',1)}
                and s=={'events':[{k:v for k,v in q.items() if k!='idempotent'}],'stage':'PASS','learn':'PENDING','commands':2}
                and rec['native_sha256']==digest(s),'native reconciliation mismatch')
        reconciliation='CROSSCHECK_PASS'
    glpi_draft='NOT_PRESENT'
    if 'named-glpi-draft.json' in names:
        from named_e17_glpi_projection import project
        require(reconciliation=='CROSSCHECK_PASS', 'GLPI draft requires verified reconciliation')
        draft=get('named-glpi-draft.json')
        require(draft==project(rec,report,source), 'GLPI draft differs from canonical readback')
        glpi_draft='CROSSCHECK_PASS_DRAFT_ONLY'
    glpi_native='NOT_PRESENT'
    if 'named-glpi-native-attempt.json' in names:
        require(glpi_draft=='CROSSCHECK_PASS_DRAFT_ONLY','GLPI attempt requires canonical draft')
        attempt=get('named-glpi-native-attempt.json')
        require(attempt=={'classification':'V3_E17_GLPI_NATIVE_ATTEMPT','source_sha':source,
                'run_id':rid,'draft_sha256':draft['draft_sha256'],'state':'UNKNOWN',
                'automatic_retry':False,'production_authorized':False},'GLPI attempt fence mismatch')
        glpi_native='OUTCOME_UNVERIFIED_NO_REPLAY'
    if 'named-glpi-native-ticket.json' in names:
        require(glpi_native=='OUTCOME_UNVERIFIED_NO_REPLAY','missing GLPI attempt fence')
        ticket=get('named-glpi-native-ticket.json')
        require(ticket['classification']=='V3_E17_GLPI_NATIVE_TICKET_READBACK' and ticket['result']=='PASS'
                and ticket['source_sha']==source and ticket['run_id']==rid and ticket['incident_id']==draft['incident_id']
                and ticket['draft_sha256']==draft['draft_sha256'] and ticket['core_readback_sha256']==draft['core_readback_sha256']
                and type(ticket['ticket_id']) is int and ticket['ticket_id']>0
                and ticket['ticket_status']==1 and ticket['entity_id']==0 and ticket['followup_count']==0
                and ticket['verified_fields_sha256']==digest({**draft['draft'],'entities_id':0,'status':1})
                and re.fullmatch(r'[a-f0-9]{64}',ticket['native_ticket_sha256'])
                and re.fullmatch(r'glpi/glpi@sha256:[a-f0-9]{64}',ticket['glpi_image'])
                and re.fullmatch(r'mariadb@sha256:[a-f0-9]{64}',ticket['glpi_db_image'])
                and ticket['native_rest_created'] is True and ticket['native_rest_readback'] is True
                and ticket['entity_mapping_qualified'] is False and ticket['action_authorized'] is False
                and ticket['automatic_retry'] is False and ticket['production_authorized'] is False,'native GLPI receipt mismatch')
        glpi_native='RECEIPT_CROSSCHECK_PASS'
    glpi_capture='NOT_PRESENT'
    if 'named-glpi-capture.json' in names:
        require(glpi_native=='RECEIPT_CROSSCHECK_PASS','GLPI capture requires native receipt')
        gc=get('named-glpi-capture.json')
        require(gc['classification']=='V3_E17_GLPI_NATIVE_CAPTURE' and gc['source_sha']==source
                and gc['run_id']==rid and gc['incident_id']==ticket['incident_id']
                and gc['ticket_id']==ticket['ticket_id'] and gc['result'] in ('PASS','FAIL'),'foreign GLPI capture')
        glpi_capture=gc['result']
        if gc['result']=='PASS':
            name='glpi-e17-ticket-1920x1080.png'
            png=b[name]
            require(gc['capture']==name and gc['native_ticket_sha256']==ticket['native_ticket_sha256']
                    and gc['draft_sha256']==ticket['draft_sha256'] and gc['ticket_readback_unchanged'] is True
                    and gc['browser_image_id']==get('named-demo-images.json')['browser_id']
                    and re.fullmatch(r'sha256:[a-f0-9]{64}',gc['glpi_image_id'])
                    and type(gc['blocked_requests']) is int and gc['blocked_requests']>=0
                    and gc['sha256']==sha(png) and gc['width']==1920 and gc['height']==1080
                    and png[:16]==b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR'
                    and struct.unpack('>II',png[16:24])==(1920,1080),'GLPI PNG mismatch')
            verify_png_chunks(png)
            glpi_capture='CROSSCHECK_PASS'
    require(('glpi-e17-ticket-1920x1080.png' in names)==(glpi_capture=='CROSSCHECK_PASS'),'unreceipted GLPI PNG')
    observability='NOT_PRESENT'
    if names & OBSERVABILITY:
        require(reconciliation=='CROSSCHECK_PASS','observability requires native reconciliation')
        require('named-observability-render.json' in names,'missing observability render')
        render=get('named-observability-render.json')
        jobs={'v3-core':'core:810','v3-twin':'twin:811','v3-evidence':'evidence:812',
              'v3-policy':'policy:813','v3-worker':'worker:815'}
        require(render['classification']=='V3_E17_OBSERVABILITY_COMPANION_RENDERED'
                and render['source_sha']==source and render['network']=='v3-e17-named-installed-ci_backend'
                and render['scrape_targets']==jobs and render['published_host_ports']==0
                and render['runtime_qualified'] is False
                and re.fullmatch(r'[a-f0-9]{64}',render['compose_sha256']),'observability topology mismatch')
        observability='RENDER_ONLY'
        baseline=None
        if 'named-observability-baseline.json' in names:
            baseline=get('named-observability-baseline.json')
            require(baseline['classification']=='V3_E17_OBSERVABILITY_BASELINE'
                    and baseline['source_sha']==source and baseline['targets']==sorted(jobs)
                    and type(baseline['observed_at']) is int and baseline['observed_at']>0
                    and set(baseline['metrics'])=={'aiops_runs_total','aiops_twin_nodes','aiops_evidence_total'}
                    and all(type(v) is int and v>=0 for v in baseline['metrics'].values())
                    and baseline['production_authorized'] is False,'baseline receipt mismatch')
            observability='BASELINE_RECEIPT_CROSSCHECK_PASS'
        if 'named-prometheus-native.json' in names:
            prom=get('named-prometheus-native.json')
            require(prom['classification']=='V3_E17_NATIVE_PROMETHEUS_READBACK' and prom['result']=='PASS'
                    and prom['source_sha']==source and prom['run_id']==rid and prom['incident_id']==episode['incident_id']
                    and prom['targets']==sorted(jobs) and prom['aggregate_only'] is True
                    and set(prom['metrics'])=={'aiops_runs_total','aiops_twin_nodes','aiops_evidence_total'}
                    and all(type(v) is int and v>=0 for v in prom['metrics'].values())
                    and prom['metrics']['aiops_runs_total']>=len(pg['snapshot']['runs'])
                    and prom['metrics']['aiops_evidence_total']>=len(pg['snapshot']['evidence']),
                    'Prometheus aggregate receipt mismatch')
            images=prom['images']; browser_id=get('named-demo-images.json')['browser_id']
            require(set(images)=={'prometheus','grafana','enterprise-browser'}
                    and images['enterprise-browser']=={'reference':browser_id,'engine_image_id':browser_id}
                    and re.fullmatch(r'sha256:[a-f0-9]{64}',browser_id),'observability browser mismatch')
            for role,repository in (('prometheus','prom/prometheus'),('grafana','grafana/grafana')):
                require(re.fullmatch(r'(?:docker[.]io/)?'+repository+r'@sha256:[a-f0-9]{64}',images[role]['reference'])
                        and re.fullmatch(r'sha256:[a-f0-9]{64}',images[role]['engine_image_id']),
                        'observability image mismatch')
            observability='PROMETHEUS_RECEIPT_CROSSCHECK_PASS'
        if 'grafana-retained-capture.json' in names:
            require(observability=='PROMETHEUS_RECEIPT_CROSSCHECK_PASS','Grafana requires Prometheus receipt')
            g=get('grafana-retained-capture.json'); name='grafana-retained-1920x1080.png'
            png=b[name]
            require(g['result']=='PASS' and g['source_sha']==source and g['run_id']==rid
                    and g['dashboard_uid']=='aiops-v3-lab' and g['metrics']==prom['metrics']
                    and g['aggregate_only'] is True and g['browser_image_id']==browser_id
                    and g['grafana_image_id']==images['grafana']['engine_image_id']
                    and g['capture']==name and g['sha256']==sha(png)
                    and g['width']==1920 and g['height']==1080
                    and png[:16]==bytes.fromhex('89504e470d0a1a0a0000000d49484452')
                    and struct.unpack('>II',png[16:24])==(1920,1080),'Grafana PNG mismatch')
            verify_png_chunks(png)
            observability='GRAFANA_CAPTURE_CROSSCHECK_PASS'
        require(('grafana-retained-1920x1080.png' in names)==
                (observability=='GRAFANA_CAPTURE_CROSSCHECK_PASS'),'unreceipted Grafana PNG')
        if 'named-observability-result.json' in names:
            require(observability=='GRAFANA_CAPTURE_CROSSCHECK_PASS','incomplete observability proof')
            o=get('named-observability-result.json')
            require(o['classification']=='V3_E17_OBSERVABILITY_COMPANION' and o['result']=='PASS'
                    and o['source_sha']==source and o['run_id']==rid and o['incident_id']==episode['incident_id']
                    and o['metrics']==prom['metrics'] and o['grafana_capture_sha256']==g['sha256']
                    and o['aggregate_only'] is True and o['incident_latency_qualified'] is False,
                    'observability terminal receipt mismatch')
            observability='AGGREGATE_CROSSCHECK_PASS'
            if baseline is not None or o.get('history_required') is True:
                require(baseline is not None and o.get('history_required') is True
                        and o['baseline_at']==baseline['observed_at']==g['history_start']
                        and o['baseline_metrics']==baseline['metrics'],'history baseline binding')
                history=g['history']
                expected_refs={'7':['A'],'8':['A','B','C','D'],'9':['A','B','C','D'],'10':['A']}
                require(set(history)==set(expected_refs),'historical panels')
                for panel,refs in expected_refs.items():
                    checks=history[panel]
                    require([v['refId'] for v in checks]==refs
                            and all(type(v['series']) is int and v['series']>0
                                    and type(v['minimum_points']) is int and v['minimum_points']>=2
                                    for v in checks),'historical queries')
                observability='LIVE_HISTORY_RECEIPT_CROSSCHECK_PASS'
    n8n_handoff='NOT_PRESENT'
    if names & N8N_HANDOFF:
        from named_e17_n8n_handoff import prepare, WORKFLOW
        require(reconciliation=='CROSSCHECK_PASS','n8n requires native reconciliation')
        # Reconstruct the exact public dossier. Dummy token is never used,
        # exported, or submitted; only the pure terminal projection is compared.
        expected,_,_=prepare(rec,report,source,'0'*64)
        if 'named-n8n-handoff-attempt.json' in names:
            attempt=get('named-n8n-handoff-attempt.json')
            require(attempt=={'classification':'V3_E17_N8N_HANDOFF_ATTEMPT',
                    'source_sha':source,'run_id':rid,'handoff_sha256':expected['handoff_sha256'],
                    'state':'UNKNOWN','automatic_retry':False,'production_authorized':False},
                    'foreign n8n attempt')
            n8n_handoff='OUTCOME_UNVERIFIED_NO_REPLAY'
        if 'named-n8n-handoff-failure.json' in names:
            failure=get('named-n8n-handoff-failure.json')
            require(failure['classification']=='V3_E17_N8N_HANDOFF_FAILURE'
                    and failure['source_sha']==source and failure['run_id']==rid
                    and failure['phase'] in ('NETWORK','GATEWAY','UI_SETUP','IMPORT_CREDENTIALS','IMPORT_WORKFLOW','EXECUTE','READBACK')
                    and failure['automatic_retry'] is False,'foreign n8n failure')
            n8n_handoff='FAIL_NO_REPLAY'
        if 'named-n8n-handoff.json' in names:
            require(n8n_handoff=='OUTCOME_UNVERIFIED_NO_REPLAY','missing attempt or contradictory n8n outcome')
            n=get('named-n8n-handoff.json')
            require(n['classification']=='V3_E17_N8N_HANDOFF_RECEIPT_CROSSCHECK' and n['result']=='PASS'
                    and n['source_sha']==source and n['run_id']==rid and n['workflow_id']==WORKFLOW
                    and n['receipt']==expected and n['handoff_sha256']==expected['handoff_sha256']
                    and n['canonical_unchanged'] is True and n['automatic_retry'] is False
                    and n['native_cli_executions']==1 and n['gateway_reads']==1
                    and n['browser_qualified'] is False
                    and re.fullmatch(r'(?:docker[.]io/)?n8nio/n8n@sha256:[a-f0-9]{64}',n['n8n_image'])
                    and re.fullmatch(r'sha256:[a-f0-9]{64}',n['n8n_image_id'])
                    and n['gateway_image_id']==get('named-demo-images.json')['browser_id'],
                    'n8n native receipt mismatch')
            totals=n['sql_totals_before']
            require(totals==n['sql_totals_after']
                    and set(totals)=={'runs','incidents','evidence','commands','events','executions'}
                    and all(type(v) is int and v>=0 for v in totals.values())
                    and totals['runs']>=len(pg['snapshot']['runs'])
                    and totals['evidence']>=len(pg['snapshot']['evidence'])
                    and n['sql_before_sha256']==n['sql_after_sha256']==digest({'owned':pg['snapshot'],'totals':totals}),
                    'n8n canonical SQL changed or foreign snapshot')
            n8n_handoff='READ_ONLY_RECEIPT_CROSSCHECK_PASS'
        if 'named-n8n-capture-failure.json' in names:
            f=get('named-n8n-capture-failure.json')
            require(n8n_handoff=='READ_ONLY_RECEIPT_CROSSCHECK_PASS' and f['source_sha']==source
                    and f['run_id']==rid and f['phase']=='UI_CAPTURE' and f['automatic_retry'] is False
                    and 'named-n8n-capture.json' not in names,'foreign canvas failure')
        if 'named-n8n-capture.json' in names:
            require(n8n_handoff=='READ_ONLY_RECEIPT_CROSSCHECK_PASS','canvas requires native receipt')
            z=get('named-n8n-capture.json');name='n8n-e17-workflow-1920x1080.png';png=b[name]
            require(z['classification']=='V3_E17_N8N_NATIVE_CANVAS' and z['result']=='PASS'
                    and z['source_sha']==source and z['run_id']==rid and z['workflow_id']==WORKFLOW
                    and z['handoff_sha256']==expected['handoff_sha256'] and z['n8n_image_id']==n['n8n_image_id']
                    and z['browser_image_id']==n['gateway_image_id'] and z['canvas_only'] is True
                    and z['execution_result_visible'] is False and z['additional_execution'] is False
                    and z['gateway_reads_unchanged'] is True and z['canonical_unchanged'] is True
                    and z['capture']==name and z['sha256']==sha(png) and z['width']==1920 and z['height']==1080
                    and png[:16]==bytes.fromhex('89504e470d0a1a0a0000000d49484452')
                    and struct.unpack('>II',png[16:24])==(1920,1080),'native n8n canvas mismatch')
            verify_png_chunks(png)
            n8n_handoff='NATIVE_CANVAS_CROSSCHECK_PASS'
        require(('n8n-e17-workflow-1920x1080.png' in names)==(n8n_handoff=='NATIVE_CANVAS_CROSSCHECK_PASS'),'unreceipted n8n PNG')
    measured='NOT_PRESENT'
    if names & MEASURED:
        from named_e17_measured_dashboard import prepare as prepare_measured
        from named_e17_measured_assets import UID, JOB, TARGET
        require(observability=='LIVE_HISTORY_RECEIPT_CROSSCHECK_PASS'
                and 'named-e17-measured-assets.json' in names,'measured snapshot needs historical receipt')
        expected_measurement,metric_text,panel=prepare_measured(rec,report,source)
        panel["gridPos"]={"x":0,"y":0,"w":24,"h":12}
        dashboard={"uid":UID,"title":"E17 measured HTTP latency - "+rid,"schemaVersion":39,
                   "version":1,"editable":False,"tags":["AIOPS V3 LAB","verified snapshot"],
                   "time":{"from":"now-5m","to":"now"},"refresh":"","timezone":"utc","panels":[panel]}
        a=get('named-e17-measured-assets.json')
        require(a['classification']=='V3_E17_MEASURED_ASSETS_STAGED' and a['source_sha']==source
                and a['run_id']==rid and a['measurement']==expected_measurement and a['dashboard_uid']==UID
                and a['metrics_sha256']==sha(metric_text.encode('ascii'))
                and a['dashboard_sha256']==digest(dashboard) and a['collector_activated'] is True
                and a['discovery_sha256']==digest([{'targets':[TARGET],'labels':{'snapshot_scope':'terminal_lab'}}]),
                'measured asset binding')
        measured='ACTIVATED_ASSETS_CROSSCHECK_PASS'
        if 'named-e17-measured-prometheus.json' in names:
            m=get('named-e17-measured-prometheus.json')
            require(m['classification']=='V3_E17_MEASURED_NATIVE_PROMETHEUS' and m['result']=='PASS'
                    and m['source_sha']==source and m['run_id']==rid
                    and m['median_ms']==expected_measurement['median_ms']
                    and m['targets']==sorted([*jobs,JOB]) and m['metrics_sha256']==a['metrics_sha256']
                    and m['snapshot_only'] is True and m['historical_samples'] is False,
                    'measured Prometheus receipt')
            measured='PROMETHEUS_SNAPSHOT_CROSSCHECK_PASS'
        if 'named-e17-measured-grafana.json' in names:
            require(measured=='PROMETHEUS_SNAPSHOT_CROSSCHECK_PASS','measured Grafana needs Prometheus')
            g2=get('named-e17-measured-grafana.json');name='grafana-e17-measured-1920x1080.png';png=b[name]
            require(g2['classification']=='V3_E17_MEASURED_NATIVE_GRAFANA' and g2['result']=='PASS'
                    and g2['source_sha']==source and g2['run_id']==rid and g2['dashboard_uid']==UID
                    and g2['dashboard_sha256']==a['dashboard_sha256'] and g2['metrics_sha256']==a['metrics_sha256']
                    and g2['median_ms']==expected_measurement['median_ms'] and g2['snapshot_only'] is True
                    and g2['historical_samples'] is False and g2['browser_image_id']==browser_id
                    and g2['grafana_image_id']==images['grafana']['engine_image_id']
                    and g2['capture']==name and g2['sha256']==sha(png) and g2['width']==1920 and g2['height']==1080
                    and png[:16]==bytes.fromhex('89504e470d0a1a0a0000000d49484452')
                    and struct.unpack('>II',png[16:24])==(1920,1080),'measured Grafana screenshot')
            verify_png_chunks(png)
            measured='NATIVE_SNAPSHOT_CAPTURE_CROSSCHECK_PASS'
        require(('grafana-e17-measured-1920x1080.png' in names)==
                (measured=='NATIVE_SNAPSHOT_CAPTURE_CROSSCHECK_PASS'),'unreceipted measured PNG')
    prometheus_capture='NOT_PRESENT'
    if names & PROMETHEUS_CAPTURE:
        require(PROMETHEUS_CAPTURE <= names and measured=='NATIVE_SNAPSHOT_CAPTURE_CROSSCHECK_PASS',
                'Prometheus targets capture needs measured companion')
        pc=get('named-e17-prometheus-capture.json')
        name='prometheus-e17-targets-1920x1080.png';png=b[name]
        targets=pc['target_inventory'];visible=pc['visible_jobs']
        expected_targets={**jobs,JOB:TARGET}
        require(pc['classification']=='V3_E17_NATIVE_PROMETHEUS_TARGETS_CAPTURE'
                and pc['result']=='PASS' and pc['source_sha']==source and pc['run_id']==rid
                and pc['metrics_sha256']==a['metrics_sha256'] and pc['snapshot_job']==JOB
                and pc['snapshot_target']==TARGET and pc['native_targets_page'] is True
                and type(targets) is list and len(targets)==len(expected_targets)
                and all(type(t) is dict and set(t)=={'job','instance','health'} and t['health']=='up' for t in targets)
                and {t['job']:t['instance'] for t in targets}==expected_targets
                and type(visible) is list and visible==sorted(set(visible))
                and JOB in visible and set(visible)<=set(expected_targets)
                and pc['prometheus_image_id']==images['prometheus']['engine_image_id']
                and pc['browser_image_id']==browser_id and pc['capture']==name
                and pc['sha256']==sha(png) and pc['width']==1920 and pc['height']==1080
                and png[:16]==bytes.fromhex('89504e470d0a1a0a0000000d49484452')
                and struct.unpack('>II',png[16:24])==(1920,1080),'native Prometheus target capture mismatch')
        verify_png_chunks(png)
        prometheus_capture='NATIVE_TARGETS_CAPTURE_CROSSCHECK_PASS'
    postgres_console='NOT_PRESENT'
    if names & POSTGRES_CONSOLE:
        require(POSTGRES_CONSOLE <= names and native=='CROSSCHECK_PASS',
                'psql console needs native readback')
        from named_e17_postgres_console import HEADER, FILE, validate as validate_console
        db=get('named-postgres-console.json');raw=b[FILE]
        rows=validate_console(raw,pg['snapshot'])
        require(db['classification']=='V3_E17_NATIVE_POSTGRES_CONSOLE'
                and db['source_sha']==source and db['run_id']==rid and db['comparison_run_id']==other
                and db['snapshot_sha256']==pg['snapshot_sha256']
                and db['postgres_image_id']==base['images']['postgres']['engine_image_id']
                and db['file']==FILE and db['sha256']==sha(raw) and db['columns']==HEADER
                and db['rows']==rows and db['read_only'] is True and db['native_psql'] is True
                and db['production_authorized'] is False and db['result']=='PASS',
                'psql console receipt differs')
        postgres_console='NATIVE_PSQL_CONSOLE_CROSSCHECK_PASS'
    capture, verified_png_count = verify_capture_receipts(
        b, get('named-console-capture.json') if 'named-console-capture.json' in names else None,
        source, rid, other, digest(action), temporal if native == 'CROSSCHECK_PASS' else None)
    return {'source_sha':source,'archive_sha256':expected_sha,'members':len(names),'run_id':rid,'comparison_run_id':other,'functional':'ARCHIVED_PASS','native':native,'reconciliation':reconciliation,'glpi_draft':glpi_draft,'glpi_native':glpi_native,'glpi_capture':glpi_capture,'observability':observability,'n8n_handoff':n8n_handoff,'measured_snapshot':measured,'prometheus_capture':prometheus_capture,'postgres_console':postgres_console,'captures':capture,'verified_png_count':verified_png_count,'evidence':len(allrefs),'history_events':report['history_events'],'production_authorized':False}

if __name__ == '__main__':
    if len(sys.argv) != 4:
        raise SystemExit('e17_verify_archive.py ZIP EXPECTED_SHA256 SOURCE_SHA')
    print(json.dumps(audit(Path(sys.argv[1]), *sys.argv[2:]), sort_keys=True))
