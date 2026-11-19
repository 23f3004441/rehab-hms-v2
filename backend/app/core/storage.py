"""
Persistent File & Document Storage Abstraction Layer
Supports Local filesystem storage (with path traversal security) and Cloud Object Storage (AWS S3, Cloudflare R2, MinIO, GCS).
"""
from __future__ import annotations
import os
import re
import uuid
import mimetypes
from pathlib import Path
from datetime import datetime
from typing import Optional

BASE_DIR = Path(__file__).resolve().parents[3]
LOCAL_UPLOAD_DIR = Path(os.getenv("STORAGE_LOCAL_DIR", BASE_DIR / "uploads"))
STORAGE_BACKEND = os.getenv("STORAGE_BACKEND", "local").lower()

# Ensure local upload directory exists
try:
    LOCAL_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
except Exception:
    pass

class StorageResult:
    def __init__(self, key: str, url: str, filename: str, content_type: str, size: int):
        self.key = key
        self.url = url
        self.filename = filename
        self.content_type = content_type
        self.size = size

    def to_dict(self) -> dict:
        return {
            "key": self.key,
            "url": self.url,
            "filename": self.filename,
            "content_type": self.content_type,
            "size": self.size
        }

def sanitize_filename(filename: str) -> str:
    """Strips directory traversal sequences and unsafe characters."""
    clean = re.sub(r'[^a-zA-Z0-9_.-]', '_', os.path.basename(filename))
    return clean or "document.bin"

class StorageManager:
    """Manages file storage across local disk or S3-compatible cloud storage."""
    
    def __init__(self):
        self.backend = STORAGE_BACKEND
        self.s3_client = None
        self.bucket = os.getenv("S3_BUCKET_NAME", "hospai-clinical-docs")
        
        if self.backend in ("s3", "r2", "minio"):
            try:
                import boto3
                from botocore.config import Config
                
                endpoint_url = os.getenv("S3_ENDPOINT_URL")
                aws_access_key = os.getenv("S3_ACCESS_KEY_ID") or os.getenv("AWS_ACCESS_KEY_ID")
                aws_secret_key = os.getenv("S3_SECRET_ACCESS_KEY") or os.getenv("AWS_SECRET_ACCESS_KEY")
                region_name = os.getenv("S3_REGION", "ap-south-1")

                self.s3_client = boto3.client(
                    "s3",
                    endpoint_url=endpoint_url,
                    aws_access_key_id=aws_access_key,
                    aws_secret_access_key=aws_secret_key,
                    region_name=region_name,
                    config=Config(signature_version="s3v4")
                )
            except Exception as e:
                # Fallback to local storage if boto3 or credentials fail
                self.backend = "local"

    def save_bytes(self, data: bytes, filename: str, content_type: Optional[str] = None) -> StorageResult:
        """Saves file bytes to the configured storage backend."""
        clean_name = sanitize_filename(filename)
        ext = os.path.splitext(clean_name)[1].lower()
        if not content_type:
            content_type, _ = mimetypes.guess_type(clean_name)
            content_type = content_type or "application/octet-stream"

        # Content-addressed or date-partitioned storage key
        now_dt = datetime.now()
        date_folder = now_dt.strftime("%Y/%m")
        unique_id = uuid.uuid4().hex[:12]
        file_key = f"{date_folder}/{unique_id}_{clean_name}"

        if self.backend == "s3" and self.s3_client:
            self.s3_client.put_object(
                Bucket=self.bucket,
                Key=file_key,
                Body=data,
                ContentType=content_type
            )
            # Pre-signed or CDN URL
            url = f"/api/storage/file/{file_key}"
            return StorageResult(file_key, url, clean_name, content_type, len(data))

        # Local storage
        dest_dir = LOCAL_UPLOAD_DIR / date_folder
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / f"{unique_id}_{clean_name}"
        dest_path.write_bytes(data)

        url = f"/api/storage/file/{file_key}"
        return StorageResult(file_key, url, clean_name, content_type, len(data))

    def get_bytes(self, file_key: str) -> tuple[bytes, str]:
        """Retrieves file bytes and content type."""
        # Prevent path traversal
        clean_key = os.path.normpath(file_key).replace("\\", "/")
        if ".." in clean_key:
            raise ValueError("Invalid file key path traversal.")

        if self.backend == "s3" and self.s3_client:
            obj = self.s3_client.get_object(Bucket=self.bucket, Key=clean_key)
            return obj["Body"].read(), obj.get("ContentType", "application/octet-stream")

        local_path = (LOCAL_UPLOAD_DIR / clean_key).resolve()
        # Verify the resolved path is within LOCAL_UPLOAD_DIR
        if not str(local_path).startswith(str(LOCAL_UPLOAD_DIR.resolve())):
            raise ValueError("Access outside upload directory is forbidden.")

        if not local_path.is_file():
            raise FileNotFoundError(f"File {clean_key} not found.")

        content_type, _ = mimetypes.guess_type(str(local_path))
        return local_path.read_bytes(), content_type or "application/octet-stream"

    def delete_file(self, file_key: str) -> bool:
        """Deletes a file from the storage backend."""
        clean_key = os.path.normpath(file_key).replace("\\", "/")
        if ".." in clean_key:
            return False

        if self.backend == "s3" and self.s3_client:
            try:
                self.s3_client.delete_object(Bucket=self.bucket, Key=clean_key)
                return True
            except Exception:
                return False

        local_path = (LOCAL_UPLOAD_DIR / clean_key).resolve()
        if str(local_path).startswith(str(LOCAL_UPLOAD_DIR.resolve())) and local_path.is_file():
            local_path.unlink()
            return True
        return False

# Global storage instance
storage = StorageManager()
