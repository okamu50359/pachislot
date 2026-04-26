from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from pachislot_predictor.publish import (
    SupabaseConfig,
    SupabaseStorageClient,
    build_supabase_object_urls,
    load_supabase_config,
)


class FakeResponse:
    def __init__(self, payload: bytes = b"{}") -> None:
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        return None

    def read(self) -> bytes:
        return self.payload


class RecordingOpener:
    def __init__(self, payload: bytes = b"{}") -> None:
        self.payload = payload
        self.requests = []

    def __call__(self, request, timeout: int = 60):
        self.requests.append((request, timeout))
        return FakeResponse(self.payload)


class PublishTest(unittest.TestCase):
    def test_build_supabase_object_urls(self) -> None:
        upload_url, public_url = build_supabase_object_urls(
            "https://example.supabase.co/",
            "public-data",
            "/payloads/pachislot payload.json",
        )
        self.assertEqual(
            upload_url,
            "https://example.supabase.co/storage/v1/object/public-data/payloads/pachislot%20payload.json",
        )
        self.assertEqual(
            public_url,
            "https://example.supabase.co/storage/v1/object/public/public-data/payloads/pachislot%20payload.json",
        )

    def test_load_supabase_config_uses_environment_defaults(self) -> None:
        config = load_supabase_config(
            environ={
                "SUPABASE_URL": "https://example.supabase.co",
                "SUPABASE_SERVICE_ROLE_KEY": "secret",
                "SUPABASE_STORAGE_BUCKET": "public-data",
            }
        )
        self.assertEqual(config.project_url, "https://example.supabase.co")
        self.assertEqual(config.service_role_key, "secret")
        self.assertEqual(config.bucket, "public-data")

    def test_upload_file_sends_supabase_headers(self) -> None:
        opener = RecordingOpener()
        client = SupabaseStorageClient(
            SupabaseConfig(
                project_url="https://example.supabase.co",
                service_role_key="secret",
                bucket="public-data",
            ),
            opener=opener,
        )
        with TemporaryDirectory() as temp_dir:
            payload_path = Path(temp_dir) / "payload.json"
            payload_path.write_text("{\"ok\":true}", encoding="utf-8")
            result = client.upload_file(
                file_path=payload_path,
                object_path="payload/pachislot_payload.json",
            )

        request, timeout = opener.requests[0]
        headers = {key.lower(): value for key, value in request.header_items()}
        self.assertEqual(timeout, 60)
        self.assertEqual(request.get_method(), "POST")
        self.assertEqual(headers["authorization"], "Bearer secret")
        self.assertEqual(headers["apikey"], "secret")
        self.assertEqual(headers["x-upsert"], "true")
        self.assertEqual(result.bytes_uploaded, 11)

    def test_download_file_writes_response_body(self) -> None:
        opener = RecordingOpener(payload=b"runtime-state")
        client = SupabaseStorageClient(
            SupabaseConfig(
                project_url="https://example.supabase.co",
                service_role_key="secret",
                bucket="public-data",
            ),
            opener=opener,
        )
        with TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "state.zip"
            result = client.download_file(
                object_path="state/runtime_state.zip",
                output_path=output_path,
            )
            self.assertEqual(output_path.read_bytes(), b"runtime-state")
            self.assertEqual(result.bytes_downloaded, 13)


if __name__ == "__main__":
    unittest.main()
