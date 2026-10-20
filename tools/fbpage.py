"""Texas Trial Tracker Facebook Page through the Graph API (no browser).

Token: C:\\Users\\natha\\.secrets\\fb_page_token.txt (never-expiring Page token for
app "TTT Page Poster", made 2026-10-11). Never print it.

Usage:
  python fbpage.py info
  python fbpage.py reels [N]                        recent published reels/videos
  python fbpage.py scheduled                        scheduled reels/videos
  python fbpage.py reel VIDEO "caption" --at "2026-10-19 19:00" [--cover JPG]
  python fbpage.py video VIDEO "caption" --at "2026-10-19 12:00"   long-form full hearing
  python fbpage.py story VIDEO                      video story, plays right away
  python fbpage.py story-from VIDEO_ID              story from a reel already on the Page
  python fbpage.py comments POST_ID                 comments on a post/reel
  python fbpage.py comment POST_OR_COMMENT_ID "text"  comment/reply as the Page
  python fbpage.py reply COMMENT_ID "text"
  python fbpage.py like COMMENT_ID
  python fbpage.py hide COMMENT_ID
Times are America/Chicago.
"""
import json, os, sys, time, datetime, argparse, subprocess
from zoneinfo import ZoneInfo
import urllib.request, urllib.parse

PAGE_ID = "1356264307565892"
V = "v25.0"
G = f"https://graph.facebook.com/{V}"
TOKEN = open(os.path.join(os.environ.get("BOYD_SECRETS_DIR") or os.path.join(os.path.expanduser("~"), ".secrets"),
                          "fb_page_token.txt")).read().strip()
CT = ZoneInfo("America/Chicago")


def call(method, path, params=None, data=None, headers=None, url=None):
    params = dict(params or {})
    if url is None:
        params["access_token"] = TOKEN
        url = f"{G}/{path}?" + urllib.parse.urlencode(params)
    body = None
    if data is not None and not isinstance(data, (bytes, bytearray)):
        body = urllib.parse.urlencode(data).encode()
    elif data is not None:
        body = data
    req = urllib.request.Request(url, data=body, method=method, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        raise SystemExit(f"API error {e.code}: {e.read().decode()[:600]}")


def upload_video(start_path, file_path, extra_finish):
    """Resumable upload used by /video_reels and /video_stories."""
    s = call("POST", start_path, data={"upload_phase": "start"})
    vid = s["video_id"]
    size = os.path.getsize(file_path)
    with open(file_path, "rb") as f:
        blob = f.read()
    call("POST", None, data=blob, url=s.get("upload_url") or
         f"https://rupload.facebook.com/video-upload/{V}/{vid}",
         headers={"Authorization": f"OAuth {TOKEN}", "offset": "0",
                  "file_size": str(size)})
    fin = {"upload_phase": "finish", "video_id": vid}
    fin.update(extra_finish)
    r = call("POST", start_path, data=fin)
    return vid, r


def cmd_info(a):
    p = call("GET", PAGE_ID, {"fields": "name,followers_count,fan_count"})
    print(json.dumps(p, indent=1))


def cmd_reels(a):
    r = call("GET", f"{PAGE_ID}/video_reels",
             {"fields": "id,description,created_time,length", "limit": a.n})
    for v in r.get("data", []):
        print(v["id"], v.get("created_time", "")[:16], round(v.get("length", 0)),
              "s |", (v.get("description") or "")[:70])


def cmd_scheduled(a):
    # Scheduled reels show up as unpublished videos (drafts too); the API does
    # not return their publish time here, so Business Suite stays the place to
    # read exact times.
    r = call("GET", f"{PAGE_ID}/videos",
             {"fields": "id,description,published", "limit": 50})
    for v in r.get("data", []):
        if not v.get("published"):
            print(v["id"], "| unpublished |", (v.get("description") or "")[:70])


def cmd_reel(a):
    when = datetime.datetime.strptime(a.at, "%Y-%m-%d %H:%M").replace(tzinfo=CT)
    vid, r = upload_video(f"{PAGE_ID}/video_reels", a.video, {
        "video_state": "SCHEDULED",
        "scheduled_publish_time": str(int(when.timestamp())),
        "description": a.caption,
    })
    if a.cover:
        set_cover(vid, a.cover)
    print(json.dumps({"video_id": vid, "scheduled": when.isoformat(), "result": r}))


def cmd_video(a):
    """Long-form ("full hearing") video, scheduled, uploaded in chunks."""
    when = datetime.datetime.strptime(a.at, "%Y-%m-%d %H:%M").replace(tzinfo=CT)
    gv = f"https://graph-video.facebook.com/{V}/{PAGE_ID}/videos"
    size = os.path.getsize(a.video)
    s = call("POST", None, url=gv, data={"access_token": TOKEN, "upload_phase": "start",
                                          "file_size": str(size)})
    sess, start, end = s["upload_session_id"], int(s["start_offset"]), int(s["end_offset"])
    video_id = s.get("video_id")
    with open(a.video, "rb") as f:
        while start < end:
            f.seek(start)
            chunk = f.read(end - start)
            bnd = "----ttt" + str(start)
            parts = []
            for k, v in {"access_token": TOKEN, "upload_phase": "transfer",
                         "upload_session_id": sess, "start_offset": str(start)}.items():
                parts.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n".encode())
            parts.append(f"--{bnd}\r\nContent-Disposition: form-data; name=\"video_file_chunk\"; "
                         f"filename=\"chunk\"\r\nContent-Type: application/octet-stream\r\n\r\n".encode()
                         + chunk + f"\r\n--{bnd}--\r\n".encode())
            r = call("POST", None, url=gv, data=b"".join(parts),
                     headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})
            start, end = int(r["start_offset"]), int(r["end_offset"])
    r = call("POST", None, url=gv, data={
        "access_token": TOKEN, "upload_phase": "finish", "upload_session_id": sess,
        "description": a.caption, "published": "false",
        "scheduled_publish_time": str(int(when.timestamp()))})
    if a.cover and video_id:
        set_cover(video_id, a.cover)
    print(json.dumps({"video_id": video_id, "scheduled": when.isoformat(), "result": r}))


