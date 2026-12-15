"""Optional pinned SSH transport for Railway -> private Oracle Redis."""
import base64
import os
from pathlib import Path
import sys
import re
from urllib.parse import urlsplit


def connection_options(environment, directory):
    host=environment.get('AI_REDIS_SSH_HOST','')
    user=environment.get('AI_REDIS_SSH_USER','')
    valid_host=isinstance(host,str) and len(host)<=253 and re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?',host)
    if not valid_host or any(not p or len(p)>63 or p.startswith('-') or p.endswith('-') for p in host.split('.')) or user!='cobudget-ai-tunnel':
        raise RuntimeError('Unexpected Redis tunnel endpoint')
    redis=urlsplit(environment['REDIS_URL'])
    if redis.scheme!='redis' or redis.hostname!='127.0.0.1' or redis.port!=16379 or redis.path!='/1' or redis.username!='ai_training':
        raise RuntimeError('Dedicated local Redis connection required')
    known=environment.get('AI_REDIS_SSH_KNOWN_HOSTS','').strip().split()
    if len(known)!=3 or known[:2]!=[host,'ssh-ed25519']:
        raise RuntimeError('Pinned Oracle host key required')
    key=base64.b64decode(environment.get('AI_REDIS_SSH_KEY_B64',''),validate=True)
    if not key.startswith(b'-----BEGIN OPENSSH PRIVATE KEY-----\n') or not key.rstrip().endswith(b'-----END OPENSSH PRIVATE KEY-----'):
        raise RuntimeError('OpenSSH identity required')
    directory=Path(directory)
    if directory.stat().st_mode&0o077:raise RuntimeError('Private tunnel directory required')
    for name,data in [('identity',key),('known_hosts',(' '.join(known)+'\n').encode())]:
        with os.fdopen(os.open(directory/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600),'wb') as stream:stream.write(data)
    return ['ssh','-F','/dev/null','-nNT','-i',str(directory/'identity'),
            '-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
            '-o','UserKnownHostsFile='+str(directory/'known_hosts'),'-o','HostKeyAlgorithms=ssh-ed25519',
            '-o','ExitOnForwardFailure=yes','-o','ConnectTimeout=10','-o','ServerAliveInterval=10',
            '-o','ServerAliveCountMax=3','-o','LogLevel=ERROR',
            '-L','127.0.0.1:16379:127.0.0.1:6379',user+'@'+host]


def main():
    if len(sys.argv)==2 and sys.argv[1]=='--check':
        from redis import Redis
        Redis.from_url(os.environ['REDIS_URL'],socket_connect_timeout=1,socket_timeout=1).ping()
        return
    if len(sys.argv)!=2:raise RuntimeError('Private tunnel directory required')
    command=connection_options(os.environ,sys.argv[1])
    os.execvp(command[0],command)


if __name__=='__main__':
    try:main()
    except Exception:
        print('Private Redis tunnel unavailable; details omitted',file=sys.stderr)
        sys.exit(1)
