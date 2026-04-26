from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


class SupabaseStorageError(RuntimeError):
    def __init__(self, message: str, status_code: int = 0):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class SupabaseConfig:
    project_url: str
    service_role_key: str
    bucket: str


@dataclass(frozen=True)
class PublishResult:
    object_path: str
    upload_url: str
    public_url: str
    bytes_uploaded: int
    content_type: str
    cache_control: str


@dataclass(frozen=True)
class DownloadResult:
    object_path: str
    download_url: str
    file_path: Path
    bytes_downloaded: int


def load_supabase_config(
    project_url: str = "",
    service_role_key: str = "",
    bucket: str = "",
    environ: dict[str, str] | None = None,
) -> SupabaseConfig:
    env = environ or os.environ
    resolved_project_url = project_url or env.get("SUPABASE_URL", "")
    resolved_service_role_key = service_role_key or env.get("SUPABASE_SERVICE_ROLE_KEY", "")
    resolved_bucket = bucket or env.get("SUPABASE_STORAGE_BUCKET", "")

    missing = []
    if not resolved_project_url:
        missing.append("SUPABASE_URL")
    if not resolved_service_role_key:
        missing.append("SUPABASE_SERVICE_ROLE_KEY")
    if not resolved_bucket:
        missing.append("SUPABASE_STORAGE_BUCKET")
    if missing:
        raise ValueError(f"Missing Supabase settings: {', '.join(missing)}")

    return SupabaseConfig(
        project_url=resolved_project_url.rstrip("/"),
        service_role_key=resolved_service_role_key,
        bucket=resolved_bucket.strip("/"),
    )


def build_supabase_object_urls(project_url: str, bucket: str, object_path: str) -> tuple[str, str]:
    normalized_base = project_url.rstrip("/")
    normalized_bucket = bucket.strip("/")
    normalized_object_path = object_path.lstrip("/")
    encoded_bucket = quote(normalized_bucket, safe="")
    encoded_object_path = quote(normalized_object_path, safe="/")
    upload_url = f"{normalized_base}/storage/v1/object/{encoded_bucket}/{encoded_object_path}"
    public_url = f"{normalized_base}/storage/v1/object/public/{encoded_bucket}/{encoded_object_path}"
    return upload_url, public_url


class SupabaseStorageClient:
    def __init__(self, config: SupabaseConfig, opener=urlopen):
        self.config = config
        self.opener = opener

    def upload_file(
        self,
        file_path: str | Path,
        object_path: str,
        content_type: str = "application/json; charset=utf-8",
        cache_control: str = "public, max-age=300",
        upsert: bool = True,
        timeout: int = 60,
    ) -> PublishResult:
        path = Path(file_path)
        return self.upload_bytes(
            data=path.read_bytes(),
            object_path=object_path,
            content_type=content_type,
            cache_control=cache_control,
            upsert=upsert,
            timeout=timeout,
        )

    def upload_bytes(
        self,
        data: bytes,
        object_path: str,
        content_type: str = "application/json; charset=utf-8",
        cache_control: str = "public, max-age=300",
        upsert: bool = True,
        timeout: int = 60,
    ) -> PublishResult:
        upload_url, public_url = build_supabase_object_urls(
            self.config.project_url,
            self.config.bucket,
            object_path,
        )
        request = Request(
            upload_url,
            data=data,
            headers={
                "Authorization": f"Bearer {self.config.service_role_key}",
                "apikey": self.config.service_role_key,
                "Content-Type": content_type,
                "cache-control": cache_control,
                "x-upsert": "true" if upsert else "false",
            },
            method="POST",
        )
        try:
            with self.opener(request, timeout=timeout) as response:
                response.read()
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="ignore").strip()
            raise SupabaseStorageError(
                f"Supabase upload failed ({exc.code}): {details}",
                status_code=exc.code,
            ) from exc
        except URLError as exc:
            raise SupabaseStorageError(f"Supabase upload failed: {exc}") from exc

        return PublishResult(
            object_path=object_path.lstrip("/"),
            upload_url=upload_url,
            public_url=public_url,
            bytes_uploaded=len(data),
            content_type=content_type,
            cache_control=cache_control,
        )

    def download_file(
        self,
        object_path: str,
        output_path: str | Path,
        timeout: int = 60,
    ) -> DownloadResult:
        download_url, _ = build_supabase_object_urls(
            self.config.project_url,
            self.config.bucket,
            object_path,
        )
        request = Request(
            download_url,
            headers={
                "Authorization": f"Bearer {self.config.service_role_key}",
                "apikey": self.config.service_role_key,
            },
            method="GET",
        )
        try:
            with self.opener(request, timeout=timeout) as response:
                payload = response.read()
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="ignore").strip()
            raise SupabaseStorageError(
                f"Supabase download failed ({exc.code}): {details}",
                status_code=exc.code,
            ) from exc
        except URLError as exc:
            raise SupabaseStorageError(f"Supabase download failed: {exc}") from exc

        file_path = Path(output_path)
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(payload)
        return DownloadResult(
            object_path=object_path.lstrip("/"),
            download_url=download_url,
            file_path=file_path,
            bytes_downloaded=len(payload),
        )


def publish_result_payload(result: PublishResult) -> dict[str, object]:
    return {
        "object_path": result.object_path,
        "upload_url": result.upload_url,
        "public_url": result.public_url,
        "bytes_uploaded": result.bytes_uploaded,
        "content_type": result.content_type,
        "cache_control": result.cache_control,
    }


def download_result_payload(result: DownloadResult) -> dict[str, object]:
    return {
        "object_path": result.object_path,
        "download_url": result.download_url,
        "file_path": str(result.file_path),
        "bytes_downloaded": result.bytes_downloaded,
    }
