from __future__ import annotations
import json, os, time
from pathlib import Path
import requests

class Publisher:
    def __init__(self, factory):
        self.f = factory
        self.cfg = factory.config

    def _mark_attempt_started(self, job: dict, platform: str) -> None:
        # Persist before making the remote request. If the process crashes after
        # the platform accepts the upload but before we receive its response,
        # the next run sees this marker and will not blindly create a duplicate.
        job_id = job.get("id")
        if not job_id:
            return
        with self.f.db() as con:
            row = con.execute("SELECT published_json FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not row:
                return
            try:
                attempts = json.loads(row["published_json"] or "{}")
            except (TypeError, ValueError):
                attempts = {}
            attempts[platform] = {
                "ok": False, "uncertain": True, "attempt_state": "in_progress",
                "error": "Upload attempt started; outcome must be checked on the platform before retrying."
            }
            con.execute("UPDATE jobs SET published_json=? WHERE id=?", (json.dumps(attempts), job_id))

    def _publish_one(self, job: dict, platform: str, previous: dict) -> dict:
        existing = previous.get(platform, {})
        if existing.get("ok") or existing.get("uncertain") or existing.get("attempt_state") == "in_progress":
            return existing
        self._mark_attempt_started(job, platform)
        try:
            result = self.youtube_upload(job) if platform == "youtube" else self.tiktok_upload(job)
            if not result.get("ok"):
                result["uncertain"] = True
                result["error"] = result.get("error") or "Platform response was not a confirmed success; inspect the account before retrying."
            return result
        except Exception as exc:
            return {"ok": False, "uncertain": True,
                    "error": str(exc) + " (Check the destination account before retrying; the platform may have accepted the upload.)"}

    def publish_all(self, job: dict) -> dict:
        result = {}
        platforms = self.cfg.get("platforms", {})
        try:
            previous = json.loads(job.get("published_json") or "{}")
        except (TypeError, ValueError):
            previous = {}
        for name in ("youtube", "tiktok"):
            if platforms.get(name, {}).get("enabled"):
                result[name] = self._publish_one(job, name, previous)
        if not result:
            result["setup"] = {"ok": False, "error": "Enable and authorize at least one platform in Settings."}
        return result

    def youtube_service(self):
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        from googleapiclient.http import MediaFileUpload
        platform = self.cfg["platforms"]["youtube"]
        client = Path(platform.get("client_secrets","youtube-client.json"))
        if not client.is_absolute(): client = self.f.data / client
        token = self.f.data / "youtube-token.json"
        scopes = ["https://www.googleapis.com/auth/youtube.upload","https://www.googleapis.com/auth/youtube.readonly"]
        creds = None
        if token.exists():
            creds = Credentials.from_authorized_user_file(str(token),scopes)
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        if not creds or not creds.valid:
            if not client.exists(): raise RuntimeError(f"Add Google OAuth Desktop credentials at {client}")
            flow = InstalledAppFlow.from_client_secrets_file(str(client),scopes)
            creds = flow.run_local_server(port=0,open_browser=True)
            token.write_text(creds.to_json(),encoding="utf-8")
        return build("youtube","v3",credentials=creds), MediaFileUpload

    def youtube_upload(self, job: dict) -> dict:
        service, media_cls = self.youtube_service()
        platform = self.cfg["platforms"]["youtube"]
        safety = self.cfg.get("publishing_safety", {})
        privacy = "private" if safety.get("test_mode", True) else platform.get("privacy", "private")
        body = {"snippet":{"title":job["title"][:100],"description":job["description"][:5000],"categoryId":"27"},
                "status":{"privacyStatus":privacy,"selfDeclaredMadeForKids":False}}
        media = media_cls(job["video_path"],mimetype="video/mp4",chunksize=8*1024*1024,resumable=True)
        response = service.videos().insert(part="snippet,status",body=body,media_body=media).execute()
        return {"ok":True,"video_id":response["id"],"url":"https://youtube.com/shorts/"+response["id"],
                "privacy_status":(response.get("status") or {}).get("privacyStatus", privacy)}

    def tiktok_upload(self, job: dict) -> dict:
        token = os.getenv("TIKTOK_ACCESS_TOKEN","").strip()
        if not token: raise RuntimeError("Set TIKTOK_ACCESS_TOKEN in the environment after approving video.publish.")
        headers = {"Authorization":f"Bearer {token}","Content-Type":"application/json; charset=UTF-8"}
        base = "https://open.tiktokapis.com"
        creator = requests.post(base+"/v2/post/publish/creator_info/query/",headers=headers,json={},timeout=30)
        creator.raise_for_status()
        info = creator.json().get("data",{})
        options = info.get("privacy_level_options",[])
        safety = self.cfg.get("publishing_safety", {})
        desired = "SELF_ONLY" if safety.get("test_mode", True) else self.cfg["platforms"]["tiktok"].get("privacy", "SELF_ONLY")
        if desired not in options:
            raise RuntimeError("Configured TikTok privacy level is not allowed by this creator account. Choose one of: " + ", ".join(options))
        privacy = desired
        path = Path(job["video_path"])
        size = path.stat().st_size
        chunk = min(10*1024*1024,size)
        init = requests.post(base+"/v2/post/publish/video/init/",headers=headers,json={
            "post_info":{"title":job["title"][:200],"privacy_level":privacy,"disable_duet":False,
                         "disable_stitch":False,"disable_comment":False,"is_aigc":True},
            "source_info":{"source":"FILE_UPLOAD","video_size":size,"chunk_size":chunk,
                           "total_chunk_count":(size+chunk-1)//chunk}
        },timeout=30)
        init.raise_for_status()
        payload = init.json().get("data",{})
        upload_url = payload.get("upload_url")
        publish_id = payload.get("publish_id")
        if not upload_url or not publish_id: raise RuntimeError("TikTok did not return an upload URL and publish ID.")
        with path.open("rb") as stream:
            start = 0
            while True:
                block = stream.read(chunk)
                if not block: break
                end = start + len(block) - 1
                response = requests.put(upload_url,data=block,headers={
                    "Content-Type":"video/mp4","Content-Length":str(len(block)),
                    "Content-Range":f"bytes {start}-{end}/{size}"
                },timeout=180)
                response.raise_for_status()
                start = end + 1
        # TikTok processes uploads asynchronously; the publish ID is not the final post ID.
        status_data = {}
        for _ in range(6):
            time.sleep(5)
            check = requests.post(base+"/v2/post/publish/status/fetch/",headers=headers,
                                  json={"publish_id":publish_id},timeout=30)
            check.raise_for_status()
            status_data = check.json().get("data",{})
            state = status_data.get("status","")
            if state == "FAILED":
                raise RuntimeError("TikTok rejected the post: " + status_data.get("fail_reason","unknown reason"))
            if state == "PUBLISH_COMPLETE":
                post_ids = status_data.get("publicaly_available_post_id",[])
                post_id = str(post_ids[0]) if post_ids else publish_id
                url = ("https://www.tiktok.com/@"+info.get("creator_username","user")+"/video/"+post_id) if post_ids else ""
                return {"ok":True,"video_id":post_id,"publish_id":publish_id,"url":url,"status":state,
                        "privacy_level":privacy}
        return {"ok":True,"video_id":publish_id,"publish_id":publish_id,"url":"",
                "status":status_data.get("status","PROCESSING_UPLOAD"),"privacy_level":privacy,
                "note":"TikTok accepted the upload; processing/moderation is still pending."}

    def fetch_metrics(self, platform: str, video_id: str) -> dict | None:
        if platform == "youtube":
            service,_ = self.youtube_service()
            data = service.videos().list(part="statistics",id=video_id).execute().get("items",[])
            if not data: return None
            s = data[0].get("statistics",{})
            return {"views":int(s.get("viewCount",0)),"likes":int(s.get("likeCount",0)),"comments":int(s.get("commentCount",0)),"shares":0}
        if platform == "tiktok":
            token = os.getenv("TIKTOK_ACCESS_TOKEN","").strip()
            if not token: return None
            headers = {"Authorization":f"Bearer {token}","Content-Type":"application/json"}
            if video_id.startswith("v_pub"):
                state = requests.post("https://open.tiktokapis.com/v2/post/publish/status/fetch/",
                    headers=headers,json={"publish_id":video_id},timeout=30)
                state.raise_for_status()
                post_ids = state.json().get("data",{}).get("publicaly_available_post_id",[])
                if not post_ids: return None
                video_id = str(post_ids[0])
            r = requests.post("https://open.tiktokapis.com/v2/video/query/?fields=id,view_count,like_count,comment_count,share_count",
                headers=headers,json={"filters":{"video_ids":[video_id]}},timeout=30)
            r.raise_for_status()
            items = r.json().get("data",{}).get("videos",[])
            if not items: return None
            v=items[0]
            return {"video_id":video_id,"views":v.get("view_count",0),"likes":v.get("like_count",0),"comments":v.get("comment_count",0),"shares":v.get("share_count",0)}
        return None
