"""Append the installed GLPI chapter to the exact V5, never invent a screenshot.

Requires Python/Pillow, FFmpeg and the installed receipt auditors from release-lab.
"""
import argparse
from hashlib import sha256
import io
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image, ImageDraw, ImageFont
from audit_installed_incident_receipts import audit, MAX_ZIP
from audit_installed_glpi_capture import verify_capture, MAX_CAPTURE

V5 = "1b50e344d92a38b79e1dc05429986dfae88434d975b23d97ed71df52af355fcb"
SIZE = (1920,1080)
FPS = 12
START = 304
DURATIONS = (10,11,11,11)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def bounded(path, size):
    with path.open("rb") as file:
        data=file.read(size+1)
    require(0<len(data)<=size, "input size")
    return data


def ff(*args):
    subprocess.run(["ffmpeg","-v","error","-nostdin",*map(str,args)],check=True,timeout=600)


def card(path, kicker, title, lead, notes):
    board=Image.new("RGB",SIZE,"#101a29")
    d=ImageDraw.Draw(board)
    fonts="/usr/share/fonts/truetype/dejavu/"
    small=ImageFont.truetype(fonts+"DejaVuSans.ttf",30)
    medium=ImageFont.truetype(fonts+"DejaVuSans.ttf",44)
    large=ImageFont.truetype(fonts+"DejaVuSans-Bold.ttf",68)
    d.rectangle((95,186,101,882),fill="#62ddca")
    for pos,value,font,color in [
        ((145,190),kicker,small,"#62ddca"),((145,280),title,large,"#f8fbff"),
        ((145,425),lead,medium,"#d1e8fa"),
        ((145,625),notes[0],small,"#aac6db"),((145,690),notes[1],small,"#aac6db"),
    ]:
        require(d.textlength(value,font=font)<SIZE[0]-pos[0]-95,"title card overflow")
        d.text(pos,value,font=font,fill=color)
    board.save(path)


def render(base,business_zip,capture_zip,business_hash,capture_hash,receiver_sha,run_ci,subtitles,out):
    require(not out.exists() and out.suffix==".mp4","new MP4 destination required")
    require(sha256(bounded(base,64*1024*1024)).hexdigest()==V5,"unexpected V5 bytes")
    business=audit(bounded(business_zip,MAX_ZIP),business_hash,receiver_sha,glpi=True)
    capture_bytes=bounded(capture_zip,MAX_CAPTURE)
    shot=verify_capture(capture_bytes,capture_hash,business)
    tail=bounded(subtitles,5*1024).decode("utf-8").strip()
    require(tail.startswith("32\n00:05:04,000 --> ") and "00:05:47,000" in tail,"subtitle timing")
    with TemporaryDirectory() as working:
        temp=Path(working)
        base_sub=temp/"v5.srt"
        ff("-i",base,"-map","0:s:0",base_sub)
        merged_sub=temp/"merged.srt"
        merged_sub.write_text(base_sub.read_text().rstrip()+"\n\n"+tail+"\n",encoding="utf-8")
        frames=[temp/f"{i}.png" for i in range(4)]
        kicker="AIOPS V3  /  LAB INSTALLÉ  /  DONNÉES SYNTHÉTIQUES"
        byline=f"CI {run_ci}   ·   {receiver_sha[:12]}   ·   {business['run_id']}"
        card(frames[0],kicker,"Vingt services, un incident","13 services techniques + 7 services complémentaires",
             (byline,"Séquence distincte des incidents historiques de la vidéo."))
        card(frames[1],kicker,"Une seule identité","n8n  →  GAMMA  →  PostgreSQL  →  GLPI",
             (byline,"Deux empreintes de preuve concordantes."))
        with ZipFile(io.BytesIO(capture_bytes)) as archive:
            frames[2].write_bytes(archive.read("glpi-ticket.png"))
        card(frames[3],kicker,"Rejeu refusé","Aucune action de remédiation soumise",
             (byline,"Ticket GLPI natif, relecture REST inchangée."))
        # Concatenate encoded streams using one decode/encode pass to keep uniform
        # picture timing without altering the source screenshots' dimensions.
        files=[]
        for img, seconds in zip(frames,DURATIONS,strict=True):
            files.extend(("-loop","1","-framerate",FPS,"-t",seconds,"-i",img))
        graphs=";".join(f"[{i}:v]setsar=1,format=yuv420p[v{i}]" for i in range(5))
        graphs+=";"+"".join(f"[v{i}]" for i in range(5))+"concat=n=5:v=1:a=0[v]"
        ff("-i",base,*files,"-i",merged_sub,"-filter_complex_threads",1,"-filter_complex",graphs,
           "-map","[v]","-map","5:s:0","-c:v","libx264","-preset","veryfast","-crf",18,"-threads",2,
           "-r",FPS,"-c:s","mov_text","-metadata:s:s:0","language=fra","-movflags","+faststart",out)
    with out.open("rb") as f:
        output_hash=__import__("hashlib").file_digest(f,"sha256").hexdigest()
    result={"classification":"V5_WITH_VERIFIED_INSTALLED_GLPI_CHAPTER",
            "source_video_sha256":V5,"video_sha256":output_hash,"duration_s":START+sum(DURATIONS),
            "chapter_start_s":START,"lab_run_id":shot["run_id"],"glpi_ticket_id":shot["ticket_id"],
            "capture_png_sha256":shot["png_sha256"],"receiver_sha":receiver_sha,
            "ci_run_id":run_ci,"audio":False,"narration":"NOT_EXPORTED_NO_SUBSTITUTION"}
    out.with_suffix(".json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ("base","business_zip","capture_zip","subtitles","out"):
        parser.add_argument(name,type=Path)
    for name in ("business-sha256","capture-sha256","receiver-sha"):
        parser.add_argument("--"+name,required=True)
    parser.add_argument("--ci-run",required=True,type=int)
    args=parser.parse_args()
    print(json.dumps(render(args.base,args.business_zip,args.capture_zip,args.business_sha256,
          args.capture_sha256,args.receiver_sha,args.ci_run,args.subtitles,args.out),indent=2))


if __name__=="__main__":
    main()
