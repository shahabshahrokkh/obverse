"""
File upload validation and private storage utilities.

D11: Private files outside MEDIA_ROOT.
Validation: Real file type via magic bytes / Pillow, max 5MB, random UUID filenames.
Security: Decompression bomb protection with MAX_IMAGE_PIXELS.
"""

import uuid
from pathlib import Path

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.storage import FileSystemStorage, Storage
from django.utils import timezone
from PIL import Image

# Protection against decompression bombs
# (50 million pixels maximum to support 12-48MP mobile photos)
Image.MAX_IMAGE_PIXELS = 50_000_000

# 5 MB maximum file size
MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024

# Allowed magic byte signatures
PDF_MAGIC = b"%PDF-"
JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"


class PrivateFileSystemStorage(Storage):
    """
    Storage for sensitive files outside public MEDIA_ROOT (D11).

    Dynamically delegates to S3Storage (private ACL + presigned temporary URLs,
    no custom_domain) when USE_S3_STORAGE=True, or local FileSystemStorage under
    PRIVATE_MEDIA_ROOT otherwise. Preserves migration deconstruct() signature.
    """

    def deconstruct(self):
        return ("apps.core.files.PrivateFileSystemStorage", [], {})

    def _get_backend(self):
        if getattr(settings, "USE_S3_STORAGE", False):
            from storages.backends.s3 import S3Storage

            return S3Storage(
                bucket_name=settings.AWS_STORAGE_BUCKET_NAME,
                access_key=settings.AWS_ACCESS_KEY_ID,
                secret_key=settings.AWS_SECRET_ACCESS_KEY,
                endpoint_url=getattr(settings, "AWS_S3_ENDPOINT_URL", None),
                region_name=getattr(settings, "AWS_S3_REGION_NAME", None),
                custom_domain=None,
                location=getattr(settings, "AWS_S3_PRIVATE_LOCATION", "media_private"),
                default_acl=getattr(settings, "AWS_S3_PRIVATE_ACL", None),
                querystring_auth=True,
                querystring_expire=getattr(settings, "AWS_PRIVATE_URL_EXPIRY", 300),
                signature_version=getattr(settings, "AWS_S3_SIGNATURE_VERSION", "s3v4"),
                addressing_style=getattr(settings, "AWS_S3_ADDRESSING_STYLE", "auto"),
                file_overwrite=False,
            )
        return FileSystemStorage(location=str(settings.PRIVATE_MEDIA_ROOT), base_url=None)

    def _open(self, name, mode="rb"):
        return self._get_backend().open(name, mode)

    def _save(self, name, content):
        return self._get_backend().save(name, content)

    def delete(self, name):
        return self._get_backend().delete(name)

    def exists(self, name):
        return self._get_backend().exists(name)

    def listdir(self, path):
        return self._get_backend().listdir(path)

    def size(self, name):
        return self._get_backend().size(name)

    def path(self, name):
        return self._get_backend().path(name)

    def url(self, name):
        return self._get_backend().url(name)

    def get_available_name(self, name, max_length=None):
        return self._get_backend().get_available_name(name, max_length=max_length)

    def get_accessed_time(self, name):
        return self._get_backend().get_accessed_time(name)

    def get_created_time(self, name):
        return self._get_backend().get_created_time(name)

    def get_modified_time(self, name):
        return self._get_backend().get_modified_time(name)

    def generate_signed_url(
        self,
        name: str,
        *,
        filename: str = "",
        mime_type: str = "",
        expire: int | None = None,
    ) -> str:
        """Return a temporary presigned download URL for private S3 objects."""
        backend = self._get_backend()
        parameters = {}
        if filename:
            parameters["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        if mime_type:
            parameters["ResponseContentType"] = mime_type
        ttl = expire or getattr(settings, "AWS_PRIVATE_URL_EXPIRY", 300)
        return backend.url(name, parameters=parameters or None, expire=ttl)


private_storage = PrivateFileSystemStorage()


def wholesale_doc_upload_to(instance, filename: str) -> str:
    """Generate unguessable random filename with UUID4 for private documents."""
    ext = Path(filename).suffix.lower()
    random_filename = f"{uuid.uuid4().hex}{ext}"
    now = timezone.now()
    return f"wholesale_docs/{now.year}/{now.month:02d}/{random_filename}"


def get_document_mime_type(filename_or_path: str, header: bytes | None = None) -> str:
    """
    Determine validated MIME type based on header or extension.
    Ensures safe Content-Type headers for download.
    """
    if header:
        if header.startswith(PDF_MAGIC):
            return "application/pdf"
        if header.startswith(JPEG_MAGIC):
            return "image/jpeg"
        if header.startswith(PNG_MAGIC):
            return "image/png"

    ext = Path(filename_or_path).suffix.lower()
    mapping = {
        ".pdf": "application/pdf",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
    }
    return mapping.get(ext, "application/octet-stream")


def validate_wholesale_document(file) -> None:
    """
    Validate uploaded wholesale documents:
    1. Maximum size limit (5MB)
    2. File extension (.pdf, .jpg, .jpeg, .png)
    3. Magic bytes / header inspection (PDF, JPEG, PNG)
    4. Image verification via Pillow (with MAX_IMAGE_PIXELS protection)
    """
    if file.size > MAX_FILE_SIZE_BYTES:
        raise ValidationError(
            f"حجم فایل نمی‌تواند بیشتر از ۵ مگابایت باشد "
            f"(حجم فعلی: {file.size / (1024 * 1024):.1f}MB).",
            code="file_too_large",
        )

    ext = Path(file.name).suffix.lower()
    if ext not in [".pdf", ".jpg", ".jpeg", ".png"]:
        raise ValidationError(
            "فقط فرمت‌های PDF، JPG و PNG مجاز هستند.",
            code="invalid_file_extension",
        )

    # Read first 16 bytes for magic check
    pos = file.tell()
    file.seek(0)
    header = file.read(16)
    file.seek(pos)

    is_pdf = header.startswith(PDF_MAGIC)
    is_jpeg = header.startswith(JPEG_MAGIC)
    is_png = header.startswith(PNG_MAGIC)

    if not (is_pdf or is_jpeg or is_png):
        raise ValidationError(
            "محتوای فایل با پسوند آن همخوانی ندارد یا فایل مخدوش است.",
            code="invalid_file_content",
        )

    # Validate image integrity with Pillow
    if is_jpeg or is_png:
        try:
            file.seek(0)
            img = Image.open(file)
            img.verify()
            # After verify(), re-open to check dimensions and structural integrity
            file.seek(0)
            img = Image.open(file)
            if img.width * img.height > Image.MAX_IMAGE_PIXELS:
                raise ValidationError(
                    "ابعاد تصویر بیش از حد مجاز است (Decompression Bomb Protection).",
                    code="image_too_large",
                )
            img.load()  # Will raise if corrupt
            file.seek(pos)
        except (Image.DecompressionBombError, Image.DecompressionBombWarning) as e:
            file.seek(pos)
            raise ValidationError(
                "ابعاد تصویر بیش از حد مجاز است (Decompression Bomb Protection).",
                code="image_too_large",
            ) from e
        except ValidationError:
            file.seek(pos)
            raise
        except Exception as e:
            file.seek(pos)
            raise ValidationError(
                "فایل تصویر مخدوش است یا باز نمی‌شود.",
                code="corrupt_image",
            ) from e
