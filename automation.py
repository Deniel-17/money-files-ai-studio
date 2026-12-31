import os, sys, re, json, time, hashlib, subprocess, textwrap, datetime
from pathlib import Path
from urllib.parse import quote
import requests, feedparser, asyncio, edge_tts

ROOT=Path(__file__).parent
OUT=ROOT/"output"; WORK=ROOT/"work"
OUT.mkdir(exist_ok=True); WORK.mkdir(exist_ok=True)
CFG=json.loads((ROOT/"config.json").read_text())
STATE=ROOT/"state.json"
if not STATE.exists(): STATE.write_text('{"seen": []}')
state=json.loads(STATE.read_text())

def clean(s):
    s=re.sub(r"<[^>]+>"," ",s or "")
    s=re.sub(r"\s+"," ",s).strip()
    return s

def choose_story():
    candidates=[]
    now=time.time()
    for url in CFG["feeds"]:
        try:
            feed=feedparser.parse(url)
            for e in feed.entries[:20]:
                title=clean(e.get("title",""))
                summary=clean(e.get("summary","") or e.get("description",""))
                link=e.get("link","")
                if not title or len(summary)<80 or not link: continue
                ident=hashlib.sha256(link.encode()).hexdigest()[:16]
                if ident in state["seen"]: continue
                published=e.get("published_parsed") or e.get("updated_parsed")
                if published and now-time.mktime(published)>CFG["max_story_age_hours"]*3600: continue
                candidates.append((e.get("published_parsed") or (0,)*9,title,summary,link,ident))
        except Exception as ex: print("Feed error:",url,ex)
    if not candidates: raise RuntimeError("No fresh, unprocessed story with a useful summary found.")
    candidates.sort(key=lambda x:x[0],reverse=True)
    _,title,summary,link,ident=candidates[0]
    return {"title":title,"summary":summary,"url":link,"id":ident}

def make_script(story):
    title=story["title"].rstrip(".")
    summary=story["summary"]
    # Trim feed text to avoid long/garbled narration.
    summary=re.split(r"(?<=[.!?])\s+",summary)[0:3]
    summary=" ".join(summary)
    summary=summary[:430].rsplit(" ",1)[0]
    # Avoid claiming the feed excerpt proves more than it says.
    return (f"Here's a business story worth knowing. {title}. "
            f"Here's the key detail: {summary} "
            f"The bigger lesson? In business, the headline is only the beginning. "
            f"Look at the decisions, incentives and consequences behind the story. "
            f"Follow The Money Files for more business stories explained.")

def run(cmd):
    print("RUN", " ".join(map(str,cmd)))
    subprocess.run(cmd,check=True)

async def voice(text,path):
    communicate=edge_tts.Communicate(text,CFG["voice"],rate="+2%")
    await communicate.save(str(path))

def pexels_clips(query):
    key=os.environ.get("PEXELS_API_KEY")
    if not key: raise RuntimeError("Missing PEXELS_API_KEY repository secret.")
    r=requests.get("https://api.pexels.com/videos/search",
        headers={"Authorization":key},
        params={"query":query,"orientation":"portrait","per_page":CFG["pexels_per_page"]},timeout=30)
    r.raise_for_status()
    videos=r.json().get("videos",[])
    chosen=[]
    for v in videos:
        files=sorted(v.get("video_files",[]),key=lambda x:(x.get("width",0),x.get("height",0)),reverse=True)
        file=next((f for f in files if f.get("width",0)>=720 and f.get("file_type")=="video/mp4"),None)
        if file:
            chosen.append(file["link"])
        if len(chosen)>=3: break
    if not chosen: raise RuntimeError("Pexels returned no usable portrait MP4 clips for: "+query)
    return chosen

