import io,tempfile,unittest
from pathlib import Path
from contextlib import redirect_stdout
from unittest.mock import Mock,patch
from capacity_client_models import config,image_identity,validate_container,start_models,status_models,managed_models_present,IMAGE,PORTS
from pocctl import main

class ClientModelsTests(unittest.TestCase):
    def test_exact_pins(self):
        self.assertEqual([v['model'] for v in config().values()],['qwen2.5:0.5b-instruct','qwen2.5:7b-instruct'])
        self.assertEqual(image_identity({'RepoDigests':[IMAGE],'Os':'linux','Architecture':'amd64','Id':'sha256:'+'a'*64}),'sha256:'+'a'*64)
        for key,value in [('RepoDigests',['wrong']),('Architecture','arm64'),('Id','tag')]:
            row={'RepoDigests':[IMAGE],'Os':'linux','Architecture':'amd64','Id':'sha256:'+'a'*64};row[key]=value
            with self.assertRaises(ValueError):image_identity(row)
    def test_container_scope(self):
        from copy import deepcopy
        ident='a'*64;image='sha256:'+'b'*64;store=Path('/tmp/model-store')
        ports={'11434/tcp':[{'HostIp':'127.0.0.1','HostPort':str(PORTS[0])}]}
        row={'Id':ident,'Image':image,'State':{'Status':'running'},'Config':{'Labels':{'io.aiops.client-project':'p'},'Env':[]},
             'HostConfig':{'NetworkMode':'bridge','PortBindings':ports,'Privileged':False,'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges']},
             'NetworkSettings':{'Networks':{'bridge':{}},'Ports':ports},'Mounts':[{'Type':'bind','Source':str(store),'Destination':'/root/.ollama','RW':True}]}
        self.assertTrue(validate_container(row,ident,image,PORTS[0],'p',store))
        for mutate in (lambda r:r['Config']['Env'].append('V3_CAPACITY_ISSUER_TOKEN=secret'),
                       lambda r:r['NetworkSettings']['Networks'].update({'backend':{}}),
                       lambda r:r['HostConfig'].update(Privileged=True),
                       lambda r:r['Mounts'][0].update(Source='/foreign'),
                       lambda r:r['HostConfig']['PortBindings']['11434/tcp'][0].update(HostIp='0.0.0.0')):
            bad=deepcopy(row);mutate(bad)
            with self.assertRaises(ValueError):validate_container(bad,ident,image,PORTS[0],'p',store)
    def test_existing_marker_prevents_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctl=Mock();ctl.root=Path(tmp);(ctl.root/'capacity-models.pending.json').write_text('{}')
            with self.assertRaises(ValueError):start_models(ctl)
            ctl.command.assert_not_called();ctl._capacity_write_once.assert_not_called()
    def test_partial_managed_state_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            ctl=Mock();ctl.root=Path(tmp);ctl.orchestration=True
            self.assertFalse(managed_models_present(ctl.root))
            pending=ctl.root/'capacity-models.pending.json'
            pending.write_text('{}');pending.chmod(0o600)
            self.assertTrue(managed_models_present(ctl.root))
            with self.assertRaises(OSError):status_models(ctl)
            ctl.command.assert_not_called()

    def test_managed_config_tamper_fails_before_docker(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            ctl=Mock();ctl.root=Path(tmp).resolve();ctl.project='p';ctl.orchestration=True
            values={
                'capacity-models.pending.json':{'classification':'SOURCE_LAB_MODELS_ATTEMPTED','project':'p'},
                'capacity-models.verified.json':{'classification':'SOURCE_LAB_PINNED_MODELS_READY','result':'PASS',
                    'product_network_attached':False,'actions_submitted':0,'production_authorized':False,
                    'image_id':'sha256:'+'c'*64,'model_containers':{'v3-client-advisory-a':'a'*64,'v3-client-advisory-c':'b'*64}},
                'ai-runtime.json':{**config(),'analyst':{'endpoint':'http://127.0.0.1:18136/v1/chat/completions','model':'qwen2.5:0.5b-instruct'}}}
            for name,val in values.items():
                path=ctl.root/name;path.write_text(json.dumps(val));path.chmod(0o600)
            (ctl.root/'capacity-model-data').mkdir(mode=0o700)
            with self.assertRaises(ValueError):status_models(ctl)
            ctl.command.assert_not_called()

    def test_cli_dispatch(self):
        with patch('pocctl.Lifecycle',autospec=True) as ctl,redirect_stdout(io.StringIO()):
            ctl.return_value.capacity_models_start.return_value={'result':'PASS'}
            self.assertEqual(main(['capacity-models-start','--orchestration','--root','/tmp/lab']),0)
            ctl.return_value.capacity_models_start.assert_called_once_with()

if __name__=='__main__':unittest.main()
