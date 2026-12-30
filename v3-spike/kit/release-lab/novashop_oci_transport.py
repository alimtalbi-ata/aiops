"""Explicit NovaShop byte transport CLI; no signed-release assertion."""
import argparse
import json
from pathlib import Path
from oci_transport import export,verify
from oci_envelope import pack,unpack
from oci_import import restore

def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest="mode",required=True)
    a=sub.add_parser("export");a.add_argument("bom",type=Path);a.add_argument("root",type=Path)
    a=sub.add_parser("verify");a.add_argument("root",type=Path);a.add_argument("bom_sha")
    a=sub.add_parser("pack");a.add_argument("root",type=Path);a.add_argument("archive",type=Path);a.add_argument("bom_sha")
    a=sub.add_parser("unpack");a.add_argument("archive",type=Path);a.add_argument("root",type=Path);a.add_argument("archive_sha");a.add_argument("bom_sha")
    a=sub.add_parser("restore");a.add_argument("root",type=Path);a.add_argument("bom_sha")
    a=p.parse_args()
    if a.mode=="export":r=export(a.bom,a.root,novashop=True)
    elif a.mode=="verify":r=verify(a.root,a.bom_sha,novashop=True)
    elif a.mode=="pack":r=pack(a.root,a.archive,a.bom_sha,novashop=True)
    elif a.mode=="unpack":r=unpack(a.archive,a.root,a.archive_sha,a.bom_sha,novashop=True)
    else:r=restore(a.root,a.bom_sha,novashop=True)
    print(json.dumps(r,sort_keys=True))

if __name__=="__main__":main()
