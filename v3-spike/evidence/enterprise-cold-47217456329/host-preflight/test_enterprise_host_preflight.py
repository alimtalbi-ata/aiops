import json
from pathlib import Path
import unittest
from unittest.mock import patch
from enterprise_host_preflight import Refusal, validate_daemon, validate_inventory, preflight

ROOT=Path('/private/aiops-v3-enterprise-lab')
INFO={'DockerRootDir':str(ROOT/'docker-data'),'SecurityOptions':['name=rootless'], 'OSType':'linux','Architecture':'x86_64','ID':'abcdef123456'}
NETWORKS='\n'.join(json.dumps({'Name':n,'Driver':d}) for n,d in [('bridge','bridge'),('host','host'),('none','null')])

class HostPreflightTests(unittest.TestCase):
    def test_valid_daemon(self): self.assertEqual(validate_daemon(INFO,ROOT),'abcdef123456')
    def test_wrong_root(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_ROOT_MISMATCH'): validate_daemon(dict(INFO,DockerRootDir='/var/lib/docker'),ROOT)
    def test_nonrootless(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_NOT_ROOTLESS'): validate_daemon(dict(INFO,SecurityOptions=['name=seccomp']),ROOT)
    def test_wrong_arch(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_PLATFORM'): validate_daemon(dict(INFO,Architecture='aarch64'),ROOT)
    def test_bad_identity(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_ID_INVALID'): validate_daemon(dict(INFO,ID=''),ROOT)
    def test_empty_inventory(self): validate_inventory('','','',NETWORKS)
    def test_existing_containers(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_CONTAINERS_PRESENT'): validate_inventory('abc','','',NETWORKS)
    def test_existing_images(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_IMAGES_PRESENT'): validate_inventory('','abc','',NETWORKS)
    def test_existing_volumes(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_VOLUMES_PRESENT'): validate_inventory('','','data',NETWORKS)
    def test_extra_network(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_NETWORKS_PRESENT'): validate_inventory('','','',NETWORKS+'\n'+json.dumps({'Name':'other','Driver':'bridge'}))
    def test_wrong_driver(self):
        with self.assertRaisesRegex(Refusal,'DAEMON_NETWORK_DRIVER'): validate_inventory('','','',NETWORKS.replace('"Driver": "null"','"Driver": "bridge"'))
    def test_root_refusal_before_paths(self):
        with patch('enterprise_host_preflight.os.getuid',return_value=0), patch('enterprise_host_preflight.private_path') as path:
            with self.assertRaisesRegex(Refusal,'ROOT_USER_REFUSED'): preflight(ROOT)
            path.assert_not_called()
    def test_wrong_root_name(self):
        with patch('enterprise_host_preflight.os.getuid',return_value=1000):
            with self.assertRaisesRegex(Refusal,'DEDICATED_ROOT_NAME_REQUIRED'): preflight(Path('/private/other'))

if __name__=='__main__': unittest.main(verbosity=2)
