"""Append an audited native Mattermost screenshot to the exact V7 video."""
import argparse
from hashlib import file_digest
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image,ImageDraw,ImageFont
from audit_mattermost_capture import audit,bounded,require,MAX_CAPTURE,MAX_BUSINESS

BASE_SHA256="540d7868adaeb8987bd377f2d30f9e2051f8aa31cbb7b431df0cac667d525f4e"
SIZE=(1920,1080)


def ff(*args):
    subprocess.run(["ffmpeg","-v","error","-nostdin",*map(str,args)],check=True,timeout=600)


def append(base,business,capture,business_sha,capture_sha,receiver,ci,out):
    require(not out.exists() and out.suffix==".mp4","new target MP4 required")
    with base.open("rb") as f:
        require(file_digest(f,"sha256").hexdigest()==BASE_SHA256,"wrong V7 input")
    raw=bounded(capture,MAX_CAPTURE)
    proof=audit(bounded(business,MAX_BUSINESS),business_sha,raw,capture_sha,receiver)
    fonts="/usr/share/fonts/truetype/dejavu/"
    with TemporaryDirectory() as work:
        d=Path(work)
        card=Image.new("RGB",SIZE,"#14283b")
        pen=ImageDraw.Draw(card)
        for xy,label,style,size,color in (
            ((130,150),"AIOPS V3  /  LAB SOURCE DISTINCT","DejaVuSans-Bold.ttf",33,"#9af2df"),
            ((130,340),"Mattermost : réponse ChatOps","DejaVuSans-Bold.ttf",66,"white"),
            ((130,520),proof["run_id"]+"    ·    CI "+str(ci),"DejaVuSans.ttf",38,"white"),
            ((130,675),"Réponse éphémère, deux preuves, décision DENY.","DejaVuSans.ttf",31,"#c4ddeb"),
        ):
            font=ImageFont.truetype(fonts+style,size)
            require(pen.textlength(label,font=font)<1660,"title overflow")
            pen.text(xy,label,font=font,fill=color)
        card_path=d/"source.png"
        card.save(card_path)
        shot=d/"mattermost.png"
        with ZipFile(io.BytesIO(raw)) as z:
            shot.write_bytes(z.read("mattermost-chatops.png"))
        srt=d/"demo.srt"
        ff("-i",base,"-map","0:s:0",srt)
        captions=srt.read_text().rstrip()
        require("00:05:55,000" in captions,"unexpected V7 subtitle timing")
        srt.write_text(captions+
            "\n\n37\n00:05:55,000 --> 00:06:01,000\nMattermost : retour à un LAB source distinct.\n\n"
            "38\n00:06:01,000 --> 00:06:12,000\nLa réponse éphémère affiche deux preuves et une décision de refus.\nAucune exécution de remédiation.\n")
        graph=";".join(f"[{i}:v]setsar=1,format=yuv420p[v{i}]" for i in range(3))+";[v0][v1][v2]concat=n=3:v=1:a=0[v]"
        ff("-i",base,"-loop",1,"-framerate",12,"-t",6,"-i",card_path,
           "-loop",1,"-framerate",12,"-t",11,"-i",shot,"-i",srt,
           "-filter_complex_threads",1,"-filter_complex",graph,"-map","[v]","-map","3:s:0",
           "-c:v","libx264","-preset","veryfast","-crf",18,"-threads",2,"-r",12,
           "-c:s","mov_text","-metadata:s:s:0","language=fra","-movflags","+faststart",out)
    with out.open("rb") as f: digest=file_digest(f,"sha256").hexdigest()
    result=dict(proof,duration_s=372,clip_start_s=355,capture_start_s=361,ci_run=ci,
                source_video_sha256=BASE_SHA256,video_sha256=digest,audio=False,
                narration="NOT_EXPORTED_NO_SUBSTITUTION")
    out.with_suffix(".json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("base","business","capture","out"):
        parser.add_argument(name,type=Path)
    for name in ("business-sha256","capture-sha256","receiver-sha"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--ci-run",type=int,required=True)
    a=parser.parse_args()
    print(json.dumps(append(a.base,a.business,a.capture,a.business_sha256,a.capture_sha256,a.receiver_sha,a.ci_run,a.out),
                     ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
