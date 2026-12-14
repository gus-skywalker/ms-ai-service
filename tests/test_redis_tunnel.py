import base64
import os
from pathlib import Path
import tempfile

import pytest
from app.core.redis_tunnel import connection_options


def configuration():
    return {'AI_REDIS_SSH_HOST':'150.136.11.57','AI_REDIS_SSH_USER':'cobudget-ai-tunnel',
            'REDIS_URL':'redis://ai_training:synthetic@127.0.0.1:16379/1',
            'AI_REDIS_SSH_KNOWN_HOSTS':'150.136.11.57 ssh-ed25519 synthetic-host-key',
            'AI_REDIS_SSH_KEY_B64':base64.b64encode(b'-----BEGIN OPENSSH PRIVATE KEY-----\nsynthetic\n-----END OPENSSH PRIVATE KEY-----\n').decode()}


def test_tunnel_pins_host_and_keeps_identity_private():
    with tempfile.TemporaryDirectory() as folder:
        args=connection_options(configuration(),folder)
        assert 'StrictHostKeyChecking=yes' in args
        assert 'ExitOnForwardFailure=yes' in args
        assert '127.0.0.1:16379:127.0.0.1:6379' in args
        assert (Path(folder)/'identity').stat().st_mode&0o077==0
        assert 'synthetic\n' not in ' '.join(args)


@pytest.mark.parametrize('key,value',[
    ('AI_REDIS_SSH_HOST','untrusted.example'),
    ('AI_REDIS_SSH_USER','root'),
    ('AI_REDIS_SSH_KNOWN_HOSTS','150.136.11.57 ssh-rsa wrong'),
    ('REDIS_URL','redis://default:synthetic@127.0.0.1:16379/0'),
    ('REDIS_URL','redis://ai_training:synthetic@150.136.11.57:6379/1'),
    ('AI_REDIS_SSH_KEY_B64','not a valid key'),
])
def test_unsafe_or_unpinned_connections_are_rejected(key,value):
    with tempfile.TemporaryDirectory() as folder:
        values={**configuration(),key:value}
        with pytest.raises((RuntimeError,ValueError)):connection_options(values,folder)
