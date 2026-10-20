import glob,json,os
from faster_whisper import WhisperModel
m=WhisperModel("large-v3",device="cuda",compute_type="float16")
out={}
for f in sorted(glob.glob("reels/*.wav")):
    segs,_=m.transcribe(f,language="en",vad_filter=True)
    out[os.path.basename(f)[:-4]]=" ".join(s.text.strip() for s in segs)
    print(f, out[os.path.basename(f)[:-4]][:200],flush=True)
json.dump(out,open("reel_text.json","w"),indent=1)