def set_cover(video_id, jpg):
    with open(jpg, "rb") as f:
        img = f.read()
    bnd = "----ttt" + str(int(time.time()))
    body = (f"--{bnd}\r\nContent-Disposition: form-data; name=\"is_preferred\"\r\n\r\ntrue\r\n"
            f"--{bnd}\r\nContent-Disposition: form-data; name=\"source\"; filename=\"cover.jpg\"\r\n"
            f"Content-Type: image/jpeg\r\n\r\n").encode() + img + f"\r\n--{bnd}--\r\n".encode()
    call("POST", f"{video_id}/thumbnails", data=body,
         headers={"Content-Type": f"multipart/form-data; boundary={bnd}"})


def cmd_story(a):
    """Video story that plays immediately. Facebook story videos max out
    around 60 s, so longer files are cut to the first 59 s."""
    path = a.video
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", path], capture_output=True, text=True).stdout or 0)
    if dur > 59.5:
        cut = os.path.join(os.environ.get("TEMP", "."), "ttt_story_cut.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", path, "-t", "59", "-c:v", "libx264",
                        "-crf", "20", "-c:a", "aac", "-movflags", "+faststart", cut], check=True)
        path = cut
    vid, r = upload_video(f"{PAGE_ID}/video_stories", path, {})
    print(json.dumps({"video_id": vid, "result": r}))


def cmd_story_from(a):
    """Story from a reel already on the Page: downloads its video via the API."""
    src = call("GET", a.video_id, {"fields": "source"}).get("source")
    if not src:
        raise SystemExit("no downloadable source for that video")
    tmp = os.path.join(os.environ.get("TEMP", "."), f"ttt_story_src_{a.video_id}.mp4")
    urllib.request.urlretrieve(src, tmp)
    a.video = tmp
    cmd_story(a)
    os.remove(tmp)


def cmd_comment(a):
    """Comment as the Page on a post/reel, or reply to a comment (same endpoint)."""
    print(call("POST", f"{a.target}/comments", data={"message": a.text}))


def cmd_comments(a):
    r = call("GET", f"{a.post}/comments",
             {"fields": "id,from{name},message,created_time,like_count,comment_count,is_hidden",
              "filter": "stream", "limit": 100})
    for c in r.get("data", []):
        print(c["id"], c.get("created_time", "")[:16], "|", (c.get("from") or {}).get("name", "?"),
              "|", (c.get("message") or "").replace("\n", " ")[:120])


def cmd_reply(a):
    print(call("POST", f"{a.comment}/comments", data={"message": a.text}))


def cmd_like(a):
    print(call("POST", f"{a.comment}/likes"))


def cmd_hide(a):
    print(call("POST", a.comment, data={"is_hidden": "true"}))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    sp.add_parser("info").set_defaults(f=cmd_info)
    p = sp.add_parser("reels"); p.add_argument("n", nargs="?", default=10, type=int); p.set_defaults(f=cmd_reels)
    sp.add_parser("scheduled").set_defaults(f=cmd_scheduled)
    p = sp.add_parser("reel"); p.add_argument("video"); p.add_argument("caption")
    p.add_argument("--at", required=True); p.add_argument("--cover"); p.set_defaults(f=cmd_reel)
    p = sp.add_parser("video"); p.add_argument("video"); p.add_argument("caption")
    p.add_argument("--at", required=True); p.add_argument("--cover"); p.set_defaults(f=cmd_video)
    p = sp.add_parser("story"); p.add_argument("video"); p.set_defaults(f=cmd_story)
    p = sp.add_parser("story-from"); p.add_argument("video_id"); p.set_defaults(f=cmd_story_from)
    p = sp.add_parser("comment"); p.add_argument("target"); p.add_argument("text"); p.set_defaults(f=cmd_comment)
    p = sp.add_parser("comments"); p.add_argument("post"); p.set_defaults(f=cmd_comments)
    p = sp.add_parser("reply"); p.add_argument("comment"); p.add_argument("text"); p.set_defaults(f=cmd_reply)
    p = sp.add_parser("like"); p.add_argument("comment"); p.set_defaults(f=cmd_like)
    p = sp.add_parser("hide"); p.add_argument("comment"); p.set_defaults(f=cmd_hide)
    a = ap.parse_args(); a.f(a)
