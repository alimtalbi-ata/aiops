"""Bounded S3 media access for the disposable NovaShop LAB.
Explicit seeding only. A restart must never recreate missing media.
"""
import os
import re
import sys
import struct
import zlib
from pathlib import Path
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from domain import PRODUCTS

BUCKET=os.environ.get("S3_BUCKET","novashop-media")
MAX_BYTES=4*1024*1024
TYPES={"png":"image/png","jpg":"image/jpeg","txt":"text/plain; charset=utf-8","mp4":"video/mp4"}
def client(*, cleanup=False):
    return boto3.client("s3",endpoint_url=os.environ["S3_ENDPOINT"],
                        region_name="us-east-1",
                        config=Config(signature_version="s3v4",s3={"addressing_style":"path"},
                                      connect_timeout=1,read_timeout=10 if cleanup else 2,retries={"total_max_attempts":1},
                                      proxies={},request_checksum_calculation="when_required",
                                      response_checksum_validation="when_required"))

def kind(key):
    if not isinstance(key,str) or not re.fullmatch(r"products/[1-8]/[a-z0-9_-]{1,48}\.(png|jpg|txt|mp4)",key):
        raise ValueError("invalid media key")
    return TYPES[key.rsplit(".",1)[1]]

def missing(error):
    return str(error.response.get("Error",{}).get("Code","")) in ("404","NoSuchKey","NotFound")

def read(key):
    content_type=kind(key)
    obj=client().get_object(Bucket=BUCKET,Key=key)
    body=obj["Body"]
    try:
        if not 0<obj["ContentLength"]<=MAX_BYTES:
            raise ValueError("invalid media length")
        data=body.read(MAX_BYTES+1)
        if len(data)!=obj["ContentLength"]: raise ValueError("truncated object")
        validate(data,content_type)
        return data,content_type
    finally:
        body.close()

def validate(data,content_type):
    if not 0<len(data)<=MAX_BYTES: raise ValueError("invalid media length")
    if content_type=="image/png" and not data.startswith(b"\x89PNG\r\n\x1a\n"): raise ValueError("invalid PNG")
    if content_type=="image/jpeg" and not data.startswith(b"\xff\xd8"): raise ValueError("invalid JPEG")
    if content_type=="video/mp4" and data[4:8]!=b"ftyp": raise ValueError("invalid MP4")
    if content_type.startswith("text/plain"): data.decode("utf-8")

def put(key,data,*,cleanup=False):
    mime=kind(key); validate(data,mime)
    return client(cleanup=cleanup).put_object(Bucket=BUCKET,Key=key,Body=data,ContentType=mime)

def check():
    client().head_bucket(Bucket=BUCKET)

def png(pid):
    # Original deterministic geometric product thumbnails, no external assets.
    w,h=320,180
    palette=[(25,107,175),(117,76,165),(16,134,126),(188,101,45),(45,112,92),(166,63,101),(66,84,150),(53,123,166)]
    base=palette[pid-1]
    raw=bytearray()
    for y in range(h):
        raw.append(0)
        for x in range(w):
            shade=int(28*(x+y)/(w+h))
            inside=(x-160)**2+(y-90)**2 < (42+pid*3)**2
            band=(x+y+pid*17)%90<8
            raw.extend((235,242,250) if inside and band else tuple(min(255,c+shade+(40 if inside else 0)) for c in base))
    def chunk(t,d):
        return struct.pack(">I",len(d))+t+d+struct.pack(">I",zlib.crc32(t+d)&0xffffffff)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,2,0,0,0))+chunk(b"IDAT",zlib.compress(raw))+chunk(b"IEND",b"")

def seed():
    check()
    video=Path("/app/demo.mp4").read_bytes()
    for pid,name,category,price,_ in PRODUCTS:
        assets={"image.png":png(pid),"description.txt":f"{name} — {category}. Produit de démonstration NovaShop. Prix fictif : {price/100:.2f} EUR.".encode(),"demo.mp4":video}
        for filename,data in assets.items():
            key=f"products/{pid}/{filename}"
            try: client().head_object(Bucket=BUCKET,Key=key)
            except ClientError as error:
                if not missing(error): raise
                put(key,data)
    print("S3_MEDIA_SEED_PASS")

def main():
    args=sys.argv[1:]
    if args==["seed"]: seed()
    elif len(args)==2 and args[0]=="put-stdin": put(args[1],sys.stdin.buffer.read(MAX_BYTES+1))
    elif len(args)==2 and args[0]=="restore-fixture":
        if os.getenv("LAB_FAULTS")!="1" or args[1]!="products/1/image.png":
            raise ValueError("not a disposable fixture")
        put(args[1],sys.stdin.buffer.read(MAX_BYTES+1),cleanup=True)
    elif len(args)==2 and args[0]=="delete-fixture":
        # Explicit LAB test command restricted to one seeded image.
        if os.getenv("LAB_FAULTS")!="1" or args[1]!="products/1/image.png": raise ValueError("not a disposable fixture")
        client().delete_object(Bucket=BUCKET,Key=args[1])
    else: raise SystemExit("media_store.py seed | put-stdin KEY | restore-fixture products/1/image.png | delete-fixture products/1/image.png")

if __name__=="__main__": main()
