import json, os
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
creds = Credentials.from_authorized_user_info(json.loads(os.environ["YT_TOKEN_JSON"]))
yt = build("youtube", "v3", credentials=creds)
vid = os.environ["VIDEO_ID"]
ACTION = os.environ.get("ACTION", "set")

OLD_DISCLOSURE = "إفصاح: الصوت في هذا الفيديو مولّد بتقنية تحويل النص إلى كلام (صوت اصطناعي)، والرسوم مرسومة بالكود."
NEW_DISCLOSURE = "إفصاح: الصوت مولّد بتقنية تحويل النص إلى كلام (صوت اصطناعي)، والصور والرسوم مولّدة بالذكاء الاصطناعي."

if ACTION == "check":
    info = json.loads(os.environ["YT_TOKEN_JSON"])
    from urllib.parse import urlencode
    q = urlencode({
        "client_id": info["client_id"],
        "redirect_uri": "http://localhost",
        "response_type": "code",
        "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/youtube.force-ssl",
        "access_type": "offline",
        "prompt": "consent",
    })
    print("CONSENT_URL: https://accounts.google.com/o/oauth2/v2/auth?" + q)
    print("TOKEN_KEYS:", sorted(info.keys()))
    print("TOKEN_SCOPES_FIELD:", info.get("scopes") or info.get("scope"))
    print("CREDS_SCOPES:", creds.scopes)
    cur = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
    st, sn = cur["status"], cur["snippet"]
    print("CHECK:", vid)
    print("title:", sn.get("title"))
    print("privacy:", st.get("privacyStatus"), "| madeForKids:", st.get("selfDeclaredMadeForKids"), "| synthetic:", st.get("containsSyntheticMedia"), "| publishAt:", st.get("publishAt"))
    print("DESC_FULL_START")
    print(sn.get("description", ""))
    print("DESC_FULL_END")
elif ACTION == "captions_probe":
    # Dry probe: captions.insert without a media body. 403 insufficientPermissions = scope missing.
    # 400 (media required / validation) = scope accepted, nothing written.
    from googleapiclient.errors import HttpError
    try:
        yt.captions().insert(part="snippet", body={"snippet": {"videoId": vid, "language": "ar", "name": "probe", "isDraft": True}}).execute()
        print("PROBE_RESULT: unexpected success (would have created draft)")
    except HttpError as e:
        print("PROBE_HTTP:", e.resp.status)
        print("PROBE_BODY:", e.content.decode("utf-8")[:600])
elif ACTION == "delete":
    yt.videos().delete(id=vid).execute()
    print("DELETED:", vid)
elif ACTION == "set_full_description":
    # Replace the whole description with the QA-approved text from set_description.json; keep privacy; flag synthetic.
    req = json.load(open("set_description.json", encoding="utf-8"))
    cur = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
    cur["snippet"]["description"] = req["description"]
    cur["status"]["containsSyntheticMedia"] = True
    resp = yt.videos().update(part="snippet,status", body=cur).execute()
    print("DESC_SET:", resp["id"], "| synthetic:", resp["status"].get("containsSyntheticMedia"))
    print("DESC_FULL_START")
    print(resp["snippet"]["description"])
    print("DESC_FULL_END")
elif ACTION == "fix_disclosure":
    # Swap the wrong "code-drawn" disclosure for the AI-generated one and set the altered-content flag.
    cur = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
    desc = cur["snippet"]["description"]
    if OLD_DISCLOSURE in desc:
        cur["snippet"]["description"] = desc.replace(OLD_DISCLOSURE, NEW_DISCLOSURE)
        print("description: old disclosure replaced")
    elif NEW_DISCLOSURE in desc:
        print("description: new disclosure already present")
    else:
        cur["snippet"]["description"] = desc.rstrip() + "\n\n" + NEW_DISCLOSURE
        print("description: WARNING no known disclosure found, appended new one")
    cur["status"]["containsSyntheticMedia"] = True
    resp = yt.videos().update(part="snippet,status", body=cur).execute()
    print("FIXED:", resp["id"], "| synthetic:", resp["status"].get("containsSyntheticMedia"))
    print("DESC_TAIL:", resp["snippet"]["description"][-260:])
elif ACTION == "ai_flag_all":
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    vids = []
    tok = None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
        vids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    print("UPLOADS:", len(vids))
    for i in range(0, len(vids), 50):
        chunk = vids[i:i + 50]
        res = yt.videos().list(part="status", id=",".join(chunk)).execute()
        for it in res["items"]:
            st = it["status"]
            if st.get("containsSyntheticMedia") is True:
                print("OK", it["id"], st.get("privacyStatus"))
                continue
            st["containsSyntheticMedia"] = True
            try:
                r2 = yt.videos().update(part="status", body={"id": it["id"], "status": st}).execute()
                print("FLAGGED", it["id"], r2["status"].get("privacyStatus"), r2["status"].get("containsSyntheticMedia"))
            except Exception as e:
                print("FAIL", it["id"], str(e)[:200])
