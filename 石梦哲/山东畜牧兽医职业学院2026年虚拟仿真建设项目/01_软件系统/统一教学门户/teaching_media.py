"""Project-local teaching media archive with owner and submission access checks."""
from datetime import datetime, timezone
from hashlib import sha256
import json
from shutil import copyfile
from threading import Lock, Timer
from time import monotonic
from urllib.parse import parse_qs, quote, urlsplit
from uuid import uuid4

from start_platform import project_path

EXTENSIONS = {"image/jpeg":".jpg","video/mp4":".mp4","video/webm":".webm"}
LIMIT = 64 * 1024 * 1024
CATEGORIES = {"lecture":"课堂资源","practice":"实训资料","assignment":"作业提交"}


class MediaArchive:
    def __init__(self, directory):
        self.directory = project_path(directory)
        self.commit_lock = Lock()
        self.live_lock = Lock()
        self.broadcasts = {}

    def _expire_live(self, class_id, stream):
        with self.live_lock:
            current = self.broadcasts.get(class_id)
            if current is None or current["id"] != stream:
                return
            remaining = current["until"] - monotonic()
            if remaining <= 0:
                del self.broadcasts[class_id]
            else:
                self._schedule_expiry(class_id, stream, remaining)

    def _schedule_expiry(self, class_id, stream, delay):
        timer = Timer(delay, self._expire_live, (class_id, stream))
        timer.daemon = True
        timer.start()

    def live(self, request, route, actor, classes):
        """Keep only the latest classroom frame, without adding to the archive."""
        args = parse_qs(urlsplit(request.path).query)
        class_id = int(args.get("class", ["0"])[0])
        teacher = classes.get(class_id)
        if teacher is None:
            raise PermissionError("请选择本人任教或已加入的班级")
        if request.command == "GET" and route == "live/frame":
            with self.live_lock:
                room = self.broadcasts.get(class_id)
                if not room or room["teacher"] != teacher or room["until"] <= monotonic():
                    raise LookupError("当前班级暂无共享画面")
                frame, sequence = room["frame"], room["sequence"]
            if not frame:
                raise LookupError("教师正在准备画面，请稍后加入")
            request.send_response(200)
            request.send_header("Cache-Control", "private, no-store")
            request.send_header("Content-Type", "image/jpeg")
            request.send_header("X-Content-Type-Options", "nosniff")
            request.send_header("Content-Length", str(len(frame)))
            request.send_header("X-Frame-Number", str(sequence))
            request.end_headers()
            request.wfile.write(frame)
            return
        if request.command != "POST" or actor["role"] != "teacher" or actor["id"] != teacher:
            raise PermissionError("只有任课教师可以共享本班画面")
        size = int(request.headers.get("Content-Length", 0))
        if route == "live/frame":
            if request.headers.get_content_type() != "image/jpeg" or not 12 <= size <= 1024 * 1024:
                raise ValueError("共享画面须为 1 MiB 以内的 JPEG")
            frame = request.rfile.read(size)
            if len(frame) != size or not self._signature("image/jpeg", frame) or not frame.endswith(b"\xff\xd9"):
                raise ValueError("共享画面不完整")
        elif route not in ("live/start", "live/stop") or size:
            raise ValueError("课堂共享操作无效")
        with self.live_lock:
            room = self.broadcasts.get(class_id)
            if route == "live/start":
                if room and room["teacher"] == teacher and room["until"] > monotonic():
                    raise ValueError("本班已在共享，请先在原窗口停止共享")
                stream = uuid4().hex
                self.broadcasts[class_id] = dict(id=stream, teacher=teacher, frame=None,
                                                 sequence=0, until=monotonic()+12)
                self._schedule_expiry(class_id, stream, 12)
                result = {"stream": stream}
            elif (not room or room["teacher"] != teacher or room["until"] <= monotonic()
                  or room["id"] != request.headers.get("X-Class-Stream")):
                raise LookupError("共享已结束，请重新开始")
            elif route == "live/stop":
                del self.broadcasts[class_id]
                result = {"stopped": True}
            else:
                room.update(frame=frame, sequence=room["sequence"]+1, until=monotonic()+12)
                result = {"sequence": room["sequence"]}
        return request.reply(200, result)

    def _entries(self):
        if not self.directory.is_dir():
            return
        for path in self.directory.glob("*.json"):
            if len(path.stem) != 32:
                continue
            try:
                yield json.loads(project_path(path).read_bytes())
            except (OSError, ValueError):
                continue

    def _permitted(self, row, actor, assignments):
        return (self._editable(row, actor)
                or (assignments and row["category"] == "assignment" and row["owner"] in assignments))

    @staticmethod
    def _editable(row, actor):
        return row["owner"] == actor["id"] or actor["role"] == "admin"

    def _metadata(self, item):
        if len(item)!=32 or any(char not in "0123456789abcdef" for char in item):
            raise LookupError("资源不存在")
        meta = project_path(self.directory / (item+".json"))
        if not meta.is_file():
            raise LookupError("资源不存在")
        return meta, json.loads(meta.read_bytes())

    def handle(self, request, route, actor, assignments, classrooms=()):
        if request.command == "GET" and route == "catalog":
            trash = parse_qs(urlsplit(request.path).query).get("trash") == ["1"]
            records = [row for row in self._entries()
                       if bool(row.get("deleted")) == trash and
                       (self._editable(row, actor) if trash else self._permitted(row, actor, assignments))]
            records=sorted(records,key=lambda row:row["created"],reverse=True)[:300]
            records=[{**row,"editable":self._editable(row, actor),
                      "submitter":assignments.get(row["owner"]) if row["category"]=="assignment" else None}
                     for row in records]
            return request.reply(200, {"items":records,"limit":LIMIT,"categories":CATEGORIES,
                                       "assignmentInbox":actor["role"]=="teacher",
                                       "classrooms":classrooms,
                                       "canMonitor":actor["role"] in ("teacher","admin")})
        if request.command == "GET" and route.startswith(("file/", "download/")):
            action, item = route.split("/", 1)
            _, row = self._metadata(item)
            if row.get("deleted") or not self._permitted(row,actor,assignments):
                raise LookupError("资源不存在")
            path = project_path(self.directory / (item+EXTENSIONS[row["mime"]]))
            name = None
            if action == "download":
                title = "".join(char if ord(char) >= 32 and char not in '\\/:*?"<>|\x7f'
                                else "_" for char in row["title"]).strip(" .")
                name = (title or "示教资源") + EXTENSIONS[row["mime"]]
            return self._send(request,path,row["mime"],name)
        if request.command == "POST" and route.startswith("manage/"):
            return self._manage(request, route.removeprefix("manage/"), actor)
        if request.command != "POST" or route != "upload":
            raise LookupError("接口不存在")
        if actor["role"] not in ("student","teacher","admin"):
            raise PermissionError("当前角色无权归档")
        args = parse_qs(urlsplit(request.path).query)
        name = args.get("title",[""])[0].strip()
        category = args.get("category",[""])[0]
        token = args.get("upload_token", [""])[0]
        if token and (len(token) != 32 or any(char not in "0123456789abcdef" for char in token)):
            raise ValueError("归档重试标识无效")
        batch = args.get("collection", [""])[0]
        if batch:
            class_id = int(args.get("class_id", ["0"])[0])
            channel = int(args.get("channel", ["0"])[0])
            if actor["role"] != "teacher" or not any(row["id"] == class_id for row in classrooms):
                raise PermissionError("仅限任课教师收取本班作业")
            if (category != "assignment" or not 1 <= channel <= 8 or not token
                    or len(batch) != 32 or any(c not in "0123456789abcdef" for c in batch)):
                raise ValueError("收取作业的批次、画面编号或归档分类无效")
            name = f"作业 {batch[:12].upper()}-{channel:02d} · {name}"
        mime = request.headers.get_content_type()
        size = int(request.headers.get("Content-Length",0))
        if not 1<=len(name)<=100 or category not in CATEGORIES or mime not in EXTENSIONS or not 12<=size<=LIMIT:
            raise ValueError("标题、分类或媒体格式无效，文件上限 64 MiB")
        prefix = request.rfile.read(12)
        if not self._signature(mime,prefix):
            raise ValueError("文件格式与媒体类型不匹配")
        self.directory.mkdir(parents=True,exist_ok=True)
        item = sha256(f"{actor['id']}:{token}".encode()).hexdigest()[:32] if token else uuid4().hex
        path = project_path(self.directory/(item+EXTENSIONS[mime]))
        partial = project_path(self.directory/(uuid4().hex+".upload"))
        manifest = project_path(self.directory/(item+".json"))
        checksum = sha256(prefix)
        metadata = {"id":item,"owner":actor["id"],"category":category,"title":name,"mime":mime,
                    "bytes":size,"created":datetime.now(timezone.utc).isoformat()}
        if batch:
            metadata.update(collection=batch, class_id=class_id, channel=channel)
        try:
            with partial.open("xb") as output:
                output.write(prefix)
                remaining = size-len(prefix)
                while remaining:
                    chunk = request.rfile.read(min(remaining,128*1024))
                    if not chunk:
                        raise ValueError("媒体上传中断")
                    output.write(chunk)
                    checksum.update(chunk)
                    remaining -= len(chunk)
            metadata["sha256"] = checksum.hexdigest()
            with self.commit_lock:
                if manifest.is_file():
                    saved = json.loads(manifest.read_bytes())
                    keys = ("owner", "category", "title", "mime", "bytes", "sha256", "collection", "class_id", "channel")
                    if not path.is_file() or any(saved.get(k) != metadata[k] for k in keys):
                        raise ValueError("该归档重试标识已用于其他内容")
                    status, metadata = 200, saved
                else:
                    staging = manifest.with_suffix(".pending")
                    try:
                        staging.write_text(json.dumps(metadata,ensure_ascii=False),encoding="utf-8")
                        partial.replace(path)
                        staging.replace(manifest)
                    except BaseException:
                        staging.unlink(missing_ok=True)
                        path.unlink(missing_ok=True)
                        raise
                    status = 201
        finally:
            partial.unlink(missing_ok=True)
        return request.reply(status,metadata)

    def _manage(self, request, item, actor):
        if actor["role"] not in ("student","teacher","admin"):
            raise PermissionError("当前角色无权管理归档")
        size = int(request.headers.get("Content-Length", 0))
        if not 2 <= size <= 4096 or request.headers.get_content_type() != "application/json":
            raise ValueError("归档操作格式无效")
        data = json.loads(request.rfile.read(size))
        if not isinstance(data, dict):
            raise ValueError("归档操作格式无效")
        action = data.get("action")
        if action not in ("edit", "copy", "trash", "restore"):
            raise ValueError("未知归档操作")
        with self.commit_lock:
            meta, row = self._metadata(item)
            if not self._editable(row, actor):
                raise LookupError("资源不存在")
            if action == "restore":
                row.pop("deleted", None)
            elif row.get("deleted"):
                raise LookupError("资源已移入回收站")
            elif action == "trash":
                row["deleted"] = True
            else:
                title, category = data.get("title"), data.get("category")
                if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100 or category not in tuple(CATEGORIES):
                    raise ValueError("标题或分类无效")
                row["title"], row["category"] = title.strip(), category
                if action == "copy":
                    return request.reply(201, self._copy(item, row, actor))
            self._replace_metadata(meta, row)
        return request.reply(200, row)

    @staticmethod
    def _replace_metadata(path, row):
        staging = project_path(path.with_suffix(".pending"))
        try:
            staging.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)

    def _copy(self, item, row, actor):
        copied = {**row, "id":uuid4().hex, "owner":actor["id"], "created":datetime.now(timezone.utc).isoformat()}
        suffix = EXTENSIONS[row["mime"]]
        original = project_path(self.directory / (item+suffix))
        target = project_path(self.directory / (copied["id"]+suffix))
        try:
            copyfile(original, target)
            self._replace_metadata(project_path(target.with_suffix(".json")), copied)
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        return copied

    @staticmethod
    def _signature(mime, prefix):
        return (mime=="image/jpeg" and prefix.startswith(bytes.fromhex("ffd8ff"))
                or mime=="video/mp4" and prefix[4:8]==b"ftyp"
                or mime=="video/webm" and prefix.startswith(bytes.fromhex("1a45dfa3")))

    @staticmethod
    def _send(request,path,mime,download_name=None):
        if not path.is_file():
            raise LookupError("资源文件不存在")
        size = path.stat().st_size
        start,end = 0,size-1
        header = request.headers.get("Range")
        if header:
            try:
                unit,part=header.split("=",1)
                first,last=part.split("-",1)
                if unit!="bytes" or not first:
                    raise ValueError
                start=int(first)
                end=min(size-1,int(last)) if last else size-1
                if not 0<=start<=end:
                    raise ValueError
            except ValueError:
                request.send_response(416)
                request.send_header("Content-Range",f"bytes */{size}")
                request.send_header("Content-Length","0")
                request.end_headers()
                return
        request.send_response(206 if header else 200)
        request.send_header("Content-Type",mime)
        request.send_header("Content-Length",str(end-start+1))
        request.send_header("Accept-Ranges","bytes")
        request.send_header("Cache-Control","private, no-store")
        request.send_header("X-Content-Type-Options","nosniff")
        if download_name:
            request.send_header("Content-Disposition", "attachment; filename*=UTF-8''" + quote(download_name, safe=""))
        if header:
            request.send_header("Content-Range",f"bytes {start}-{end}/{size}")
        request.end_headers()
        with path.open("rb") as source:
            source.seek(start)
            remaining=end-start+1
            while remaining:
                chunk=source.read(min(remaining,128*1024))
                if not chunk:
                    break
                request.wfile.write(chunk)
                remaining-=len(chunk)
