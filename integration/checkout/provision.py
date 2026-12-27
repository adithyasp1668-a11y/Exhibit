"""Operator-only key provisioning for the private, single-machine adapter pair."""
import argparse
import json
import os
import secrets
import shutil
import subprocess
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import (
    Encoding, PublicFormat, PrivateFormat, NoEncryption, load_pem_private_key)
from local import STATE


def save(path, content):
    with open(path,"xb",opener=lambda p,f: os.open(p,f,0o600)) as f:
        f.write(content)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--approved-local-install",action="store_true",required=True)
    p.parse_args()
    kube = (["wsl.exe","-d","Ubuntu-24.04","--exec","bash","-lc",
             'export PATH="$HOME/.local/bin:$PATH"; exec kubectl "$@"',"kubectl"]
            if os.name=="nt" else [shutil.which("kubectl") or str(Path.home()/".local/bin/kubectl")])
    kube += ["--context","kind-exibit-lab","-n","boutique"]
    subprocess.run(kube+["get","node","exibit-lab-control-plane","-o","name"],check=True)
    STATE.mkdir(parents=True,exist_ok=True,mode=0o700)
    pem=STATE/"approve.pem"
    config=STATE/"adapter.json"
    if not config.exists():
        for name in ("exibit-recovery-access","exibit-observer-access"):
            if subprocess.check_output(kube+["get","secret",name,"--ignore-not-found","-o","name"]).strip():
                raise SystemExit("Existing credentials found. Refusing to replace them.")
        key=Ed25519PrivateKey.generate()
        save(pem,key.private_bytes(Encoding.PEM,PrivateFormat.PKCS8,NoEncryption()))
        tokens={name:secrets.token_urlsafe(40) for name in ("LAB_READ_TOKEN","LAB_EXEC_TOKEN","OBSERVE_TOKEN")}
        save(config,json.dumps(dict(**tokens,APPROVAL_SIGNING_KEY_FILE=str(pem),
             LAB_ADAPTER_URL="http://127.0.0.1:8765",OBSERVATION_URL="http://127.0.0.1:8766")).encode())
    cfg=json.loads(config.read_text())
    pub=load_pem_private_key(pem.read_bytes(),None).public_key().public_bytes(
        Encoding.PEM,PublicFormat.SubjectPublicKeyInfo).decode()
    for name,values in [
        ("exibit-recovery-access",dict(APPROVAL_VERIFY_KEY=pub,LAB_READ_TOKEN=cfg["LAB_READ_TOKEN"],
                                      LAB_EXEC_TOKEN=cfg["LAB_EXEC_TOKEN"])),
        ("exibit-observer-access",dict(OBSERVE_TOKEN=cfg["OBSERVE_TOKEN"]))]:
        doc=dict(apiVersion="v1",kind="Secret",metadata=dict(name=name,namespace="boutique"),stringData=values)
        result=subprocess.run(kube+["create","-f","-"],input=json.dumps(doc).encode(),capture_output=True)
        if result.returncode and b"AlreadyExists" not in result.stderr:
            raise SystemExit("Secret creation failed. Check namespace and permissions.")
        print(name,"created" if not result.returncode else "already exists, left unchanged")


if __name__=="__main__":
    main()
