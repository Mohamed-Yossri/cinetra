"""Authenticated callers can serve seekable MP4 without loading it into memory."""

import re
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.utils.http import content_disposition_header, http_date, parse_http_date_safe


class _RangeReader:
    def __init__(self, path, start, length):
        self.stream = path.open("rb")
        self.stream.seek(start)
        self.remaining = length

    def __iter__(self):
        return self

    def __next__(self):
        if self.remaining <= 0:
            self.close()
            raise StopIteration
        data = self.stream.read(min(64 * 1024, self.remaining))
        if not data:
            self.close()
            raise StopIteration
        self.remaining -= len(data)
        return data

    def close(self):
        self.stream.close()


def video_response(request, path, *, filename=None, private=True):
    metadata = path.stat()
    size = metadata.st_size
    etag = f'"{metadata.st_mtime_ns:x}-{size:x}"'
    headers = {"Accept-Ranges": "bytes", "ETag": etag,
               "Last-Modified": http_date(metadata.st_mtime),
               "Cache-Control": "private, no-store" if private else "no-cache"}
    if filename:
        headers["Content-Disposition"] = content_disposition_header(
            request.GET.get("download") == "1", filename)
    requested = request.headers.get("Range", "") if request.method == "GET" else ""
    if_range = request.headers.get("If-Range")
    if if_range and if_range != etag:
        timestamp = parse_http_date_safe(if_range)
        if timestamp is None or timestamp < int(metadata.st_mtime):
            requested = ""
    # Unsupported units and multipart ranges may be ignored (RFC 9110).
    match = re.fullmatch(r"bytes=(\d{0,20})-(\d{0,20})", requested)
    if match and any(match.groups()):
        first, last = match.groups()
        start = int(first) if first else max(0, size - int(last))
        end = min(int(last), size - 1) if first and last else size - 1
        if start >= size or end < start or (not first and int(last) == 0):
            return HttpResponse(status=416, headers={**headers, "Content-Range": f"bytes */{size}"})
        length = end - start + 1
        return StreamingHttpResponse(_RangeReader(path, start, length), status=206,
            content_type="video/mp4", headers={**headers, "Content-Length": str(length),
                                               "Content-Range": f"bytes {start}-{end}/{size}"})
    headers["Content-Length"] = str(size)
    if request.method == "HEAD":
        return HttpResponse(content_type="video/mp4", headers=headers)
    return FileResponse(path.open("rb"), content_type="video/mp4", headers=headers,
                        filename=filename or "", as_attachment=request.GET.get("download") == "1")
