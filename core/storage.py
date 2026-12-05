"""Private file storage and unique filename generators for protected LMS uploads."""

import os
import uuid
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils.deconstruct import deconstructible


@deconstructible
class PrivateMediaStorage(FileSystemStorage):
    """Store sensitive files outside public MEDIA_ROOT so they require permission checks."""

    def __init__(self, location=None, base_url=None):
        super().__init__(location=location or settings.PRIVATE_MEDIA_ROOT, base_url=base_url)


private_storage = PrivateMediaStorage()


@deconstructible
class UniqueUploadPath:
    """Deconstructible callable producing UUID-prefixed filenames for migrations."""

    def __init__(self, prefix):
        self.prefix = prefix

    def __call__(self, instance, filename):
        base, ext = os.path.splitext(os.path.basename(filename))
        safe_base = ''.join(ch if ch.isalnum() or ch in ('-', '_') else '_' for ch in base)[:48] or 'file'
        return f'{self.prefix}/{uuid.uuid4().hex[:12]}_{safe_base}{ext.lower()}'


def unique_upload_path(prefix):
    return UniqueUploadPath(prefix)
