"""Private server-owned LAB admission receipt archive.

Call save_verified only from the cooperating publication callback, after
independent persisted readback and before authority completion. A crash can
leave an orphan or incomplete file: neither authorizes recovery. Resolve only
with the exact COMMITTED binding supplied by guarded rearm, under BUSY.
Not an authority, a restore guard, an HTTP route, or a retry mechanism.
"""
from copy import deepcopy
import json
import os
from pathlib import Path

from collector_admission_fence import scope_key, check_episode, identity, require
from collector_lab_config import private_dir, private_file, exclusive_file
from collector_persisted_receipt import verify_persisted_receipt
from collector_receipt import digest, validate_receipt

MAX_BYTES = 262144
KEYS = {'scope', 'generation', 'episode', 'batch', 'run_id', 'receipt_sha256'}


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def checked_binding(binding):
    require(type(binding) is dict and set(binding) == KEYS)
    require(type(binding['scope']) is list)
    scope_key(tuple(binding['scope']))
    require(type(binding['generation']) is int and binding['generation'] >= 0)
    check_episode(binding['episode'], binding['batch'])
    require(identity(binding['run_id'], r'RUN-[A-F0-9]{16}')
            and identity(binding['receipt_sha256'], r'[a-f0-9]{64}'))
    return deepcopy(binding)


def check_response(binding, response):
    correlation = response['publication']['correlation']
    require(digest(response) == binding['receipt_sha256']
            and validate_receipt(correlation, response) == binding['run_id'])
    incident = correlation['incidents'][0]
    require(digest(incident) == binding['batch']
            and [incident['tenant'], incident['resource']] == binding['scope'][:2]
            and {s['event_id'] for s in incident['evidence']} ==
                {binding['episode'] + '-' + p for p in ('baseline', 'incident', 'log')})
    return correlation


class AdmissionArchive:
    """Existing private directory; caller holds the cooperative maintenance lock."""

    def __init__(self, root):
        self.root = Path(root)
        require(self.root.is_absolute() and self.root != Path('/'))
        private_dir(self.root)
        st = self.root.stat()
        self._directory_identity = (st.st_dev, st.st_ino)

    def _directory(self):
        private_dir(self.root)
        st = self.root.stat()
        require((st.st_dev, st.st_ino) == self._directory_identity)

    def _path(self, binding):
        self._directory()
        return self.root / (binding['receipt_sha256'] + '.json')

    def load(self, binding):
        binding = checked_binding(binding)
        path = self._path(binding)
        expected = private_file(path)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            st = os.fstat(source.fileno())
            require((st.st_dev, st.st_ino) == expected and 0 < st.st_size <= MAX_BYTES)
            raw = source.read(MAX_BYTES + 1)
        require(0 < len(raw) <= MAX_BYTES and private_file(path) == expected)
        self._directory()
        record = json.loads(raw)
        require(type(record) is dict and set(record) == {'binding', 'response'}
                and canonical(record) == raw and record['binding'] == binding)
        check_response(binding, record['response'])
        return record['response']

    def _comparison_record(self, binding, action, comparison):
        binding = checked_binding(binding)
        response = self.load(binding)
        require(type(action) is dict and identity(action.get('receipt_id'), r'ACT-[a-f0-9]{32}')
                and action.get('classification') == 'SYNTHETIC_LAB_ACTION_RECEIPT'
                and action.get('status') == 'SIMULATED'
                and action.get('production_authorized') is False
                and action.get('executed_on_host') is False
                and action.get('operational_decision') == 'DENY'
                and action['binding']['run_id'] == action['binding']['workflow_id'] == binding['run_id']
                and action['binding']['incident_id'] == response['publication']['core']['run']['incident_id']
                and identity(comparison, r'RUN-[A-F0-9]{16}') and comparison != binding['run_id'])
        return {'binding': binding, 'action_receipt_id': action['receipt_id'],
                'action_receipt_sha256': digest(action), 'comparison_run_id': comparison}

    def _comparison_path(self, binding):
        self._directory()
        return self.root / ('comparison-' + binding['receipt_sha256'] + '.json')

    def save_comparison(self, binding, action, comparison):
        """Server-only selection after publishing the comparison; never an authority.

        No overwrite or automatic retry. Verify still checks the persisted
        Core/Evidence/Worker data under BUSY before any rearm.
        """
        record = self._comparison_record(binding, action, comparison)
        path = self._comparison_path(record['binding'])
        raw = canonical(record)
        require(0 < len(raw) <= MAX_BYTES)
        exclusive_file(path, raw)
        require(self.select_comparison(binding, action) == comparison)

    def select_comparison(self, binding, action):
        binding = checked_binding(binding)
        path = self._comparison_path(binding)
        expected = private_file(path)
        # A previous exclusive write can leave a complete but unsynced file.
        # Validate its exact bytes before syncing, never rewrite or replace it.
        fd = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'r+b') as source:
            st = os.fstat(source.fileno())
            require((st.st_dev, st.st_ino) == expected and 0 < st.st_size <= MAX_BYTES)
            raw = source.read(MAX_BYTES + 1)
            require(0 < len(raw) <= MAX_BYTES and private_file(path) == expected)
            self._directory()
            record = json.loads(raw)
            require(type(record) is dict and canonical(record) == raw
                    and record == self._comparison_record(binding, action, record['comparison_run_id']))
            os.fsync(source.fileno())
            source.seek(0)
            require(source.read(MAX_BYTES + 1) == raw and private_file(path) == expected)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            require((st.st_dev, st.st_ino) == self._directory_identity)
            os.fsync(fd)
        finally:
            os.close(fd)
        self._directory()
        require(private_file(path) == expected)
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as source:
            st = os.fstat(source.fileno())
            require((st.st_dev, st.st_ino) == expected
                    and source.read(MAX_BYTES + 1) == raw)
        self._directory()
        require(private_file(path) == expected)
        return record['comparison_run_id']

    def save_verified(self, binding, response, *, read_context):
        binding, response = checked_binding(binding), deepcopy(response)
        correlation = check_response(binding, response)
        require(verify_persisted_receipt(correlation, response, read_context=read_context)
                == binding['run_id'])
        raw = canonical({'binding': binding, 'response': response})
        require(0 < len(raw) <= MAX_BYTES)
        path = self._path(binding)
        try:
            exclusive_file(path, raw)
        except FileExistsError:
            # No overwrite; an incomplete or conflicting file blocks the caller.
            require(self.load(binding) == response)
            # A prior exclusive_file may have written every byte but failed
            # its file fsync. Directory fsync alone cannot make that durable.
            expected = private_file(path)
            existing = os.open(path, os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK)
            try:
                st = os.fstat(existing)
                require((st.st_dev, st.st_ino) == expected
                        and private_file(path) == expected)
                os.fsync(existing)
                require(private_file(path) == expected)
            finally:
                os.close(existing)
        require(self.load(binding) == response)
        fd = os.open(self.root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
        try:
            st = os.fstat(fd)
            require((st.st_dev, st.st_ino) == self._directory_identity)
            os.fsync(fd)
        finally:
            os.close(fd)
        self._directory()
        return binding['receipt_sha256']