elif ACTION == "ai_check_all":
    ch = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]
    pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
    vids = []
    tok = None
    while True:
        r = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
        vids += [i["contentDetails"]["videoId"] for i in r["items"]]
        tok = r.get("nextPageToken")
        if not tok:
            break
    print("UPLOADS:", len(vids))
    for i in range(0, len(vids), 50):
        chunk = vids[i:i + 50]
        res = yt.videos().list(part="status,snippet", id=",".join(chunk)).execute()
        for it in res["items"]:
            st = it["status"]
            print("CHK", it["id"], "| privacy:", st.get("privacyStatus"), "| synthetic:", st.get("containsSyntheticMedia"), "|", (it["snippet"].get("title") or "")[:40])
elif ACTION == "captions_off":
    for it in yt.captions().list(part="id,snippet", videoId=vid).execute().get("items", []):
        sn = it.get("snippet") or {}
        if (sn.get("trackKind") or "").lower() == "asr":
            yt.captions().delete(id=it["id"]).execute()
            print("DELETED_ASR", it["id"])
    for it in yt.captions().list(part="id,snippet", videoId=vid).execute().get("items", []):
        sn = it.get("snippet") or {}
        print("LEFT", it["id"], sn.get("trackKind"), sn.get("language"))
    print("OFF_DONE")
elif ACTION == "captions_check":
    for it in yt.captions().list(part="id,snippet", videoId=vid).execute().get("items", []):
        sn = it.get("snippet") or {}
        print("CAP", it["id"], sn.get("trackKind"), sn.get("language"), sn.get("name"))
    print("CAP_DONE")
elif ACTION == "synthetic":
    cur = yt.videos().list(part="status", id=vid).execute()["items"][0]
    st = cur["status"]
    st["containsSyntheticMedia"] = True
    r = yt.videos().update(part="status", body={"id": vid, "status": st}).execute()
    print("SYNTHETIC:", r["status"].get("containsSyntheticMedia"), "| privacy:", r["status"].get("privacyStatus"))
elif ACTION == "upload_file":
    # Upload a prebuilt, QA-passed video committed to the repo; metadata from upload_request.json.
    from googleapiclient.http import MediaFileUpload
    req = json.load(open("upload_request.json", encoding="utf-8"))
    body = {"snippet": {"title": req["title"][:100], "description": req["description"], "tags": req["tags"],
                        "categoryId": "27", "defaultLanguage": "ar", "defaultAudioLanguage": "ar"},
            "status": {"privacyStatus": os.environ.get("PRIVACY", "unlisted"),
                       "selfDeclaredMadeForKids": True, "containsSyntheticMedia": True}}
    r = yt.videos().insert(part="snippet,status", body=body,
                           media_body=MediaFileUpload(req["file"], chunksize=-1, resumable=True))
    resp = None
    while resp is None:
        _, resp = r.next_chunk()
    new_id = resp["id"]
    print("UPLOADED:", new_id, "https://www.youtube.com/watch?v=" + new_id)
    if req.get("thumbnail") and os.path.exists(req["thumbnail"]):
        try:
            _mime = "image/png" if req["thumbnail"].lower().endswith(".png") else "image/jpeg"
            yt.thumbnails().set(videoId=new_id, media_body=MediaFileUpload(req["thumbnail"], mimetype=_mime)).execute()
            print("Thumbnail set")
        except Exception as e:
            print("Thumbnail failed:", e)
    cap = req.get("captions")
    if cap and os.path.exists(cap):
        try:
            yt.captions().insert(part="snippet",
                                 body={"snippet": {"videoId": new_id, "language": "ar", "name": "Arabic", "isDraft": False}},
                                 media_body=MediaFileUpload(cap, mimetype="application/octet-stream")).execute()
            print("Captions uploaded:", cap)
        except Exception as e:
            print("Captions failed:", e)
    try:  # drop auto-generated tracks so only the manual Arabic subtitles remain
        for it in yt.captions().list(part="id,snippet", videoId=new_id).execute().get("items", []):
            kind = (it.get("snippet") or {}).get("trackKind")
            print("TRACK", it["id"], kind, (it.get("snippet") or {}).get("language"))
            if kind == "ASR":
                yt.captions().delete(id=it["id"]).execute()
                print("deleted ASR track", it["id"])
    except Exception as e:
        print("ASR cleanup failed:", e)
else:
    cur = yt.videos().list(part="snippet,status", id=vid).execute()["items"][0]
    _priv = os.environ.get("PRIVACY", "public")
    cur["status"]["privacyStatus"] = _priv
    if _priv == "public":
        cur["status"].pop("publishAt", None)
    resp = yt.videos().update(part="snippet,status", body=cur).execute()
    print("SET:", resp["id"], resp["status"]["privacyStatus"])
