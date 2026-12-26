import subprocess
import requests
import yaml


def a(cmd, url, texto):
    # ruleid: nova-py-shell-true
    subprocess.run(cmd, shell=True)
    # ok: nova-py-shell-true
    subprocess.run("ls", shell=True)
    # ok: nova-py-shell-true
    subprocess.run(["ls", cmd])
    # ruleid: nova-py-requests-verify-false
    requests.get(url, verify=False)
    # ok: nova-py-requests-verify-false
    requests.get(url, timeout=5)
    # ruleid: nova-py-yaml-load
    yaml.load(texto)
    # ok: nova-py-yaml-load
    yaml.load(texto, Loader=yaml.SafeLoader)
