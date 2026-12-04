import os
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from enterprise_daemon_guard import capture, guarded_session, Refusal


class GuardTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve() / 'aiops-v3-enterprise-lab'
        self.root.mkdir(mode=0o700)
        for name in ('docker-data','docker-client'):
            (self.root/name).mkdir(mode=0o700)
        self.sock = socket.socket(socket.AF_UNIX)
        self.addCleanup(self.sock.close)
        self.sock.bind(str(self.root/'docker.sock'))
        (self.root/'docker.sock').chmod(0o600)
        self.uid = os.getuid()
        self.info = {'DockerRootDir':str(self.root/'docker-data'), 'SecurityOptions':['name=rootless'],
                     'OSType':'linux','Architecture':'x86_64','ID':'abcdef123456'}

    def snap(self, expected=None):
        return capture(self.root,self.uid,'abcdef123456',expected)

    def test_repeat_identity(self):
        with patch('enterprise_daemon_guard.read_info',return_value=self.info):
            self.assertEqual(self.snap(),self.snap(self.snap()))

    def test_foreign_daemon(self):
        with patch('enterprise_daemon_guard.read_info',return_value=dict(self.info,ID='foreign123456')):
            with self.assertRaisesRegex(Refusal,'DAEMON_CHANGED'): self.snap()

    def test_nonrootless(self):
        with patch('enterprise_daemon_guard.read_info',return_value=dict(self.info,SecurityOptions=[])):
            with self.assertRaisesRegex(Refusal,'DAEMON_NOT_ROOTLESS'): self.snap()

    def test_socket_replaced_before_info(self):
        with patch('enterprise_daemon_guard.read_info',return_value=self.info) as info:
            old = self.snap()
            (self.root/'docker.sock').rename(self.root/'old.sock')
            with socket.socket(socket.AF_UNIX) as replacement:
                replacement.bind(str(self.root/'docker.sock'))
                (self.root/'docker.sock').chmod(0o600)
                with self.assertRaisesRegex(Refusal,'DAEMON_PATHS_CHANGED'): self.snap(old)
            self.assertEqual(info.call_count,1)

    def test_data_directory_replaced_during_info(self):
        def replace(_):
            (self.root/'docker-data').rename(self.root/'old-data')
            (self.root/'docker-data').mkdir(mode=0o700)
            return self.info
        with patch('enterprise_daemon_guard.read_info',side_effect=replace):
            with self.assertRaisesRegex(Refusal,'DAEMON_PATHS_CHANGED_DURING_CHECK'): self.snap()

    def test_client_config_nonempty(self):
        (self.root/'docker-client'/'config.json').write_text('{}')
        with patch('enterprise_daemon_guard.read_info') as info:
            with self.assertRaisesRegex(Refusal,'CLIENT_CONFIG_NOT_EMPTY'): self.snap()
            info.assert_not_called()

    def test_public_root_refusal(self):
        with patch('enterprise_daemon_guard.os.getuid',return_value=0), patch('enterprise_daemon_guard.installation_lease') as lease:
            with self.assertRaisesRegex(Refusal,'ROOT_USER_REFUSED'):
                with guarded_session(self.root): pass
            lease.assert_not_called()

if __name__ == '__main__': unittest.main(verbosity=2)