def render(story,script):
    audio=WORK/"voice.mp3"; srt=WORK/"captions.srt"; clips=[]
    asyncio.run(voice(script,audio))
    # Derive broad search terms from headline; footage is illustrative.
    words=re.findall(r"[A-Za-z]{4,}",story["title"])
    stop={"with","from","after","into","over","what","when","this","that","have","will","says","said","company","business"}
    query=" ".join([w for w in words if w.lower() not in stop][:4]) or "business office finance"
    try: urls=pexels_clips(query)
    except Exception: urls=pexels_clips("business office finance")
    for i,u in enumerate(urls):
        p=WORK/f"clip{i}.mp4"
        rr=requests.get(u,timeout=90); rr.raise_for_status(); p.write_bytes(rr.content); clips.append(p)
    # Concatenate clips into a silent portrait bed, looping short clips if needed.
    concat=WORK/"clips.txt"
    concat.write_text("".join(f"file '{p.resolve()}'\n" for p in clips))
    bed=WORK/"bed.mp4"
    run(["ffmpeg","-y","-f","concat","-safe","0","-i",str(concat),"-an","-vf",
         "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,setsar=1,fps=30",
         "-t",str(CFG["video_seconds"]),"-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p",str(bed)])
    # Word-group captions with approximate timings; final audio duration is measured.
    probe=subprocess.check_output(["ffprobe","-v","error","-show_entries","format=duration","-of","default=nw=1:nk=1",str(audio)],text=True)
    duration=float(probe.strip())
    words=script.split(); groups=[" ".join(words[i:i+6]) for i in range(0,len(words),6)]
    def stamp(sec):
        ms=int(sec*1000); h=ms//3600000; ms%=3600000; m=ms//60000; ms%=60000; s=ms//1000; ms%=1000
        return f"{h:02}:{m:02}:{s:02},{ms:03}"
    with srt.open("w") as f:
        for i,g in enumerate(groups):
            a=duration*i/len(groups); b=duration*(i+1)/len(groups)
            f.write(f"{i+1}\n{stamp(a)} --> {stamp(b)}\n{g}\n\n")
    safe_srt=str(srt.resolve()).replace("\\","/").replace(":","\\:")
    final=OUT/(datetime.datetime.utcnow().strftime("%Y%m%d")+"_"+story["id"]+".mp4")
    run(["ffmpeg","-y","-stream_loop","-1","-i",str(bed),"-i",str(audio),"-vf",
         f"subtitles='{safe_srt}':force_style='FontName=DejaVu Sans,FontSize=18,PrimaryColour=&H00FFFFFF,OutlineColour=&H00101010,BorderStyle=1,Outline=3,Shadow=1,Alignment=2,MarginV=170'",
         "-map","0:v:0","-map","1:a:0","-t",str(min(duration,CFG["video_seconds"])),"-c:v","libx264","-preset","veryfast","-crf","22","-c:a","aac","-b:a","160k","-movflags","+faststart",str(final)])
    (OUT/"latest.txt").write_text(str(final.name))
    (WORK/"metadata.json").write_text(json.dumps({"title":story["title"][:95],"description":f"{story['summary']}\n\nSource: {story['url']}\n\nFollow The Money Files for more business stories explained.","tags":["business","money","brands","finance","shorts","TheMoneyFiles"],"source":story["url"],"script":script},indent=2))
    state["seen"].append(story["id"]); state["seen"]=state["seen"][-500:]
    STATE.write_text(json.dumps(state,indent=2))
    print("Rendered:",final)

def upload():
    token=json.loads(os.environ["YOUTUBE_TOKEN_JSON"])
    meta=json.loads((WORK/"metadata.json").read_text())
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaFileUpload
    from google.oauth2.credentials import Credentials
    creds=Credentials.from_authorized_user_info(token,scopes=["https://www.googleapis.com/auth/youtube.upload"])
    yt=build("youtube","v3",credentials=creds)
    name=(OUT/"latest.txt").read_text().strip()
    body={"snippet":{"title":meta["title"][:95],"description":meta["description"][:5000],"tags":meta["tags"],"categoryId":"27"},"status":{"privacyStatus":os.getenv("YOUTUBE_PRIVACY","private"),"selfDeclaredMadeForKids":False}}
    result=yt.videos().insert(part="snippet,status",body=body,media_body=MediaFileUpload(str(OUT/name),mimetype="video/mp4",resumable=True)).execute()
    print("YouTube upload complete:",result.get("id"))

if __name__=="__main__":
    if len(sys.argv)<2: raise SystemExit("Use: build or upload")
    if sys.argv[1]=="build":
        if not os.environ.get("PEXELS_API_KEY"): raise SystemExit("Set PEXELS_API_KEY in GitHub Actions secrets.")
        story=choose_story(); print("Selected:",story["title"])
        script=make_script(story); print("SCRIPT:",script)
        render(story,script)
    elif sys.argv[1]=="upload":
        if not os.environ.get("YOUTUBE_TOKEN_JSON"): raise SystemExit("Missing YOUTUBE_TOKEN_JSON.")
        # Google client is installed only for upload.
        upload()
